"""Qwen-Image-Edit-2511. Fixed, local ComfyUI graph for Image Studio Pro."""

import os

MODEL = "qwen-image-edit-2511-fp8mixed"
REVISION = "f68ace85e60b4a02a323e394253731947657b7d2"
FILES = (
    (
        "diffusion_models/qwen_image_edit_2511_fp8mixed.safetensors",
        20533762817,
        "c9fdc158e46d3b61ef75f21ae866ca2fe808bf4a53643120d1c1e87c19280a4e",
    ),
    (
        "text_encoders/qwen_2.5_vl_7b_fp8_scaled.safetensors",
        9384670680,
        "cb5636d852a0ea6a9075ab1bef496c0db7aef13c02350571e388aea959c5c0b4",
    ),
    (
        "vae/qwen_image_vae.safetensors",
        253806246,
        "a70580f0213e67967ee9c95f05bb400e8fb08307e017a924bf3441223e023d1f",
    ),
)


def verify(app, verified=None):
    links = []
    for relative, size, digest in FILES:
        path = app.MODEL_CACHE_ROOT / MODEL / relative
        if not (
            path.is_file()
            and path.resolve() == path
            and path.stat().st_size == size
            and os.statvfs(path).f_flag & os.ST_RDONLY
        ):
            raise ValueError("The verified Qwen Edit cache is unavailable.")
        identity = (path, path.stat().st_ino, path.stat().st_mtime_ns, digest)
        if verified is not None and identity not in verified:
            if app._sha256_file(path) != digest:
                raise ValueError("Qwen Edit checkpoint verification failed.")
            verified.add(identity)
        links.append((path, "models/" + relative))
    if not app._ensure_comfy_shared_links(MODEL, links):
        raise ValueError("A local model conflicts with the Qwen Edit cache.")
    return True


def graph(prompt, seed, names, *, variant="fp8mixed", portrait_anchor=False):
    if variant not in ("fp8mixed", "bf16", "int8_convrot") or not 1 <= len(names) <= 3:
        raise ValueError("Qwen Edit accepts one to three approved views.")
    nodes = {}

    def add(key, operation, **inputs):
        nodes[key] = {"class_type": operation, "inputs": inputs}
        return [key, 0]

    model = add(
        "1",
        "UNETLoader",
        unet_name=f"qwen_image_edit_2511_{variant}.safetensors",
        weight_dtype="default",
    )
    clip = add(
        "2",
        "CLIPLoader",
        clip_name="qwen_2.5_vl_7b_fp8_scaled.safetensors",
        type="qwen_image",
        device="default",
    )
    vae = add("3", "VAELoader", vae_name="qwen_image_vae.safetensors")
    images = {
        "image" + str(i): add(str(20 + i), "LoadImage", image=name)
        for i, name in enumerate(names, 1)
    }
    model = add("4", "ModelSamplingAuraFlow", model=model, shift=3.1)
    model = add("5", "CFGNorm", model=model, strength=1.0)
    # The Comfy-Org package specifies its own reference method. The Plus node
    # jointly encodes up to three vision inputs and independently appends their VAE latents.
    positive = add(
        "6", "TextEncodeQwenImageEditPlus", clip=clip, vae=vae, prompt=prompt, **images
    )
    negative = add(
        "7", "TextEncodeQwenImageEditPlus", clip=clip, vae=vae, prompt="", **images
    )
    if portrait_anchor:
        # Private comparison, never a request parameter. Use all approved
        # portraits for vision tokens and only the primary view for layout.
        if len(names) < 2:
            raise ValueError("The portrait study needs two or three views.")
        for node in ("6", "7"):
            nodes[node]["inputs"].pop("vae")
        first = add("30", "VAEEncode", pixels=images["image1"], vae=vae)
        positive = add("31", "ReferenceLatent", conditioning=positive, latent=first)
        negative = add("32", "ReferenceLatent", conditioning=negative, latent=first)
    latent = add("8", "EmptySD3LatentImage", width=1024, height=1024, batch_size=1)
    samples = add(
        "10",
        "KSampler",
        model=model,
        positive=positive,
        negative=negative,
        latent_image=latent,
        seed=seed,
        steps=40,
        cfg=4.0,
        sampler_name="euler",
        scheduler="simple",
        denoise=1.0,
    )
    decoded = add(
        "11",
        "VAEDecodeTiled",
        samples=samples,
        vae=vae,
        tile_size=512,
        overlap=64,
        temporal_size=64,
        temporal_overlap=8,
    )
    add("9", "SaveImage", images=decoded, filename_prefix="studio")
    return nodes
