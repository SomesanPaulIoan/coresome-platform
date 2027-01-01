"""Non-overlapping host stages and nested CUDA events, only for isolated profile workers."""
from collections import Counter
import gc
import time
from pathlib import Path

import torch
from precision import multiply,pack,selected


def clear():
    gc.collect()
    for i in range(torch.cuda.device_count()):
        with torch.cuda.device(i):
            torch.cuda.synchronize()
            torch.cuda.empty_cache()


def memory(reset=False):
    sizes=[]
    for i in range(torch.cuda.device_count()):
        torch.cuda.synchronize(i)
        if reset:
            torch.cuda.reset_peak_memory_stats(i)
        free,total=torch.cuda.mem_get_info(i)
        sizes.append(dict(allocated=torch.cuda.memory_allocated(i),reserved=torch.cuda.memory_reserved(i),
                          peak_allocated=torch.cuda.max_memory_allocated(i),peak_reserved=torch.cuda.max_memory_reserved(i),
                          free=free,total=total))
    return sizes


def memory_host():
    return int(Path("/sys/fs/cgroup/memory.current").read_text())


def convert(layers,kind,model,check):
    # Every mixed matrix is a subset of the full FP8 profile. Never re-quantize.
    for i,params in enumerate(layers):
        check()
        for key in list(params):
            use=key.endswith(".weight") and selected(kind,model,i,key[:-7])
            w=params[key]
            if isinstance(w,tuple):
                if not use:
                    raise ValueError("Reconstruct a higher precision profile from the source checkpoint")
            elif use:
                with torch.cuda.device(w.device):
                    params[key]=pack(w)
            del w


def census(layers,shared):
    stats=[Counter() for _ in range(torch.cuda.device_count())]
    for layer in [*layers,shared]:
        for v in layer.values():
            for t in (v if isinstance(v,tuple) else (v,)):
                stats[t.device.index][str(t.dtype)]+=t.nbytes
    return stats


def projection(x,p,name):
    w=p[name+".weight"]
    bias=p.get(name+".bias")
    if isinstance(w,tuple):
        return multiply(x,w,bias)
    return torch.nn.functional.linear(x,w,bias)


class Meter:
    def __init__(self):
        self.live=False
        self.events=[]
        self.edges=[]

    def record(self,label,fn,*args):
        if not self.live:
            return fn(*args)
        ordinal=torch.cuda.current_device()
        start,end=torch.cuda.Event(enable_timing=True),torch.cuda.Event(enable_timing=True)
        start.record()
        result=fn(*args)
        end.record()
        self.events.append((ordinal,label,start,end))
        return result

    def bridge(self,values,device):
        # The reference code synchronizes the previous slot before each hop.
        t=time.monotonic()
        result=[v.cpu().to(device) for v in values]
        self.edges.append(dict(src=values[0].device.index,dst=device.index,
                               one_way=sum(v.nbytes for v in values),seconds=time.monotonic()-t))
        return result

    def collect(self):
        items=[Counter() for _ in range(torch.cuda.device_count())]
        for i,k,a,b in self.events:
            b.synchronize()
            items[i][k+"_ms"]+=a.elapsed_time(b)
            items[i][k+"_calls"]+=1
        self.events.clear()
        hops=self.edges
        self.edges=[]
        self.live=False
        return dict(cuda=items,hops=hops)


def encode(name,frames,artifact,check):
    import av
    import hashlib
    tick=time.monotonic()
    with av.open(name,"w",options={"movflags":"+faststart"}) as result:
        stream=result.add_stream("libx264",rate=15)
        stream.width,stream.height,stream.pix_fmt=1920,1088,"yuv420p"
        stream.options={"crf":"12","preset":"fast","threads":"4"}
        for frame_no,rgb in enumerate(frames):
            check()
            assert rgb.shape==(1088,1920,3) and rgb.isfinite().all()
            f=av.VideoFrame.from_ndarray((rgb*255).round().clamp(0,255).byte().numpy(),format="rgb24")
            f.pts=frame_no
            result.mux(stream.encode(f))
        result.mux(stream.encode())
    elapsed=time.monotonic()-tick
    with av.open(name) as check_file:
        assert check_file.streams.video[0].average_rate==15
        hashes=[hashlib.sha256(f.to_ndarray(format="yuv420p").tobytes()).hexdigest()
                for f in check_file.decode(video=0)]
        assert len(hashes)==len(frames)
    artifact(name)
    return dict(encode_s=elapsed,frames=len(hashes),distinct=len(set(hashes)),output=name)


def stream(model,name,check,downloads,report):
    from weights import receive
    file=Path(name)
    if file.name!=name or file.exists() or file.is_symlink():
        raise ValueError("Require a fresh experiment workspace")
    report["phase"]="download "+name
    start=time.monotonic()
    receive([model[0],model[1],{name:model[2][name]}],check)
    downloads[name]=time.monotonic()-start
    return file
