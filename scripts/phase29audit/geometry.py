"""Measure camera evidence across a complete take. A moving or warping subject also creates residuals."""
import argparse
from collections import deque
import json
from pathlib import Path

import av
import cv2
import numpy as np
from scripts.phase2912.quality import digest


def tracks(series):
    p=cv2.goodFeaturesToTrack(series[0],maxCorners=600,qualityLevel=.006,minDistance=8,blockSize=5)
    if p is None:
        return None
    original=p
    for a,b in zip(series,list(series)[1:]):
        if len(p)<24:
            return None
        q,ok,_=cv2.calcOpticalFlowPyrLK(a,b,p,None,winSize=(23,23),maxLevel=3)
        back,valid,_=cv2.calcOpticalFlowPyrLK(b,a,q,None,winSize=(23,23),maxLevel=3)
        keep=(ok[:,0]>0)&(valid[:,0]>0)&(np.linalg.norm(back-p,axis=-1)[:,0]<.65)
        keep&=(q[:,0,0]>=2)&(q[:,0,0]<b.shape[1]-2)&(q[:,0,1]>=2)&(q[:,0,1]<b.shape[0]-2)
        original,p=original[keep],q[keep]
    return original[:,0],p[:,0]


def fit(x,y,w,h):
    if len(x)<24 or np.ptp(x,axis=0).min()<.38*h:
        return None
    affine,amask=cv2.estimateAffinePartial2D(x,y,ransacReprojThreshold=1.5)
    matrix,mask=cv2.findHomography(x,y,cv2.RANSAC,1.5)
    if matrix is None or affine is None or mask.sum()<16 or amask.sum()<12:
        return None
    def transform(points):
        return cv2.perspectiveTransform(points[:,None].astype(np.float32),matrix)[:,0]
    corners=np.array([[w*.5,h*.5],[w*.3,h*.5],[w*.7,h*.5],[w*.5,h*.3],[w*.5,h*.7]])
    c,l,r,u,d=transform(corners)
    delta=transform(x)-y
    dist=np.linalg.norm(delta,axis=1)
    scale=np.linalg.norm(affine[0,:2])
    if not np.isfinite(dist).all() or not .1<scale<10:
        return None
    def density(m):
        return round(float(m.mean()),5)
    return dict(tracked=len(x),plane=density(mask),similarity=density(amask),
                median_px=round(float(np.median(np.linalg.norm(y-x,axis=1))),4),
                scale_percent=round(float(100*(scale-1)),4),
                center_dx=round(float(c[0]-w/2),3),center_dy=round(float(c[1]-h/2),3),
                projected_width_change=round(float(np.linalg.norm(r-l)-.4*w),3),
                projected_height_change=round(float(np.linalg.norm(d-u)-.4*h),3),
                outside_2px=density(dist>2),plane_error_p90=round(float(np.percentile(dist,90)),3))


def compute(path,output):
    cv2.setNumThreads(1)
    cv2.setRNGSeed(30)
    inspections=[]
    changes=[]
    last=None
    with av.open(str(path)) as clip:
        v=clip.streams.video[0]
        v.codec_context.thread_count=2
        fps=int(v.average_rate)
        assert v.average_rate==fps and fps in (15,16,24)
        hop=round(fps/2)
        samples=deque(maxlen=hop+1)
        for i,pic in enumerate(clip.decode(video=0)):
            assert i==pic.pts*pic.time_base*fps
            h=round(v.height*960/v.width)
            img=pic.reformat(width=960,height=h,format="gray").to_ndarray()[(h-540)//2:(h-540)//2+540].copy()
            if last is not None:
                changes.append(round(float(cv2.absdiff(img,last).mean()),4))
            last=img
            samples.append(img)
            if i>=hop and (i%hop==0 or i==v.frames-1):
                pair=tracks(samples)
                inspections.append(dict(start=i-hop,end=i,metrics=fit(*pair,960,540) if pair else None))
        assert i+1==v.frames
    valid=[r["metrics"] for r in inspections if r["metrics"]]
    median={k:round(float(np.median([r[k] for r in valid])),4) for k in valid[0]} if valid else {}
    summary=dict(file=path.parent.name+"/"+path.name,sha256=digest(path),fps=fps,frames=i+1,
                 median=median,changes=changes,intervals=inspections,
                 note="960 by 540, adjacent frames and half-second tracks with backward check. A high similarity fit is compatible with a digital move. A low fit can come from real depth, object motion, specularities or deformation.")
    output.mkdir(exist_ok=True,parents=True)
    (output/(path.parent.name+"-"+path.stem+".json")).write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
    print(summary["file"],len(valid),{k:median.get(k) for k in ("similarity","median_px","scale_percent","center_dx","outside_2px")},flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("videos",nargs="+",type=Path)
    a=p.parse_args()
    for path in a.videos:
        compute(path,a.out)
