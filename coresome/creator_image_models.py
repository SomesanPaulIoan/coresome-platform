"""Fixed, text-only candidate graphs. Reuse the attested Qwen encoder in the Klein cache."""
import os

ZIMAGE = "z-image-turbo-bf16"
BASE = "flux2-klein-base-4b"
PINS = {
    ZIMAGE: "6fc90a3b1b653e935a0d175e260736de25b84df5",
    BASE: "a3b4f4849157f664bdbc776fd7453c2783562f4d",
}
FILES = {
    ZIMAGE: (
        ("diffusion_models/z_image_turbo_bf16.safetensors",12309866400,
         "2407613050b809ffdff18a4ac99af83ea6b95443ecebdf80e064a79c825574a6"),
        ("vae/ae.safetensors",335304388,"afc8e28272cd15db3919bacdb6918ce9c1ed22e96cb12c4d5ed0fba823529e38"),
    ),
    BASE: (("diffusion_models/flux-2-klein-base-4b.safetensors",7751105712,
            "9c5fed22b76baea749d88fc2abe3ad53245e7b21a0d353a762665eea00043b92"),),
}


def links(app, model, verified=None):
    files=[]
    for relative,size,digest in FILES[model]:
        source=app.MODEL_CACHE_ROOT/model/relative
        dest="models/"+relative
        if (not source.is_file() or source.resolve()!=source or source.stat().st_size!=size
                or not os.statvfs(source).f_flag & os.ST_RDONLY):
            raise ValueError("The required read-only checkpoint is missing.")
        identity=(source,source.stat().st_ino,source.stat().st_mtime_ns,digest)
        if verified is not None and identity not in verified:
            if app._sha256_file(source)!=digest:
                raise ValueError("Checkpoint verification failed.")
            verified.add(identity)
        files.append((source,dest))
    if not app._ensure_comfy_shared_links(model,files):
        raise ValueError("A workspace file conflicts with the model cache.")
    return files


def graph(app, model, width, height, prompt, seed, *, compact=False):
    if model not in PINS:
        raise ValueError("Unknown image model.")
    _,g=app._comfy_workflow(dict(model_id="flux2-klein-4b",workflow="text_to_image",
                                width=width,height=height,prompt=prompt,seed=seed,steps=4))
    if compact:
        g["70"]["inputs"]["weight_dtype"]="fp8_e4m3fn"
    if model==BASE:
        g["70"]["inputs"]["unet_name"]="flux-2-klein-base-4b.safetensors"
        g["76"]={"class_type":"CLIPTextEncode","inputs":{"clip":["71",0],"text":""}}
        g["63"]["inputs"]["cfg"]=4.
        g["62"]["inputs"]["steps"]=50
        return g
    g={k:g[k] for k in ("9","65","70","71","72","74","76")}
    g["70"]["inputs"]["unet_name"]="z_image_turbo_bf16.safetensors"
    g["71"]["inputs"]["type"]="lumina2"
    g["72"]["inputs"]["vae_name"]="ae.safetensors"
    g["66"]={"class_type":"EmptySD3LatentImage","inputs":{"width":width,"height":height,"batch_size":1}}
    g["67"]={"class_type":"ModelSamplingAuraFlow","inputs":{"model":["70",0],"shift":3.0}}
    g["64"]={"class_type":"KSampler","inputs":{"model":["67",0],"positive":["74",0],"negative":["76",0],
             "seed":seed,"steps":9,"cfg":1.0,"sampler_name":"euler","scheduler":"simple",
             "latent_image":["66",0],"denoise":1.0}}
    return g
