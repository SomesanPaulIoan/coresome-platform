"""Private single-click colour tracking study. No semantic model or customer exposure."""
import argparse
import json
from pathlib import Path
import av
import cv2
import numpy as np
from coresome import creator_media as media
from scripts.phase298.production import digest
from scripts.phase299.master import verified, SIZE

# This control is defined in RGB, not in terms of the hue of a current frame.
# Preserve local luminosity and shadows, including the folds of the fabric.
LUMA = np.array([.299,.587,.114],dtype=np.float32)
COLORS = {"violet":[128,53,214],"emerald":[18,159,99],"crimson":[202,29,74]}


class Selection:
    def __init__(self,point):
        self.click=point
        self.previous=None
        self.records=[]

    def mask(self, frame):
        hsv=cv2.cvtColor(frame,cv2.COLOR_RGB2HSV)
        gray=cv2.cvtColor(frame,cv2.COLOR_RGB2GRAY)
        h,s,v=cv2.split(hsv)
        if self.previous is None:
            x,y=self.click
            if not (6<=y<len(h)-6 and 6<=x<h.shape[1]-6):
                raise ValueError("Select inside the picture")
            hue,sat,_=np.median(hsv[y-5:y+6,x-5:x+6],axis=(0,1))
            if sat<100:
                raise ValueError("Choose a distinctive saturated region")
            self.hue=int(hue)
            prior=None
        else:
            old_gray,old,box=self.previous
            x,y,w,height=box
            x0,y0=max(0,x-45),max(0,y-45)
            rect=np.s_[y0:y+height+45,x0:x+w+45]
            a,b=gray[rect],old_gray[rect]
            flow=cv2.calcOpticalFlowFarneback(a,b,None,.5,3,21,3,5,1.1,0)
            yy,xx=np.indices(a.shape,dtype=np.float32)
            prior=np.zeros_like(old)
            prior[rect]=cv2.remap(old[rect],xx+flow[:,:,0],yy+flow[:,:,1],cv2.INTER_LINEAR)
        d=abs(h.astype(np.int16)-self.hue)
        d=np.minimum(d,180-d)
        candidate=((d<=16)&(s>=74)&(v>=28)).astype(np.uint8)
        _,labels,stats,centers=cv2.connectedComponentsWithStats(candidate,8)
        if prior is None:
            idx=labels[y,x]
            if not idx:
                raise ValueError("No matching region")
            overlap=1.
        else:
            support=np.bincount(labels[prior>127].ravel(),minlength=len(stats))
            support[0]=0
            idx=int(support.argmax())
            overlap=float(support[idx]/max(1,(prior>127).sum()+stats[idx,4]-support[idx]))
            if idx==0 or overlap<.74:
                raise ValueError("Selection lost. Inspect the mask before continuing.")
        x,y,w,height,area=map(int,stats[idx])
        if area<128 or area>.15*h.size or min(w,height)<12:
            raise ValueError("Ambiguous colour selection")
        # Follow subpixel edges. A prior alone must never colour an occluder.
        inside=(labels==idx).astype(np.uint8)*255
        # Reflected colour on an adjacent forearm can touch the garment at
        # the hip. Remove narrow bridges, then keep the connected body only.
        radius=max(2,round(min(w,height)*.031))
        kernel=cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(2*radius+1,2*radius+1))
        body=cv2.morphologyEx(inside,cv2.MORPH_OPEN,kernel)
        _,regions,sizes,_=cv2.connectedComponentsWithStats(body,8)
        if len(sizes)<2:
            raise ValueError("Check the selection boundary")
        main=1+int(np.argmax(sizes[1:,4]))
        body=(regions==main).astype(np.uint8)*255
        if np.count_nonzero(body)<area*.86:
            raise ValueError("Ambiguous connected regions")
        inside=cv2.bitwise_and(inside,cv2.dilate(body,np.ones((3,3),np.uint8)))
        bound=cv2.dilate(inside,np.ones((5,5),np.uint8))>0
        allowed=(d<=22)&(s>36)&(v>=22)&bound
        mask=cv2.GaussianBlur(inside,(5,5),.97)
        if prior is not None:
            mask=cv2.addWeighted(mask,.72,prior,.28,0)
        mask[~allowed]=0
        self.previous=(gray,mask,(x,y,w,height))
        self.records.append(dict(xy=centers[idx].round(2).tolist(),support=area,iou=round(overlap,4),
                                 nonzero=int(np.count_nonzero(mask))))
        return mask


def tint(rgb,mask,color):
    if color not in COLORS:
        raise ValueError("Unsupported colour")
    active=mask>0
    selected=rgb[active].astype(np.float32)
    y=(selected@LUMA)[:,None]
    target=np.array(COLORS[color],np.float32)
    c=target-target@LUMA
    amplitude=np.ptp(selected,axis=1,keepdims=True)/np.ptp(c)
    # Reduce chroma only as far as the output gamut requires.
    amp=np.minimum(amplitude,np.minimum((255-y)/max(c),-y/min(c)))
    mixed=y+c*amp
    out=rgb.copy()
    alpha=mask[active,None].astype(np.float32)/255
    out[active]=np.clip(np.rint(selected+(mixed-selected)*alpha),0,255).astype(np.uint8)
    return out,float(np.max(abs(out[active].astype(np.float32)@LUMA-y[:,0])))


def render(root, target, color, point):
    cv2.setNumThreads(1)
    src,shot,(a,b)=verified(root,"rig2-first/stride")
    track=Selection(point)
    masks=[]
    maximum=0
    def pictures():
        nonlocal maximum
        with av.open(str(src)) as video:
            video.streams.video[0].codec_context.thread_count=2
            for i,f in enumerate(video.decode(video=0)):
                if not a<=i<b:
                    continue
                rgb=f.to_ndarray(format="rgb24")[4:-4]
                mask=track.mask(rgb)
                ok,png=cv2.imencode(".png",mask)
                assert ok
                masks.append(png)
                out,change=tint(rgb,mask,color)
                maximum=max(maximum,change)
                if change>.51 or not np.array_equal(out[mask==0],rgb[mask==0]):
                    raise ValueError("Unselected pixel or luminance changed")
                yield av.VideoFrame.from_ndarray(out,format="rgb24").reformat(format="yuv420p")
    def mattes():
        for data in masks:
            y=cv2.imdecode(data,cv2.IMREAD_GRAYSCALE)
            yield av.VideoFrame.from_ndarray(y,format="gray").reformat(format="yuv420p")
    target.mkdir(mode=0o700,parents=True,exist_ok=True)
    records=dict(source=shot["sha256"],selection_xy=point,color=color,track=track.records)
    for name,sequence in ((color,pictures()),(color+"-mask",mattes())):
        dest=target/(name+".mp4")
        if dest.exists():
            raise ValueError("Choose a fresh output")
        records[name]=media.encode_mp4([],dest,SIZE,24,lambda:None,
            edit=dict(crf=14,max_mbps=35,provenance="Coresome | guided optical-flow colour selection"),
            composition=(b-a,sequence))
        records[name]["sha256"]=digest(dest)
    records.update(max_luma_error=maximum,changed_outside_mask_before_encode=0)
    (target/(color+".json")).write_text(json.dumps(records,indent=2)+"\n")
    print(color,len(track.records),track.hue,min(r["iou"] for r in track.records),maximum)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("target",type=Path)
    p.add_argument("--color",choices=COLORS,default="violet")
    p.add_argument("--point",type=int,nargs=2,default=(1260,450))
    a=p.parse_args()
    render(a.root,a.target,a.color,a.point)
