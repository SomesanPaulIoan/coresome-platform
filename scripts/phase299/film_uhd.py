"""Private 4K viewing master from the graded HD edit. Keep AAC packets and shot boundaries intact."""
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from fractions import Fraction
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

import av
import cv2
import numpy as np

from coresome import creator_media as media
from scripts.phase299.restore import aligned, digest, frames, read_model, reconstruct, support

MODEL = "75ccb509fb5474d0f7d9990cddf4fb863f2ff711c770d8dc4fb903517e64c544"


def neighbors(sequence,edges):
    previous=None
    current=next(sequence)
    index=0
    while current is not None:
        following=next(sequence,None)
        others=[]
        if previous is not None and index not in edges:
            others.append(previous)
        if following is not None and index+1 not in edges:
            others.append(following)
        yield current,others
        previous,current=current,following
        index+=1


def pictures(src,edges,filters,*,fps=24):
    def process(rgb,others):
        if rgb.shape!=(1080,1920,3):
            raise ValueError("Check input raster")
        y,change=aligned(rgb,others)
        return reconstruct(rgb,y,change,support(y),filters)
    # Threads share immutable source arrays. Limit both work in flight and
    # reorder buffers. No inter-shot neighbours, including at a fade boundary.
    with ThreadPoolExecutor(max_workers=3) as pool, closing(frames(src,fps=fps)) as sequence:
        source=neighbors(sequence,edges)
        waiting=deque()
        i=0
        while True:
            while len(waiting)<4:
                item=next(source,None)
                if item is None:
                    break
                waiting.append(pool.submit(process,*item))
            if not waiting:
                break
            rgb=waiting.popleft().result()
            yield av.VideoFrame.from_ndarray(rgb,format="rgb24").reformat(format="yuv420p")
            i+=1
            if i%fps==0:
                print(src.name,i,flush=True)


def packets(path,duration):
    h=hashlib.sha256()
    with av.open(str(path)) as clip:
        a,=clip.streams.audio
        if (a.codec_context.name!="aac" or a.rate!=48000 or a.channels!=2
                or a.start_time!=0 or a.duration*a.time_base!=duration):
            raise ValueError("Review score timebase")
        count=0
        for packet in clip.demux(a):
            if packet.size:
                h.update(f"{packet.pts*packet.time_base},{packet.duration*packet.time_base},{packet.size}|".encode())
                h.update(bytes(packet))
                count+=1
    if not count:
        raise ValueError("Missing soundtrack")
    return dict(packets=count,sha256=h.hexdigest())


def mux(ffmpeg,video,src,target,seconds):
    subprocess.run([str(ffmpeg),"-nostdin","-v","error","-n","-i",str(video),"-i",str(src),
                    "-map","0:v:0","-map","1:a:0","-map_metadata","-1","-c","copy","-metadata",
                    "comment=Coresome | 2x temporal enhancement from edited HD | private",
                    "-movflags","+faststart","-movie_timescale","48000",str(target)],check=True)
    reference=packets(src,seconds)
    if reference!=packets(target,seconds):
        raise ValueError("Audio packets or clock changed")
    return reference


def verify(path,src,count,*,fps=24):
    deltas=[]
    with av.open(str(path)) as clip, av.open(str(src)) as original:
        stream,=clip.streams.video
        if ((stream.width,stream.height)!=(3840,2160) or stream.average_rate!=fps or
                stream.frames!=count or stream.duration*stream.time_base!=Fraction(count,fps)):
            raise ValueError("Check master format")
        for s in (stream,original.streams.video[0]):
            s.codec_context.thread_count=2
        for i,(after,before) in enumerate(zip(clip.decode(video=0),original.decode(video=0),strict=True)):
            if after.pts*after.time_base*fps!=i or before.pts*before.time_base*fps!=i:
                raise ValueError("Lost cadence")
            def gray(pic):
                return pic.reformat(width=480,height=270,format="gray").to_ndarray().astype(np.float32)
            deltas.append(float(np.abs(gray(after)-gray(before)).mean()))
    if len(deltas)!=count or max(deltas)>6:
        raise ValueError("Check master alignment")
    return dict(decoded=len(deltas),max_downsample_mae=round(max(deltas),4),
                median_downsample_mae=round(float(np.median(deltas)),4),last_mae=round(deltas[-1],4))


def run(root,name,ffmpeg,*,compact=False):
    cv2.setNumThreads(1)
    start=time.monotonic()
    target=root/"finish"/(name+"-4k.mp4")
    src=root/(name+".mp4")
    model=root/"compare/patch-fit.json"
    decisions=json.loads(src.with_suffix(".json").read_bytes())
    count=decisions["frames"]
    if (digest(model)!=MODEL or decisions["sha256"]!=digest(src) or not decisions.get("sync")
            or src.is_symlink() or target.exists() or target.with_suffix(".json").exists()
            or not 120<=count<=1440 or count%24 or shutil.disk_usage(root).free<6*2**30):
        raise ValueError("Check project, source, filter bank or storage")
    edges=sorted({c["at"]+delta for c in decisions["cuts"] for delta in (0,c["dissolve"])})
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        tmp=Path(tmp)
        stage=tmp/"video.mp4"
        delivered=tmp/"master.mp4"
        # Reserve a two-second VBV buffer plus container and AAC overhead.
        limit = min(55, 1000//(count//24+2)) if compact else 55
        crf = 18 if compact else 15
        stats=media.encode_mp4([],stage,(3840,2160),24,lambda:None,
            edit=dict(crf=crf,max_mbps=limit,provenance="Coresome | edited HD to 4K | private"),
            composition=(count,pictures(src,edges,read_model(model))),rgb_composition=compact)
        if compact:
            stats.update(crf=crf,max_mbps=limit)
        audio=mux(ffmpeg,stage,src,delivered,count//24)
        checks=verify(delivered,src,count)
        stats.update(source=decisions["sha256"],sha256=digest(delivered),native=False,
            treatment="Local 2x temporal reconstruction from edited HD",model=MODEL,edges=edges,
            bytes=delivered.stat().st_size,audio=audio,verification=checks,wall_s=round(time.monotonic()-start,3))
        proof=tmp/"proof.json"
        proof.write_text(json.dumps(stats,indent=2)+"\n")
        os.link(delivered,target)
        os.link(proof,target.with_suffix(".json"))
    print(name,stats["wall_s"],checks,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("name",choices=("casa-r2","mare","verre","automatic-r2"))
    p.add_argument("--ffmpeg",type=Path,required=True)
    a=p.parse_args()
    run(a.root,a.name,a.ffmpeg)
