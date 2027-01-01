"""Private tempo comparisons on a common 30 Hz clock. Never extend the short benchmark."""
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
from scripts.phase30.compare import paper
from scripts.phase30.keep import SELECTED
from scripts.phase30.verify import verify_video


def clock(source,fps,n):
    if fps not in (15,30) or n%30:
        raise ValueError("Unexpected clock")
    with av.open(str(source)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        if v.average_rate!=fps or v.frames*30<n*fps:
            raise ValueError("Short source or mislabeled rate")
        frames=clip.decode(video=0)
        index=-1
        for tick in range(n):
            target=tick*fps//30
            if index!=target:
                pic=next(frames)
                if pic.pts*pic.time_base*fps!=target:
                    raise ValueError("Non-contiguous presentation")
                image=pic.reformat(width=928,height=522,format="rgb24",interpolation="LANCZOS").to_ndarray()
                index=target
            yield image


def playback(folder):
    source=folder/"playback-symmetric-30.mp4"
    report=read(source.with_suffix(".json"))
    original=folder/"native-1080.mp4"
    if (report["input_sha256"]!=digest(original) or report["video"]["sha256"]!=digest(source)
            or report["method"]!="symmetric" or report["video"]["fps"]!=30
            or report["video"]["grid"]!=[1920,1080] or report["video"]["repeats"]):
        raise ValueError("Changed playback or source")
    return source,report["video"]["frames"]


def pair(left,right,dest,labels,rate,n,*,right_native=15):
    if right_native not in (15,24):
        raise ValueError("Unexpected right sample clock")
    if dest.exists() or dest.with_suffix(".json").exists():
        raise ValueError("Use a new presentation")
    cv2.setNumThreads(1)
    canvas=np.array(paper([(24,labels[0]),(968,labels[1])],1920,656,16))
    font=ImageFont.truetype("DejaVuSans.ttf",18)
    with av.open(str(dest),"w",options={"movflags":"+faststart"}) as result:
        stream=result.add_stream("libx264",rate=30)
        stream.width,stream.height,stream.pix_fmt=1920,656,"yuv420p"
        stream.options={"crf":"12","preset":"fast","threads":"2"}
        src=zip(clock(left,rate,n),clock(right,30,n),strict=True)
        for i,(l,r) in enumerate(src):
            canvas[64:586,24:952]=l
            canvas[64:586,968:1896]=r
            shot=Image.fromarray(canvas)
            text=ImageDraw.Draw(shot)
            text.text((24,607),"SHORE     /     SYNCHRONIZED PLAYBACK    •    REVIEW SIZE",fill="#9bd4cd",font=font)
            method="Interpolated midpoint" if right_native==15 else "Interpolated"
            text.text((968,607),method if (i*right_native)%30 else "Native sample",fill="#9bd4cd",font=font)
            text.text((1896,607),f"{i//30:02d} s    /    {i%30:02d}     ·     {i:03d}",anchor="ra",fill="#f7ede1",font=font)
            frame=av.VideoFrame.from_image(shot)
            frame.pts=i
            frame.time_base=Fraction(1,30)
            result.mux(stream.encode(frame))
        result.mux(stream.encode())
    report=verify_video(dest,n,30,[1920,656])
    report.update(inputs=[digest(left),digest(right)],labels=labels,fps_in=[rate,30],right_native=right_native,
                  note="All panels start at zero. Both follow their own display timestamps. "
                       "A 15 fps source occupies two display ticks. No extra frames are generated in this comparison.")
    dest.with_suffix(".json").write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    print(dest.name,report["frames"],report["repeats"],flush=True)


def render(folder,view):
    root=folder.parent
    rig,stage=folder.name.split("-",1)
    group={"rig2":"4 × 4090","rig4":"5 × 5080"}[rig]
    right,n=playback(folder)
    title=group+"    /    30 fps playback"
    if view=="reference":
        left=root/"rig2-opening/native-1080.mp4"
        if digest(left)!=SELECTED:
            raise ValueError("Wrong benchmark")
        pair(left,right,folder/"benchmark.mp4",["Approved opening    /    4 × 4090    /    15 fps",title],15,150)
    elif view=="rate":
        pair(folder/"native-1080.mp4",right,folder/"rate.mp4",[group+"    /    15 fps native",title],15,n)
    elif view=="rigs" and rig=="rig4":
        left,total=playback(root/("rig2-"+stage))
        if total!=n:
            raise ValueError("Unmatched lengths")
        pair(left,right,folder/"both.mp4",["4 × 4090    /    30 fps playback",title],30,n)
    else:
        raise ValueError("Unknown panel")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("view",choices=("reference","rate","rigs"))
    args=p.parse_args()
    render(args.folder,args.view)
