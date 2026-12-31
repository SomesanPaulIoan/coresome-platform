"""Recompute the evidence packet from private, checksum-verified trial files using PyAV."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from coresome.creator_media import ShotReview

# Engineering comparison at the rates recorded in PHASE_25_CREATIVE_WORKSPACE_MATRIX.md.
# Never use this offline estimate in a quote, a deployment or a customer invoice.
RATES = {"RTX 4080":.18, "RTX 4080 SUPER":.20, "RTX 4090":.35, "RTX 5080":.27}


def verify(path, receipt):
    import av
    with path.open("rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==receipt["sha256"]
    width,height,count = receipt.get("target") or [receipt[k] for k in ("width","height","frames")]
    review = ShotReview()
    with av.open(str(path)) as clip:
        assert clip.streams.video[0].average_rate==receipt["fps"]
        for n,frame in enumerate(clip.decode(video=0)):
            assert (frame.width,frame.height,frame.pts*frame.time_base*receipt["fps"])==(width,height,n)
            review.observe(frame)
    assert review.frames==count
    return review.warnings(receipt["fps"]) if "target" in receipt else []


def collect(path, inventory):
    run = json.loads(path.read_bytes())
    count = run["count"]
    assert run["mining_restored"] and run["storage_released"] and run["closed_intervals"]==1
    assert len(set(run["devices"]))==count
    models = [inventory[k]["gpu"].removeprefix("NVIDIA GeForce ") for k in run["devices"]]
    rate = round(sum(RATES[k] for k in models),2)
    result = dict(name=path.parent.name, rig=run["rig"], boards=models, mode=run["mode"],
                  ready_s=run["ready_seconds"], rate_usd=rate, cost_usd=rate*run["ready_seconds"]/3600)
    if not run.get("exact_devices"):
        status = "frame-rate conversion failed" if path.parent.name=="rig4-clock-conversion" else "interrupted before collection"
        return dict(result, status=status)
    shots = [job for batch in run["batches"] for job in batch["shots"]]
    warnings = {}
    for item in shots:
        if item.get("error"):
            continue
        issues = verify(path.parent/item["output"],item)
        if issues:
            warnings[item["output"]]=issues
    for name, movie in run.get("films",{}).items():
        verify(path.parent/name,movie)
    if run["mode"]=="post":
        import av
        with av.open(str(Path(__file__).resolve().parents[2]/"docs/evidence/phase21-2/wan-a14b-managed.mp4")) as source:
            track = source.streams.video[0]
            movie = run["films"]["detail-4x.mp4"]
            matched = (track.average_rate == movie["fps"] and track.frames == movie["frames"]
                       and track.duration * track.time_base == movie["duration_seconds"])
            if not matched:
                if path.parent.name != "rig4-detail" or run.get("source_clock"):
                    raise ValueError("Neural enlargement changed source timing")
                warnings["detail-4x.mp4"] = ["Rejected. The original 16 fps was encoded at 24 fps."]
            result["source_clock_matched"] = matched
    measurements = run["batches"] or [run["delivery"]]
    wall = sum(x["wall_s"] for x in measurements)
    lanes = [b for x in measurements for b in x["boards"]]
    n = sum(x["samples"]*len(x["boards"]) for x in measurements)
    result.update(status="rejected timing" if result.get("source_clock_matched") is False else "measured", attempted=len(shots), decoded=sum("sha256" in s for s in shots),
                  render_s=wall, peak_board_mib=max(r["peak_mib"] for r in lanes),
                  raw_util=sum(x["samples"]*sum(r["mean_driver_util"] for r in x["boards"]) for x in measurements)/n,
                  peak_cgroup_gib=max(x["peak_cgroup_bytes"] for x in measurements)/1024**3,
                  pcie_ms=statistics.median(r["roundtrip_ms"] for r in run["transfer"]),
                  max_c=max(r["peak_c"] for r in lanes), detail_fps=run["detail"]["fps"], review=warnings,
                  films={name:dict(wall_s=movie["elapsed_s"],estimate_usd=rate*movie["elapsed_s"]/3600)
                         for name,movie in run.get("films",{}).items()})
    return result


def compare(entries, left, right):
    def inputs(path):
        data = entries[path]
        return (data["input_sha256"], data["pins"],
                [{k:s[k] for k in ("output","target","seed","steps","source","prompt")}
                 for b in data["batches"] for s in b["shots"]])
    assert inputs(left)==inputs(right), (left,right)
    if right != "rig4-5":  # The second 5080 host used the subsequent film-capable harness.
        assert entries[left]["probe_sha256"]==entries[right]["probe_sha256"]


def report(root, baseline, dest):
    inventory=json.loads(baseline.read_bytes())["boards"]
    runs = {}
    summary = []
    for path in sorted(root.glob("rig*/trial.json")):
        name = path.parent.name
        runs[name]=json.loads(path.read_bytes())
        summary.append(collect(path,inventory))
    for a,b in (("rig2-4","rig3-5"),("rig2-4","rig4-5"),("rig2-film","rig3-film"),("rig2-edit","rig3-edit")):
        compare(runs,a,b)
    total = sum(r["cost_usd"] for r in summary)
    gpu_seconds = sum(r["ready_s"]*len(r["boards"]) for r in summary)
    assert total<=gpu_seconds*.35/3600<=3.49676915
    dest.mkdir(exist_ok=True,parents=True)
    (dest/"runs.json").write_text(json.dumps(runs,indent=2)+"\n")
    receipt = dict(ready_estimate_usd=total, conservative_usd=gpu_seconds*.35/3600,
                   attempted_takes=sum(r.get("attempted",0) for r in summary),
                   decoded_takes=sum(r.get("decoded",0) for r in summary),
                   verified_masters=sum(len(r.get("films",{})) for r in summary),
                   runs=summary)
    (dest/"measurements.json").write_text(json.dumps(receipt,indent=2)+"\n")
    print({k:v for k,v in receipt.items() if k!="runs"})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("root","baseline","dest"):
        parser.add_argument(key,type=Path)
    args=parser.parse_args()
    if not __debug__:
        parser.error("Assertions required")
    report(**vars(args))
