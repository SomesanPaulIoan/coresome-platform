"""One real picture at every even tick. Every odd tick uses two chronological neighbours, including the last."""
import argparse
from fractions import Fraction
import json
from pathlib import Path
import time

import av
import cv2
import numpy as np
import torch

from coresome import creator_inference as inference
from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase30.timing import model,predict,MODES
from scripts.phase30.verify import verify_stage,verify_video,endpoint


def intervals(path,n,after):
    """The right-hand guard is real but never played at t=30. Preview guards come from the same raw clip."""
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        if v.average_rate!=15 or v.frames<n+(after is None) or (after is not None and v.frames!=n):
            raise ValueError("No matching guard picture")
        stream=clip.decode(video=0)
        left=next(stream)
        a=left.to_ndarray(format="rgb24")
        for i in range(n):
            if left.pts*left.time_base*15!=i:
                raise ValueError("Time discontinuity")
            if i+1==n and after is not None:
                b=after
            else:
                right=next(stream)
                if right.pts*right.time_base*15!=i+1:
                    raise ValueError("Wrong right neighbour")
                b=right.to_ndarray(format="rgb24")
            if a.shape!=b.shape or np.array_equal(a,b):
                raise ValueError("Unusable interpolation interval")
            yield i,left,a,b
            if i+1<n:
                a,left=b,right


def push(out,v,pic,k):
    pic.pts=k
    pic.time_base=Fraction(1,30)
    pic.pict_type=0
    out.mux(v.encode(pic))


def encode(path,dest,n,after,engine,method):
    if method not in MODES:
        raise ValueError("Unsupported interpolator")
    if dest.exists():
        raise FileExistsError(dest)
    with av.open(str(dest),"w",options={"movflags":"+faststart"}) as result:
        stream=result.add_stream("libx264",rate=30)
        stream.width,stream.height,stream.pix_fmt=1920,1080,"yuv420p"
        stream.options={"crf":"9","preset":"slow","threads":"2"}
        for i,original,left,right in intervals(path,n,after):
            if (original.width,original.height,original.format.name)!=(1920,1080,"yuv420p"):
                raise ValueError("Wrong source pixels")
            rgb=predict(engine,left,right,(method,))[method]
            # Do not pass original frames through an RGB conversion or a restoration model.
            push(result,stream,original,2*i)
            push(result,stream,av.VideoFrame.from_ndarray(rgb,format="rgb24"),2*i+1)
            if (i+1)%15==0:
                print(dest.parent.name,dest.name,i+1,"of",n,round(engine.metrics["motion_seconds"],2),flush=True)
        result.mux(stream.encode())


def pair_stats(a,m,b):
    left=float(cv2.absdiff(a,m).mean())
    right=float(cv2.absdiff(m,b).mean())
    span=float(cv2.absdiff(a,b).mean())
    return dict(left=left,right=right,span=span,
                balance=min(left,right)/max(left,right,.001),excess=(left+right)/max(span,.001))


def inspect(path,dest,n,after):
    timing=verify_video(dest,n*2,30,[1920,1080])
    if timing["repeats"]:
        raise ValueError("Duplicate output picture")
    errors=[]
    rows=[]
    with av.open(str(dest)) as clip:
        clip.streams.video[0].codec_context.thread_count=2
        frames=clip.decode(video=0)
        for i,original,_,right in intervals(path,n,after):
            kept,mid=next(frames),next(frames)
            if (kept.pts*kept.time_base*30,mid.pts*mid.time_base*30)!=(2*i,2*i+1):
                raise ValueError("Unmatched timing")
            y=original.to_ndarray()
            err=cv2.absdiff(kept.to_ndarray(),y)
            luma=err[:1080]
            errors.append(dict(y=float(luma.mean()),chroma=float(err[1080:].mean()),
                               mse=float(cv2.norm(luma,cv2.NORM_L2SQR)/luma.size)))
            a=original.reformat(width=960,height=540,format="gray").to_ndarray()
            m=mid.reformat(width=960,height=540,format="gray").to_ndarray()
            b=cv2.cvtColor(cv2.resize(right,(960,540),interpolation=cv2.INTER_AREA),cv2.COLOR_RGB2GRAY)
            rows.append(dict(frame=2*i+1,**pair_stats(a,m,b)))
    if len(errors)!=n or len(rows)!=n:
        raise ValueError("Incomplete comparison")
    worst=max(range(n),key=lambda j:errors[j]["y"])
    flags=[r["frame"] for r in rows if r["balance"]<.4 or r["excess"]>2.5]
    return dict(video=timing,even_samples=errors,worst_even_frame=2*worst,peak_y_mae=errors[worst]["y"],
                mean_y_mae=float(np.mean([e["y"] for e in errors])),
                psnr_y=float(10*np.log10(255**2/max(.000001,np.mean([e["mse"] for e in errors])))),
                midpoint_changes=rows,inspect=flags)


def render(folder,weights,method):
    control=verify_stage(folder)
    path=folder/"native-1080.mp4"
    raw=read(path.with_suffix(".json"))
    if (digest(path)!=raw["sha256"] or raw["source_sha256"]!=control["video"]["sha256"]
            or raw["repeats"] or raw["fps"]!=15 or raw["grid"]!=[1920,1080]):
        raise ValueError("Require validated native material")
    n={76:75,228:225,450:450}[raw["frames"]]
    end=endpoint(folder,read(folder/"trial.json")) if n==450 else None
    dest=folder/f"playback-{method}-30.mp4"
    engine=model(weights)
    start=time.monotonic()
    encode(path,dest,n,end,engine,method)
    elapsed=time.monotonic()-start
    report=inspect(path,dest,n,end)
    report.update(input_sha256=raw["sha256"],method=method,model=inference.RIFE,engine=engine.metrics,
                  precision="float32",execution="CPU",torch=torch.__version__,seconds=elapsed,
                  last_endpoint="next native picture in joint decode" if n==450 else f"native preview frame {n}",
                  native_fps=15,output_fps=30,generated=n,interpolated=n,spatial_scale=1,
                  note="H.264 CRF 9. Original YUV samples feed even times. Odd times use two neighboring pictures. "
                       "The last 30 fps instant uses the next decoded picture as right context. "
                       "No hold, retiming, artificial cut or spatial resizing. Inspect flags for asymmetric change or large excursions.")
    with dest.with_suffix(".json").open("x") as stream:
        json.dump(report,stream,indent=2,allow_nan=False)
        stream.write("\n")
    print(dest,elapsed,report["psnr_y"],report["peak_y_mae"],report["inspect"][:20])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("weights",type=Path)
    p.add_argument("method",choices=MODES)
    args=p.parse_args()
    render(args.folder,args.weights,args.method)
