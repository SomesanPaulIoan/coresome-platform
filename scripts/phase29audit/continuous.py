"""Audit conditional coverage and extract new samples only, without synthetic transitions."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import tempfile

import av
import cv2
import numpy as np
from scripts.phase2912.quality import digest
from scripts.phase299.joins import join


def coverage(shots):
    if len(shots)!=6:
        raise ValueError("Incomplete trajectory")
    origin=shots[0]
    starts=[]
    for i,s in enumerate(shots):
        prefix=bool(i and origin["persistent"])
        overlap=17 if i else 0
        if (s.get("error") or s.get("guide") or s.get("destination") or s.get("enhancement")
                or s["context_frames"]!=overlap or s["carry"]!=bool(i) or s["overlap"]!=overlap
                or s["target"]!=[1280,736,120+(overlap or 1)] or s["native_fps"]!=24
                or s["latent"]!=[1,48,35 if i else 31,46,80] or s["lane"]!=origin["lane"]
                or s["context_grid"]!=[1,48,s["latent"][2]+int(prefix),46,80]
                or s["fixed_prefix"]!=prefix or s["persistent"]!=origin["persistent"]
                or not s["initial_sha"] or s["initial_sha"]!=origin["initial_sha"]):
            raise ValueError("Invalid history coverage")
        if i:
            prev=shots[i-1]
            if (s["source"]!=prev["output"] or not s["inherited_tail"]
                    or s["inherited_tail"]!=prev["tail_sha256"] or s["history_sha256"]!=prev["sha256"]):
                raise ValueError("Parent mismatch")
        starts.append(overlap or 1)
    if len({s["output"] for s in shots})!=6:
        raise ValueError("Reused clip")
    return starts


def render(folder,report,lane,out):
    takes=[s for b in report["batches"] for s in b["shots"] if s["lane"]==lane]
    starts=coverage(takes)
    result=out/(folder.name+"-"+takes[0]["output"].removesuffix("0.mp4")+".mp4")
    if result.exists() or result.with_suffix(".json").exists():
        raise FileExistsError(result)
    records=[]
    seen={}
    repeats=[]
    deltas=[]
    last=None
    for s in takes:
        src=folder/s["output"]
        assert src.parent==folder and digest(src)==s["sha256"]==report["artifacts"][src.name]
    n=0
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        path=Path(tmp)/"continuous.mp4"
        with av.open(str(path),"w",options={"movflags":"+faststart"}) as file:
            st=file.add_stream("libx264",rate=24)
            st.width,st.height,st.pix_fmt=1280,736,"yuv420p"
            st.options={"crf":"11","preset":"fast","threads":"3"}
            for start,s in zip(starts,takes,strict=True):
                item={k:s[k] for k in ("output","sha256","source","seed","prompt","steps","fixed_prefix",
                    "initial_sha","inherited_tail","tail_sha256","context_grid")}
                item.update(offset=n,skip=start,delivered=120)
                small=[]
                with av.open(str(folder/s["output"])) as clip:
                    v=clip.streams.video[0]
                    assert v.average_rate==24 and [v.width,v.height,v.frames]==s["target"]
                    v.codec_context.thread_count=2
                    for i,pic in enumerate(clip.decode(video=0)):
                        assert pic.pts*pic.time_base*24==i
                        thumb=pic.reformat(width=480,height=276,format="gray").to_ndarray()[3:-3].copy()
                        small.append(thumb)
                        if i<start:
                            continue
                        sample=hashlib.sha256(pic.to_ndarray(format="yuv420p")).digest()
                        if sample in seen:
                            repeats.append([seen[sample],n])
                        seen[sample]=n
                        if last is not None:
                            deltas.append(round(float(cv2.absdiff(thumb,last).mean()),4))
                        last=thumb
                        pic.pts=n
                        pic.time_base=1/v.average_rate
                        pic.pict_type=av.video.frame.PictureType.NONE
                        file.mux(st.encode(pic))
                        n+=1
                assert len(small)==start+120
                if records:
                    item["join"]=join(previous,small[:start],small[start:])
                previous=small[-24:]
                records.append(item)
            file.mux(st.encode())
        with av.open(str(path)) as check:
            for i,f in enumerate(check.decode(video=0)):
                assert f.time_base*f.pts*24==i
            assert i+1==n==720 and len(deltas)==719
        warnings=[r["offset"] for r in records[1:] if r["join"]["join_multiple"]>2.0 or r["join"]["exact_repeat_pairs"]]
        summary=dict(source=folder.name,origin=report["input_sha256"][takes[0]["source"]],lane=lane,sha256=digest(path),
                     records=records,duplicates=repeats,inspect=warnings,luma_change=deltas,
                     note="Six conditional windows. First conditioning frame and every history frame excluded. Inspect every join and identity change. No automatic acceptance.")
        os.link(path,result)
        result.with_suffix(".json").write_text(json.dumps(summary,indent=2,allow_nan=False)+"\n")
        print(result.name,"join flags",warnings,"exact repeats",len(repeats),flush=True)


def process(folder):
    cv2.setNumThreads(1)
    report=json.loads((folder/"trial.json").read_bytes())
    if (report["mode"]!="memory" or report["closed_intervals"]!=1 or not report["mining_restored"]
            or not report["storage_released"] or report.get("guard",True) or not report.get("exact_devices")):
        raise ValueError("Unverified trial")
    out=folder.parent/"Sequences"
    out.mkdir(exist_ok=True)
    for lane in range(report["count"]):
        shots=[s for b in report["batches"] for s in b["shots"] if s["lane"]==lane]
        if len(shots)<6 or any(s.get("error") for s in shots):
            print("Incomplete, retain raw",folder.name,lane)
            continue
        render(folder,report,lane,out)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    process(p.parse_args().folder)
