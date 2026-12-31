"""Editorial exit with two moving plates. No generative camera or new anatomy claim."""
from functools import lru_cache
import argparse
import json
import math
from pathlib import Path
import cv2
import av
import numpy as np
from scripts.phase2912.quality import verified, digest
from scripts.phase2912.finish import render


def plate(root, paths, proof):
    seq = []
    for path,start,stop in paths:
        raw = root/path
        shot = verified(raw,json.loads((raw.parent/"trial.json").read_bytes()))
        assert 0<=start<stop<=shot["decoded"] and start>=shot["overlap"]
        proof.append(dict(source=path,sha256=shot["sha256"],first=start,end_exclusive=stop))
        with av.open(str(raw)) as media:
            media.streams.video[0].codec_context.thread_count=2
            seq.extend(frame.to_ndarray(format="bgr24") for i,frame in enumerate(media.decode(video=0)) if start<=i<stop)
    assert len(seq)==sum(b-a for _,a,b in paths)
    return seq


H,W=480,832
Y,X=np.indices((H,W),np.float32)
FOCAL=W/(2*math.tan(math.radians(22)))
DIRECTION=np.arctan((X-W/2)/FOCAL)
OFFSET=math.radians(42.4)
REMAP=cv2.INTER_CUBIC


def retimer(seq):
    @lru_cache(maxsize=2)
    def motion(i):
        a,b=[cv2.cvtColor(x,cv2.COLOR_BGR2GRAY) for x in seq[i:i+2]]
        return [cv2.calcOpticalFlowFarneback(x,y,None,.5,4,19,4,5,1.2,0) for x,y in ((a,b),(b,a))]

    def read(t):
        assert -.00001 <= t <= len(seq)-1+.00001, t
        i = int(t)
        if abs(t-round(t))<1e-5:
            return seq[round(t)]
        f = t-i
        left,right=motion(i)
        def move(src,field,gain):
            return cv2.remap(src,X-gain*field[:,:,0],Y-gain*field[:,:,1],cv2.INTER_LINEAR,
                             borderMode=cv2.BORDER_REPLICATE)
        return cv2.addWeighted(move(seq[i],left,f),1-f,move(seq[i+1],right,1-f),f,0)
    return read


def lookup(t):
    # Begin slowing at ten seconds, easing from real time to 0.53x over four seconds.
    return t-.47*(min(4,max(0,t-10))**2/8+max(0,t-14))


def relevel(image,horizon):
    # The surf vanishing line is at row 257. Omit the blown-out left quarter
    # and map its horizon onto the measured right edge of the moving source.
    v=np.where(Y<horizon,257*Y/horizon,257+(Y-horizon)*(H-257)/(H-horizon))
    return cv2.remap(image,209+X*.747,v.astype("float32"),REMAP,borderMode=cv2.BORDER_REPLICATE)


def pan(left,right,amount):
    if amount<=0:
        return left
    if amount>=1:
        return right
    angle=DIRECTION+OFFSET*amount
    def project(plate,relative):
        h=FOCAL*np.tan(relative)+W/2
        v=(Y-H/2)*np.cos(DIRECTION)/np.cos(relative)+H/2
        return cv2.remap(plate,h,v,REMAP,borderMode=cv2.BORDER_REFLECT_101)
    # Match the adjoining strips of the moving shoreline, keeping the actors on the left plate.
    a,b=project(left,angle),project(right,angle-OFFSET)
    dx=np.tan(OFFSET/2-OFFSET*amount)*FOCAL+W/2
    ramp=np.clip((X-dx+12)/24,0,1)
    if -64 < dx < W+64:
        edgeA=left[:,-12:].mean(axis=1)
        edgeB=right[:,:12].mean(axis=1)
        shift=cv2.GaussianBlur((edgeA-edgeB).astype(np.float32)[:,None,:],(1,37),8)
        gain=(np.exp(-np.maximum(X-dx-7,0)/130)*min(1,(1-amount)*10))[:,:,None]
        b=np.clip(b.astype(np.float32)+gain*shift,0,255)
    return np.clip(a*(1-ramp[:,:,None])+b*ramp[:,:,None],0,255).astype("uint8")


def export(root, aligned=False):
    cv2.setNumThreads(1)
    folder=root/("PanoramaB" if aligned else "Panorama")
    folder.mkdir()
    target=folder/"crossing.mp4"
    sources=[]
    cast=retimer(plate(root,[(f"rig2-coverage/silk{i}.mp4",17 if i else 1,137 if i in (1,2) else (121 if not i else 96))
                            for i in range(4)],sources))
    beach=retimer(plate(root,[("rig2-turn/away.mp4",56,137)],sources))
    log=[]
    if aligned:
        rows=[]
        for i in range(396,516):
            edge=cast(lookup(i/24)*24)[:,-35:-5].astype(np.float32)
            signal=np.median(edge[:,:,1]-edge[:,:,2],axis=1)
            rows.append(167+np.argmax(signal[170:225]-signal[164:219]))
        levels=cv2.GaussianBlur(np.float32(rows)[:,None],(1,17),2.5)[:,0]
        assert levels.min()>170 and levels.max()<221
    with av.open(str(target),"w",options={"movflags":"+faststart"}) as out:
        track=out.add_stream("libx264",rate=24)
        track.width,track.height,track.pix_fmt=W,H,"yuv420p"
        track.options={"crf":"12","threads":"2","preset":"fast"}
        for n in range(600):
            t=n/24
            p=np.clip((t-16.5)/5,0.,1.)
            theta=float(p*p*(3-2*p))
            c=24*lookup(t) if theta<1 else None
            b=(n-396)*80/203 if theta>0 else None
            surf=beach(b) if b is not None else None
            if aligned and surf is not None:
                surf=relevel(surf,levels[min(n-396,len(levels)-1)])
            pic=pan(cast(c) if c is not None else None,surf,theta)
            frame=av.VideoFrame.from_ndarray(pic,format="bgr24")
            frame.pts=n
            out.mux(track.encode(frame))
            log.append([n,c,b,round(math.degrees(OFFSET)*theta,5)])
        out.mux(track.encode())
    proof=dict(technique="Editorial two-plane projection and optical-flow retime",camera_generated=False,registered=aligned,
               sha256=digest(target),sources=sources,table="frame / walk / surf / virtual yaw degrees",frames=log)
    target.with_suffix(".json").write_text(json.dumps(proof)+"\n")
    render(root,"silk",[(folder.name+"/crossing.mp4",0,600)],output="silk-final" if aligned else "silk-pan")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--aligned",action="store_true")
    export(**vars(p.parse_args()))
