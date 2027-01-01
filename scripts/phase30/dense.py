"""Memory-bounded dense attention for the archived LongCat 13.6B transformer.

The key/value set is unchanged. Every query is projected from the pre-residual
input, in a second pass after the full keys and values have been materialized.
No quantization, local attention, KV eviction or interpolation.
"""
import torch


def attend_in_place(core,x,rope,context_tokens,area,p,bias,scale,gate):
    if not 0<context_tokens<len(x) or context_tokens%area or len(x)%area:
        raise ValueError("Invalid temporal boundary")
    heads=x.shape[-1]//128
    k=torch.empty((len(x),heads,128),device=x.device,dtype=x.dtype)
    v=torch.empty_like(k)

    def slices():
        for start in range(0,len(x),core.BATCH):
            end=min(start+core.BATCH,len(x))
            yield slice(start,end),torch.arange(start,end,device=x.device)//area

    def project(sl,position):
        z=core.modified(x[sl],bias,scale,position)
        return core.linear(z,p,"attn.qkv").reshape(-1,3,heads,128).unbind(1)

    for sl,pos in slices():
        a,b,c=project(sl,pos)
        k[sl]=core.rotation(core.rms(b,p["attn.k_norm.weight"]),rope[sl])
        v[sl]=c
        del a,b,c
    for sl,pos in slices():
        a,b,c=project(sl,pos)
        q=core.rotation(core.rms(a,p["attn.q_norm.weight"]),rope[sl])
        del a,b,c
        clean=max(0,min(sl.stop,context_tokens)-sl.start)
        if clean:
            q[:clean]=core.attend(q[:clean],k[:context_tokens],v[:context_tokens])
        if clean<len(q):
            q[clean:]=core.attend(q[clean:],k,v)
        update=core.linear(q.flatten(1),p,"attn.proj")
        x[sl]=x[sl].float()+gate[pos]*update
        del q,update


def validate_capacity(core,pair,check,report):
    """Run one actual block per device with the maximum continuation grid before paying for the scene."""
    import time
    n=len(pair[0].calls)
    grid=(23,68,120)
    area=grid[1]*grid[2]
    report["capacity"]=[]
    for slot in range(n):
        check()
        branch=next(t for t in pair if slot in t.order)
        index=branch.order.index(slot)
        layer=branch.layers[index]
        device=torch.device("cuda",slot)
        with torch.cuda.device(device):
            torch.cuda.empty_cache()
            start=time.monotonic()
            dim=layer["attn.qkv.weight"].shape[1]
            x=torch.zeros((grid[0]*area,dim),device=device,dtype=core.DT)
            y=x[:512].clone()
            clock=torch.zeros(grid[0],layer["adaLN_modulation.1.weight"].shape[1],dtype=torch.float32,device=device)
            rope=core.rotary(grid,device)
            core.block(x,y,clock,rope,4*area,area,layer)
            assert torch.isfinite(x[:128]).all()
            torch.cuda.synchronize(device)
            free,total=torch.cuda.mem_get_info()
            report["capacity"].append(dict(slot=slot,layer=index,tokens=len(x),elapsed=time.monotonic()-start,
                    free_after_block=free,total_bytes=total,peak_reserved=torch.cuda.max_memory_reserved()))
            del x,y,clock,rope
            torch.cuda.empty_cache()
    check()
