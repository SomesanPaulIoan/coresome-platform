"""Dense A14B worker for a single video. No token routing, cross-host links or head collectives."""
import math

import torch
from torch.nn import functional as F
from meters import projection


DT=torch.bfloat16
TILE=3072


def frequencies(grid,device):
    # Split the 64 complex pairs in a 128-channel head between time, height and width.
    factors=[]
    for j,(count,pairs) in enumerate(zip(grid,(22,21,21),strict=True)):
        dims=[1,1,1,pairs]
        dims[j]=count
        freq=1./torch.pow(10000,torch.arange(pairs,dtype=torch.float64,device=device)/pairs)
        angle=torch.outer(torch.arange(count,device=device),freq)
        factors.append(torch.polar(torch.ones_like(angle),angle).reshape(dims).expand(*grid,pairs))
    return torch.cat(factors,-1).reshape(math.prod(grid),1,64)


def rotate(x,phase):
    pairs=torch.view_as_complex(x.double().reshape(*x.shape[:-1],64,2))
    return torch.view_as_real(pairs*phase).flatten(-2).float().to(DT)


def rms(x,scale):
    z=x.float()
    return (z*torch.rsqrt(z.square().mean(-1,keepdim=True)+1e-6)).to(x.dtype)*scale


def norm(x,w=None,b=None):
    return F.layer_norm(x.float(),(x.size(-1),),w,b,1e-6)


def dense(q,k,v):
    def as_heads(t):
        return t.transpose(0,1).unsqueeze(0)
    return F.scaled_dot_product_attention(as_heads(q),as_heads(k),as_heads(v)).squeeze(0).transpose(0,1)


def tile_ranges(size,tile=TILE):
    for offset in range(0,size,tile):
        yield slice(offset,min(size,offset+tile))


def layer(x,p,clock,text,phase,meter,first,tile=TILE):
    dim=x.shape[-1]
    heads=dim//128
    s0,s1,s2,s3,s4,s5=(clock+p["modulation"]).unbind(1)

    def act(sl):
        z=norm(x[sl])
        if first:
            z=z.to(DT).float()
        return (z*(1+s1)+s0).to(DT)

    def proj(z,group,op):
        a=projection(z,p,group+"."+op)
        if op in ("q","k"):
            a=rms(a,p[group+".norm_"+op+".weight"])
        return a.reshape(-1,heads,128)

    # K,V must see every original position before the first in-place residual write.
    k=torch.empty((len(x),heads,128),dtype=DT,device=x.device)
    v=torch.empty_like(k)
    for sl in tile_ranges(len(x),tile):
        z=act(sl)
        k[sl]=rotate(proj(z,"self_attn","k"),phase[sl])
        v[sl]=proj(z,"self_attn","v")
    for sl in tile_ranges(len(x),tile):
        q=rotate(proj(act(sl),"self_attn","q"),phase[sl])
        a=meter.record("self",dense,q,k,v)
        x[sl].add_(projection(a.flatten(1),p,"self_attn.o")*s2)
    del k,v,q,a,z
    k=proj(text,"cross_attn","k").to(DT)
    v=proj(text,"cross_attn","v")
    for sl in tile_ranges(len(x),tile):
        z=norm(x[sl],p["norm3.weight"],p["norm3.bias"]).to(DT)
        q=proj(z,"cross_attn","q").to(DT)
        a=meter.record("cross",dense,q,k,v)
        x[sl].add_(projection(a.flatten(1),p,"cross_attn.o"))
        z=(norm(x[sl])*(1+s4)+s3).to(DT)
        hidden=F.gelu(projection(z,p,"ffn.0"),approximate="tanh")
        x[sl].add_(projection(hidden,p,"ffn.2")*s5)
        del hidden
    return x


def stamp(t,device):
    a=torch.tensor([t],device=device,dtype=torch.float64)
    freq=torch.pow(10000,-torch.arange(128,dtype=torch.float64,device=device)/128)
    phi=torch.outer(a,freq)
    return torch.cat((phi.cos(),phi.sin()),-1).float()


def unpatch(pixel,grid):
    t,h,w=grid
    return pixel.reshape(t,h,w,2,2,16).permute(5,0,1,3,2,4).reshape(1,16,t,h*2,w*2)


def assignment(n):
    if n not in (2,3,4,5):
        raise ValueError("Unreviewed topology")
    # Keep one fewer block at the root on three devices for the FP32 modulation matrices.
    return [((i+1)*n-1)//40 for i in range(40)]


class Expert:
    def __init__(self,n,mode,meter):
        self.order=assignment(n)
        self.shared={}
        self.layers=[{} for _ in self.order]
        self.meter=meter
        self.mode=mode
        self.phase={}
        self.calls=[0]*n

    def tensor(self,k,v):
        if v.dtype!=torch.float32:
            raise ValueError("Require original FP32 DiT")
        if k.startswith("blocks."):
            _,index,key=k.split(".",2)
            i=int(index)
            dest=self.layers[i]
            gpu=self.order[i]
            fp32=key.startswith("norm3.") or ".norm_" in key or key=="modulation"
        else:
            dest=self.shared
            gpu=self.order[-1] if k.startswith("head.") else 0
            key=k
            fp32=k.startswith(("time_","head."))
        if key in dest:
            raise ValueError("Repeated key")
        dest[key]=v.to(torch.device("cuda",gpu),torch.float32 if fp32 else DT)

    def verify(self):
        channels={"t2v":16,"i2v":36}[self.mode]
        if len(self.shared)!=15 or any(len(d)!=27 for d in self.layers):
            raise ValueError("Missing or unexpected parameters")
        if self.shared["patch_embedding.weight"].shape!=(5120,channels,1,2,2):
            raise ValueError("Wrong conditioning channels")

    def predict(self,x,t,context,image,check):
        if (image is None)!=(self.mode=="t2v"):
            raise ValueError("Unexpected image conditioning")
        p=self.shared
        if image is not None:
            x=torch.cat([x,image],dim=1)
        root=torch.device("cuda",0)
        x=F.conv3d(x.to(root,DT),p["patch_embedding.weight"],p["patch_embedding.bias"],stride=(1,2,2))
        grid=tuple(x.shape[-3:])
        x=x.flatten(2).transpose(1,2).squeeze(0).contiguous().float()
        text=projection(F.gelu(projection(context.to(root,DT),p,"text_embedding.0"),
                               approximate="tanh"),p,"text_embedding.2")
        time=projection(F.silu(projection(stamp(t,root),p,"time_embedding.0")),p,"time_embedding.2")
        clock=projection(F.silu(time),p,"time_projection.1").view(1,6,-1)
        for slot in dict.fromkeys(self.order):
            device=torch.device("cuda",slot)
            with torch.cuda.device(device):
                if slot:
                    x,time,text,clock=self.meter.bridge((x,time,text,clock),device)
                if (grid,slot) not in self.phase:
                    self.phase[grid,slot]=frequencies(grid,device)
                phase=self.phase[grid,slot]
                for i,owner in enumerate(self.order):
                    if owner==slot:
                        check()
                        self.meter.record("block",layer,x,self.layers[i],clock,text,phase,self.meter,i==0)
                        self.calls[slot]+=1
                if slot==self.order[-1]:
                    offset,gain=(p["head.modulation"]+time.unsqueeze(1)).unbind(1)
                    pixels=[projection(norm(x[s])*(1+gain)+offset,p,"head.head") for s in tile_ranges(len(x))]
                    return unpatch(torch.cat(pixels),grid).cpu()
                torch.cuda.synchronize(device)
