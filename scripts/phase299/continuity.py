"""Private rejection cue for the three marked subjects. Loss must be inspected, including intended exits."""
import json
from pathlib import Path
import sys
import cv2
import numpy as np
from scripts.phase299.group import SEEDS, frames, match
from scripts.phase298.production import digest


def patch(hsv,head):
    x,y,s=head
    row=round(y+s*1.35)
    col=round(x)
    w=round(s*.27)
    if min(row,col)<w or row+w>hsv.shape[0] or col+w>hsv.shape[1]:
        raise ValueError("Check partial exit")
    return hsv[row-w:row+w,col-w:col+w].reshape(-1,3).astype(float)


def garment(samples,seed):
    h,s,v=samples.T
    gap=abs(h-seed[0])
    similar=(np.minimum(gap,180-gap)<15)&(s>60)
    if seed[1]<60:
        similar=(s<70)&(v>140)
    return float(similar.mean())


def outside(previous,rgb,heads):
    """Check for a new tall region outside the trio in a nearly fixed background."""
    size=float(np.median([s for x,y,s in heads]))
    left=max(0,int(min(x-.8*s for x,y,s in heads)))
    right=min(rgb.shape[1],int(max(x+.8*s for x,y,s in heads))+1)
    change=(cv2.absdiff(previous,rgb).max(axis=2)>40).astype("uint8")
    change[:,left:right]=0
    change[:,:8]=change[:,-8:]=0
    change=cv2.morphologyEx(change,cv2.MORPH_OPEN,np.ones((5,5),np.uint8))
    _,_,stats,_=cv2.connectedComponentsWithStats(change,connectivity=8)
    return max(([int(x),int(y),int(w),int(h),int(n)] for x,y,w,h,n in stats[1:]
                if h>=2*size and n>.5*size*size),key=lambda r:r[-1],default=None)


def audit(src):
    meta=json.loads(src.with_suffix(".json").read_bytes())
    if not meta["continuous_parent_chain"] or digest(src)!=meta["sha256"]:
        raise ValueError("Choose a verified chain")
    positions=[(x,y,60) for x,y in SEEDS]
    records=[]
    low=0
    warning=None
    unexpected=None
    baseline=None
    consecutive=0
    joins={c["at"] for c in meta["cuts"] if c["at"]}
    for i,frame in enumerate(frames(src)):
        image=frame.reformat(width=640,height=360,format="gray").to_ndarray()
        rgb=frame.reformat(width=640,height=360,format="rgb24").to_ndarray()
        hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
        if not i:
            references=[image[y-30:y+30,x-30:x+30].copy() for x,y in SEEDS]
            colors=[np.median(patch(hsv,p),axis=0) for p in positions]
        if warning:
            continue
        if i+1 in joins:
            baseline=(i+1,rgb,positions)
            consecutive=0
        try:
            pairs=[match(ref,image,prior) for ref,prior in zip(references,positions,strict=True)]
            positions=[p[1] for p in pairs]
            if baseline and i<baseline[0]+12 and i>=baseline[0] and not unexpected:
                box=outside(baseline[1],rgb,positions+baseline[2])
                consecutive=consecutive+1 if box else 0
                if consecutive>=3:
                    unexpected=dict(frame=i,at=round(i/24,4),box_640x360_and_area=box,
                                    reason="Inspect new region outside the tracked group")
            if min(np.diff([r[0] for r in positions]))<36:
                raise ValueError("Inspect subject crossing")
            confidence=[garment(patch(hsv,p),c) for p,c in zip(positions,colors,strict=True)]
            records.append([min(x[0] for x in pairs),*confidence])
            low=low+1 if min(confidence)<.28 else 0
            if low>=3:
                raise ValueError("Check wardrobe or body position")
        except ValueError as exc:
            warning=dict(frame=i,at=round(i/24,4),reason=str(exc))
    return dict(source=meta["sha256"],decoded=i+1,matched=len(records),review=warning,outside_warning=unexpected,
        min_confidence=np.round(np.min(records,axis=0),4).tolist() if records else None,
        method="Frontal templates, left-to-right separation and three colour patches. No identity score.")


if __name__=="__main__":
    cv2.setNumThreads(1)
    report={}
    for path in map(Path,sys.argv[2:]):
        item=audit(path)
        print(path.stem,item["matched"],item["review"],item["outside_warning"],flush=True)
        report[path.stem]=item
    Path(sys.argv[1]).write_text(json.dumps(report,indent=2)+"\n")
