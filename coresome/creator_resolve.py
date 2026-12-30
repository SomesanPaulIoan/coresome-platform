"""Resolve 2x. Verified FP32 residual inference with overlapping, bounded tiles."""
import base64
import hashlib
import math

if __package__:
    from . import creator_inference as engine, creator_resolve_weights as pin
else:
    import creator_inference as engine
    import creator_resolve_weights as pin

# Residual mix, optional noise-model mix and overshoot allowance in 8-bit levels.
PROFILES = {"preserve": (.82, 0, 2), "portrait": (.58, .08, 1),
            "product": (.74, 0, 1), "landscape": (.94, 0, 3),
            "detail": (1., 0, 5), "restore": (.78, .50, 2)}


def weights(device):
    from safetensors.torch import load
    data = base64.b64decode(pin.WEIGHTS, validate=True)
    if len(data) != pin.SIZE or hashlib.sha256(data).hexdigest() != pin.SHA:
        raise ValueError("Resolve model failed verification.")
    return {k:v.to(device) for k,v in load(data).items()}


def _pass(image, coeff, noise, profile, strength, tile, device, report, check, stats):
    """Raised cosine blend of valid predictions. Context is never used for blending."""
    import numpy as np
    from PIL import Image
    import torch
    import torch.nn.functional as F

    mix,denoise,margin=PROFILES[profile]
    overlap=max(4,min(32,tile//12))
    halo=14 if noise else 8
    stride=tile-overlap
    out=Image.new("RGB",(image.width*2,image.height*2))
    t=(np.arange(2*overlap,dtype=np.float32)+.5)/(2*overlap)
    ramp=(1-np.cos(math.pi*t))*.5
    with torch.inference_mode():
        for y in range(0,max(1,image.height-overlap),stride):
            for x in range(0,max(1,image.width-overlap),stride):
                check()
                r,b=min(image.width,x+tile),min(image.height,y+tile)
                left,top=max(0,x-halo),max(0,y-halo)
                region=image.crop((left,top,min(r+halo,image.width),min(b+halo,image.height)))
                v=torch.from_numpy(np.array(region)).to(device=device,dtype=torch.float32)
                v=v.permute(2,0,1).unsqueeze(0).div_(255)
                if noise:
                    v=v.lerp(engine.reconstruct(v,noise,1),denoise*strength/100)
                neural=engine.reconstruct(v,coeff,2)
                base=F.interpolate(v,scale_factor=2,mode="bicubic",align_corners=False)
                # Preserve local RGB bounds. Suppress ringing along lettering and hard contours.
                maximum=F.interpolate(F.max_pool2d(v,3,1,1),scale_factor=2,mode="nearest")
                minimum=-F.interpolate(F.max_pool2d(-v,3,1,1),scale_factor=2,mode="nearest")
                pixels=base.lerp(neural,mix*strength/100).clamp(min=minimum-margin/255,max=maximum+margin/255)
                patch=pixels[0,:,2*(y-top):2*(b-top),2*(x-left):2*(r-left)].permute(1,2,0)
                data=patch.mul(255).round().clamp_(0,255).byte().cpu().numpy()
                if x:
                    prev=np.asarray(out.crop((2*x,2*y,2*(x+overlap),2*b)))
                    data[:,:2*overlap]=np.rint(prev+(data[:,:2*overlap].astype(np.float32)-prev)*ramp[None,:,None])
                if y:
                    prev=np.asarray(out.crop((2*x,2*y,2*r,2*(y+overlap))))
                    data[:2*overlap]=np.rint(prev+(data[:2*overlap].astype(np.float32)-prev)*ramp[:,None,None])
                out.paste(Image.fromarray(data),(2*x,2*y))
                stats["tiles"]+=1
                report((r-x-(overlap if x else 0))*(b-y-(overlap if y else 0)))
    stats["overlap"]=overlap
    return out


def resolve(source, edge, profile="preserve", strength=90, *, device="cuda", tile=None,
            check=lambda:None, progress=lambda done,total:None):
    from PIL import Image
    import torch

    if (profile not in PROFILES or type(edge) is not int or type(strength) is not int
            or not 1<=strength<=100 or min(source.size)<16 or max(source.size)>4096
            or not max(source.size)<edge<=min(8192,max(source.size)*8)):
        raise ValueError("Choose a supported source, output and enhancement strength.")
    if tile is None:
        free=torch.cuda.mem_get_info()[0] if device=="cuda" else 0
        tile=512 if free>4*1024**3 else 256 if free>1024**3 else 128
    if type(tile) is not int or not 32<=tile<=512:
        raise ValueError("Unsupported tile size.")
    check()
    coeff=weights(device)
    noise=({k:v.to(device) for k,v in engine.coefficients(engine.NOISE).items()}
           if PROFILES[profile][1] else None)
    sizes=[]
    n=max(source.size)
    target=tuple(round(k*edge/n) for k in source.size)
    # Downsample only the last pass. Avoid a 16K intermediate for irregular inputs.
    while n<edge:
        sizes.append(4096 if 4096 < 2*n < edge else min(edge,2*n))
        n=sizes[-1]
    stats=dict(passes=len(sizes),tiles=0,retries=0,model="resolve-2x-1",profile=profile)
    done=0
    inputs=[source.size]+[tuple(round(k*n/max(source.size)) for k in source.size) for n in sizes[:-1]]
    total=sum(w*h for w,h in inputs)
    def advance(count):
        nonlocal done
        done+=count
        progress(done,total)
    src=source.convert("RGBA")
    alpha=src.getchannel("A")
    opaque=alpha.getextrema()==(255,255)
    rgb=src.convert("RGB") if opaque else Image.merge("RGB",src.convert("RGBa").split()[:3])
    del src
    for i,stage in enumerate(sizes):
        if max(rgb.size)>4096:
            raise ValueError("The intermediate exceeds the qualified limit.")
        start=done
        while True:
            try:
                rgb=_pass(rgb,coeff,noise if i==0 else None,profile,strength,tile,device,advance,check,stats)
                break
            except torch.cuda.OutOfMemoryError:
                if tile<=32:
                    raise ValueError("Insufficient GPU memory for the minimum tile.")
            torch.cuda.empty_cache()
            tile=max(32,tile//2)
            done=start
            stats["retries"]+=1
        check()
        if max(rgb.size)!=stage:
            rgb=rgb.resize(target if i==len(sizes)-1 else inputs[i+1],Image.Resampling.LANCZOS)
    stats["final_tile"]=tile
    if opaque:
        rgb.putalpha(255)
    else:
        alpha=alpha.resize(target,Image.Resampling.LANCZOS)
        rgb=Image.merge("RGBa",(*rgb.split(),alpha)).convert("RGBA")
    return rgb,stats
