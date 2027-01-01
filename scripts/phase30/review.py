"""Measure the whole native take and the preserved interval in display space. No creative pass flag."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase29audit.performance import describe,visible_boxes,POSE,MODEL
from scripts.phase29audit.exit_review import spans,wardrobe,examine,COLORS
from scripts.phase29audit.landmarks import background,motion
from scripts.phase30.verify import verify_stage


def luma(clip,i):
    if (clip.width,clip.height,clip.pts*clip.time_base*15)!=(1920,1080,i):
        raise ValueError("Unexpected frame")
    return clip.to_ndarray(format="yuv420p")[:1080]


def prefix(a,b):
    # Compare independently decoded prefixes. New future context can influence the existing tail.
    with av.open(str(a)) as src,av.open(str(b)) as dst:
        n=src.streams.video[0].frames
        differences=[]
        for i,(before,after) in enumerate(zip(src.decode(video=0),dst.decode(video=0))):
            differences.append(round(float(cv2.absdiff(luma(before,i),luma(after,i)).mean()),5))
    if len(differences)!=n:
        raise ValueError("Missing frames")
    return dict(pictures=n,luma_mae=differences,median=float(np.median(differences)),
                worst=max(differences),frame=int(np.argmax(differences)))


def analyze(path,data):
    if data["body"]!=POSE or data["face"]!=MODEL or data["fps"]!=15 or digest(path)!=data["sha256"]:
        raise ValueError("Unverified observations")
    n=data["frames"]
    if n not in (76,228,304,380,450):
        raise ValueError("Unknown study length")
    observations=[]
    images=[]
    masks=[]
    tracks=[]
    changes=[]
    widths=[]
    last=None
    with av.open(str(path)) as clip:
        clip.streams.video[0].codec_context.thread_count=2
        for i,(pic,obs) in enumerate(zip(clip.decode(video=0),data["observations"],strict=True)):
            if obs["frame"]!=i:
                raise ValueError("Unaligned observation")
            luma(pic,i)
            thumb=pic.reformat(width=480,height=270,format="gray").to_ndarray()
            if last is not None:
                changes.append(float(cv2.absdiff(thumb,last).mean()))
            last=thumb
            row=visible_boxes(obs,1920,1080)
            images.append(pic.reformat(width=640,height=360,format="gray").to_ndarray())
            masks.append(background(row))
            rgb=pic.reformat(width=640,height=360,format="bgr24").to_ndarray()
            hsv=cv2.cvtColor(rgb,cv2.COLOR_BGR2HSV)
            row["color"]=[wardrobe(hsv,b) for b in row["bodies"]]
            observations.append(row)
            # Flag residual dress color without a visible body. Exclude greens to avoid palms and sea.
            h,s,v=cv2.split(hsv)
            red=((h>155)|(h<8))&(s>70)&(v<208)
            widths.append(round(float(np.mean(red)),6))
            if i%5==4:
                item=motion(images,masks)
                tracks.append(dict(end=i,direction=item["direction"] if item else "unknown",
                                   dx=item["median"] if item else None))
                images,masks=images[-1:],masks[-1:]
    if len(observations)!=n:
        raise ValueError("Missing source frame")
    groups=[]
    for start in range(0,n-74,75):
        group=observations[start:start+75]
        summary=describe(group,15)
        series=[r for r in tracks if start<=r["end"]<start+75]
        groups.append(dict(start=start,**summary,
            color_matches=sum(tuple(r["color"])==COLORS for r in group),
            background={key:sum(r["direction"]==key for r in series)
                        for key in ("left","right","mixed or small","unknown")}))
    joins={str(i):round(changes[i-1]/max(.01,float(np.median(changes[i-9:i-1]+changes[i:i+8]))),4)
           for i in range(76,n,76)}
    counts=[len(r["bodies"]) for r in observations]
    return dict(groups=groups,body_runs=spans(counts),landmarks=tracks,boundary_ratios=joins,
        unexpected_red=[i for i in range(n) if counts[i]==0 and widths[i]>.004],
        red_fraction=widths,exit=examine(observations,15) if n==450 else None,
        note="Five-second groups count 75 pictures. Body runs, color alerts and duplicate checks include the entire file. Color outside the body track can come from scenery. Inspect every alert. Ankle correlations, screen-space tracks and detector counts cannot identify people or certify natural acting.")


def review(folder):
    cv2.setNumThreads(1)
    result=verify_stage(folder)
    path=folder/"native-1080.mp4"
    source=read(path.with_suffix(".json"))
    if source["source_sha256"]!=result["video"]["sha256"] or source["sha256"]!=digest(path):
        raise ValueError("Presentation mismatch")
    pose=folder.parent/"Motion"/(folder.name+"-native-1080.json")
    report=analyze(path,read(pose))
    rig,mode=folder.name.rsplit("-",1)
    if mode!="opening":
        d=read(folder/"trial.json")
        if "window" in d:
            from scripts.phase30.window import WINDOWS
            parent=WINDOWS[d["window"]].folders(folder.parent,d["rig"])[-1]
        else:
            parent=folder.parent/(rig+("-opening" if mode=="walk" else "-walk"))
        report["prefix"]=prefix(parent/path.name,path)
    report.update(name=folder.name,sha256=source["sha256"],pose_sha256=digest(pose),stage=result)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    result=review(args.folder)
    with args.out.open("x") as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
        stream.write("\n")
    print(result["name"],result["body_runs"][:12],result["boundary_ratios"])
    print([(d["start"],d["color_matches"],d["ankle_correlations"],d["background"]) for d in result["groups"]])
