"""Thirty-second review copy with the exact union of two presentation clocks."""
import argparse
from fractions import Fraction
import json
import math
import os
from pathlib import Path
import tempfile

import av
import cv2
import numpy as np
from PIL import Image,ImageDraw,ImageFont

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase29audit.audit import negative


def schedule(rates):
    if tuple(rates) not in ((24,15),(15,15)):
        raise ValueError("Unexpected sources")
    clock=math.lcm(*rates)
    ticks=sorted({n*clock//rate for rate in rates for n in range(rate*30)})
    return clock,{a:b-a for a,b in zip(ticks,ticks[1:]+[30*clock],strict=True)}


def source(root,rig,whole):
    folder=root/(rig+("-horizon" if whole else "-memory"))
    d=read(folder/"trial.json")
    assert d["exact_devices"] and not d["guard"] and d["mining_restored"] and d["storage_released"]
    assert d["closed_intervals"]==1 and d["rig"]==rig and d["mode"]==("horizon" if whole else "memory")
    path=folder/"scene.mp4" if whole else root/"Sequences"/(rig+"-memory-shore.mp4")
    r=read(path.with_suffix(".json"))
    assert r["sha256"]==digest(path)
    if whole:
        assert d["artifacts"]["scene.mp4"]==r["sha256"] and r["latent_sha256"]==d["volume_sha256"]
        rows=d["requests"]
    else:
        assert r["origin"]==d["input_sha256"]["cast0.png"] and r["source"]==folder.name
        rows=[s for b in d["batches"] for s in b["shots"] if s["output"].startswith("shore")]
        for s,q in zip(rows,r["records"],strict=True):
            assert all(s[k]==q[k] for k in ("prompt","seed","output","sha256","fixed_prefix"))
            assert s["sha256"]==d["artifacts"][s["output"]]
    assert len(rows)==6
    inputs=[(s["prompt"],s["negative_prompt"] if whole else negative(s["worker"]),s["seed"]) for s in rows]
    return path,dict(file=str(path.relative_to(root)),sha256=r["sha256"],fps=15 if whole else 24,
                     origin=d["input_sha256"]["cast0.png"],instructions=inputs)


def pictures(path,fps):
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        assert v.average_rate==fps and v.frames==fps*30 and v.duration*v.time_base==30
        for i,pic in enumerate(clip.decode(video=0)):
            assert i==pic.pts*pic.time_base*fps
            yield cv2.resize(pic.to_ndarray(format="rgb24"),(936,round(pic.height*936/pic.width)),interpolation=cv2.INTER_AREA)
        assert i+1==fps*30


def render(root,rig):
    label={"rig2":"4 × 4090","rig4":"5 × 5080"}
    cross=rig=="both"
    historical=rig in ("silk-4090","silk-5080")
    if historical:
        key=rig+"-guided"
        host="rig2" if rig=="silk-4090" else "rig4"
        register=read(Path(__file__).resolve().parents[2]/"docs/evidence/phase30/lineage.json")
        film=register["phase2912"]["films"][key]
        left=root.parent/"phase2912"/(key+".mp4")
        assert film["export"]==[1920,1080,720,24] and digest(left)==film["sha256"]
        assert len(film["cuts"])==6 and all(c["shot"].startswith(host+"-full/") for c in film["cuts"])
        x=dict(archive="phase2912",file=left.name,sha256=film["sha256"],fps=24)
        right,y=source(root,host,True)
        labels=["29.12   /   Silk   /   Guided edit","30   /   LongCat   /   Raw scene   /   "+label[host]]
    elif rig=="retake":
        from scripts.phase29audit.horizon import verify
        left,x=source(root,"rig2",True)
        right=root/"rig2-retake"/"scene.mp4"
        verified=verify(right.parent)
        assert verified["parent"]==x["sha256"]
        trial=read(right.parent/"trial.json")
        instructions=[(j["prompt"],j["negative_prompt"],j["seed"]) for j in trial["requests"]]
        y=dict(x,file=str(right.relative_to(root)),sha256=verified["sha256"],instructions=instructions)
        labels=["4 × 4090   /   Original turn","4 × 4090   /   Revised direction after 10.13 s"]
    else:
        a,b=("rig2","rig4") if cross else (rig,rig)
        left,x=source(root,a,cross)
        right,y=source(root,b,True)
        assert x["origin"]==y["origin"] and x["instructions"]==y["instructions"]
        labels=["LongCat   /   "+label[a] if cross else "Wan 5B   /   one "+label[a].split()[-1],
                "LongCat   /   "+label[b]]
    rates=(x["fps"],y["fps"])
    clock,duration=schedule(rates)
    streams=[pictures(left,rates[0]),pictures(right,rates[1])]
    out=root/"Scenes"
    out.mkdir(exist_ok=True)
    path=out/(rig+".mp4")
    assert not path.exists() and not path.with_suffix(".json").exists()
    image=Image.new("RGB",(1920,656),"#0d1318")
    draw=ImageDraw.Draw(image)
    for i,name in enumerate(labels):
        x0=16+960*i
        draw.text((x0,14),name,fill="#f3e7d2",font=ImageFont.truetype("DejaVuSans.ttf",25))
        sub="original cadence" if not historical else ("edited master" if not i else "different prompts and seeds")
        draw.text((x0,610),f"{rates[i]} fps    /    {sub}    /    30 s",fill="#9bc5bc",
                  font=ImageFont.truetype("DejaVuSans.ttf",18))
    canvas=np.array(image)
    cv2.setNumThreads(1)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        candidate=Path(tmp)/path.name
        with av.open(str(candidate),"w",options={"movflags":"+faststart"}) as result:
            dest=result.add_stream("libx264",rate=clock)
            dest.width,dest.height,dest.pix_fmt=1920,656,"yuv420p"
            dest.codec_context.time_base=Fraction(1,clock)
            dest.options={"crf":"14","threads":"3","preset":"fast","bf":"0"}
            def mux(packets):
                for packet in packets:
                    assert packet.time_base==Fraction(1,clock)
                    packet.duration=duration[packet.pts]
                    result.mux(packet)
            for tick in duration:
                for side,rate in enumerate(rates):
                    if tick%(clock//rate)==0:
                        raw=next(streams[side])
                        start=12+960*side
                        top=(656-len(raw))//2
                        canvas[top:top+len(raw),start:start+936]=raw
                canvas[646:649,:round(1920*(tick+duration[tick])/(30*clock))]=[114,184,169]
                frame=av.VideoFrame.from_ndarray(canvas,format="rgb24")
                frame.time_base=Fraction(1,clock)
                frame.pts=tick
                mux(dest.encode(frame))
            mux(dest.encode())
        assert all(next(s,None) is None for s in streams)
        with av.open(str(candidate)) as video:
            track,=video.streams.video
            assert track.time_base*track.duration==30
            for frame,tick in zip(video.decode(video=0),duration,strict=True):
                assert frame.pts*frame.time_base==Fraction(tick,clock)
        report=dict(sha256=digest(candidate),inputs=[x,y],labels=labels,clock=clock,frames=len(duration),
                    note="Both complete scenes at their original speed. Display changes whenever either source advances. No invented, dropped or blended pictures. The raw sources have different conditioning boundaries across architectures.")
        if historical:
            report["note"]="Historical edit against raw scene. Different guidance, seeds, instructions, staging and resolution. A viewing comparison only. Both clocks preserved. Audio omitted."
        elif rig=="retake":
            report["note"]="Same protected opening, model, schedule, seeds and original reference. Revised direction in sampling windows three to five. The last window follows the new history."
        os.link(candidate,path)
        path.with_suffix(".json").write_text(json.dumps(report,indent=2)+"\n")
        print(path.name,len(duration),path.stat().st_size)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("rig",choices=("rig2","rig4","both","retake","silk-4090","silk-5080"))
    args=p.parse_args()
    render(args.root,args.rig)
