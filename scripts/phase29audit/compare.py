"""Full-motion, time-locked pairs. Keep the two source grids and the inspection crop explicit."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import tempfile

import av
import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from scripts.phase2912.quality import digest
from scripts.phase29audit.audit import negative

# Top left of the 940 by 404 pixel HD crop, chosen once for each subject.
CROP = {"speed":(400,385),"cast":(505,80),"refraction":(490,184),"entrance":(475,260),
        "stride":(456,76),"terrace":(225,193),"glass":(490,336),"linen":(540,330),
        "citrus":(430,277),"pool":(385,314),"villa":(440,260),"walk":(470,75)}
SUBJECTS={"speed":"run","cast":"silk0","refraction":"flacon","entrance":"villa1"}


def read(path):
    return json.loads(path.read_bytes())


def original(file):
    d=read(file.parent/"trial.json")
    assert d["mining_restored"] and d["storage_released"] and d["closed_intervals"]==1 and not d["guard"]
    row,=[j for b in d["batches"] for j in b["shots"] if j["output"]==file.name]
    assert row["sha256"]==digest(file)==d["artifacts"][file.name]
    ref=row.get("source")
    return dict(row,negative=negative(row.get("worker")),reference_hash=d["input_sha256"].get(ref,d["artifacts"].get(ref)) if ref else None)


def fit(rgb):
    h,w=rgb.shape[:2]
    if (w,h)==(1920,1088):
        return rgb[4:-4]
    if (w,h)==(1920,1080):
        return rgb
    target=round(w*9/16)
    assert h>=target
    offset=(h-target)//2
    return cv2.resize(rgb[offset:offset+target],(1920,1080),interpolation=cv2.INTER_CUBIC)


def frames(src,first=0,count=120):
    with av.open(str(src)) as f:
        v,=f.streams.video
        v.codec_context.thread_count=2
        assert v.average_rate==24 and v.frames>=first+count
        n=0
        for i,pic in enumerate(f.decode(video=0)):
            if i>=first+count:
                break
            if i>=first:
                assert pic.pts*pic.time_base*24==i
                yield fit(pic.to_ndarray(format="rgb24"))
                n+=1
        assert n==count


def plate(texts):
    image=Image.new("RGB",(1920,1080),"#0d1318")
    d=ImageDraw.Draw(image)
    for i,words in enumerate(texts):
        x=i*960+10
        d.text((x+5,9),words,fill="#f3e7d2",font=ImageFont.truetype("DejaVuSans.ttf",25))
        d.text((x+5,600),"DETAIL   /   1:1 DELIVERY PIXELS",fill="#9bc5bc",font=ImageFont.truetype("DejaVuSans.ttf",18))
    return np.array(image)


def metrics(rgb,previous,xy):
    x,y=xy
    roi=rgb[y:y+404,x:x+940]
    grey=cv2.cvtColor(roi,cv2.COLOR_RGB2GRAY)
    # Energy removed by a mild blur. Sensitive to noise, sharpening, subject size and contrast.
    fine=cv2.absdiff(grey,cv2.GaussianBlur(grey,(5,5),.95))
    small=cv2.cvtColor(cv2.resize(rgb,(480,270),interpolation=cv2.INTER_AREA),cv2.COLOR_RGB2GRAY)
    change=float(cv2.absdiff(small,previous).mean()) if previous is not None else None
    return small,dict(fine=float(fine.mean()),change=change,near_white=float((small>=248).mean()),
                      near_black=float((small<=6).mean()),contrast=float(grey.std()))


def render(folder,stem,paths,labels,subject,*,first=(0,0),count=120,require=True,differences=(),notes=""):
    cv2.setNumThreads(1)
    target=folder/(stem+".mp4")
    folder.mkdir(exist_ok=True,parents=True)
    assert not target.exists() and not target.with_suffix(".json").exists()
    inputs=[]
    for src,label,start in zip(paths,labels,first,strict=True):
        with av.open(str(src)) as f:
            v,=f.streams.video
            item=dict(file=src.parent.name+"/"+src.name,label=label,sha256=digest(src),
                      grid=[v.width,v.height,v.frames],first=start)
        if require:
            row=original(src)
            item.update({k:row.get(k) for k in ("source","reference_hash","seed","prompt","negative","steps","shift_used",
                         "guidance","sampler","scheduler","stream_weights","worker","seconds","denoise","enhancement")})
        inputs.append(item)
    if require:
        for key in ("reference_hash","seed","prompt","negative","steps","shift_used","guidance","sampler","scheduler"):
            if key not in differences and inputs[0][key]!=inputs[1][key]:
                raise ValueError(f"{stem} mismatched {key}")
        assert all(not i.get("source") or i["reference_hash"] for i in inputs)
    xy=CROP[subject]
    x,y=xy
    stats=[[],[]]
    prev=[None,None]
    canvas=plate(labels)
    with tempfile.TemporaryDirectory(dir=folder) as work:
        draft=Path(work)/"pair.mp4"
        with av.open(str(draft),"w",options={"movflags":"+faststart"}) as result:
            stream=result.add_stream("libx264",rate=24)
            stream.width,stream.height,stream.pix_fmt=1920,1080,"yuv420p"
            stream.options={"crf":"13","threads":"3","preset":"veryfast"}
            seq=[frames(p,f,count) for p,f in zip(paths,first,strict=True)]
            for n,pair in enumerate(zip(*seq,strict=True)):
                for side,rgb in enumerate(pair):
                    prev[side],row=metrics(rgb,prev[side],xy)
                    stats[side].append(row)
                    a=side*960+10
                    canvas[55:584,a:a+940]=cv2.resize(rgb,(940,529),interpolation=cv2.INTER_AREA)
                    canvas[636:1040,a:a+940]=rgb[y:y+404,x:x+940]
                canvas[1054:1057]=[29,48,57]
                canvas[1054:1057,:round((n+1)*1920/count)]=[144,209,187]
                pic=av.VideoFrame.from_ndarray(canvas,format="rgb24")
                pic.pts=n
                result.mux(stream.encode(pic))
            result.mux(stream.encode())
        with av.open(str(draft)) as check:
            check.streams.video[0].codec_context.thread_count=2
            for i,f in enumerate(check.decode(video=0)):
                assert f.pts*f.time_base*24==i
            assert i+1==count
        for obj,rows in zip(inputs,stats,strict=True):
            obj["median"]={k:round(float(np.median([r[k] for r in rows if r[k] is not None])),5) for k in rows[0]}
        record=dict(inputs=inputs,frames=count,fps=24,roi=[x,y,940,404],note=notes,
                    operation="Centre 16:9 crop, cubic resize below HD. Full view above, one delivery pixel per encoded pixel below.",
                    caveat="Fine is mean 8-bit luma residual against a 5x5 Gaussian in the crop. Change is absolute luma difference at 480x270. Neither measures preference.",
                    sha256=digest(draft),series=stats)
        os.link(draft,target)
        target.with_suffix(".json").write_text(json.dumps(record,indent=2,allow_nan=False)+"\n")
        print(stem,[i["median"]["fine"] for i in inputs],flush=True)


def previous(root):
    data=root.parent/"phase2912"
    for rig,lo,hi in ((4,"rig4-second","rig4-native"),(2,"rig2-coverage","rig2-native-2")):
        for subject,low in SUBJECTS.items():
            paths=[data/lo/(low+".mp4"),data/hi/(subject+".mp4")]
            render(root/"Pairs",f"grid-{rig}-{subject}",paths,["832 × 480   /   Enlarged","1920 × 1088   /   Direct crop"],subject,
                notes="Matching initial inputs and settings. Different grid and noise shape. "+
                      ("Weights streamed for both." if rig==4 else "Only the HD worker streamed weights."))
    for phase,film,subject in (("phase299","mare","stride"),("phase2912","silk-coast","cast")):
        r=root.parent/phase
        old=phase=="phase299"
        low=r/("Compact/Media/299/Films/View-mare.mp4" if old else "Small/silk-coast.mp4")
        high=r/("Films/mare.mp4" if old else "silk-coast.mp4")
        render(root/"Pairs","preview-"+film,[low,high],["Highlights   /   "+("720p" if old else "540p"),"Full delivery   /   1080p"],subject,
               first=(50,50),require=False,notes="Same edit and frames. This isolates viewing-copy loss, including compression.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    previous(p.parse_args().root)
