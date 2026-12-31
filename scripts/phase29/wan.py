"""One private Wan lane, executed by the signed rental probe with exactly one CUDA device."""
import json
import os
from pathlib import Path
import sys
import time

import av
import numpy as np
from PIL import Image
import torch

started = time.monotonic()
settings = json.loads(sys.stdin.readline())
sys.argv[1:] = []
sys.path.insert(0, "/opt/ComfyUI")
import comfy.options
comfy.options.enable_args_parsing()
import comfy.sd
import comfy.utils
import nodes
from comfy_extras.nodes_model_advanced import ModelSamplingSD3
from comfy_extras.nodes_wan import Wan22ImageToVideoLatent


@torch.inference_mode()
def render():
    assert torch.cuda.device_count() == 1
    sampler, scheduler, guidance = settings.get("sampling", ("uni_pc", "simple", 5.))
    if (sampler, scheduler, guidance) not in (
            ("uni_pc", "simple", 5.), ("uni_pc", "simple", 3.5),
            ("dpmpp_2m", "simple", 3.5), ("euler", "simple", 3.5)):
        raise ValueError("Unsupported qualification recipe")
    torch.set_num_threads(2)
    root = Path("/opt/coresome/models/wan2.2-ti2v-5b")
    assert os.statvfs(root).f_flag & os.ST_RDONLY
    width, height, length = settings["target"]
    clip = comfy.sd.load_clip([str(root/"text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors")],
                              clip_type=comfy.sd.CLIPType.WAN, disable_dynamic=True)
    encoder = nodes.CLIPTextEncode()
    positive = encoder.encode(clip, settings["prompt"])[0]
    negative = encoder.encode(clip, "jitter, sudden cut, distorted architecture, text, watermark, flicker")[0]
    del clip
    comfy.model_management.unload_all_models()
    state, metadata = comfy.utils.load_torch_file(str(root/"vae/wan2.2_vae.safetensors"), return_metadata=True)
    vae = comfy.sd.VAE(sd=state, metadata=metadata)
    del state
    reference = None
    overlap = settings.get("overlap", 0)
    if overlap:
        from collections import deque
        assert overlap in (1, 5, 9, 13, 17) and overlap < length
        with av.open(settings["source"]) as clip:
            history = deque((f.to_ndarray(format="rgb24") for f in clip.decode(video=0)), maxlen=overlap)
        assert len(history) == overlap
        reference = torch.from_numpy(np.stack(history)).float().div_(255)
    elif settings["source"]:
        with Image.open(settings["source"]) as im:
            reference = torch.from_numpy(np.array(im.convert("RGB"))).unsqueeze(0).float().div_(255)
    latent, = Wan22ImageToVideoLatent.execute(vae, width, height, length, 1, start_image=reference).result
    refinement = None
    if settings.get("refine"):
        with av.open(settings["refine"]) as clip:
            assert clip.streams.video[0].average_rate == 24
            frames = np.stack([f.to_ndarray(format="rgb24") for f in clip.decode(video=0)])
        assert frames.shape == (length,736,1280,3) and width == 1920 and height == 1088
        compressed = vae.encode(torch.from_numpy(frames).float()/255.)
        refinement = dict(method="VAE encode, spatial latent interpolation, anchored diffusion",
                          input=list(frames.shape), input_latent=list(compressed.shape),
                          denoise=settings["denoise"])
        del frames
        grown = torch.nn.functional.interpolate(compressed.float(),size=latent["samples"].shape[-3:],
                                                mode="trilinear",align_corners=False)
        latent["samples"][:,:,1:] = grown[:,:,1:]
        del compressed, grown
    model = comfy.sd.load_diffusion_model(str(root/"diffusion_models/wan2.2_ti2v_5B_fp16.safetensors"),
                                          disable_dynamic=True)
    model = ModelSamplingSD3().patch(model, settings.get("shift",8.))[0]
    torch.cuda.synchronize()
    previous_mode = comfy.model_management.vram_state
    if settings.get("stream_weights"):
        # This process owns one lane. Keep activations on GPU and stage individual
        # layers with the runtime's existing offload implementation.
        comfy.model_management.vram_state = comfy.model_management.VRAMState.NO_VRAM
    sampling = time.monotonic()
    generated = nodes.KSampler().sample(model, settings["seed"], settings["steps"], guidance,
                                        sampler, scheduler, positive, negative, latent, denoise=settings.get("denoise",1.))[0]
    torch.cuda.synchronize()
    sampled = time.monotonic()
    del model
    comfy.model_management.vram_state = previous_mode
    comfy.model_management.unload_all_models()
    samples = generated["samples"]
    tiling = settings.get("tiles")
    def decoded_frames():
        import gc
        gc.collect()
        torch.cuda.empty_cache()
        if not settings.get("stream_decode"):
            pixels = vae.decode_tiled(samples, **tiling) if tiling else vae.decode(samples)
            pixels = pixels.reshape(-1, height, width, 3)
            assert len(pixels) == length and pixels.isfinite().all()
            yield from pixels
            return
        # Only VAE decoding is windowed. The denoiser saw the whole latent sequence.
        cursor = 0
        for start in range(0, samples.shape[2], 9):
            end = min(start + 12, samples.shape[2])
            decoded = vae.decode_tiled(samples[:, :, start:end].contiguous(), **tiling)
            block = decoded.reshape(-1, height, width, 3)
            assert len(block) == 4*(end-start-1)+1
            for rgb in block[cursor-4*start:]:
                assert rgb.isfinite().all()
                yield rgb
                cursor += 1
            del block, decoded
            if end == samples.shape[2]:
                break
        assert cursor == length
    with av.open(settings["output"], "w", options={"movflags":"+faststart"}) as out:
        track = out.add_stream("libx264", rate=24)
        track.width, track.height, track.pix_fmt = width, height, "yuv420p"
        track.options = {"crf":"15", "preset":"fast", "threads":"2"}
        for n, rgb in enumerate(decoded_frames()):
            frame = av.VideoFrame.from_ndarray(rgb.mul(255).round().clamp(0, 255).byte().cpu().numpy(), format="rgb24")
            frame.pts = n
            out.mux(track.encode(frame))
        out.mux(track.encode())
    with av.open(settings["output"]) as src:
        assert src.streams.video[0].average_rate == 24
        count, change, previous = 0, [], None
        for frame in src.decode(video=0):
            assert (frame.width, frame.height, frame.pts*frame.time_base*24) == (width, height, count)
            tiny = frame.reformat(width=96, height=54, format="gray").to_ndarray().astype(float)
            if previous is not None:
                change.append(float(np.abs(previous-tiny).mean()))
            previous = tiny
            count += 1
        assert count == length
        frame.to_image().save(settings["output"]+".png")
    return dict(latent=list(samples.shape), decoded_shape=[count, height, width, 3], shift_used=settings.get("shift",8.),
                sampler=sampler,scheduler=scheduler,guidance=guidance,native_fps=24,enhancement=refinement,context_frames=overlap,
                prep_s=sampling-started, sample_s=sampled-sampling, seconds=time.monotonic()-started,
                torch_peak_bytes=torch.cuda.max_memory_reserved(), decoded=count, fps=24,
                mean_luma_change=float(np.mean(change)), frozen_pairs=sum(x<.05 for x in change),
                max_luma_change=max(change), name=torch.cuda.get_device_name())


Path(settings["output"]+".json").write_text(json.dumps(render()))
