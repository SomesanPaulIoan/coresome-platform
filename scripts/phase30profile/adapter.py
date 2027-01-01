"""Isolated publisher CFG-step adapter. Never fuse, resave or mutate the source matrices."""
import torch
import torch.nn.functional as F

MODULES={"attn.proj":1,"attn.qkv":3,"cross_attn.kv_linear":2,"cross_attn.q_linear":1,
         "ffn.w1":1,"ffn.w2":1,"ffn.w3":1}


def schedule(steps,shift):
    if steps!=16 or shift!=12:
        raise ValueError("Require publisher step count and frozen shift")
    index=torch.arange(steps)*50//steps
    s=((50-index)*20).float()/1000
    return [*(shift*s/(1+(shift-1)*s)).tolist(),0.]


def read(layer,params,get):
    entries={}
    for name,n in MODULES.items():
        w=params[name+".weight"]
        if w.dtype!=torch.bfloat16 or w.ndim!=2 or w.shape[0]%n:
            raise ValueError("Require unfused BF16 source")
        root=f"lora.blocks.{layer}.{name}".replace(".","___lorahyphen___")
        def take(suffix,shape):
            v=get(root+"."+suffix)
            if v.dtype!=torch.float32 or tuple(v.shape)!=shape or not v.isfinite().all():
                raise ValueError("Invalid publisher adapter")
            return v.to(w.device,dtype=w.dtype)
        gain=take("alpha_scale",())
        down=take("lora_down.weight",(128*n,w.shape[1]))
        up=[take("lora_up."+("" if n==1 else f"blocks.{j}.")+"weight",(w.shape[0]//n,128)) for j in range(n)]
        entries[name]=(down,up,gain)
    return entries


def apply(x,entry):
    down,up,scale=entry
    y=F.linear(x,down)
    if len(up)==1:
        return F.linear(y,up[0])*scale
    parts=y.chunk(len(up),dim=-1)
    return torch.cat([F.linear(v,w) for v,w in zip(parts,up,strict=True)],dim=-1)*scale


def install(core,tower,file,check):
    from safetensors import safe_open
    additions={}
    stats=[]
    with safe_open(file,framework="pt",device="cpu") as source:
        remain=set(source.keys())
        def get(name):
            remain.remove(name)
            return source.get_tensor(name)
        for i,p in enumerate(tower.layers):
            check()
            entry=read(i,p,get)
            stats.append(dict(layer=i,slot=tower.order[i],
                bytes=sum(t.nbytes for d,u,g in entry.values() for t in (d,*u,g)),
                scales={k:float(v[2]) for k,v in entry.items()}))
            additions[id(p)]=entry
        if remain or len(additions)!=48:
            raise ValueError("Incomplete adapter mapping")
    base=core.linear
    def linear(x,p,name):
        y=base(x,p,name)
        e=additions.get(id(p),{}).get(name)
        return y if e is None else y+apply(x,e)
    core.linear=linear
    return stats,base
