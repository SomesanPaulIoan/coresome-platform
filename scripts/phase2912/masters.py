"""Conform first five seconds. Preserve grid, treatment and time in evidence."""
import argparse
import json
from pathlib import Path
import tempfile
import time

import av
import cv2
import numpy as np
from coresome import creator_media as media
from scripts.phase2912.quality import digest,verified
from scripts.phase299.film_uhd import MODEL, pictures, read_model, verify


def extract(path, *, crop=False, spatial=False):
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        for i,pic in enumerate(clip.decode(video=0)):
            if i>=120:
                break
            assert pic.pts*pic.time_base*24==i
            rgb=pic.to_ndarray(format="rgb24")
            if crop:
                y,x=(a//2 for a in rgb.shape[:2])
                rgb=rgb[y-216:y+216,x-384:x+384].copy()
            elif spatial:
                assert rgb.shape==(480,832,3)
                rgb=cv2.resize(rgb[6:474],(1920,1080),interpolation=cv2.INTER_CUBIC)
            else:
                assert rgb.shape==(1088,1920,3)
                rgb=rgb[4:-4]
            yield av.VideoFrame.from_ndarray(rgb,format="rgb24").reformat(format="yuv420p")


def master(root,source,mode):
    cv2.setNumThreads(1)
    raw=root/source
    row=verified(raw,json.loads((raw.parent/"trial.json").read_bytes()))
    assert row["target"]==([832,480,121] if mode=="motion" else [1920,1088,121])
    prefix="flow" if mode=="motion" else raw.parent.name.split("-")[0]+"-"+raw.stem
    folder=root/"compare"
    dest=folder/(prefix+".json")
    assert not dest.exists()
    doc=dict(source=source,source_sha256=digest(raw),seed=row["seed"],raw=row["target"],outputs={})
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        def make(name,frames,size,*,fps=24,interpolate=None,description):
            start=time.monotonic()
            path=Path(temp)/(prefix+"-"+name+".mp4")
            cfg=dict(crf=15,max_mbps=55,provenance="Coresome | "+description)
            if interpolate:
                cfg["interpolate"]=True
                args=dict(sources=[(interpolate,(832,480),120,24)])
            else:
                args=dict(sources=[],composition=(120,frames))
            r=media.encode_mp4(target=path,size=size,fps=fps,check=lambda:None,edit=cfg,**args)
            assert r["frames"]==5*fps
            r.update(sha256=digest(path),seconds=round(time.monotonic()-start,3),treatment=description)
            doc["outputs"][path.name]=r
            print(path.name,r["seconds"],flush=True)
            return path
        if mode=="motion":
            def first():
                with av.open(str(raw)) as clip:
                    for n,f in enumerate(clip.decode(video=0)):
                        if n<120:
                            yield f
            small=make("24",first(),(832,480),description="Original 24 fps cadence, first 120 frames")
            make("60",None,(832,480),fps=60,interpolate=small,description="Bidirectional motion interpolation from 24 fps")
        else:
            hd=make("hd",extract(raw),(1920,1080),description="1920 x 1088 direct grid, trim 4 rows on each edge")
            if mode=="compare":
                model=folder/"patch-fit.json"
                assert digest(model)==MODEL
                uhd=make("uhd",pictures(hd,[0],read_model(model)),(3840,2160),
                         description="Temporal enhancement from HD using frozen 2x filters")
                doc["filter"]=MODEL
                doc["verification"]=verify(uhd,hd,120)
                for label,path in (("hd",hd),("uhd",uhd)):
                    make(label+"-crop",extract(path,crop=True),(768,432),description="Centre 768 x 432 source pixels at 1 to 1")
                base={"speed":"run","cast":"silk0"}.get(raw.stem)
                if base:
                    other=root/"rig2-coverage"/(base+".mp4")
                    low=verified(other,json.loads((other.parent/"trial.json").read_bytes()))
                    assert low["seed"]==row["seed"] and low["source"]==row["source"]
                    doc["spatial_control"]=dict(source=str(other.relative_to(root)),sha256=digest(other),
                        prompt_match=low["prompt"]==row["prompt"],seed=low["seed"],grid=low["target"])
                    make("spatial",extract(other,spatial=True),(1920,1080),
                         description="Independent sample at 832 x 480, cubic resize to HD")
        for file in doc["outputs"]:
            assert not (folder/file).exists()
        for file in doc["outputs"]:
            (Path(temp)/file).rename(folder/file)
        dest.write_text(json.dumps(doc,indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("source")
    p.add_argument("mode",choices=("compare","motion","conform"))
    master(**vars(p.parse_args()))
