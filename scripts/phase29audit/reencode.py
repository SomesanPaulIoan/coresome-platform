"""Re-encode the spatially enlarged video before diffusion. No temporal resampling."""
import hashlib
from pathlib import Path

import av
import numpy as np
from PIL import Image,ImageOps
import torch


def frames(path,n,w,h):
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        assert (v.average_rate,v.frames,v.width,v.height)==(24,n,1280,736)
        v.codec_context.thread_count=2
        for i,pic in enumerate(clip.decode(video=0)):
            assert i==pic.pts*pic.time_base*24
            enlarged=ImageOps.fit(pic.to_image(),(w,h),method=Image.Resampling.BICUBIC)
            yield torch.from_numpy(np.array(enlarged))
        assert i+1==n


def initialize(settings,latent,vae):
    from exchange import scratch_slot
    w,h,n=settings["target"]
    src=Path(settings["refine"])
    assert (w,h,n)==(1920,1088,121) and settings["denoise"] in (.18,.32)
    assert src.name in ("stage1.mp4","glass-arc.mp4","terrace-pass.mp4") and src.parent==Path(".")
    with src.open("rb") as f:
        parent=hashlib.file_digest(f,"sha256").hexdigest()
    with scratch_slot(Path.cwd()):
        pixels=torch.empty((n,h,w,3),dtype=torch.float32)
        for i,pic in enumerate(frames(src,n,w,h)):
            pixels[i].copy_(pic).div_(255)
        encoded=vae.encode_tiled(pixels,tile_x=640,tile_y=448,overlap=96,tile_t=49,overlap_t=13)
        del pixels
    x=latent["samples"]
    assert x.shape==encoded.shape==(1,48,31,68,120) and encoded.isfinite().all()
    mask=latent["noise_mask"]
    assert not mask[:,:,:1].any() and mask[:,:,1:].all()
    x[:,:,1:]=encoded[:,:,1:].to(x)
    return dict(method="Bicubic center fit, HD tiled VAE encode, anchored diffusion",parent_sha256=parent,
                input=[n,736,1280,3],input_latent=list(encoded.shape),denoise=settings["denoise"])
