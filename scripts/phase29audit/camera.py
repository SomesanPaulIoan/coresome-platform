"""Private 5B camera conditioning. Project rays and masked RGB latents once before denoising."""
import hashlib
import math
import time

import torch
import torch.nn.functional as F


def pose(mode,t):
    """Camera-to-world center, yaw. Right handed image coordinates, positive depth forward."""
    if not 0<=t<=1:
        raise ValueError("Invalid pose time")
    u=t*t*(3-2*t)
    if mode=="static":
        return (0.,0.,0.),0.
    if mode=="approach":
        return (0.,0.,1.65*u),0.
    if mode=="pass":
        # Keep a point 3.8 units in front of the start framed during an oblique advance.
        x,z=1.1*u,1.3*u
        return (x,0.,z),-math.atan2(x,3.8-z)
    if mode=="dolly":
        return (1.35*u,0.,0.),0.
    if mode in ("pan","sweep"):
        return (0.,0.,0.),math.radians(42 if mode=="pan" else 71)*u
    if mode in ("orbit","arc"):
        a=math.radians(27 if mode=="orbit" else 16)*u
        r=2.2
        return (r*math.sin(a),0.,r*(1-math.cos(a))),-a
    raise ValueError("Unexpected trajectory")


def clock(index,n,history):
    """Keep the supplied history at the starting pose, then move during new time only."""
    if not 0<=index<n or history not in (1,17) or n<=history:
        raise ValueError("Invalid history")
    return max(0,index-history+1)/(n-history)


def embedding(mode,indices,n,h,w,device,history=1):
    """At the rendering aspect, avoid subsequent rescaling of the intrinsics."""
    cy,cx=h/2,w/2
    focal=.532139961*w
    y,x=torch.meshgrid(torch.arange(h,device=device),torch.arange(w,device=device),indexing="ij")
    raw=F.normalize(torch.stack([(x+.5-cx)/focal,(y+.5-cy)/focal,torch.ones_like(x)],-1),dim=-1)
    records=[]
    for index in indices:
        center,yaw=pose(mode,clock(index,n,history))
        c,s=math.cos(yaw),math.sin(yaw)
        rot=raw.new_tensor([[c,0,s],[0,1,0],[-s,0,c]])
        d=raw@rot.T
        m=torch.linalg.cross(raw.new_tensor(center).expand_as(d),d)
        records.append(torch.cat([m,d],-1))
    # Channel order moment xyz, direction xyz, four consecutive samples per channel.
    return torch.stack(records,0).permute(3,0,1,2).reshape(1,-1,h,w)


def moments(t):
    if t<0:
        raise ValueError("Invalid time")
    return [0]*4 if not t else list(range(4*t-3,4*t+1))


def control(adapter,mode,target,history=1):
    w,h,n=target
    assert (n-1)%4==0 and w%32==h%32==0
    device=torch.device("cuda",0)
    weights={k:v.to(device=device,dtype=torch.bfloat16) for k,v in adapter.items()}
    def conv(x,name,stride=1,padding=0):
        return F.conv2d(x,weights[name+".weight"],weights[name+".bias"],stride=stride,padding=padding)
    keys="residual_blocks.0."
    outputs=[]
    for t in range((n-1)//4+1):
        ray=embedding(mode,moments(t),n,h,w,device,history).to(torch.bfloat16)
        z=conv(F.pixel_unshuffle(ray,16),"conv",stride=2)
        y=conv(F.relu(conv(z,keys+"conv1",padding=1)),keys+"conv2",padding=1)
        outputs.append((z+y).cpu())
    return torch.stack(outputs,dim=2)


def split(weight):
    if weight.shape[1]!=100:
        raise ValueError("Expected 48 noise, 4 mask and 48 source channels")
    return weight[:,:48].contiguous(),weight[:,48:].contiguous()


def condition(latent,rgb,anchor,history):
    """Protect the original cast and the inherited tail as separate clean temporal cells."""
    cells=1+(history-1)//4
    x,mask=latent["samples"],latent["noise_mask"]
    if history not in (1,17) or rgb.shape!=x.shape or (history==17)!=(anchor is not None):
        raise ValueError("Unverified camera history")
    assert not mask[:,:,:cells].any() and mask[:,:,cells:].all()
    rgb[:,:,:cells]=x[:,:,:cells]
    if anchor is not None:
        assert anchor.shape==x[:,:,:1].shape and torch.isfinite(anchor).all()
        latent["samples"]=torch.cat((anchor.to(x),x),dim=2)
        latent["noise_mask"]=torch.cat((torch.zeros_like(mask[:,:,:1]),mask),dim=2)
        rgb=torch.cat((anchor.to(rgb),rgb),dim=2)
        cells+=1
    return rgb,cells


def load(settings,vae,latent,reference,anchor=None):
    import comfy.sd
    import comfy.utils
    import comfy.latent_formats
    import comfy.model_management as mm
    from safetensors.torch import load_file
    w,h,n=settings["target"]
    history=len(reference)
    assert history==(settings.get("overlap") or 1)
    metadata={"trajectory":settings["camera"],"fx_over_width":.532139961,"fy_over_height":.532139961*w/h,
              "poses":[pose(settings["camera"],clock(i,n,history)) for i in range(n)]}
    origin=comfy.utils.common_upscale(reference.movedim(-1,1),
                                     w,h,"bilinear","center").movedim(1,-1)
    # The publisher zeros unknown RGB in [-1,1]. Our encoder accepts [0,1].
    frames=torch.full((n,h,w,3),.5)
    frames[:history]=origin
    start=time.monotonic()
    rgb=vae.encode_tiled(frames,tile_x=640,tile_y=448,overlap=96,tile_t=49,overlap_t=13)
    del frames
    rgb,cells=condition(latent,rgb,anchor,history)
    metadata.update(clean_cells=cells,history=history,fixed_prefix=anchor is not None)
    if anchor is not None:
        metadata["anchor_sha256"]=hashlib.sha256(anchor.cpu().float().contiguous().numpy().tobytes()).hexdigest()
    normal=comfy.latent_formats.Wan22().process_in(rgb)
    mask=torch.zeros_like(normal[:,:4])
    mask[:,:,:cells]=1.
    cond=torch.cat((mask,normal),dim=1)
    mm.unload_all_models()
    sd=load_file("optics.safetensors",device="cpu")
    proj=sd["patch_embedding.weight"]
    assert proj.shape==(3072,100,1,2,2) and proj.dtype==torch.bfloat16
    sd["patch_embedding.weight"],extra=split(proj)
    controls={k.removeprefix("control_adapter."):sd.pop(k) for k in list(sd) if k.startswith("control_adapter.")}
    assert len(controls)==6
    # A convolution on concatenated inputs equals the sum of two convolutions, with bias once.
    # This leaves the signed runtime's 48-channel timestep mask and noise model intact.
    fixed=F.conv3d(cond.to("cuda",torch.float32),extra.to("cuda",torch.float32),stride=(1,2,2)).cpu()
    motion=control(controls,settings["camera"],settings["target"],history)
    if anchor is not None:
        motion=torch.cat((motion[:,:,:1],motion),dim=2)
    assert fixed.shape==motion.shape==(1,3072,latent["samples"].shape[2],h//32,w//32)
    assert torch.isfinite(motion).all() and torch.isfinite(fixed).all()
    metadata["ray_projection_sha256"]=hashlib.sha256(motion.contiguous().view(torch.uint8).numpy()).hexdigest()
    delta=(fixed+motion.float()).to("cuda")
    del controls,fixed,motion,extra,proj
    torch.cuda.empty_cache()
    model=comfy.sd.load_diffusion_model_state_dict(sd,model_options={"dtype":torch.bfloat16},disable_dynamic=True)
    assert isinstance(model.model.latent_format,comfy.latent_formats.Wan22)
    metadata.update(prep_s=time.monotonic()-start,calls=0)
    def attach(module,args,out):
        assert out.shape[1:]==delta.shape[1:]
        metadata["calls"]+=1
        return out+delta.to(out)
    model.model.diffusion_model.patch_embedding.register_forward_hook(attach)
    return model,metadata
