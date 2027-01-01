"""Private 15-to-30 study. Evaluate odd native pictures without revealing them to the interpolator."""
import argparse
from contextlib import ExitStack
from fractions import Fraction
import json
from pathlib import Path
import time

import av
import cv2
import numpy as np
from PIL import Image
import torch

from coresome import creator_inference as inference
from scripts.phase2912.quality import digest
from scripts.phase298.reference_test import frames,luma
from scripts.phase299.midpoint import mix
from scripts.phase29audit.cases import read
from scripts.phase30.verify import verify_video

MODES=("motion","adaptive","symmetric")
ROIS={"face":(0,89),"hands":(9,53),"feet":(15,64)}


def model(weights):
    cv2.setNumThreads(1)
    torch.set_num_threads(2)
    return inference.Engine({inference.RIFE:weights},device="cpu",tile=320,check=lambda:None)


def predict(engine,left,right,methods):
    if left.shape!=right.shape or left.dtype!=np.uint8 or right.dtype!=np.uint8:
        raise ValueError("Check adjacent sources")
    a,b=Image.fromarray(left),Image.fromarray(right)
    mid=np.asarray(engine.render(a,b,.5))
    result=dict(motion=mid)
    if "adaptive" in methods:
        result["adaptive"]=mix(left,right,mid,.5)
    if "symmetric" in methods:
        reverse=np.asarray(engine.render(b,a,.5))
        result["symmetric"]=cv2.addWeighted(mid,.5,reverse,.5,0)
    return result


def masks(obs,a,b):
    moving=cv2.absdiff(luma(a),luma(b))>=12
    areas={"moving":moving}
    for name,(joint,r) in ROIS.items():
        area=np.zeros(moving.shape,dtype=np.uint8)
        for body in obs["bodies"]:
            for index in ((joint,) if name=="face" else (joint,joint+1)):
                x,y,confidence=body["joints"][index]
                if confidence>.40:
                    cv2.circle(area,(round(x*3),round(y*3)),r,1,-1)
        areas[name]=(area==1)
    return areas


def measure(actual,test,regions):
    error=cv2.absdiff(actual,luma(test))
    return dict(mae=float(error.mean()),**{name:[int(error[mask].sum()),int(mask.sum())] for name,mask in regions.items()})


def summary(rows):
    result={}
    for key in rows[0]["errors"]:
        values=[r["errors"][key] for r in rows]
        errors=[r["mae"] for r in values]
        record=dict(mean=float(np.mean(errors)),worst_index=rows[int(np.argmax(errors))]["index"],
                    p95=float(np.percentile(errors,95)),wins_over_blend=sum(
                        e<row["errors"]["blend"]["mae"] for e,row in zip(errors,rows,strict=True)))
        for region in ("moving",*ROIS):
            count=sum(v[region][1] for v in values)
            record[region]=sum(v[region][0] for v in values)/count if count else None
        result[key]=record
    return result


def screen(stack,path,n):
    clip=stack.enter_context(av.open(str(path),"w",options={"movflags":"+faststart"}))
    v=clip.add_stream("libx264",rate=15)
    v.width,v.height,v.pix_fmt=1920,1080,"yuv420p"
    v.options={"crf":"12","preset":"fast","threads":"2"}
    def push(image,i):
        if not 0<=i<n:
            raise ValueError("Too many frames")
        frame=av.VideoFrame.from_ndarray(image,format="rgb24")
        frame.pts=i
        frame.time_base=Fraction(1,15)
        clip.mux(v.encode(frame))
    stack.callback(lambda:clip.mux(v.encode()))
    return push


def challenge(folder,weights,out):
    info=read(folder/"native-1080.json")
    path=folder/"native-1080.mp4"
    track=read(folder.parent/"Motion"/(folder.name+"-native-1080.json"))
    if (info["frames"]!=76 or info["fps"]!=15 or info["grid"]!=[1920,1080] or
            digest(path)!=info["sha256"] or track["sha256"]!=info["sha256"] or track["frames"]!=76):
        raise ValueError("Use a verified opening")
    out.mkdir(mode=0o700,parents=True)
    data=iter(frames(path,fps=15))
    engine=model(weights)
    start=time.monotonic()
    rows=[]
    left=next(data)
    with ExitStack() as stack:
        writers={name:screen(stack,out/(name+".mp4"),75) for name in MODES}
        for i in range(1,75,2):
            true,right=next(data),next(data)
            # Do not expose withheld pixels, boxes or ground truth motion to any predictor.
            predictions=predict(engine,left,right,MODES)
            predictions.update(hold=left,blend=cv2.addWeighted(left,.5,right,.5,0))
            regions=masks(track["observations"][i],left,right)
            actual=luma(true)
            scores={key:measure(actual,pic,regions) for key,pic in predictions.items()}
            rows.append(dict(index=i,errors=scores))
            for key,write in writers.items():
                write(left,i-1)
                write(predictions[key],i)
            left=right
            print(folder.name,i,round(time.monotonic()-start,1),flush=True)
        for write in writers.values():
            write(left,74)
    result=dict(source=info["sha256"],seconds=time.monotonic()-start,device="cpu",torch=torch.__version__,
                fps=15,held_out=37,model=inference.RIFE,engine=engine.metrics,rows=rows,scores=summary(rows),
                copies={k:verify_video(out/(k+".mp4"),75,15,[1920,1080])["sha256"] for k in MODES},
                note="Reconstruction from a wider 2/15 s interval. The test is harder than delivery at 1/15 s. "
                     "Luma error before compression. The true middle picture is used only for evaluation. "
                     "Moving pixels change by 12 or more luma levels between endpoints. Face, wrist and ankle "
                     "regions are circles of radius 89, 53 and 64 pixels respectively, including some background.")
    (out/"holdout.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(result["scores"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("folder","weights","out"):
        p.add_argument(key,type=Path)
    args=p.parse_args()
    challenge(args.folder,args.weights,args.out)
