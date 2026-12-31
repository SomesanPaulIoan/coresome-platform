"""Private 2x video reconstruction experiment with a fixed, disjoint fitting set."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import time

import cv2
import numpy as np
from PIL import Image

from scripts.phase298.reference_test import digest, frames, luma, metrics, writing


# These digests identify the two owned training pairs, not a model download.
PAIRS={
    "benchmark":("23d9b7b562e942859c2dd47ecf7561d56d8ad9dbdef009c42affb13a0cb8d245",
                 "a6f92415ceb817f5d0e735c88a7dcbdb13ce5e5e434061b005ac24f55aef19fd"),
    "holdout":("da55124e041b10f4115519f71148eef4f0b6a2a69cfee1bc2debd1e266d3e4c5",
               "c28c19aab3afc3d0d3004413be4dd6f06bd3dbd8104e34d56bbbf622701e9f18"),
}


def aligned(current, neighbors):
    """Estimate a symmetric temporal residual. Discard occlusions, cuts and unsupported pixels."""
    y=luma(current)
    h,w=y.shape
    grid=np.stack(np.meshgrid(np.arange(w,dtype=np.float32),np.arange(h,dtype=np.float32)),axis=-1)
    mass=np.ones_like(y,dtype=np.float32)
    value=np.zeros_like(mass)
    def flow(a,b):
        return cv2.calcOpticalFlowFarneback(a,b,None,.5,4,17,3,5,1.1,0)
    for pic in neighbors:
        other=luma(pic)
        if abs(cv2.absdiff(y,other).mean())>32:
            continue
        uv=flow(y,other)
        warp=grid+uv
        error=uv+cv2.remap(flow(other,y),warp,None,cv2.INTER_LINEAR)
        delta=cv2.remap(other.astype(np.float32),warp,None,cv2.INTER_LINEAR)-y
        inside=(warp[...,0]>=0)&(warp[...,0]<w-1)&(warp[...,1]>=0)&(warp[...,1]<h-1)
        valid=inside&((error*error).sum(2)<.5)&(abs(delta)<16)
        if valid.mean()<.5:
            continue
        weight=valid*np.exp(-delta*delta/96)
        mass+=weight
        value+=delta*weight
    return y.astype(np.float32),value/mass


def support(y):
    # Soft routing prevents a moving edge crossing a hard tile or class boundary.
    variance=np.maximum(0,cv2.blur(y*y,(5,5))-cv2.blur(y,(5,5))**2)
    return cv2.GaussianBlur(variance/(variance+144),(5,5),.85)


def sequence(path):
    stream=frames(path)
    prev,cur=None,next(stream)
    while cur is not None:
        nxt=next(stream,None)
        y,change=aligned(cur,[x for x in (prev,nxt) if x is not None])
        yield cur,y,change,support(y)
        prev,cur=cur,nxt


def fit(root,model):
    if model.exists():
        raise ValueError("Keep the previous fit")
    moments=np.zeros((104,104),np.float64)
    count=0
    start=time.monotonic()
    rng=np.random.default_rng(299)
    for folder,pins in PAIRS.items():
        ref,small=[root/folder/(n+".mp4") for n in ("reference","compressed")]
        if (digest(ref),digest(small))!=pins:
            raise ValueError("Unverified fitting data")
        for i,((_,y,d,w),target) in enumerate(zip(sequence(small),frames(ref),strict=True)):
            h,b=y.shape
            rows=rng.integers(2,h-2,6000)
            cols=rng.integers(2,b-2,6000)
            def patch(arr):
                return np.lib.stride_tricks.sliding_window_view(arr,(5,5))[rows-2,cols-2].reshape(-1,25)
            truth=luma(target).reshape(h,2,b,2).transpose(0,2,1,3)[rows,cols].reshape(-1,4)
            middle=y[rows,cols,None]
            x=np.column_stack([patch(y)-middle,patch(d)])
            alpha=w[rows,cols,None]
            stats=np.column_stack([(1-alpha)*x,alpha*x,truth-middle]).astype(np.float64)
            moments+=stats.T@stats
            count+=len(stats)
        if i!=119:
            raise ValueError("Unexpected duration")
        print(folder,count,flush=True)
    coef=np.linalg.solve(moments[:100,:100]+count*.025*np.eye(100),moments[:100,100:])
    filters=coef.reshape(2,2,5,5,4).transpose(0,1,4,2,3).copy()
    filters[:,0,:,2,2]-=filters[:,0].sum(axis=(-1,-2))
    report=dict(pairs=PAIRS,samples=count,filters=filters.round(9).tolist(),seconds=round(time.monotonic()-start,3))
    model.write_text(json.dumps(report,indent=2)+"\n")
    print("Frozen",digest(model),flush=True)


def reconstruct(rgb,y,delta,weight,filters):
    h,w=y.shape
    output=np.empty((2*h,2*w),np.float32)
    for j in range(4):
        def apply(k):
            return cv2.filter2D(y,-1,filters[k,0,j])+cv2.filter2D(delta,-1,filters[k,1,j])
        learned=apply(0)*(1-weight)+apply(1)*weight
        output[j//2::2,j%2::2]=y+learned
    base=np.array(Image.fromarray(rgb).resize((2*w,2*h),Image.Resampling.LANCZOS))
    diff=output-luma(base)
    # Limit large departures at high-contrast boundaries. Preserve source chroma.
    return np.clip(np.rint(base+np.clip(diff,-12,12)[...,None]),0,255).astype(np.uint8)


def read_model(model):
    data=json.loads(model.read_bytes())
    filters=np.array(data["filters"],np.float32)
    if (filters.shape!=(2,2,4,5,5) or not np.isfinite(filters).all()
        or data["pairs"]!={k:list(v) for k,v in PAIRS.items()}
        or np.abs(filters[:,0].sum(axis=(-1,-2))).max()>1e-5):
        raise ValueError("Unexpected filter bank")
    return filters


def restore(small,target,model):
    if target.exists() or digest(small) in {s for r in PAIRS.values() for s in r}:
        raise ValueError("Choose a fresh independent test")
    filters=read_model(model)
    start=time.monotonic()
    with ExitStack() as stack:
        write=writing(stack,target,(1920,1080),16)
        for i,(rgb,y,d,w) in enumerate(sequence(small)):
            if y.shape!=(540,960):
                raise ValueError("Use the designated input class")
            write(reconstruct(rgb,y,d,w,filters),i)
    if i!=119:
        raise ValueError("Expected five seconds")
    return dict(model=digest(model),seconds=round(time.monotonic()-start,3),source=digest(small))


def uhd(hd,model):
    """Render a full 4K viewing copy. Do not mix this with the known-reference evaluation."""
    import av
    from coresome import creator_media as media
    target=hd.parent.parent/"finish"/("aligned-"+hd.name)
    meta=json.loads(hd.with_suffix(".json").read_bytes())
    if (target.exists() or meta["sha256"]!=digest(hd) or meta["crop"]!=[0,4,1920,1080]
            or meta["frames"] not in (120,240) or len(meta["cuts"])!=1):
        raise ValueError("Choose a verified single HD source")
    filters=read_model(model)
    def pictures():
        for i,(rgb,y,d,w) in enumerate(sequence(hd)):
            if y.shape!=(1080,1920):
                raise ValueError("Check input raster")
            result=reconstruct(rgb,y,d,w,filters)
            yield av.VideoFrame.from_ndarray(result,format="rgb24").reformat(format="yuv420p")
            if (i+1)%30==0:
                print(target.name,i+1,flush=True)
    stats=media.encode_mp4([],target,(3840,2160),24,lambda:None,
        edit=dict(crf=15,max_mbps=55,provenance="Coresome | 2x temporal reconstruction from HD | private study"),
        composition=(meta["frames"],pictures()))
    stats.update(model=digest(model),sha256=digest(target),source=meta["sha256"],native=False)
    target.with_suffix(".json").write_text(json.dumps(stats,indent=2)+"\n")


def compare(folder,model):
    target=folder/"patch.mp4"
    small=folder/"compressed.mp4"
    score=json.loads((folder/"scores.json").read_bytes())
    if score["compressed_sha256"]!=digest(small):
        raise ValueError("Changed source")
    row=restore(small,target,model)
    ref=folder/"reference.mp4"
    if score["reference_sha256"]!=digest(ref):
        raise ValueError("Changed reference")
    row.update(metrics(ref,target))
    row["versus_resize"]={k:(row[k]>=score["lanczos"][k] if k in ("psnr_y_db","block_ssim_y")
                              else row[k]<=score["lanczos"][k])
                          for k in ("psnr_y_db","block_ssim_y","temporal_error_y","temporal_p95_y")}
    (folder/"patch.json").write_text(json.dumps(row,indent=2)+"\n")
    print(folder.name,row["versus_resize"],flush=True)


if __name__=="__main__":
    cv2.setNumThreads(1)
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("task",choices=["fit","compare","uhd"])
    p.add_argument("folder",type=Path)
    p.add_argument("model",type=Path)
    a=p.parse_args()
    {"fit":fit,"compare":compare,"uhd":uhd}[a.task](a.folder,a.model)
