"""Experimental single-source Bernini-R 1.3B. Fixed tensor graph, no model code or custom kernels.

Independent SDPA implementation following ByteDance/Bernini at e6c2cf11843470b08491745947abcba9c3c6b079.
Uses a local FP8 UMT5 encoder and Euler flow integration rather than the upstream UniPC runtime.
"""
from pathlib import Path
import gc
import time
import sys

import av
import torch
import torch.nn.functional as F
import numpy as np


def phases(t,h,w,device):
    def angle(size,index):
        return index[...,None]*10000.**(-torch.arange(size,device=device).float()/size)
    xyz=torch.cartesian_prod(*(torch.arange(n,device=device) for n in (t,h,w)))
    grid=torch.cat([angle(k,v) for k,v in zip((22,21,21),xyz.T)],-1)
    source=grid+angle(64,torch.tensor(1.,device=device))
    both=torch.cat((source,grid))
    return torch.polar(torch.ones_like(both),both)[None,None]


def flow(state,source,xt,context,time_value,phase):
    dtype=source.dtype
    def linear(x,name):
        return F.linear(x,state[name+".weight"],state[name+".bias"])
    def norm(x):
        return F.layer_norm(x.float(),(1536,),eps=1e-6)
    def attention(x,kv,name,rotary=False):
        def split(values):
            return values.view(1,-1,12,128).transpose(1,2)
        def project(x,letter):
            y=linear(x,name+".to_"+letter)
            y=split(F.rms_norm(y.float(),(1536,),state[name+".norm_"+letter+".weight"].float(),1e-6).to(dtype))
            if rotary:
                pairs=torch.view_as_complex(y.float().reshape(1,12,-1,64,2))
                y=torch.view_as_real(pairs*phase).flatten(-2).to(dtype)
            return y
        q,k=project(x,"q"),project(kv,"k")
        v=split(linear(kv,name+".to_v"))
        y=F.scaled_dot_product_attention(q,k,v).transpose(1,2).reshape(1,-1,1536)
        return linear(y,name+".to_out.0")
    def embed(x,name,activation):
        base="condition_embedder."+name+"_embedder.linear_"
        return linear(activation(linear(x,base+"1")),base+"2")
    theta=time_value*1000*10000.**(-torch.arange(128,device=xt.device)/128.)
    temb=embed(torch.cat([theta.cos(),theta.sin()])[None].to(dtype),"time",F.silu)
    modulators=linear(F.silu(temb),"condition_embedder.time_proj").reshape(1,6,-1).float()
    text=embed(context,"text",lambda x:F.gelu(x,approximate="tanh"))
    x=F.conv3d(torch.cat([source,xt.to(dtype)],dim=2),state["patch_embedding.weight"],
               state["patch_embedding.bias"],stride=(1,2,2)).flatten(2).transpose(1,2).contiguous()
    for i in range(30):
        b=f"blocks.{i}."
        a,s,g,c,h,j=(modulators+state[b+"scale_shift_table"].float()).chunk(6,dim=1)
        u=(norm(x)*(1+s)+a).to(dtype)
        x=(x.float()+g*attention(u,u,b+"attn1",True)).to(dtype)
        u=(norm(x)*state[b+"norm2.weight"].float()+state[b+"norm2.bias"].float()).to(dtype)
        x=x+attention(u,text,b+"attn2")
        u=(norm(x)*(1+h)+c).to(dtype)
        u=linear(F.gelu(linear(u,b+"ffn.net.0.proj"),approximate="tanh"),b+"ffn.net.2")
        x=(x.float()+j*u).to(dtype)
    x=x[:,x.shape[1]//2:]
    a,s=(state["scale_shift_table"].float()+temb.float()).chunk(2,dim=1)
    y=linear((norm(x)*(1+s)+a).to(dtype),"proj_out").float()
    _,channels,t,h,w=xt.shape
    return y.reshape(1,t,h//2,w//2,2,2,channels).permute(0,6,1,2,4,3,5).reshape(xt.shape)


@torch.inference_mode()
def prepare(params,batches,report,artifact,check):
    from weights import receive
    from safetensors.torch import load_file
    from vace import write
    sys.path.insert(0,"/opt/ComfyUI")
    import comfy.options
    comfy.options.enable_args_parsing()
    import comfy.sd
    import comfy.utils
    import nodes
    report["phase"]="weights"
    started=time.monotonic()
    for model in params["models"]:
        receive(model,check)
    report["download_s"]=time.monotonic()-started
    report["phase"]="text"
    clip=comfy.sd.load_clip(["/opt/coresome/models/wan2.2-ti2v-5b/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors"],
                            clip_type=comfy.sd.CLIPType.WAN,disable_dynamic=True)
    records=params["edits"]
    def encode(prompt):
        result=nodes.CLIPTextEncode().encode(clip,prompt)[0][0][0].to("cuda",torch.bfloat16)
        assert result.shape[2]==4096
        return F.pad(result[:,:512],(0,0,0,max(0,512-result.size(1))))
    contexts=[encode(r[2]) for r in records]
    empty=encode("")
    del clip
    comfy.model_management.unload_all_models()
    gc.collect()
    report["phase"]="vae"
    sd,meta=comfy.utils.load_torch_file("vae.safetensors",return_metadata=True)
    vae=comfy.sd.VAE(sd=sd,metadata=meta)
    del sd
    fmt=comfy.latent_formats.Wan21()
    report["phase"]="load denoiser"
    weights={}
    for i in (0,1):
        for k,v in load_file(str(i)+".safetensors").items():
            weights[k]=v.to("cuda",torch.bfloat16)
    report["keys"]=len(weights)
    report["edits"]={}
    for i,(name,video,request) in enumerate(records):
        check()
        report["phase"]=name
        with av.open(video) as clip:
            pixels=np.stack([f.reformat(width=544,height=320,format="rgb24").to_ndarray()
                for n,f in enumerate(clip.decode(video=0)) if n<33])
        assert len(pixels)==33
        write(name+"-input.mp4",pixels)
        artifact(name+"-input.mp4")
        source=fmt.process_in(vae.encode(torch.from_numpy(pixels).float()/255)).to("cuda",torch.bfloat16)
        seed=29790+i
        noise=torch.randn(source.shape,generator=torch.Generator().manual_seed(seed)).cuda()
        _,_,t,h,w=source.shape
        phase=phases(t,h//2,w//2,source.device)
        times=torch.linspace(1.,0.,25)
        times=times*5/(1+4*times)
        start=time.monotonic()
        for u,v in zip(times,times[1:]):
            check()
            uncond=flow(weights,source,noise,empty,float(u),phase)
            directed=flow(weights,source,noise,contexts[i],float(u),phase)
            noise+=float(v-u)*(uncond+4*(directed-uncond))
        torch.cuda.synchronize()
        sample_s=time.monotonic()-start
        assert torch.isfinite(noise).all()
        rgb=vae.decode(fmt.process_out(noise)).reshape(33,320,544,3)
        write(name+".mp4",rgb.clamp(0,1).mul(255).byte().cpu().numpy())
        artifact(name+".mp4")
        report["edits"][name]=dict(seed=seed,prompt=request,sample_s=sample_s,steps=24,shift=5,guidance=4)
    report["phase"]="done"
    return dict(model="Bernini-R 1.3B",frames=33)
