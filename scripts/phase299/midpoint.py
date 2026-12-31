"""Private motion-confidence ablation using only the two source neighbours."""
from pathlib import Path
import json
import sys
import cv2
import numpy as np
import torch

from scripts.phase298.interpolation import compare,inference,luma


def support(a,b):
    # Work in source-pixel units. Use the larger of the two displacement
    # magnitudes near occlusions and allow a generous rim for moving edges.
    h,w=a.shape[:2]
    size=(w//2,h//2)
    y,z=(cv2.resize(luma(pic),size,interpolation=cv2.INTER_AREA) for pic in (a,b))
    def distance(p,q):
        field=cv2.calcOpticalFlowFarneback(p,q,None,.5,4,15,3,5,1.1,0)
        return cv2.magnitude(field[...,0],field[...,1])*2
    displacement=np.maximum(distance(y,z),distance(z,y))
    dilation=cv2.dilate(displacement,np.ones((9,9),np.uint8))
    # Even on weakly textured moving objects retain interpolation if a
    # high contrast boundary crosses the pixel.
    edge=cv2.GaussianBlur(cv2.absdiff(y,z).astype(np.float32),(9,9),2.)
    gate=np.clip(np.maximum((dilation-.33)/1.67,(edge-6)/18),0,1)
    gate=cv2.GaussianBlur(gate*gate*(3-2*gate),(11,11),2.5)
    return cv2.resize(gate,(w,h))


def mix(a,b,prediction,fraction):
    if (a.shape!=b.shape or a.shape!=prediction.shape or len(a.shape)!=3 or a.shape[-1]!=3 or
            min(a.shape[:2])<32 or not 0<=fraction<=1):
        raise ValueError("Check interpolation pair")
    if fraction==0 or fraction==1:
        return b if fraction==1 else a
    blend=cv2.addWeighted(a,1-fraction,b,fraction,0)
    weight=support(a,b)[...,None]
    return np.rint(blend+weight*(prediction.astype(np.float32)-blend)).clip(0,255).astype(np.uint8)


if __name__=="__main__":
    root=Path(sys.argv[1])
    weights=Path(sys.argv[2])
    cv2.setNumThreads(1)
    torch.set_num_threads(2)
    engine=inference.Engine({inference.RIFE:weights},device="cpu",tile=320,check=lambda:None)
    studies=[("rig2-first","glass",0),("rig2-first","stride",0),("rig2-first","terrace",0),
             ("rig4-long","prism",12),("rig2-long","portrait",12),("rig4-long","atrium",12)]
    for folder,name,start in studies:
        dest=root/"confidence"/name
        if dest.exists():
            raise ValueError("Use a new study")
        report=compare(root/folder/(name+".mp4"),start,dest,engine,adapt=mix)
        print(name,report["scores"]["adaptive"],flush=True)
