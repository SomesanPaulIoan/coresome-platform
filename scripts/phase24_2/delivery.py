"""Write an owner-only demonstration package after technical and visual review."""
import argparse
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.phase24_2.inspect_take import inspect


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assemble(root, budget, directory, review):
    source, film = root / "first", root / "master"
    opening, take = [json.loads((folder/"run.json").read_bytes()) for folder in (source,film)]
    ref, movie = opening["workload"], take["workload"]
    checks = inspect(film)
    clips = movie["clips"]
    if (digest(source/"last.png") != ref["sha256"]["last.png"] or len(clips) != 10
            or movie["frames"] != sum(clip["frames"] for clip in clips)
            or not all(clip["pixel_handoff_verified"] and clip["sha256"] == digest(film/f"clip-{i:02d}.mp4")
                       for i,clip in enumerate(clips,1))
            or not all(record["exact_gpu_scope"] and record["terminated"] and record["customer_charge_usd"]==0
                       for record in (opening,take))):
        raise ValueError("Check original media, handoffs, completion and scope.")
    anchors = []
    for index,name in ((0,"first"), (4,"managed81"), (7,"long")):
        record = json.loads((root/name/"run.json").read_bytes())
        work = record["workload"]
        if (digest(root/name/"last.png")!=work["sha256"]["last.png"]
                or not record["terminated"] or not record["exact_gpu_scope"]):
            raise ValueError("Check all three source frames.")
        anchors.append(dict(start_frame=index*49, start_seconds=index*49/24,
            model=record["model_id"],gpu=record["gpu_model"],count=record["gpu_count"],
            cache=record["cache_revisions"],image_digest=record["registry_digest"],
            **{k:work[k] for k in ("native","frames","fps","prompt","negative_prompt","seed","steps","sha256","job_seconds")}))
    if [i for i,c in enumerate(clips) if c["input"]=="upload"]!=[0,4,7]:
        raise ValueError("Unexpected edit points.")
    intervals = [r for r in budget["closed_intervals"] if r["suite"].startswith("phase242-film")
                 or r["suite"] in ("phase242-opening","phase242-managed81","phase242-continue")]
    if len(intervals)!=9 or sum(r["evidence_retained"] for r in intervals)!=8:
        raise ValueError("Reconcile all demonstration and source intervals first.")
    def cost(rows):
        return float(round(sum(Decimal(str(e["ready_seconds"]))*Decimal(str(e["rate_usd"]))/3600 for e in rows),6))
    used = [entry for entry in intervals if entry["suite"] in ("phase242-film-master","phase242-opening","phase242-managed81")]
    result = {
        "title":"First Light — Created with Coresome",
        "production_path":"Managed Creator Studio project, save, generate, assemble and export on production hardware. Internal qualification identity using pinned SSH. Signed-in dashboard acceptance is outstanding.",
        "published_to_linkedin":False, "visual_review":review, "sha256":digest(film/"master.mp4"),
        "references":anchors,
        "edit":"Three related views. Each starts from the native final frame of a separately reviewed T2V clip. Seven joins use the previous TI2V final frame. The two cuts occur at frames 196 and 343.",
        "model":take["model_id"],"gpus":"1 × RTX 4090","image_digest":take["registry_digest"],
        "cache":take["cache_revisions"],"driver_versions":take["gpu_driver_versions"],
        "processing":"Three groups of 4, 3 and 3 conditioned 49-frame passes. Native 832×480, 832×468 center crop, upscaled to 1920×1080 at native 24 fps. No loop, interpolation, narration, subtitles or slow motion.",
        "generation_seconds":round(sum(row["job_seconds"] for row in clips),3),
        "generation_seconds_including_reference":round(sum(a["job_seconds"] for a in anchors)+sum(row["job_seconds"] for row in clips),3),
        "film_and_reference_ready_seconds":round(sum(i["ready_seconds"] for i in used),6),
        "film_and_reference_ready_usd":cost(used),
        "all_demo_attempts_ready_seconds":round(sum(i["ready_seconds"] for i in intervals),6),
        "all_demo_attempts_ready_usd":cost(intervals),
        "other_runs":"All-attempts total includes the interrupted I2V render with unknown generation time, both conditioning samples and two rejected TI2V versions with visible artifacts. The three source jobs also supported qualification and are counted once in the phase total.",
        "ready_intervals":intervals, "actual_charge_usd":0,"payments":0,
        "workload":movie,"decode_checks":checks,
    }
    directory.mkdir(exist_ok=True,parents=True)
    name = directory / "First-Light-Created-with-Coresome"
    with name.with_suffix(".mp4").open("xb") as target, (film/"master.mp4").open("rb") as original:
        shutil.copyfileobj(original,target)
    assert digest(name.with_suffix(".mp4")) == result["sha256"]
    with name.with_suffix(".json").open("x") as target:
        json.dump(result,target,indent=2,ensure_ascii=False)
        target.write("\n")


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("budget",type=Path)
    parser.add_argument("delivery",type=Path)
    parser.add_argument("--review",required=True)
    args=parser.parse_args()
    assemble(args.root,json.loads(args.budget.read_bytes()),args.delivery,args.review)
