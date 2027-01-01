"""Preserve every short candidate and compare it to the approved take at actual presentation times."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import time

import av
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase297.measure import charged
from scripts.phase29audit.cases import read
from scripts.phase30.aperture import crop
from scripts.phase30.compare import paper
from scripts.phase30.rapid import OUT,ROOT,PRO,PREFIX,Short
from scripts.phase30.keep import SELECTED


def ticks():
    # 120 is the common clock, not the output frame rate.
    times=sorted(set(range(0,360,5))|set(range(0,360,8)))
    return {a:b-a for a,b in zip(times,times[1:]+[360],strict=True)}


def pictures(path,fps):
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        if (v.width,v.height,v.average_rate)!=(1920,1080,fps) or v.frames<fps*3:
            raise ValueError("Wrong native clock or size")
        for i,pic in enumerate(clip.decode(video=0)):
            if i>=fps*3:
                return
            if pic.pts*pic.time_base*fps!=i:
                raise ValueError("Timestamp discontinuity")
            yield pic.reformat(width=928,height=522,format="rgb24",interpolation="LANCZOS").to_ndarray()


def compare(approved,other,dest,steps):
    if digest(approved)!=SELECTED or dest.exists():
        raise ValueError("Use the approved control and fresh output")
    labels=[(24,"Approved opening    /    15 fps"),(968,f"Short trial    /    {steps} steps    /    24 fps")]
    page=paper(labels,1920,608,16)
    canvas=np.array(page)
    streams=pictures(approved,15),pictures(other,24)
    periods=ticks()
    with av.open(str(dest),"w",options={"movflags":"+faststart"}) as result:
        v=result.add_stream("libx264",rate=120)
        v.width,v.height,v.pix_fmt=1920,608,"yuv420p"
        v.codec_context.time_base=Fraction(1,120)
        v.options={"crf":"12","threads":"2","preset":"fast","bf":"0"}
        def send(packets):
            for packet in packets:
                if packet.time_base!=Fraction(1,120):
                    raise ValueError("Clock changed")
                packet.duration=periods[packet.pts]
                result.mux(packet)
        for t in periods:
            for j,stride in enumerate((8,5)):
                if t%stride==0:
                    x=labels[j][0]
                    canvas[64:586,x:x+928]=next(streams[j])
            frame=av.VideoFrame.from_ndarray(canvas,format="rgb24")
            frame.time_base=Fraction(1,120)
            frame.pts=t
            send(v.encode(frame))
        send(v.encode())
    with av.open(str(dest)) as clip:
        v,=clip.streams.video
        if v.duration*v.time_base!=3:
            raise ValueError("Unmatched duration")
        for frame,t in zip(clip.decode(video=0),periods,strict=True):
            if frame.pts*frame.time_base!=Fraction(t,120):
                raise ValueError("Wrong comparison timestamp")
    return dict(sha256=digest(dest),a=SELECTED,b=digest(other),source_fps=[15,24],seconds=3,
                presentations=len(periods),note="Each source advances on its own original timestamps. Both reduced for viewing.")


def review(folder,ffmpeg):
    d=read(folder/"trial.json")
    rig=d["rig"]
    task=Short(rig)
    if (folder.name!=rig+"-short" or d["mode"]!=task.mode or d["billing_group"]!=PREFIX
            or d["probe_sha256"]!=task.digest or not d["exact_devices"] or d["count"]!=PRO[rig]
            or len(set(d["devices"]))!=PRO[rig] or d["pins"]!=task.pins or d["guard"] or d.get("fault")
            or d["input_sha256"]!={k:hashlib.sha256(v).hexdigest() for k,v in task.files.items()}
            or d["closed_intervals"]!=1 or d["manifest"]!=read(ROOT/(rig+"-opening")/"trial.json")["manifest"]):
        raise ValueError("Check actual run before comparison")
    batch,=d["batches"]
    receipt=dict(source=folder.name,ready_seconds=d["ready_seconds"],equivalent_usd=charged(d),
                 batch_seconds=batch["wall_s"],boards=batch["boards"],takes=[],
                 note="Each take used one GPU. Worker times include preparation, sampling, decode and local verification. "
                      "Warm takes reuse the loaded models and prompt with a new seed. Network delivery and browser startup excluded.")
    export=folder/"Review"
    export.mkdir(mode=0o700)
    pairs=[]
    for j in task.batches[0]:
        before=j.copy()
        after=before.pop("following")
        pairs.extend((before,after))
    for k,(job,take) in enumerate(zip(pairs,batch["shots"],strict=True)):
        if not job.items()<=take.items() or take["lane"]!=k//2:
            raise ValueError("Mismatched parameters")
        record=dict(take)
        receipt["takes"].append(record)
        if "error" in take:
            continue
        src=folder/take["output"]
        dst=export/src.name
        if (take["latent"]!=[1,48,19,68,120] or take["decoded_shape"]!=[73,1088,1920,3]
                or take["native_fps"]!=24 or take["enhancement"] is not None or take["context_frames"]
                or take["warm"]!=bool(k%2) or take["sha256"]!=digest(src) or d["artifacts"][src.name]!=digest(src)):
            raise ValueError("Wrong trajectory")
        start=time.monotonic()
        result=crop(src,dst,ffmpeg,73,24)
        record["conform_and_verify_seconds"]=time.monotonic()-start
        dst.with_suffix(".json").write_text(json.dumps(result,indent=2)+"\n")
        record.update(display_sha256=result["sha256"],repeats=result["repeats"])
        if not take["warm"]:
            record["comparison"]=compare(ROOT/"rig2-opening/native-1080.mp4",dst,
                                          export/("pair-"+src.name),take["steps"])
        print(src.name,round(take["seconds"],2),round(take["sample_s"],2),result["repeats"],flush=True)
    return receipt


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=PRO)
    p.add_argument("ffmpeg",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    result=review(OUT/(a.rig+"-short"),a.ffmpeg)
    with a.out.open("x") as stream:
        json.dump(result,stream,indent=2,allow_nan=False)
        stream.write("\n")
