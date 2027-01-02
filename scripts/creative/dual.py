"""Private 2 × 5080 Edit-2511 capacity probe. Never imported by a deployed editor.

Use the same node implementations and sampling parameters as the fixed studio graph.
Stage the vision encoder first, free it, then place two contiguous sets of blocks.
The split is serial and makes no claim of simultaneous compute.
"""

import gc
import sys
import time
from pathlib import Path


def engine(cpu=False):
    import torch

    if cpu:
        assert not list(Path("/dev").glob("nvidia*"))
    else:
        assert torch.cuda.device_count() == 2
        assert all(torch.cuda.get_device_name(i).endswith("5080") for i in range(2))
    sys.path.insert(0, "/opt/ComfyUI")
    sys.argv = [
        "comfy",
        "--disable-all-custom-nodes",
        "--base-directory",
        "/tmp" if cpu else "/workspace/ComfyUI",
    ]
    if cpu:
        sys.argv.append("--cpu")
    import comfy.options

    comfy.options.enable_args_parsing()
    import comfy.model_management as management
    import nodes
    from comfy import sd, utils
    from comfy_extras.nodes_cfg import CFGNorm
    from comfy_extras.nodes_model_advanced import ModelSamplingAuraFlow
    from comfy_extras.nodes_qwen import TextEncodeQwenImageEditPlus
    from comfy_extras.nodes_sd3 import EmptySD3LatentImage

    return (
        torch,
        management,
        sd,
        utils,
        nodes,
        CFGNorm,
        EmptySD3LatentImage,
        ModelSamplingAuraFlow,
        TextEncodeQwenImageEditPlus,
    )


def distribute(net, torch, check, report):
    front, back = (torch.device("cuda", i) for i in range(2))
    blocks = net.transformer_blocks
    assert len(blocks) == 60 and not list(net.parameters(recurse=False))
    for name, child in net.named_children():
        if name != "transformer_blocks":
            child.to(front)
    # Positional embeddings, attention masks and timestep are shared by all
    # blocks within a forward pass. Copy each only once across the boundary.
    cache = {}
    traffic = report["boundary"] = {"forwards": 0, "activation_bytes": 0}

    def send(tensor, device):
        if not isinstance(tensor, torch.Tensor) or tensor.device == device:
            return tensor
        traffic["activation_bytes"] += tensor.numel() * tensor.element_size()
        return tensor.to(device)

    def transfer(module, args, kwargs):
        assert not args
        if module is blocks[30]:
            check()
            cache.clear()
            traffic["forwards"] += 1
        torch.cuda.set_device(back)
        inputs = {}
        for name, value in kwargs.items():
            if name in ("temb", "encoder_hidden_states_mask", "image_rotary_emb"):
                if name not in cache:
                    cache[name] = send(value, back)
                inputs[name] = cache[name]
            else:
                inputs[name] = send(value, back)
        return args, inputs

    def finish(module, args, output):
        cache.clear()
        torch.cuda.set_device(front)
        return tuple(send(v, front) for v in output)

    for i, block in enumerate(blocks):
        check()
        device = front if i < 30 else back
        block.to(device)
        if i >= 30:
            block.register_forward_pre_hook(transfer, with_kwargs=True)
    blocks[-1].register_forward_hook(finish)

    def verify():
        counts = [0, 0]
        for i, block in enumerate(blocks):
            index = int(i >= 30)
            weights = list(block.parameters())
            assert weights and all(t.device == (front, back)[index] for t in weights)
            counts[index] += 1
        return counts

    report["blocks_before"] = verify()
    return verify


def run(store, project, revision, params, report, artifact, check):
    import image_studio as studio
    import numpy as np
    from PIL import Image

    torch, mgmt, sd, utils, nodes, CFGNorm, Empty, Shift, Plus = engine()
    root = store.base / "models"
    assert params["variant"] == "fp8mixed"
    store.verify(studio.qwen_edit.MODEL)

    def sync():
        for i in range(2):
            torch.cuda.synchronize(i)
        check()
        return time.monotonic()

    def trim():
        mgmt.unload_all_models()
        gc.collect()
        mgmt.soft_empty_cache()
        for i in range(2):
            with torch.cuda.device(i):
                torch.cuda.empty_cache()

    def encode(graph, images, vae):
        clip = sd.load_clip(
            [str(root / "text_encoders" / graph["2"]["inputs"]["clip_name"])],
            clip_type=sd.CLIPType.QWEN_IMAGE,
            disable_dynamic=True,
        )
        return tuple(
            Plus.execute(clip, graph[node]["inputs"]["prompt"], vae, *images)[0]
            for node in ("6", "7")
        )

    def diffuse(graph, positive, negative, row):
        start = sync()
        model = sd.load_diffusion_model(
            str(root / "diffusion_models" / graph["1"]["inputs"]["unet_name"]),
            disable_dynamic=True,
        )
        model = Shift().patch_aura(model, shift=graph["4"]["inputs"]["shift"])[0]
        model = CFGNorm.execute(model, strength=graph["5"]["inputs"]["strength"])[0]
        # Apply the sampling object patch without letting a subsequent single-device
        # auto-placement undo the cut. This affects only this disposable process.
        model.patch_model(load_weights=False)
        verify = distribute(model.model.diffusion_model, torch, check, row)
        original = mgmt.load_models_gpu

        def remaining(models, *args, **kwargs):
            other = [m for m in models if m.model is not model.model]
            if other:
                return original(other, *args, **kwargs)

        latent = Empty.execute(**graph["8"]["inputs"])[0]
        config = graph["10"]["inputs"]
        loaded = sync()
        row["load_s"] = loaded - start
        mgmt.load_models_gpu = remaining
        try:
            samples = nodes.KSampler().sample(
                model,
                config["seed"],
                config["steps"],
                config["cfg"],
                config["sampler_name"],
                config["scheduler"],
                positive,
                negative,
                latent,
                denoise=config["denoise"],
            )[0]
            row["denoise_s"] = sync() - loaded
            row["blocks_after"] = verify()
            assert row["boundary"]["forwards"] >= config["steps"]
            return samples
        finally:
            mgmt.load_models_gpu = original
            torch.cuda.set_device(0)
            model.unpatch_model(unpatch_weights=False)

    rows = report["renders"] = []
    with torch.inference_mode():
        for case in params["cases"]:
            start = sync()
            row = dict(case, state="failed", cold=True, edge=1024, peaks=[0, 0, 0, 0])
            rows.append(row)
            for i in range(2):
                torch.cuda.reset_peak_memory_stats(i)
            try:
                request = store.validate_request(
                    {
                        "project": project,
                        "operation": "generate",
                        "width": 1024,
                        "height": 1024,
                        "steps": 40,
                        "prompt": case["prompt"],
                        "seed": case["seed"],
                        "model": case["model"],
                        "revision": revision,
                        "rights": True,
                    }
                )
                refs = row["refs"] = request["references"]
                graph = studio.qwen_edit.graph(
                    request["conditioning"], case["seed"], refs
                )
                images = [
                    torch.from_numpy(
                        np.asarray(store.image(src).convert("RGB"), dtype=np.float32)
                        / 255.0
                    )[None]
                    for src in refs
                ]
                state, meta = utils.load_torch_file(
                    str(root / "vae" / graph["3"]["inputs"]["vae_name"]),
                    return_metadata=True,
                )
                vae = sd.VAE(sd=state, metadata=meta)
                del state
                positive, negative = encode(graph, images, vae)
                trim()
                row["encode_s"] = sync() - start
                samples = diffuse(graph, positive, negative, row)
                trim()
                decoded = sync()
                options = {
                    k: v
                    for k, v in graph["11"]["inputs"].items()
                    if k not in ("samples", "vae")
                }
                out = nodes.VAEDecodeTiled().decode(vae, samples, **options)[0]
                assert (
                    tuple(out.shape) == (1, 1024, 1024, 3) and torch.isfinite(out).all()
                )
                img = Image.fromarray(
                    (out[0].clamp(0, 1) * 255).to(torch.uint8).cpu().numpy()
                )
                name = case["name"] + ".png"
                Path(name).write_bytes(studio.png(img))
                artifact(name)
                row["decode_and_save_s"] = sync() - decoded
                row["state"] = "complete"
                del samples, positive, negative, vae, out
                trim()
            finally:
                row["seconds"] = round(time.monotonic() - start, 4)
                row["allocator_peak_mib"] = [
                    torch.cuda.max_memory_reserved(i) / 2**20 for i in range(2)
                ]
                row["peaks"][0] = max(row["allocator_peak_mib"])
                row["peaks"][3] = int(Path("/sys/fs/cgroup/memory.peak").read_text())
    return {"attempts": len(rows)}
