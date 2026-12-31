"""One sample per full Pro reservation. Sequential contiguous transformer shards, no collectives."""
from collections import Counter
import gc
import os
from pathlib import Path
import sys
import time

import av
import numpy as np
from PIL import Image
import torch


def layout(boards,wide=False):
    if boards not in (4,5):
        raise ValueError("Unexpected topology")
    if wide and boards==5:
        # GPU zero also owns the input embedding, output head and full latent.
        return [s for s,n in enumerate([6,9,9,8,8]) for _ in range(n)]
    return [i*boards//40 for i in range(40)]


def shard(network,devices,observed,check,*,wide=False):
    """Keep global attention. Move hidden states at shard seams via host, no peer requirement."""
    order=layout(len(devices),wide)
    observed["order"]=order
    blocks=network.blocks
    assert len(blocks)==len(order) and not list(network.parameters(recurse=False))
    for name,child in network.named_children():
        if name!="blocks":
            child.to(devices[0])
    cached={}
    observed.update(block_calls=[0]*len(devices),host_bridge_payload=0)
    def move(x,dst):
        if not isinstance(x,torch.Tensor) or x.device==dst:
            return x
        observed["host_bridge_payload"]+=x.element_size()*x.numel()
        return x.cpu().to(dst)
    def hook(i):
        slot=order[i]
        dst=devices[slot]
        def enter(module,args,kwargs):
            if i==0 or slot!=order[i-1]:
                check()
                torch.cuda.set_device(dst)
                cached.clear()
                if slot:
                    cached.update({k:move(kwargs[k],dst) for k in ("context","freqs","e")})
            inp=tuple(move(x,dst) for x in args)
            assert inp[0].device==module.self_attn.q.weight.device==dst
            observed["block_calls"][slot]+=1
            observed["input_dtype"]=str(inp[0].dtype)
            return inp,{**kwargs,**cached}
        return enter
    def restore(module,args,result):
        cached.clear()
        torch.cuda.set_device(devices[0])
        return move(result,devices[0])
    for i,block in enumerate(blocks):
        check()
        block.to(devices[order[i]])
        block.register_forward_pre_hook(hook(i),with_kwargs=True)
    blocks[-1].register_forward_hook(restore)
    sizes=Counter()
    for p in network.parameters():
        sizes[f"{p.device}/{p.dtype}"]+=p.numel()*p.element_size()
    observed["parameter_bytes"]=dict(sizes)
    assert {p.device for p in network.parameters()}==set(devices)
    assert all(block.self_attn.q.weight.dtype==torch.float16 for block in blocks)


def encode(pixels,settings,check):
    name=settings["output"]
    w,h,n=settings["target"]
    assert pixels.shape==(n,h,w,3)
    with av.open(name,"w",options={"movflags":"+faststart"}) as out:
        v=out.add_stream("libx264",rate=16)
        v.width,v.height,v.pix_fmt=w,h,"yuv420p"
        v.options={"crf":"12","preset":"fast","threads":"4"}
        for idx,rgb in enumerate(pixels):
            check()
            assert rgb.isfinite().all()
            frame=av.VideoFrame.from_ndarray((rgb*255).round().clamp(0,255).byte().numpy(),format="rgb24")
            frame.pts=idx
            out.mux(v.encode(frame))
        out.mux(v.encode())
    with av.open(name) as clip:
        assert clip.streams.video[0].average_rate==16
        for index,frame in enumerate(clip.decode(video=0)):
            assert (frame.width,frame.height,frame.pts*frame.time_base*16)==(w,h,index)
        assert index+1==n


@torch.inference_mode()
def prepare(params,batches,report,artifact,check):
    from weights import receive
    import traceback
    os.environ.update(USE_HUB_KERNELS="NO",HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1")
    assert not batches and torch.cuda.device_count()==params["boards"]
    report["request"]=s=params["shot"]
    report["checkpoint"]=params["checkpoint"]
    start=time.monotonic()
    report["phase"]="runtime"
    sys.argv[1:]=[]
    sys.path.insert(0,"/opt/ComfyUI")
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.sd
    import comfy.model_management as management
    import comfy.utils
    import nodes
    from comfy_extras.nodes_model_advanced import ModelSamplingSD3
    from comfy_extras.nodes_wan import WanImageToVideo
    import window
    report["token_blocks"]=window.install()
    report["downloads"]={}
    repo,revision,files=params["checkpoint"]
    def fetch(name):
        report["phase"]="download "+name
        t=time.monotonic()
        receive((repo,revision,{name:files[name]}),check)
        report["downloads"][name]=time.monotonic()-t
    def clear():
        management.unload_all_models()
        gc.collect()
        torch.cuda.empty_cache()
    devices=[torch.device("cuda",i) for i in range(params["boards"])]
    fetch("vae.safetensors")
    fetch("precision.safetensors")
    report["phase"]="conditioning"
    w,h,n=s["target"]
    clip=comfy.sd.load_clip([str(Path("precision.safetensors").resolve())],
        clip_type=comfy.sd.CLIPType.WAN,disable_dynamic=True)
    encoder=nodes.CLIPTextEncode()
    positive=encoder.encode(clip,s["prompt"])[0]
    negative=encoder.encode(clip,s["negative_prompt"])[0]
    report["text_dtype"]=str(positive[0][0].dtype)
    del clip
    clear()
    sd,meta=comfy.utils.load_torch_file("vae.safetensors",return_metadata=True)
    vae=comfy.sd.VAE(sd=sd,metadata=meta)
    del sd
    with Image.open(s["source"]) as im:
        pixels=torch.from_numpy(np.array(im.convert("RGB"))).unsqueeze(0).float()/255
    positive,negative,latent=WanImageToVideo.execute(positive,negative,vae,w,h,n,1,start_image=pixels).result
    clear()
    fetch("high.safetensors")
    fetch("low.safetensors")
    report["stages"]={}
    def load(stage):
        report["phase"]="shard "+stage
        tick=time.monotonic()
        model=comfy.sd.load_diffusion_model(stage+".safetensors",model_options={
            "dtype":torch.float16,"load_device":devices[0],"offload_device":torch.device("cpu")},disable_dynamic=True)
        assert model is not None
        observed=report["stages"][stage]=dict(evaluations=[])
        shard(model.model.diffusion_model,devices,observed,check,wide=w==1920)
        for device in devices:
            torch.cuda.synchronize(device)
        observed["load_s"]=time.monotonic()-tick
        return model
    early=load("high")
    outer=ModelSamplingSD3().patch(early,s["shift"])[0]
    network=early.model.diffusion_model
    forward=network.forward
    late=None
    def route(x,timestep,*args,**kw):
        nonlocal late
        check()
        t=float(timestep.flatten()[0])
        assert (timestep==t).all()
        stage="high" if t>=900 else "low"
        if stage=="low" and late is None:
            # One descending schedule. Evacuate the spent stage before placing the other.
            network.to("cpu")
            torch.cuda.empty_cache()
            late=load("low")
        if stage=="high" and late is not None:
            raise RuntimeError("Nonmonotonic expert transition")
        report["phase"]=stage+" forward"
        tick=time.monotonic()
        fn=forward if late is None else late.model.diffusion_model.forward
        out=fn(x,timestep,*args,**kw)
        torch.cuda.synchronize(devices[0])
        report["stages"][stage]["evaluations"].append([t,time.monotonic()-tick])
        return out
    network.forward=route
    loader=management.load_models_gpu
    def keep_shards(models,*args,**kw):
        other=[p for p in models if p.model is not early.model]
        if other:
            return loader(other,*args,**kw)
    management.load_models_gpu=keep_shards
    report["phase"]="sampler"
    tick=time.monotonic()
    try:
        # Keep a single multistep solver history across the noise boundary.
        out=nodes.KSampler().sample(outer,s["seed"],s["steps"],s["guidance"],"uni_pc","simple",
                                    positive,negative,latent)[0]["samples"].cpu()
    except Exception as exc:
        # Only structured class names and code locations leave the workspace.
        report["cause"]=type(exc).__name__
        report["trace"]=[(Path(x.filename).name,x.lineno) for x in traceback.extract_tb(exc.__traceback__)[-15:]]
        raise
    finally:
        management.load_models_gpu=loader
        network.forward=forward
    report["sample_s"]=time.monotonic()-tick
    assert late is not None and all(min(v["block_calls"])>0 for v in report["stages"].values())
    report["phase"]="decode"
    del early,late,outer,network,forward
    clear()
    rgb=vae.decode_tiled(out,tile_x=56,tile_y=48,overlap=8,tile_t=12,overlap_t=3).cpu().reshape(n,h,w,3)
    encode(rgb,s,check)
    artifact(s["output"])
    report["phase"]="returned"
    return dict(elapsed_s=time.monotonic()-start,
                peak_cuda_reserved=[torch.cuda.max_memory_reserved(i) for i in range(len(devices))])
