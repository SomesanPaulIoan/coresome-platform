"""Experimental shared noise field across grids. No generated images or latent state enter this operation."""
import math

import torch


def basis(n):
    k=torch.arange(n,dtype=torch.float64,device="cpu")
    q=torch.cos(k[:,None]*(k[None,:]+.5)*(math.pi/n))*math.sqrt(2/n)
    q[0]/=math.sqrt(2)
    return q


def to_patches(x):
    *prefix,h,w=x.shape
    if h%2 or w%2:
        raise ValueError("Unaligned transformer patch grid")
    return x.reshape(-1,h//2,2,w//2,2).permute(0,2,4,1,3).reshape(-1,h//2,w//2)


def from_patches(a,shape):
    h,w=a.shape[-2:]
    return a.reshape(-1,2,2,h,w).permute(0,3,1,4,2).reshape(shape)


def lift(lo,hi):
    """Replace the shared rectangle in an orthogonal basis per patch component."""
    if (lo.shape[:-2]!=hi.shape[:-2] or lo.shape[-2]>=hi.shape[-2] or lo.shape[-1]>=hi.shape[-1]
            or lo.device.type!="cpu" or hi.device.type!="cpu" or lo.dtype!=hi.dtype):
        raise ValueError("Mismatched noise fields")
    a,b=to_patches(lo),to_patches(hi)
    y,x=(basis(i) for i in a.shape[-2:])
    v,u=(basis(i) for i in b.shape[-2:])
    freq=v@b.double()@u.T
    freq[:,:len(y),:len(x)]=y@a.double()@x.T
    return from_patches((v.T@freq@u).to(hi.dtype),hi.shape)


def generate(seed,cells):
    if (seed,cells) not in tuple(zip(range(31100,31106),(20,23,23,23,23,22),strict=True)):
        raise ValueError("Use the locked scene only")
    ref=torch.randn(1,16,cells,90,160,generator=torch.Generator(device="cpu").manual_seed(seed))
    detail=torch.randn(1,16,cells,136,240,generator=torch.Generator(device="cpu").manual_seed(seed+2**31))
    return lift(ref,detail)
