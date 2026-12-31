"""Private source-cadence finishing comparison. Never conflate generated, refined, cropped and enhanced grids."""
import argparse
from fractions import Fraction
import json
import os
from pathlib import Path
import tempfile
import time

import av
import cv2
import numpy as np
from scripts.phase2912.quality import digest
from scripts.phase299.film_uhd import MODEL,pictures,read_model,verify
from scripts.phase29audit.cases import read

FIT=Path(__file__).resolve().parents[2]/"docs/evidence/phase299/patch-fit.json"


def clean_aperture(src,*,fps=24):
    with av.open(str(src)) as file:
        v=file.streams.video[0]
        v.codec_context.thread_count=2
        for n,pic in enumerate(file.decode(video=0)):
            if (pic.width,pic.height,pic.pts*pic.time_base*fps)!=(1920,1088,n):
                raise ValueError("Check source grid or rate")
            yuv=pic.to_ndarray(format="yuv420p")
            planes=yuv[1088:].reshape(2,544,960)
            cropped=np.concatenate((yuv[4:1084],planes[:,2:-2].reshape(540,1920)))
            yield av.VideoFrame.from_ndarray(cropped,format="yuv420p")


def encode(out,frames,size,n,crf,*,fps=24):
    start=time.monotonic()
    with av.open(str(out),"w",options={"movflags":"+faststart"}) as file:
        st=file.add_stream("libx264",rate=fps)
        st.width,st.height=size
        st.pix_fmt="yuv420p"
        st.options={"crf":str(crf),"preset":"fast","threads":"3"}
        for i,pic in enumerate(frames):
            assert (pic.width,pic.height)==size
            pic.pts=i
            pic.time_base=Fraction(1,fps)
            file.mux(st.encode(pic))
        file.mux(st.encode())
        assert i+1==n
    with av.open(str(out)) as result:
        st=result.streams.video[0]
        assert st.frames==n and (st.width,st.height)==size and st.average_rate==fps
        assert st.duration*st.time_base==Fraction(n,fps)
        for i,f in enumerate(result.decode(video=0)):
            assert f.pts*f.time_base*fps==i
        assert i+1==n
    return dict(sha256=digest(out),seconds=time.monotonic()-start,grid=[*size,n],fps=fps,crf=crf)


def finish(path):
    cv2.setNumThreads(1)
    report=read(path.parent/"trial.json")
    assert report["exact_devices"] and not report["guard"] and report["storage_released"] and report["mining_restored"]
    if report["mode"]=="aperture":
        assert report["phase"]=="returned" and report["closed_intervals"]==1
        entry=dict(report["request"],sha256=report["artifacts"][path.name])
        assert entry["output"]==path.name
        n,fps=49,16
    else:
        entry,=[s for b in report["batches"] for s in b["shots"] if s["output"]==path.name]
        n,fps=121,24
    assert entry["sha256"]==digest(path)==report["artifacts"][path.name]
    assert entry["target"]==[1920,1088,n] and entry["fps"]==fps and digest(FIT)==MODEL
    folder=path.parent.parent/"Masters"
    folder.mkdir(exist_ok=True)
    label=path.parent.name+"-"+path.stem
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        hd=Path(temp)/(label+"-hd.mp4")
        high=Path(temp)/(label+"-4k.mp4")
        if any((folder/f.name).exists() or (folder/f.with_suffix(".json").name).exists() for f in (hd,high)):
            raise FileExistsError(label)
        before=encode(hd,clean_aperture(path,fps=fps),(1920,1080),n,11,fps=fps)
        origin="Generative second pass" if entry.get("enhancement") else "Direct diffusion"
        before.update(source=entry["sha256"],note=origin+" at 1920 × 1088. Four lines cropped from each edge vertically. H.264, no retiming.")
        after=encode(high,pictures(hd,set(),read_model(FIT),fps=fps),(3840,2160),n,15,fps=fps)
        after.update(source=before["sha256"],native=False,filter_sha256=MODEL,checks=verify(high,hd,n,fps=fps),
                     note="Enhanced 4K. Motion-aligned twofold reconstruction from the HD conform. No interpolation. "+before["note"])
        for f,r in ((hd,before),(high,after)):
            target=folder/f.name
            os.link(f,target)
            target.with_suffix(".json").write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
        print(label,after["checks"],flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("files",type=Path,nargs="+")
    for path in p.parse_args().files:
        finish(path)
