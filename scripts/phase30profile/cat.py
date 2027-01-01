"""Private LongCat precision trial. One shared tower, serial CFG, identical source in each arm."""
from collections import Counter
import os
import sys
import time
import threading

import torch
from PIL import Image,ImageOps
import numpy as np
from safetensors import safe_open

import core
from meters import Meter,memory,memory_host,clear,projection,census,convert,encode,stream


def install(meter):
    attend,block=core.attend,core.block
    def attention(q,k,v):
        return meter.record("cross" if len(k)==512 else "self",attend,q,k,v)
    def measured_block(*args):
        return meter.record("block",block,*args)
    core.attend=attention
    core.block=measured_block
    core.linear=projection
    core.bridge=meter.bridge
    # Serial guidance reads the same physical transformer twice. No head sharding.
    core.placement=lambda n,role:[i*n//48 for i in range(48)]


def load(tower,params,report,check):
    model=params["checkpoint"]
    seen=Counter()
    for name in sorted(model[2]):
        if not name.startswith("dit--"):
            continue
        file=stream(model,name,check,report["downloads"],report)
        report["phase"]="load "+name
        t=time.monotonic()
        with safe_open(name,framework="pt",device="cpu") as f:
            for k in f.keys():
                check()
                weight=f.get_tensor(k)
                seen[str(weight.dtype)]+=weight.nbytes
                tower.tensor(k,weight)
                del weight
        memory()
        report["loading_s"][name]=time.monotonic()-t
        file.unlink()  # Only the just-verified ephemeral rental shard.
    assert len(tower.shared)==14 and all(len(b)==21 for b in tower.layers)
    report["source_bytes"]=seen
    report["placement"]=tower.order


def denoise(tower,emb,anchor,job,meter,entry,check,deadline):
    w,h,frames=job["target"]
    steps=core.step_schedule(job["steps"],job["shift"])
    rng=torch.Generator(device="cpu").manual_seed(job["seed"])
    x=torch.randn(1,16,1+(frames-1)//4,h//8,w//8,generator=rng)
    x[:,:,:1]=anchor
    entry.update(initial_sha256=core.latent_hash(x),steps=[],job=job,pre=memory(True),host_start=memory_host())
    prior=tower.calls.copy()
    for i,(sigma,end) in enumerate(zip(steps[:-1],steps[1:],strict=True)):
        check()
        if time.monotonic()>deadline-620:
            entry["stopped"]="save completed samples before the reservation deadline"
            return None
        meter.live=i<2
        t=time.monotonic()
        pos,neg=(tower.predict(x,sigma*1000,1,text,check) for text in emb)
        v=core.guidance(pos,neg,job["guidance"])
        assert v.isfinite().all()
        x[:,:,1:]+=(sigma-end)*v[:,:,1:]
        wall=time.monotonic()-t
        detail=meter.collect()
        if i>=2:
            del detail["cuda"]
        entry["steps"].append(dict(wall_s=wall,**detail))
        if job["diagnostic"]:
            break
    entry["post"]=memory()
    entry["host_end"]=memory_host()
    entry["blocks"]=[a-b for a,b in zip(tower.calls,prior,strict=True)]
    assert entry["blocks"]==[2*tower.order.count(slot)*len(entry["steps"]) for slot in range(len(tower.calls))]
    assert torch.equal(x[:,:,:1],anchor)
    entry["latent_sha256"]=core.latent_hash(x)
    return x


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
    import comfy.utils
    import comfy.latent_formats
    import comfy.model_management as management
    meter=Meter()
    install(meter)
    base=params["checkpoint"]
    s=params["shots"][0]
    assert s["target"]==[1920,1088,77] and s["steps"]==50 and s["fps"]==15
    report.update(checkpoint=base,vae=params["vae"],downloads={},loading_s={},profiles=[],
                  scope="serial guided 48-layer tower, 77-frame single-step probe, 17-frame complete samples",
                  requests=params["shots"],seeds=params["seeds"])
    start=time.monotonic()
    for model in (params["vae"],base):
        for name in model[2]:
            if not name.startswith("dit--"):
                stream(model,name,check,report["downloads"],report)
    report["phase"]="text"
    t=time.monotonic()
    report["text_before"]=memory(True)
    texts=core.text_pair(base[2],[q["prompt"] for q in params["shots"]]+[s["negative_prompt"]])
    report["text_after"]=memory()
    report["text_s"]=time.monotonic()-t
    emb=[texts[0],texts[-1]]
    report["text_hashes"]=[core.latent_hash(v) for v,_ in emb]
    clear()
    report["phase"]="anchor"
    t=time.monotonic()
    memory(True)
    sd,meta=comfy.utils.load_torch_file("vae.safetensors",return_metadata=True)
    vae=comfy.sd.VAE(sd=sd,metadata=meta)
    del sd
    fmt=comfy.latent_formats.Wan21()
    with Image.open(s["source"]) as inp:
        image=ImageOps.fit(inp.convert("RGB"),(1920,1088),method=Image.Resampling.LANCZOS)
    x=torch.from_numpy(np.array(image)).unsqueeze(0).float()/255
    anchor=fmt.process_in(vae.encode(x)).float().cpu()
    assert anchor.shape==(1,16,1,136,240)
    report["anchor_sha256"]=core.latent_hash(anchor)
    report["anchor_after"]=memory()
    report["anchor_s"]=time.monotonic()-t
    management.unload_all_models()
    clear()
    tower=core.Tower(n,0,threading.Lock())
    load(tower,params,report,check)
    report["cold_to_weights_s"]=time.monotonic()-start
    pending=[]
    stop=False
    for kind in ("bf16","mixed","fp8"):
        clear()
        t=time.monotonic()
        report["phase"]=kind+" conversion"
        convert(tower.layers,kind,"longcat",check)
        clear()
        variant=dict(precision=kind,conversion_s=time.monotonic()-t,weights=census(tower.layers,tower.shared),runs=[])
        report["profiles"].append(variant)
        for frames,seed in [(77,s["seed"])]+[(17,z) for z in params["seeds"]]:
            tower.rope.clear()
            clear()
            job=dict(s,target=[1920,1088,frames],diagnostic=frames==77,seed=seed,output=f"{kind}-{seed}")
            report["phase"]=kind+" "+str(frames)+" "+str(seed)
            run={}
            variant["runs"].append(run)
            def process():
                latent=denoise(tower,emb,anchor,job,meter,run,check,deadline)
                if latent is not None and not job["diagnostic"]:
                    path=job["output"]+".npz"
                    np.savez(path,samples=latent.numpy())
                    artifact(path)
                    pending.append((latent,run))
                return dict(complete=latent is not None)
            run["measure"]=measure(process)
            if not run["measure"]["complete"]:
                stop=True
                break
        if stop:
            break
    del tower
    clear()
    for latent,run in pending:
        check()
        name=run["job"]["output"]
        report["phase"]="decode "+name
        t=time.monotonic()
        memory(True)
        frames=vae.decode_tiled(fmt.process_out(latent),tile_x=52,tile_y=44,overlap=8,tile_t=12,overlap_t=3)
        frames=frames.cpu().view(17,1088,1920,3)[1:]
        run.update(decode_s=time.monotonic()-t,decode_memory=memory())
        run["video"]=encode(name+".mp4",frames,artifact,check)
        del frames
    report["phase"]="partial" if stop else "returned"
    return dict(elapsed_s=time.monotonic()-start,complete_samples=len(pending))
