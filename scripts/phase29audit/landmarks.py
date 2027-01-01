"""Screen-space movement behind the walkers. No pose, depth or lens calibration is assumed."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase29audit.performance import POSE,visible_boxes


def background(observation):
    free=np.zeros((360,640),np.uint8)
    free[12:180,12:-12]=255
    for b in observation["bodies"]:
        left,top,right,bottom=b["box"][:4]
        cv2.rectangle(free,(int(left)-12,int(top)-12),(int(right)+12,int(bottom)+12),0,-1)
    return free


def motion(images,masks):
    features=cv2.goodFeaturesToTrack(images[0],maxCorners=500,qualityLevel=.01,minDistance=5,
                                    mask=masks[0],blockSize=5)
    if features is None:
        return None
    first=features
    for a,b,mask in zip(images[:-1],images[1:],masks[1:],strict=True):
        if len(first)<16:
            return None
        end,valid,_=cv2.calcOpticalFlowPyrLK(a,b,features,None,winSize=(19,19),maxLevel=3)
        back,ok,_=cv2.calcOpticalFlowPyrLK(b,a,end,None,winSize=(19,19),maxLevel=3)
        keep=(valid[:,0]>0)&(ok[:,0]>0)&(np.linalg.norm(back-features,axis=2)[:,0]<.65)
        # A track entering a person box, the picture edge or lower half is discarded permanently.
        xy=np.rint(end[:,0]).astype(int)
        keep&=mask[xy[:,1].clip(0,359),xy[:,0].clip(0,639)]>0
        first,features=first[keep],end[keep]
    if len(first)<16 or np.ptp(first[:,0,0])<64:
        return None
    dx=(features-first)[:,0,0]
    q25,mid,q75=np.percentile(dx,[25,50,75])
    return dict(n=len(dx),q25=round(float(q25),3),median=round(float(mid),3),q75=round(float(q75),3),
                direction="left" if q75<-2 else "right" if q25>2 else "mixed or small")


def measure(path):
    cv2.setNumThreads(1)
    pose=path.parent.parent/"Motion"/(path.parent.name+"-scene.json")
    data=read(pose)
    if (path.name!="scene.mp4" or data["body"]!=POSE or data["frames"]!=450
            or data["fps"]!=15 or digest(path)!=data["sha256"]):
        raise ValueError("Unmatched motion record")
    items=[]
    images=[]
    masks=[]
    with av.open(str(path)) as clip:
        video,=clip.streams.video
        video.codec_context.thread_count=2
        for i,(pic,obs) in enumerate(zip(clip.decode(video=0),data["observations"],strict=True)):
            if (pic.width,pic.height,pic.pts*pic.time_base*15,obs["frame"])!=(1280,720,i,i):
                raise ValueError("Picture or timestamp mismatch")
            images.append(pic.reformat(width=640,height=360,format="gray").to_ndarray())
            masks.append(background(visible_boxes(obs,1280,720)))
            if i%5==4:
                # First interval covers 0 to 4, every subsequent interval covers five frame advances.
                items.append(dict(start=i-len(images)+1,end=i,flow=motion(images,masks)))
                images,masks=images[-1:],masks[-1:]
    if len(items)!=90:
        raise ValueError("Incomplete trajectory")
    groups=[]
    for i in range(0,90,15):
        labels=[x["flow"]["direction"] if x["flow"] else "unknown" for x in items[i:i+15]]
        groups.append(dict(start_s=i//3,**{d:labels.count(d) for d in ("left","right","mixed or small","unknown")}))
    return dict(source=data["source"],sha256=data["sha256"],pose_digest=digest(pose),
                periods=groups,tracks=items,
                note="Horizontal pixel motion in the upper half of a 640 by 360 picture. Exclude people and a "
                     "12-pixel surround throughout. Require 16 forward-backward tracks spanning 64 pixels. "
                     "Left or right means at least three quarters agree beyond two pixels. "
                     "Perspective, moving foliage and waves can affect the result. Inspect the shot.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scene",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    result=measure(args.scene)
    args.out.write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(result["periods"])
