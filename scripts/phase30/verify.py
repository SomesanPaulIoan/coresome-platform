"""Verify physical native-grid receipts and the unaltered presentation clock."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import av
import numpy as np

from scripts.phase2912.quality import digest
from scripts.phase297.measure import charged
from scripts.phase29audit.cases import read
from scripts.phase29audit.horizon import sha
from scripts.phase30.native import controls,archived,GRID
from scripts.phase30.trial import PREFIX,PRO


def verify_video(path,frames,fps,grid):
    seen={}
    repeated=[]
    luma=[]
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        v.codec_context.thread_count=2
        if ([v.width,v.height]!=grid or v.frames!=frames or v.average_rate!=fps
                or v.duration*v.time_base*fps!=frames):
            raise ValueError("Wrong video dimensions or timebase")
        for i,pic in enumerate(clip.decode(video=0)):
            if pic.pts*pic.time_base*fps!=i or [pic.width,pic.height]!=grid:
                raise ValueError("Timing or aperture changed")
            pixels=pic.to_ndarray(format="yuv420p")
            h=sha(pixels)
            if h in seen:
                repeated.append([seen[h],i])
            seen[h]=i
            luma.append(round(float(pixels[:v.height].mean()),4))
    if len(luma)!=frames:
        raise ValueError("Incomplete decode")
    return dict(sha256=digest(path),frames=frames,fps=fps,grid=grid,repeats=repeated,
                luma=luma,last_sha256=h,seconds=frames/fps)


def trajectory(folder,trial,expected,*,first=0):
    parts=[]
    origin=None
    for i,(job,n) in enumerate(zip(expected["shots"],(20,23,23,23,23,22),strict=True)):
        if i>=len(trial["segments"]):
            break
        receipt=trial["segments"][i]
        path=folder/job["output"]
        if not path.is_file() or path.is_symlink() or trial["artifacts"][path.name]!=digest(path):
            raise ValueError("Missing or altered latent")
        with np.load(path,allow_pickle=False) as archive:
            x=archive["samples"]
        count=4 if i else 1
        if (x.shape!=(1,16,n,136,240) or x.dtype!=np.float32 or not np.isfinite(x).all()
                or receipt["context"]!=count or sha(x)!=receipt["latent_sha256"]):
            raise ValueError("Not a native Full HD latent")
        if i==0:
            origin=x[:,:,:1].copy()
            previous=origin
            if sha(origin)!=trial["anchor_sha256"]:
                raise ValueError("Source latent mismatch")
        if not np.array_equal(previous,x[:,:,:count]) or sha(previous)!=receipt["context_sha256"]:
            raise ValueError("Broken motion history")
        previous=np.concatenate((origin,x[:,:,-3:]),axis=2)
        if (sha(previous)!=receipt["next_sha256"] or job["seed"]!=receipt["seed"] or
                len(receipt["step_s"])!=(job["steps"] if i>=first else 0)
                or not all(0<t<math.inf for t in receipt["step_s"])):
            raise ValueError("Unverified sampling")
        parts.append(x[:,:,count:])
    if not parts:
        raise ValueError("Empty trajectory")
    return np.concatenate([origin,*parts],axis=2)


def verify_opening(folder):
    d=read(folder/"trial.json")
    n=PRO[d["rig"]]
    original=read(folder.parent/"Baseline"/"trial.json")
    expected=controls(folder.parent)
    if (folder.name!=d["rig"]+"-opening" or d["mode"]!="opening" or d["billing_group"]!=PREFIX
            or d["closed_intervals"]!=1 or not d["exact_devices"] or d["guard"] or d.get("fault")
            or d["phase"]!="returned" or d["count"]!=n or len(set(d["devices"]))!=n
            or d["models"]!=["NVIDIA GeForce RTX "+("4090" if n==4 else "5080")]
            or d["manifest"]!=original["manifest"] or d["probe_sha256"]!=original["probe_sha256"]):
        raise ValueError("Unverified physical placement or closure")
    if (d["requests"]!=expected["shots"] or d["checkpoint"]!=expected["checkpoint"] or d["vae"]!=expected["vae"]
            or d["input_sha256"]["cast0.png"]!=hashlib.sha256(archived(folder.parent,"inputs/cast0.png")).hexdigest()
            or set(d["downloads"])!=set(d["checkpoint"][2])|set(d["vae"][2])
            or len(d["segments"])!=1 or len(d["execution"])!=2 or len(d["capacity"])!=n):
        raise ValueError("Unmatched candidate")
    if (d["delivery"]!=dict(output="opening.mp4",target=[1920,1088,76],fps=15,decoded=77,
                           skip_start=1,skip_end=0,offsets=[0],origin="direct native diffusion")
            or set(d["artifacts"])!={"latent0.npz","opening.mp4"}):
        raise ValueError("Incorrect opening")
    pixels=verify_video(folder/"opening.mp4",76,15,GRID)
    volume=trajectory(folder,d,expected)
    if d["artifacts"]["opening.mp4"]!=pixels["sha256"] or volume.shape!=(1,16,20,136,240):
        raise ValueError("Output mismatch")
    calls=[0]*n
    for j,t in enumerate(d["execution"]):
        layers=24 if n==4 else 16
        order=[2*j]*layers+[2*j+1]*layers+[4]*(48-2*layers)
        if t["order"]!=order or t["blocks"]!=[50*order.count(i) for i in range(n)]:
            raise ValueError("Missing guidance participation")
        calls=[a+b for a,b in zip(calls,t["blocks"],strict=True)]
    if [(c["slot"],c["tokens"]) for c in d["capacity"]]!=[(i,187680) for i in range(n)]:
        raise ValueError("Missing maximum-size test")
    return dict(source=folder.name,video=pixels,block_calls=calls,latent_grid=list(volume.shape),
        sample_seconds=sum(d["segments"][0]["step_s"]),ready_seconds=d["ready_seconds"],
        equivalent_usd=charged(d),setup=d["setup"],capacity=d["capacity"],memory_events=d["memory_events"],
        note="One 76-picture opening. Direct 1920 × 1088 diffusion. No 30-second approval or quality score.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    args=p.parse_args()
    if not __debug__:
        p.error("Verification requires assertions")
    result=verify_opening(args.folder)
    (args.folder/"opening.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(result["source"],result["block_calls"],result["ready_seconds"],result["equivalent_usd"])
