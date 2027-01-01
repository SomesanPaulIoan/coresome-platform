"""One real-time inspection track from two independent source clocks. Never synthesize frames."""
import argparse
import json
from pathlib import Path
from fractions import Fraction
import math
import os
import tempfile

import av
import cv2

from scripts.phase29audit.compare import CROP,fit,plate,read
from scripts.phase2912.quality import digest
from scripts.phase29audit.audit import negative


def shot(file):
    d=read(file.parent/"trial.json")
    assert d["mining_restored"] and d["storage_released"] and d["closed_intervals"]==1 and not d["guard"]
    assert d["artifacts"][file.name]==digest(file)
    candidates=d.get("requests") or ([d["request"]] if "request" in d else [j for b in d["batches"] for j in b["shots"]])
    row,=[j for j in candidates if j["output"]==file.name]
    with av.open(str(file)) as handle:
        v=handle.streams.video[0]
        assert [v.width,v.height,v.frames]==row["target"] and v.average_rate.denominator==1
        rate=int(v.average_rate)
    return dict(file=file.parent.name+"/"+file.name,grid=row["target"],sha256=d["artifacts"][file.name],
                fps=rate,reference=d["input_sha256"].get(row["source"],d["artifacts"].get(row["source"])),
                history=row.get("overlap",0),prompt=row["prompt"],
                seed=row["seed"],steps=row["steps"],conditioning=row["source"],
                negative=row["negative_prompt"] if "negative_prompt" in row else negative(row.get("worker")))


def validate(inputs,ignore):
    for field in ("prompt","negative","seed","reference"):
        if field not in ignore and inputs[0][field]!=inputs[1][field]:
            raise ValueError(f"Different {field}")
    if any(v["conditioning"] and not v["reference"] for v in inputs):
        raise ValueError("Missing origin bytes")
    if len({v.get("history",0) for v in inputs})!=1:
        raise ValueError("Different inherited time")


def timeline(inputs,seconds):
    rate=math.lcm(*(v["fps"] for v in inputs))
    if not 1<=rate<=120 or any(v.get("history",0)<0 or
            seconds*v["fps"]+v.get("history",0)>v["grid"][2] for v in inputs):
        raise ValueError("Unmatched viewing interval")
    return rate,[[n*v["fps"]//rate for v in inputs] for n in range(rate*seconds)]


def view(path,subject,history):
    x,y=CROP[subject]
    with av.open(str(path)) as clip:
        v=clip.streams.video[0]
        v.codec_context.thread_count=2
        for n,f in enumerate(clip.decode(video=0)):
            assert f.pts*f.time_base*v.average_rate==n
            if n<history:
                continue
            a=fit(f.to_ndarray(format="rgb24"))
            yield cv2.resize(a,(940,529),interpolation=cv2.INTER_AREA),a[y:y+404,x:x+940]


def pair(files,subject,labels,out,*,seconds=5,ignore=()):
    assert len(files)==len(labels)==2 and not out.exists() and not out.with_suffix(".json").exists()
    inputs=[shot(f) for f in files]
    validate(inputs,ignore)
    cv2.setNumThreads(1)
    rate,schedule=timeline(inputs,seconds)
    canvas=plate(labels)
    sources=[view(f,subject,s["history"]) for f,s in zip(files,inputs,strict=True)]
    last=[-1,-1]
    out.parent.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        path=Path(tmp)/"playback.mp4"
        with av.open(str(path),"w",options={"movflags":"+faststart"}) as result:
            stream=result.add_stream("libx264",rate=rate)
            stream.width,stream.height,stream.pix_fmt=1920,1080,"yuv420p"
            stream.options={"crf":"13","threads":"3","preset":"veryfast"}
            for tick,indices in enumerate(schedule):
                for i,index in enumerate(indices):
                    if last[i]==index:
                        continue
                    assert index==last[i]+1
                    full,detail=next(sources[i])
                    last[i]=index
                    start=i*960+10
                    canvas[55:584,start:start+940]=full
                    canvas[636:1040,start:start+940]=detail
                canvas[1054:1057,:round((tick+1)*1920/len(schedule))]=[144,209,187]
                f=av.VideoFrame.from_ndarray(canvas,format="rgb24")
                f.pts=tick
                result.mux(stream.encode(f))
            result.mux(stream.encode())
        with av.open(str(path)) as check:
            v=check.streams.video[0]
            assert v.average_rate==rate
            for n,picture in enumerate(check.decode(video=0)):
                assert picture.pts*picture.time_base==Fraction(n,rate)
            assert n+1==len(schedule)
        report=dict(inputs=inputs,labels=labels,clock=rate,seconds=seconds,roi=CROP[subject],sha256=digest(path),
                    note="Output clock is the least common multiple of input frame rates. Hold each source sample for its exact display interval. No blending or interpolation. Inspect originals for the final partial second.")
        if inputs[0]["history"]:
            report["note"]=f'The raw windows include {inputs[0]["history"]} conditioning frames up front. The synchronized crop shows just {seconds} new seconds. No smoothing or interpolation.'
        os.link(path,out)
        out.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("subject",choices=sorted(CROP))
    p.add_argument("files",type=Path,nargs=2)
    p.add_argument("--labels",nargs=2,required=True)
    args=p.parse_args()
    pair(args.files,args.subject,args.labels,args.output)
