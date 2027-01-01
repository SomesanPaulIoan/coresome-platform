"""One publisher expert in VRAM at a time. Preserve every solver state across the handoff."""
import hashlib
import os
import sys
import time

import torch
import numpy as np
from PIL import Image,ImageOps
from safetensors import safe_open

from flow import UniPC
from meters import Meter,memory,memory_host,clear,convert,census,encode,stream
from transformer import Expert
import umt5


def digest(z):
    return hashlib.sha256(z.detach().cpu().contiguous().view(torch.uint8).numpy().tobytes()).hexdigest()


def load(params,stage,report,check,meter):
    model=params["checkpoint"]
    expert=Expert(params["boards"],params["task"],meter)
    record=dict(expert=stage,shards=[],order=expert.order)
    report["experts"].append(record)
    for name in sorted(model[2]):
        if not name.startswith(stage+"-"):
            continue
        file=stream(model,name,check,report["downloads"],report)
        report["phase"]="load "+name
        t=time.monotonic()
        size=0
        with safe_open(name,framework="pt",device="cpu") as f:
            for k in f.keys():
                check()
                w=f.get_tensor(k)
                size+=w.nbytes
                expert.tensor(k,w)
                del w
        memory()
        record["shards"].append(dict(name=name,bytes=size,transfer_and_load_s=time.monotonic()-t))
        file.unlink()
    assert len(record["shards"])==6
    expert.verify()
    return expert


def conditioning(vae,fmt,source,frames):
    with Image.open(source) as image:
        pixels=ImageOps.fit(image.convert("RGB"),(1920,1088),method=Image.Resampling.LANCZOS)
    video=torch.full((frames,1088,1920,3),.5)
    video[0]=torch.from_numpy(np.array(pixels)).float()/255
    z=fmt.process_in(vae.encode(video)).float().cpu()
    count=(frames-1)//4+1
    assert z.shape==(1,16,count,136,240) and z.isfinite().all()
    mask=torch.zeros(1,4,count,136,240)
    mask[:,:,0]=1
    return torch.cat([mask,z],dim=1)


class Scene:
    def __init__(self,task,job,kind,seed,report,initial):
        self.x=initial.clone()
        self.solver=UniPC(task,job["steps"])
        self.kind=kind
        self.name=f"{kind}-{seed}"
        self.info=dict(precision=kind,seed=seed,initial_sha256=digest(self.x),stages=[])
        report["runs"].append(self.info)

    def advance(self,model,emb,image,stage,measure,check,deadline):
        solver=self.solver
        first=solver.i
        begin=digest(self.x)
        entry=dict(expert=stage,initial_sha256=begin,first=first,steps=[],pre=memory(True),host_start=memory_host())
        self.info["stages"].append(entry)
        prev=model.calls.copy()
        def loop():
            for i in range(first,len(solver.route)):
                route=solver.route[i]
                if route["expert"]!=stage:
                    break
                check()
                if time.monotonic()>deadline-320:
                    entry["stopped"]="reservation guard"
                    return dict(complete=False)
                model.meter.live=i<first+2
                t=time.monotonic()
                pos,neg=(model.predict(self.x,route["t"],text,image,check) for text in emb)
                v=neg+route["cfg"]*(pos-neg)
                self.x=solver.step(self.x,v,stage)
                detail=model.meter.collect()
                if i>=first+2:
                    del detail["cuda"]
                entry["steps"].append(dict(wall_s=time.monotonic()-t,**route,**detail))
            return dict(complete=True)
        entry["measure"]=measure(loop)
        entry["post"]=memory()
        entry["host_end"]=memory_host()
        entry["latent_sha256"]=digest(self.x)
        entry["blocks"]=[a-b for a,b in zip(model.calls,prev,strict=True)]
        assert entry["blocks"]==[2*len(entry["steps"])*model.order.count(j) for j in range(len(model.calls))]
        return entry["measure"]["complete"]


@torch.inference_mode()
def prepare(params,batches,report,artifact,check,measure,deadline):
    os.environ.update(USE_HUB_KERNELS="NO",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
    n=params["boards"]
    assert torch.cuda.device_count()==n and n in (2,3,4,5) and not batches
    sys.argv[1:]=[]
    sys.path.insert(0,"/opt/ComfyUI")
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.sd
    import comfy.latent_formats
    import comfy.model_management as management
    task=params["task"]
    job=params["shot"]
    w,h,frames=job["target"]
    assert [w,h]==[1920,1088] and frames in (17,77) and task in ("i2v","t2v")
    assert (job["source"] is None)==(task=="t2v")
    start=time.monotonic()
    report.update(checkpoint=params["checkpoint"],task=task,shot=job,downloads={},experts=[],runs=[],
                  conversions=[],release_checks=[],scope="one sharded expert, serial paired guidance")
    meter=Meter()
    def fetch(name):
        return stream(params["checkpoint"],name,check,report["downloads"],report)
    vocab=fetch("vocab.model")
    weights=fetch("encoder.pth")
    report["phase"]="BF16 UMT5"
    t=time.monotonic()
    memory(True)
    emb=umt5.encode([job["prompt"],job["negative_prompt"]],weights,vocab,check)
    report.update(text_after=memory(),text_s=time.monotonic()-t,text_sha256=[digest(x) for x in emb])
    weights.unlink()
    clear()
    archive=fetch("vae.pth")
    report["phase"]="reference"
    t=time.monotonic()
    memory(True)
    sd=umt5.tensor_archive(archive)
    assert all(v.dtype==torch.float32 for v in sd.values())
    vae=comfy.sd.VAE(sd=sd)
    del sd
    fmt=comfy.latent_formats.Wan21()
    image=conditioning(vae,fmt,job["source"],frames) if task=="i2v" else None
    report.update(anchor_after=memory(),anchor_s=time.monotonic()-t,
                  anchor_sha256=digest(image) if image is not None else None)
    management.unload_all_models()
    clear()
    modes=params["precisions"]
    scenes=[]
    for seed in params["seeds"]:
        rng=torch.Generator(device="cuda:0").manual_seed(seed)
        initial=torch.randn(1,16,(frames-1)//4+1,136,240,generator=rng,device="cuda:0").cpu()
        for kind in modes:
            scenes.append(Scene(task,job,kind,seed,report,initial))
    for stage in ("high","low"):
        report["release_checks"].append(dict(before=stage,memory=memory(True)))
        model=load(params,stage,report,check,meter)
        if stage=="high":
            report["cold_to_weights_s"]=time.monotonic()-start
        for kind in modes:
            report["phase"]=stage+" "+kind
            t=time.monotonic()
            convert(model.layers,kind,"wan",check)
            clear()
            report["conversions"].append(dict(expert=stage,precision=kind,seconds=time.monotonic()-t,
                                              weights=census(model.layers,model.shared)))
            for scene in scenes:
                if scene.kind!=kind:
                    continue
                model.phase.clear()
                clear()
                if not scene.advance(model,emb,image,stage,measure,check,deadline):
                    report["phase"]="partial"
                    return dict(complete=False)
                if stage=="low":
                    assert scene.solver.i==job["steps"] and scene.x.isfinite().all()
                    path=scene.name+".npz"
                    np.savez(path,samples=scene.x.numpy())
                    artifact(path)
        # Reclaim all DiT tensors before loading the next expert or the video decoder.
        del model
        clear()
        post=memory()
        report["release_checks"][-1]["after"]=post
        if max(x["allocated"] for x in post)>1024**3:
            raise ValueError("Unexpected resident tensors after expert release")
    for scene in scenes:
        check()
        report["phase"]="decode "+scene.name
        t=time.monotonic()
        memory(True)
        rgb=vae.decode_tiled(fmt.process_out(scene.x),tile_x=52,tile_y=44,overlap=8,tile_t=12,overlap_t=3)
        rgb=rgb.cpu().view(frames,h,w,3)
        scene.info.update(decode_s=time.monotonic()-t,decode_memory=memory())
        # Preserve frame 0, including I2V's first image, and keep an interpolation guard.
        scene.info["video"]=encode(scene.name+".mp4",rgb,artifact,check)
        del rgb
    report["phase"]="returned"
    return dict(elapsed_s=time.monotonic()-start,complete_samples=len(scenes))
