"""Verify every private Wan take before selection. Preserve original attempts and separate playback costs."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from scripts.phase2912.quality import digest
from scripts.phase297.measure import charged
from scripts.phase29audit.cases import read
from scripts.phase30.aperture import crop
from scripts.phase30.quick_take import Quick,OUT,PREFIX,PRO,ROOT
from scripts.phase30.sync import pair,playback
from scripts.phase30.verify import verify_video


def store(path,data):
    with path.open("x") as f:
        json.dump(data,f,indent=2,allow_nan=False)
        f.write("\n")


def validate_step(job,take,i,previous):
    if not job.items()<=take.items():
        raise ValueError("Changed prompts, input or sampling")
    if "error" in take:
        return
    step=35 if i else 31
    cells=91 if i==2 else step
    frames=4*(cells-1)+1
    if (take["context_grid"]!=[1,48,step+int(i>0),68,120] or take["step_grid"]!=[1,48,step,68,120]
            or take["latent"]!=[1,48,cells,68,120] or take["decoded_shape"]!=[frames,1088,1920,3]
            or take["decoded"]!=frames or take["native_fps"]!=24 or take["enhancement"] is not None
            or take["context_frames"]!=job["overlap"] or take["warm"]!=bool(i)
            or take["fixed_prefix"]!=bool(i) or not take["initial_sha"] or bool(take["volume_sha"])!=(i==2)
            or [take["sampler"],take["scheduler"],take["guidance"]]!=job["sampling"]
            or take["shift_used"]!=job["shift"]):
        raise ValueError("Changed time grid, spatial grid or history")
    if i and (not previous or "error" in previous or take["history_sha256"]!=previous["sha256"]
              or take["inherited_tail"]!=previous["tail_sha256"] or take["initial_sha"]!=previous["initial_sha"]):
        raise ValueError("Unverified continuation")


def review(rig,ffmpeg):
    folder=OUT/(rig+"-quick")
    d=read(folder/"trial.json")
    task=Quick(rig)
    if (d["rig"]!=rig or d["mode"]!=task.mode or d["billing_group"]!=PREFIX
            or d["probe_sha256"]!=task.digest or not d["exact_devices"] or d["count"]!=PRO[rig]
            or len(set(d["devices"]))!=PRO[rig] or d["pins"]!=task.pins or d["guard"] or d.get("fault")
            or d["input_sha256"]!={k:hashlib.sha256(v).hexdigest() for k,v in task.files.items()}
            or d["closed_intervals"]!=1 or d["manifest"]!=read(ROOT/(rig+"-opening")/"trial.json")["manifest"]
            or not d["mining_restored"] or not d["storage_released"] or d["phase"]!="returned"):
        raise ValueError("Review the allocation before using results")
    batch,=d["batches"]
    receipt=dict(source=folder.name,ready_seconds=d["ready_seconds"],equivalent_usd=charged(d),
                 batch_seconds=batch["wall_s"],boards=batch["boards"],takes=[],
                 note="Independent trajectories. Elapsed worker time includes the two provisional context decodes. "
                      "The last decode processes the entire trajectory. No splicing of MP4s.")
    if len(batch["shots"])!=PRO[rig]*3:
        raise ValueError("Missing attempt")
    for lane,first in enumerate(task.batches[0]):
        opening=first.copy()
        jobs=[opening,*opening.pop("sequence")]
        takes=batch["shots"][3*lane:3*lane+3]
        for i,(job,take) in enumerate(zip(jobs,takes,strict=True)):
            validate_step(job,take,i,takes[i-1] if i else None)
            if take["lane"]!=lane:
                raise ValueError("Unexpected device change")
            if "error" not in take:
                source=folder/job["output"]
                if source.is_symlink() or digest(source)!=take["sha256"] or take["sha256"]!=d["artifacts"][source.name]:
                    raise ValueError("Unverified worker output")
        entry=dict(lane=lane,steps=opening["steps"],windows=takes)
        receipt["takes"].append(entry)
        if any("error" in t for t in takes):
            print(lane,"incomplete",flush=True)
            continue
        target=folder/f'n{opening["steps"]:02d}'
        target.mkdir(mode=0o700)
        start=time.monotonic()
        result=crop(folder/takes[-1]["output"],target/"native-1080.mp4",ffmpeg,361,24)
        store(target/"native-1080.json",result)
        entry.update(conform_and_verify_seconds=time.monotonic()-start,display_sha256=result["sha256"],
                     repeats=result["repeats"],worker_seconds=sum(t["seconds"] for t in takes),
                     sampling_seconds=sum(t["sample_s"] for t in takes))
        print(target.name,round(entry["worker_seconds"],1),entry["repeats"],flush=True)
    store(folder/"review.json",receipt)


def present(rig,steps,weights):
    import torch
    from coresome import creator_inference as inference
    from scripts.phase30.cadence import present as convert
    from scripts.phase30.reference import validate
    from scripts.phase30.timing import model

    folder=OUT/(rig+"-quick")
    matched,=[e for e in read(folder/"review.json")["takes"] if e["steps"]==steps]
    chosen=folder/f"n{steps:02d}"
    src=chosen/"native-1080.mp4"
    raw=read(src.with_suffix(".json"))
    if (raw["sha256"]!=matched["display_sha256"] or raw["sha256"]!=digest(src) or raw["repeats"]
            or raw["source_sha256"]!=matched["windows"][-1]["sha256"]):
        raise ValueError("Require validated native material")
    dest=chosen/"playback-30.mp4"
    engine=model(weights)
    report=convert(src,dest,engine,15)
    validate(engine.metrics,360)
    video=verify_video(dest,450,30,[1920,1080])
    if video["repeats"]:
        raise ValueError("Repeated playback pictures")
    report.update(input_sha256=raw["sha256"],method="symmetric",model=inference.RIFE,engine=engine.metrics,
                  precision="float32",execution="CPU",torch=torch.__version__,steps=steps,video=video)
    store(dest.with_suffix(".json"),report)
    print(dest,report["seconds"],video["sha256"],flush=True)
    original,n=playback(ROOT/(rig+"-walk"))
    if n!=450:
        raise ValueError("Unmatched control")
    pair(original,dest,chosen/"comparison.mp4",
         ["Masterpiece    /    LongCat    /    15 to 30 fps",f"Wan 5B    /    {steps} steps    /    24 to 30 fps"],
         30,450,right_native=24)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=PRO)
    p.add_argument("tool",type=Path,help="FFmpeg for all native takes, or RIFE weights with --play")
    p.add_argument("--play",type=int)
    args=p.parse_args()
    if args.play is None:
        review(args.rig,args.tool)
    else:
        present(args.rig,args.play,args.tool)
