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
from scripts.phase30.native import controls,archived,GRID,worker,continue_worker,shared_field,retain_endpoint,HERE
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


def trajectory(folder,trial,expected,*,first=0,prior=()):
    parts=[]
    origin=None
    for i,(job,n) in enumerate(zip(expected["shots"],(20,23,23,23,23,22),strict=True)):
        if i>=len(trial["segments"]):
            break
        receipt=trial["segments"][i]
        if i<first:
            path,previous_receipt=prior[i]
            match={k:previous_receipt[k] for k in ("seed","context","context_sha256","next_sha256","latent_sha256")}
            match.update(step_s=[],inherited=digest(path))
            if receipt!=match or path.name in trial["artifacts"]:
                raise ValueError("Invalid inherited evidence")
            expected_sha=receipt["inherited"]
        else:
            path=folder/job["output"]
            expected_sha=trial["artifacts"][path.name]
        if not path.is_file() or path.is_symlink() or expected_sha!=digest(path):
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


STAGES={"opening":(0,1,76),"walk":(1,3,228),"scene":(3,6,450)}


def endpoint(folder,d):
    path=folder/"endpoint.npz"
    if path.is_symlink() or digest(path)!=d["artifacts"][path.name]:
        raise ValueError("End sample changed")
    with np.load(path,allow_pickle=False) as archive:
        rgb=archive["rgb"]
        if (archive.files!=["rgb"] or rgb.shape!=(1088,1920,3) or rgb.dtype!=np.uint8
                or d["endpoint"]!=dict(file=path.name,decode_index=451,at_seconds=30,sha256=sha(rgb))):
            raise ValueError("End sample mismatch")
    return rgb[4:-4].copy()


def verify_opening(folder):
    if folder.name.split("-",1)[1]!="opening":
        raise ValueError("Require opening")
    return verify_stage(folder)


def verify_stage(folder):
    d=read(folder/"trial.json")
    branch="field-" if d["mode"].startswith("field-") else ""
    mode=d["mode"].removeprefix(branch)
    window=None
    if "window" in d:
        from scripts.phase30.window import WINDOWS,programs,validate_state
        window=WINDOWS[d["window"]]
        if window.mode!=d["mode"] or branch:
            raise ValueError("Incorrect checkpoint stage")
        first,last,frames=window.first,window.first+1,window.frames
        mode="scene"
    else:
        first,last,frames=STAGES[mode]
    n=PRO[d["rig"]]
    original=json.loads(archived(folder.parent,"trial.json"))
    expected=controls(folder.parent)
    if (folder.name!=d["rig"]+"-"+d["mode"] or folder.is_symlink() or d["billing_group"]!=PREFIX
            or d["closed_intervals"]!=1 or not d["exact_devices"] or d["guard"] or d.get("fault")
            or d["phase"]!="returned" or d["count"]!=n or len(set(d["devices"]))!=n
            or d["models"]!=["NVIDIA GeForce RTX "+("4090" if n==4 else "5080")]
            or d["manifest"]!=original["manifest"] or d["probe_sha256"]!=original["probe_sha256"]):
        raise ValueError("Unverified physical placement or closure")
    if (d["requests"]!=expected["shots"] or d["checkpoint"]!=expected["checkpoint"] or d["vae"]!=expected["vae"]
            or d["input_sha256"]["cast0.png"]!=hashlib.sha256(archived(folder.parent,"inputs/cast0.png")).hexdigest()
            or set(d["downloads"])!=set(d["checkpoint"][2])|set(d["vae"][2])
            or len(d["segments"])!=last or len(d["execution"])!=2 or len(d["capacity"])!=n):
        raise ValueError("Unmatched candidate")
    raw=archived(folder.parent,"inputs/setup_case.py")
    build=continue_worker if first else worker
    code=build(raw)
    if branch:
        code=shared_field(code)
        if (d["input_sha256"]["coupling.py"]!=digest(HERE/"coupling.py")
                or any(r["detail_seed"]!=r["seed"]+2**31 or r["noise"]!="orthogonal DCT per patch component"
                       for r in d["segments"][first:])):
            raise ValueError("Missing field receipt")
    history_digest=digest(HERE/"history.py")
    if window:
        code,helper=programs(raw,window)
        history_digest=hashlib.sha256(helper).hexdigest()
    elif mode=="scene":
        code=retain_endpoint(code)
    if (d["input_sha256"]["setup_case.py"]!=hashlib.sha256(code).hexdigest()
            or d["input_sha256"]["dense.py"]!=digest(HERE/"dense.py")
            or d["pins"]!=original["pins"] or d["memory_events"]["oom_kill"]):
        raise ValueError("Unrecognized runtime")
    delivery=dict(output=mode+".mp4",target=[1920,1088,frames],fps=15,decoded=453 if last==6 else frames+1,
                  skip_start=1,skip_end=2 if last==6 else 0,offsets=[76*i for i in range(last)],
                  origin="direct native diffusion")
    media=delivery["output"]
    prior=[]
    artifacts={f"latent{i}.npz" for i in range(first,last)}
    if first:
        if d["input_sha256"]["history.py"]!=history_digest:
            raise ValueError("Unknown handoff implementation")
        parts=d["delivery"]["pieces"]
        if not 1<=len(parts)<=8 or parts!=[f"part{i}.npz" for i in range(len(parts))]:
            raise ValueError("Unexpected media chain")
        signature=d["delivery"]["sha256"]
        delivery.update(pieces=parts,sha256=signature)
        artifacts.update(parts)
        for k in parts:
            if d["artifacts"][k]!=digest(folder/k):
                raise ValueError("Changed payload")
        if window:
            sources=window.folders(folder.parent,d["rig"])
            validate_state(d["input_sha256"],sources,folder)
        else:
            sources=[folder.parent/(d["rig"]+"-"+branch+("walk" if i else "opening")) for i in range(first)]
        verify_stage(sources[-1])
        for i,src in enumerate(sources):
            prior.append((src/f"latent{i}.npz",read(src/"trial.json")["segments"][i]))
    else:
        artifacts.add(media)
        signature=d["artifacts"][media]
    if last==6:
        endpoint(folder,d)
        artifacts.add("endpoint.npz")
    if d["delivery"]!=delivery or set(d["artifacts"])!=artifacts:
        raise ValueError("Incorrect delivery")
    pixels=verify_video(folder/media,frames,15,GRID)
    volume=trajectory(folder,d,expected,first=first,prior=prior)
    if (pixels["sha256"]!=signature or volume.shape!=(1,16,(delivery["decoded"]-1)//4+1,136,240)
            or (first and sha(volume)!=d["volume_sha256"])):
        raise ValueError("Output mismatch")
    calls=[0]*n
    for j,t in enumerate(d["execution"]):
        layers=24 if n==4 else 16
        order=[2*j]*layers+[2*j+1]*layers+[4]*(48-2*layers)
        if t["order"]!=order or t["blocks"]!=[50*(last-first)*order.count(i) for i in range(n)]:
            raise ValueError("Missing guidance participation")
        calls=[a+b for a,b in zip(calls,t["blocks"],strict=True)]
    if [(c["slot"],c["tokens"]) for c in d["capacity"]]!=[(i,187680) for i in range(n)]:
        raise ValueError("Missing maximum-size test")
    return dict(source=folder.name,video=pixels,block_calls=calls,latent_grid=list(volume.shape),
        sample_seconds=sum(sum(t["step_s"]) for t in d["segments"]),ready_seconds=d["ready_seconds"],
        equivalent_usd=charged(d),setup=d["setup"],capacity=d["capacity"],memory_events=d["memory_events"],
        note="Direct 1920 × 1088 diffusion. Time and charges cover this stage alone. No creative score.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    args=p.parse_args()
    if not __debug__:
        p.error("Verification requires assertions")
    d=read(args.folder/"trial.json")
    mode="scene" if "window" in d else d["mode"].removeprefix("field-")
    if d.get("phase")=="returned" and mode in ("scene","walk") and not (args.folder/(mode+".mp4")).exists():
        from scripts.phase30.history import recover
        charged(d)
        recover(args.folder,d)
    result=verify_stage(args.folder)
    (args.folder/(mode+".json")).write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(result["source"],result["block_calls"],result["ready_seconds"],result["equivalent_usd"])
