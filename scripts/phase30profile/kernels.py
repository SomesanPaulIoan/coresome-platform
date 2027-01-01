"""Component measurements in an internal signed reservation. These are not end-to-end video runs."""
from concurrent.futures import ThreadPoolExecutor
import gc
import time

import torch
from torch.nn import functional as F
from torch.nn.attention import sdpa_kernel,SDPBackend
from precision import pack,multiply


def bench(op,device,check,n=5):
    rows=[]
    for i in range(n):
        check()
        torch.cuda.synchronize(device)
        torch.cuda.reset_peak_memory_stats(device)
        base=torch.cuda.memory_allocated(device)
        start=torch.cuda.Event(enable_timing=True)
        end=torch.cuda.Event(enable_timing=True)
        t=time.monotonic()
        start.record()
        x=op()
        end.record()
        end.synchronize()
        rows.append(dict(ms=start.elapsed_time(end),wall_ms=1000*(time.monotonic()-t),base=base,
                         allocated=torch.cuda.max_memory_allocated(device),reserved=torch.cuda.max_memory_reserved(device)))
        if not torch.isfinite(x).all():
            raise ValueError("Nonfinite kernel output")
        del x
    return rows


def summary(a,b):
    return dict(relative_l2=float(torch.linalg.vector_norm(a.float()-b.float())/torch.linalg.vector_norm(a.float())),
                maximum=float((a.float()-b.float()).abs().max()))


def project(dim,device,check):
    gen=torch.Generator(device=device).manual_seed(31100)
    def rand(*shape):
        return torch.randn(*shape,device=device,dtype=torch.bfloat16,generator=gen)
    x=rand(3072,dim)
    w=rand(dim,dim)/dim**.5
    info=dict(width=dim,rows=len(x),bf16_bytes=w.nbytes)
    info["bf16"]=bench(lambda:F.linear(x,w),device,check)
    source=F.linear(x,w)
    packed=pack(w)
    info["fp8_bytes"]=sum(t.nbytes for t in packed)
    info["dequant_then_bf16"]=bench(lambda:F.linear(x,(packed[0].float()*packed[1]).bfloat16()),device,check)
    try:
        info["scaled_mm_including_pack"]=bench(lambda:multiply(x,packed),device,check)
        info["error_vs_bf16"]=summary(source,multiply(x,packed))
        a,s=pack(x)
        unit=torch.ones((),dtype=torch.float32,device=device)
        def fast():
            return torch._scaled_mm(a,packed[0].t(),scale_a=unit,scale_b=unit,out_dtype=torch.float32,use_fast_accum=False)
        info["scaled_mm_only"]=bench(fast,device,check)
        info["operands"]=[str(a.dtype),str(packed[0].dtype)]
        info["output"]=str(fast().dtype)
    except (RuntimeError,NotImplementedError) as e:
        if isinstance(e,torch.OutOfMemoryError):
            raise
        info["unsupported"]=type(e).__name__
    return info


def attention(width,frames,device,check):
    area=68*120
    count=area*((frames-1)//4+1)
    gen=torch.Generator(device=device).manual_seed(31100)
    # Identical strides and head width to the HD transformer. No dense S x S materialization.
    def tensor(n):
        x=torch.randn(n,width//128,128,generator=gen,dtype=torch.bfloat16,device=device)
        return x.transpose(0,1).unsqueeze(0)
    q,k,v=tensor(3072),tensor(count),tensor(count)
    item=dict(tokens=count,queries=q.size(2),heads=q.size(1),width=width,frames=frames,
              default_backend=int(torch._fused_sdp_choice(q,k,v)))
    ref=None
    for name in ("FLASH_ATTENTION","EFFICIENT_ATTENTION","CUDNN_ATTENTION"):
        with sdpa_kernel([getattr(SDPBackend,name)]):
            try:
                def run():
                    return F.scaled_dot_product_attention(q,k,v)
                stats=bench(run,device,check,n=3)
                current=run()
                if ref is None:
                    ref=current
                item[name]=dict(times=stats,**summary(current,ref))
                del current
            except (RuntimeError,NotImplementedError) as e:
                if isinstance(e,torch.OutOfMemoryError):
                    raise
                item[name]=dict(unavailable=type(e).__name__)
    return item


@torch.inference_mode()
def worker(i,check):
    device=torch.device("cuda",i)
    with torch.cuda.device(device):
        torch.cuda.empty_cache()
        out=dict(slot=i,sm=torch.cuda.get_device_capability(),board=torch.cuda.get_device_name(),
                 projection=[],attention=[])
        for w in (4096,5120):
            out["projection"].append(project(w,device,check))
            torch.cuda.empty_cache()
            for f in (17,77):
                out["attention"].append(attention(w,f,device,check))
                torch.cuda.empty_cache()
        return out


def prepare(params,batches,report,artifact,check):
    n=params["boards"]
    assert n==torch.cuda.device_count() and not batches
    report["phase"]="component benchmark"
    report["scope"]="Synthetic matrices with model dimensions, no video or quality inference"
    with ThreadPoolExecutor(max_workers=n) as pool:
        jobs=[pool.submit(worker,i,check) for i in range(n)]
        report["components"]=[f.result() for f in jobs]
    report["phase"]="returned"
    return dict(complete=len(report["components"]))
