"""Verify the paired trials. A complete tensor receipt is not a creative acceptance."""
import hashlib
import json
from pathlib import Path
from statistics import median

import numpy as np

from scripts.phase30profile.launch import Profile,RATE
from scripts.phase30.verify import verify_video
from scripts.phase30profile.flow import schedule


ARMS=("bf16","mixed","fp8")


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def require(condition,reason):
    if not condition:
        raise ValueError(reason)


def trace(folder):
    raw=(folder/"trial.json").read_bytes()
    d=json.loads(raw)
    rig,n,mode=d["rig"],d["count"],d["mode"]
    require(folder.name==f"{rig}-{n}-{mode}" and not folder.is_symlink(),"Wrong destination")
    task=Profile(rig,n,mode)
    if "cuda_to_selection" in d:
        from scripts.phase30profile.device_order import align,validate_order
        require(mode in ("cat-pair","i2v-pair","t2v-pair","i2v-replay"),"Unreviewed sampling order")
        validate_order(d["cuda_to_selection"],n)
        if mode!="i2v-replay":
            align(task)
    elif mode=="i2v-replay":
        raise ValueError("Missing replay device mapping")
    require(d["billing_group"]==task.prefix and d["pins"]==task.pins and d["probe_sha256"]==task.digest and
            {k:sha(v) for k,v in task.files.items()}==d["input_sha256"],"Revalidate signed program")
    require(d["storage_released"] and d["mining_restored"] and d["closed_intervals"]==len(d["intervals"])==1
            and d["intervals"][0]["count"]==n and d["intervals"][0]["seconds"]==d["ready_seconds"]>0,
            "Check cleanup before reporting")
    require(d["phase"]=="returned" and not d.get("fault") and d.get("guard") is False and d["exact_devices"]
            and not d["memory_events"]["oom_kill"] and len(set(d["devices"]))==n,"Incomplete trial")
    require(d["checkpoint"]==task.params["checkpoint"] and len(d["setup"]["boards"])==n,"Unpinned input")
    for filename,digest in d["artifacts"].items():
        path=folder/filename
        require(Path(filename).name==filename and not path.is_symlink() and path.is_file()
                and sha(path.read_bytes())==digest,"Damaged artifact")
    return d,task,sha(raw)


def measure_steps(parts,n,kind):
    rows=[step for entry in parts for step in entry["steps"]]
    require(all(row["wall_s"]>0 for row in rows) and all(p["measure"]["complete"] for p in parts),
            "Incomplete denoising")
    calls=[sum(p["blocks"][j] for p in parts) for j in range(n)]
    depth=48 if kind=="longcat" else 40
    require(all(calls) and sum(calls)==len(rows)*2*depth,"Missing branch or participant")
    profile=[]
    for part in parts:
        for i,row in enumerate(part["steps"][:2]):
            cuda=row["cuda"]
            require(len(cuda)==n and sum(slot["block_calls"] for slot in cuda)==depth*2,
                    "No complete per-slot profile")
            profile.append(dict(stage=part.get("expert","full"),index=i,
                            block_s=sum(slot["block_ms"] for slot in cuda)/1000,
                            self_s=sum(slot["self_ms"] for slot in cuda)/1000,
                            cross_s=sum(slot["cross_ms"] for slot in cuda)/1000,
                            wall_s=row["wall_s"],cuda=cuda))
    hops=[h for row in rows for h in row["hops"]]
    require(len(hops)==2*(n-1)*len(rows) and all(h["dst"]==h["src"]+1 for h in hops),
            "Unexpected transport pattern")
    boards=[]
    for i in range(n):
        obs=[p["measure"]["boards"][i] for p in parts]
        boards.append(dict(block_calls=calls[i],
            peak_allocated_bytes=max(p["post"][i]["peak_allocated"] for p in parts),
            peak_reserved_bytes=max(p["post"][i]["peak_reserved"] for p in parts),
            peak_extra_allocator_bytes=max(p["post"][i]["peak_allocated"]-p["pre"][i]["allocated"] for p in parts),
            peak_mib=max(m["peak_mib"] for m in obs),peak_c=max(m["peak_c"] for m in obs),
            observed_joules=sum(m["profile"]["observed_joules"] for m in obs),
            observed_seconds=sum(m["profile"]["observed_seconds"] for m in obs),
            raw_by_stage=obs))
    return dict(steps=len(rows),wall_s=sum(p["measure"]["wall_s"] for p in parts),boards=boards,
                step_s=[r["wall_s"] for r in rows],median_step_s=median(r["wall_s"] for r in rows),
                gpu_event_details=profile,bridges_s=sum(h["seconds"] for h in hops),
                staged_bytes_each_direction=sum(h["one_way"] for h in hops))


def gather(folder):
    d,task,fingerprint=trace(folder)
    n=task.params["boards"]
    cat=task.mode=="cat-pair"
    family="longcat" if cat else task.params["task"]
    seeds=task.params["seeds"]
    require(d["setup"]["complete_samples"]==len(seeds)*3,"Incomplete experiment")
    group=dict(model=d["checkpoint"][:2],family=family,receipt_sha256=fingerprint,rig=d["rig"],boards=n,
               scope=d["scope"],seeds=seeds,ready_seconds=d["ready_seconds"],
               setup=d["setup"],download_s=sum(d["downloads"].values()),cold_to_weights_s=d["cold_to_weights_s"],
               text_s=d["text_s"],anchor_s=d["anchor_s"],anchor=d["anchor_sha256"],weights=[],runs=[],
               usd_equivalent=d["ready_seconds"]*n*float(RATE[d["rig"]])/3600,
               note="Shared cold preparation included once. No media or operational pass follows from numerical variation.")
    if "cuda_to_selection" in d:
        group["cuda_to_selection"]=d["cuda_to_selection"]
    raw_by_key={}
    if cat:
        require(d["requests"]==task.params["shots"] and d["vae"]==task.params["vae"],"Changed conditioning")
        for arm in d["profiles"]:
            group["weights"].append({k:arm[k] for k in ("precision","weights","conversion_s")})
            for run in arm["runs"]:
                job=run["job"]
                frames=job["target"][2]
                prefix=arm["precision"]+"-"+str(job["seed"])
                expected=dict(task.params["shots"][0],target=[1920,1088,frames],diagnostic=frames==77,
                              seed=job["seed"],output=prefix)
                require(job==expected and frames in (17,77),"Changed shot at source")
                k=arm["precision"],job["seed"],frames
                require(k not in raw_by_key,"Duplicate run")
                raw_by_key[k]=run
    else:
        require(d["shot"]==task.params["shot"] and d["task"]==family,"Changed A14B recipe")
        require([e["expert"] for e in d["experts"]]==["high","low"],"Missing expert")
        _,official=schedule(family,d["shot"]["steps"])
        group.update(weights=d["conversions"],releases=d["release_checks"],expert_load=d["experts"])
        for run in d["runs"]:
            hi,lo=run["stages"]
            require(hi["initial_sha256"]==run["initial_sha256"] and hi["latent_sha256"]==lo["initial_sha256"],
                    "Changed latent at expert boundary")
            observed=[{k:step[k] for k in ("t","cfg","expert")} for part in (hi,lo) for step in part["steps"]]
            require(observed==official,"Wrong guidance schedule")
            k=run["precision"],run["seed"],d["shot"]["target"][2]
            require(k not in raw_by_key,"Duplicate run")
            raw_by_key[k]=run
    expected={(arm,seed,17) for arm in ARMS for seed in seeds}
    if cat:
        expected.update((arm,seeds[0],77) for arm in ARMS)
    require(set(raw_by_key)==expected,"Unpaired inputs")
    filenames=set()
    for arm,seed,frames in sorted(expected):
        run=raw_by_key[arm,seed,frames]
        control=raw_by_key["bf16",seed,frames]
        require(run["initial_sha256"]==control["initial_sha256"],"Changed random field")
        diagnostic=frames==77
        parts=[run] if cat else run["stages"]
        sample=measure_steps(parts,n,family)
        require(sample["steps"]==(1 if diagnostic else 50 if cat else 40),"Different sampling budget")
        row=dict(precision=arm,seed=seed,diagnostic=diagnostic,shape=[1920,1088,frames],
                 initial=run["initial_sha256"],denoising=sample,latent=parts[-1]["latent_sha256"])
        group["runs"].append(row)
        if diagnostic:
            continue
        name=f"{arm}-{seed}"
        filenames.update((name+".npz",name+".mp4"))
        with np.load(folder/(name+".npz"),allow_pickle=False) as archive:
            x=archive["samples"]
            require(x.dtype==np.float32 and x.shape==(1,16,5,136,240) and np.isfinite(x).all()
                    and sha(x.tobytes())==row["latent"],"Bad output state")
            if cat:
                require(sha(x[:,:,:1].tobytes())==group["anchor"],"Missing frozen cell")
        row.update(decode_s=run["decode_s"],encode_s=run["video"]["encode_s"],name=name)
        if cat:
            row["video"]=verify_video(folder/(name+".mp4"),16,15,[1920,1088])
        else:
            from scripts.phase30profile.wan_clock import check
            row["video"]=check(folder/(name+".mp4"))
        row["video"]["repeated"]=bool(row["video"]["repeats"])
        require(row["video"]["sha256"]==d["artifacts"][name+".mp4"],"Video mismatch")
    require(filenames==set(d["artifacts"]),"Unaccounted outputs")
    return group
