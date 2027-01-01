"""Screen each 24-to-30 prediction on moving pixels, keeping the actual fractional timestamps."""
import argparse
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase30.cadence import ticks
from scripts.phase30.quick_review import store
from scripts.phase30.verify import verify_video


def inspect(a,pic,b,r):
    delta=cv2.absdiff(a,b)
    mask=cv2.compare(delta,24,cv2.CMP_GE)
    pixels=cv2.countNonZero(mask)
    if pixels<512:
        return dict(active=pixels,inspect=["little movement"])
    change=cv2.mean(delta,mask)[0]
    left,right=[cv2.mean(cv2.absdiff(x,pic),mask)[0]/change for x in (a,b)]
    f=r/5
    blend=cv2.mean(cv2.absdiff(cv2.addWeighted(a,1-f,b,f,0),pic),mask)[0]/change
    flags=[]
    if min(left/f,right/(1-f))<.24:
        flags.append("near hold")
    if blend<.06*min(f,1-f)*2:
        flags.append("near linear blend")
    if left+right>1.65:
        flags.append("large excursion")
    return dict(active=pixels,span=round(change,4),left=round(left,5),right=round(right,5),
                blend_distance=round(blend,5),inspect=flags)


def audit(folder):
    from scripts.phase30.midpoints import y
    from scripts.phase30.reference import validate

    cv2.setNumThreads(1)
    source=folder/"native-1080.mp4"
    out=folder/"playback-30.mp4"
    meta=read(out.with_suffix(".json"))
    if (digest(source)!=meta["input_sha256"] or digest(out)!=meta["video"]["sha256"]
            or meta["native_fps"]!=24 or meta["synthesized_times"]!=360 or meta["spatial_scale"]!=1):
        raise ValueError("Check playback provenance")
    validate(meta["engine"],360)
    for path,frames,fps in ((source,361,24),(out,450,30)):
        if verify_video(path,frames,fps,[1920,1080])["repeats"]:
            raise ValueError("Repeated frames")
    kept=[]
    events=[]
    with av.open(str(source)) as src,av.open(str(out)) as result:
        for clip in (src,result):
            clip.streams.video[0].codec_context.thread_count=2
        native=src.decode(video=0)
        a,b=y(next(native),0,24),y(next(native),1,24)
        pos=0
        for (i,j,r),frame in zip(ticks(15),result.decode(video=0),strict=True):
            if j>pos:
                a,b=b,y(next(native),j+1,24)
                pos+=1
            if j!=pos:
                raise ValueError("Mismatched timestamps")
            p=y(frame,i,30)
            if r:
                events.append(dict(display=i,native=j,fraction=r/5,**inspect(a,p,b,r)))
            else:
                kept.append(cv2.mean(cv2.absdiff(a,p))[0])
    if len(kept)!=90 or len(events)!=360 or pos!=359:
        raise ValueError("Missing picture")
    return dict(input_sha256=meta["input_sha256"],output_sha256=meta["video"]["sha256"],
                originals=len(kept),predictions=len(events),peak_y_mae=max(kept),mean_y_mae=float(np.mean(kept)),
                flags=[e for e in events if e["inspect"]],predicted=events,
                note="Diagnostics on decoded luma changes of at least 24 levels between native endpoints. "
                     "Inspect flagged pictures at full size. The detector cannot certify identity or quality.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("output",type=Path)
    opts=p.parse_args()
    result=audit(opts.folder)
    print(result["mean_y_mae"],result["peak_y_mae"],len(result["flags"]))
    store(opts.output,result)
