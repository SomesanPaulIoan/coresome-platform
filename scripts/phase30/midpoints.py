"""Audit the motion in every inserted midpoint against both real neighbors in display space."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase29audit.performance import visible_boxes,MODEL,POSE
from scripts.phase30.reference import validate
from scripts.phase30.sync import playback
from scripts.phase30.verify import endpoint,verify_video


def measure(a,m,b):
    # All three buffers have the same limited-range luma representation. Distances use the
    # subset that genuinely moved, so minor compression noise on static sand cannot pass a hold.
    if any(v.ndim!=2 or v.shape!=a.shape or v.dtype!=np.uint8 for v in (a,m,b)):
        raise ValueError("Incompatible planes")
    span=cv2.absdiff(a,b)
    mask=cv2.compare(span,24,cv2.CMP_GE)
    pixels=cv2.countNonZero(mask)
    if pixels<512:
        return dict(active=pixels,inspect=["little movement"])
    change=cv2.mean(span,mask)[0]
    left,right=(cv2.mean(cv2.absdiff(x,m),mask)[0]/change for x in (a,b))
    blend=cv2.mean(cv2.absdiff(cv2.addWeighted(a,.5,b,.5,0),m),mask)[0]/change
    flags=[]
    if min(left,right)<.12:
        flags.append("near hold")
    if blend<.06:
        flags.append("near linear blend")
    if left+right>1.65:
        flags.append("large excursion")
    return dict(active=pixels,span=round(change,4),left=round(left,5),right=round(right,5),
                blend_distance=round(blend,5),inspect=flags)


def y(frame,i,fps):
    if (frame.pts*frame.time_base*fps!=i or frame.format.name!="yuv420p"
            or (frame.width,frame.height)!=(1920,1080)):
        raise ValueError("Unexpected presentation timing or layout")
    return frame.to_ndarray()[:1080]


def observed(folder,source,n,fps):
    path=folder.parent/"Motion"/(folder.name+"-"+source.stem+".json")
    d=read(path)
    if (d["sha256"]!=digest(source) or d["face"]!=MODEL or d["body"]!=POSE or d["fps"]!=fps
            or d["frames"]!=len(d["observations"]) or d["frames"]!=n):
        raise ValueError("Unverified observations")
    rows=[]
    for i,record in enumerate(d["observations"]):
        if record["frame"]!=i:
            raise ValueError("Misaligned observations")
        row=visible_boxes(record,1920,1080)
        rows.append((len(row["bodies"]),row["faces"]))
    return rows


def review(folder):
    cv2.setNumThreads(1)
    dest,ticks=playback(folder)
    n=ticks//2
    raw={75:76,225:228,450:450}[n]
    report=read(dest.with_suffix(".json"))
    original=folder/"native-1080.mp4"
    if (report["generated"],report["interpolated"],report["spatial_scale"])!=(n,n,1):
        raise ValueError("Wrong synthesis ratio")
    validate(report["engine"],n)
    for path,total,fps in ((original,raw,15),(dest,2*n,30)):
        state=verify_video(path,total,fps,[1920,1080])
        if state["repeats"]:
            raise ValueError("Duplicate output picture")
    after=endpoint(folder,read(folder/"trial.json")) if n==450 else None
    prior=observed(folder,original,raw,15)
    final=observed(folder,dest,2*n,30)
    alerts=[]
    rows=[]
    with av.open(str(original)) as src,av.open(str(dest)) as dst:
        for clip in (src,dst):
            clip.streams.video[0].codec_context.thread_count=2
        native,delivered=src.decode(video=0),dst.decode(video=0)
        a=y(next(native),0,15)
        for i in range(n):
            even=y(next(delivered),2*i,30)
            m=y(next(delivered),2*i+1,30)
            if i+1==n and after is not None:
                b=av.VideoFrame.from_ndarray(after,format="rgb24").to_ndarray(format="yuv420p")[:1080]
            else:
                b=y(next(native),i+1,15)
            row=measure(a,m,b)
            row["frame"]=2*i+1
            if not np.any(a!=m) or not np.any(b!=m):
                raise ValueError("Source picture repeated at midpoint")
            if abs(float(cv2.absdiff(even,a).mean())-report["even_samples"][i]["y"])>1e-6:
                raise ValueError("Changed original sample error")
            if prior[i]!=final[2*i]:
                row["inspect"].append("original detection change")
            neighbors=prior[i:i+2]
            for j,name in enumerate(("bodies","faces")):
                counts=[r[j] for r in neighbors]
                if not min(counts)<=final[2*i+1][j]<=max(counts):
                    row["inspect"].append("midpoint "+name)
            if row["inspect"]:
                alerts.append(row["frame"])
            rows.append(row)
            a=b
        if next(delivered,None) is not None:
            raise ValueError("Unexpected extra frame")
    active=[r for r in rows if "left" in r]
    return dict(name=folder.name,source=digest(original),delivery=digest(dest),native=n,inserted=n,
                exact_repeats=0,intermediate_evaluations=report["engine"]["intermediate_frames"],
                inspect=alerts,join_midpoints=[152*i-1 for i in range(1,6) if 152*i<ticks],
                minimum_distance=min((min(r["left"],r["right"]) for r in active),default=None),
                note="Frame numbers are zero-based 30 fps ticks. Ratios divide mean absolute luma change by "
                     "the mean native interval change where the endpoints differ by at least 24 levels. "
                     "Counts flag candidates for review, including partial exits. Neither proves identity or realism.",
                rows=rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("output",type=Path)
    args=p.parse_args()
    result=review(args.folder)
    with args.output.open("x") as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
        stream.write("\n")
    print(result["name"],result["inserted"],result["minimum_distance"],result["inspect"][:36])
