"""Frame-aligned HD study. Review proxy plus unscaled, paired full-frame prints."""
import argparse
from fractions import Fraction
import json
from pathlib import Path

import av
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase30.checkpoint import SOURCE
from scripts.phase30.verify import verify_video


def paper(title,width,height,pad=24):
    page=Image.new("RGB",(width,height),"#0d161a")
    pencil=ImageDraw.Draw(page)
    for x,label in title:
        pencil.text((x,pad),label,fill="#f7ede1",font=ImageFont.truetype("DejaVuSans.ttf",24))
    return page


def frame_label(i):
    return f"{i//900:02d}:{(i//15)%60:02d}:{i%15:02d}     /     {i:03d}"


def aligned(a,b,n):
    with av.open(str(a)) as ca,av.open(str(b)) as cb:
        for clip in (ca,cb):
            clip.streams.video[0].codec_context.thread_count=2
        for i,(l,r) in enumerate(zip(ca.decode(video=0),cb.decode(video=0))):
            if l.pts*l.time_base*15!=i or r.pts*r.time_base*15!=i:
                raise ValueError("Changed source clock")
            yield i,l.to_ndarray(format="rgb24"),r.to_ndarray(format="rgb24")
            if i+1==n:
                return
    raise ValueError("Truncated source")


def compare(left,right,labels,n,folder,extra=()):
    if n not in (76,228,304,380,450) or left==right or not all(0<=i<n for i in extra):
        raise ValueError("Wrong pairing")
    folder.mkdir(mode=0o700,parents=True)
    full=folder/"Frames"
    full.mkdir()
    proxy=folder/"comparison.mp4"
    layout=np.array(paper([(24,labels[0]),(968,labels[1])],1920,656,16))
    font=ImageFont.truetype("DejaVuSans.ttf",18)
    indices={0,n-1,*range(37,n,75),*range(76,n,76),*extra}
    pairs={}
    with av.open(str(proxy),"w",options={"movflags":"+faststart"}) as screen:
        video=screen.add_stream("libx264",rate=15)
        video.width,video.height,video.pix_fmt=1920,656,"yuv420p"
        video.options={"crf":"13","preset":"fast","threads":"3"}
        for i,a,b in aligned(left,right,n):
            time=frame_label(i)
            if i in indices:
                w=a.shape[1]+b.shape[1]+72
                page=paper([(24,labels[0]),(a.shape[1]+48,labels[1]),(w-330,time)],w,1180)
                for x,img in ((24,a),(a.shape[1]+48,b)):
                    page.paste(Image.fromarray(img),(x,76+(1080-img.shape[0])//2))
                dest=full/f"{i:03d}.png"
                page.save(dest,compress_level=2)
                pairs[dest.name]=digest(dest)
            for x,img in ((24,a),(968,b)):
                layout[64:586,x:x+928]=cv2.resize(img,(928,522),interpolation=cv2.INTER_AREA)
            panel=Image.fromarray(layout)
            draw=ImageDraw.Draw(panel)
            draw.text((16,609),"SHORE     /     SAME TIME     •     15 FPS     /     REVIEW SIZE",fill="#9bd4cd",font=font)
            draw.text((1904,609),time,anchor="ra",font=font,fill="#f7ede1")
            out=av.VideoFrame.from_image(panel)
            out.pts=i
            out.time_base=Fraction(1,15)
            screen.mux(video.encode(out))
        screen.mux(video.encode())
    report=verify_video(proxy,n,15,[1920,656])
    report.update(names=labels,inputs=[digest(p) for p in (left,right)],prints=pairs,
                  note="Matched source indices. Both panels reduced for screening. The PNG files retain original pixel dimensions. No frame interpolation.")
    proxy.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")
    print(folder.name,len(pairs),report["frames"],report["repeats"])


def render(folder,extra=()):
    cv2.setNumThreads(1)
    left=folder.parent/"Baseline"/"scene.mp4"
    right=folder/"native-1080.mp4"
    info=read(right.with_suffix(".json"))
    name=folder.name.rsplit("-",1)[1]
    if (digest(left)!=SOURCE or digest(right)!=info["sha256"] or info["fps"]!=15
            or info["source_sha256"]!=digest(folder/(name+".mp4")) or info["grid"]!=[1920,1080]):
        raise ValueError("Wrong source")
    board={"rig2":"4 × 4090","rig4":"5 × 5080"}[folder.name.split("-")[0]]
    compare(left,right,["Reference    /    720p    /    4 × 4090","Native    /    1080p    /    "+board],
            info["frames"],folder/"Review",extra)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--extra",type=int,nargs="*",default=[])
    args=p.parse_args()
    render(args.folder,args.extra)
