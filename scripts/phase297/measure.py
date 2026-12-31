"""Measure delivery and temporal anomalies. No automated pass/fail for aesthetics."""
from pathlib import Path
import argparse
import hashlib
import json
import math
import statistics

import av
import numpy as np


def inspect(path):
    with av.open(str(path)) as clip:
        stream=clip.streams.video[0]
        stream.codec_context.thread_count=2
        fps=stream.average_rate
        frames=[]
        for i,frame in enumerate(clip.decode(video=0)):
            if (frame.width,frame.height)!=(stream.width,stream.height) or frame.pts*frame.time_base*fps!=i:
                raise ValueError(f"{path.name}: inconsistent presentation")
            frames.append(frame.reformat(width=160,height=90,format="gray").to_ndarray())
        if len(frames)!=stream.frames or len(frames)<3:
            raise ValueError(f"{path.name}: incomplete stream")
        video=np.array(frames,dtype=np.float32)
        d=np.abs(np.diff(video,axis=0)).mean(axis=(1,2))
        brightness=video.mean(axis=(1,2))
        # Cursor positions for the reviewer. Deliberate cuts, glints and fast action also trigger these.
        return dict(width=stream.width,height=stream.height,fps=float(fps),frames=len(frames),
            seconds=round(float(len(frames)/fps),5),codec=stream.codec_context.name,
            mean_delta=round(float(d.mean()),4),median_delta=round(float(np.median(d)),4),
            max_delta=round(float(d.max()),4),max_at=int(d.argmax()+1),
            low_change_pairs=int((d<.05).sum()),first_last=round(float(np.abs(video[0]-video[-1]).mean()),4),
            max_brightness_jump=round(float(np.abs(np.diff(brightness)).max()),4),
            median_brightness_acceleration=round(float(np.median(np.abs(np.diff(brightness,n=2)))),4))


def rate(receipt):
    return {"NVIDIA GeForce RTX 4080 SUPER":.2,"NVIDIA GeForce RTX 4080":.18,
            "NVIDIA GeForce RTX 4090":.35,"NVIDIA GeForce RTX 5080":.27}[receipt["models"][0]]*receipt["count"]


def charged(receipt):
    intervals=receipt["intervals"]
    if not receipt["mining_restored"] or not receipt["storage_released"] or len(intervals)!=receipt["closed_intervals"]:
        raise ValueError("Unreconciled rental")
    for row in intervals:
        if row["count"]!=receipt["count"] or not math.isclose(row["seconds"],row["stopped_at"]-row["started_at"],abs_tol=.001):
            raise ValueError("Billing interval mismatch")
    seconds=sum(r["seconds"] for r in intervals)
    if not math.isclose(seconds,receipt["ready_seconds"],abs_tol=.001):
        raise ValueError("Ready seconds mismatch")
    return seconds*rate(receipt)/3600


def summarize(receipt):
    runs=([receipt["setup"]] if "setup" in receipt else [])+receipt.get("batches",[])
    wall=sum(b["wall_s"] for b in runs)
    summary=dict(ready_rate=rate(receipt),ready_estimate=round(charged(receipt),8),
        measured_stage_s=round(wall,4),stage_estimate=round(wall*rate(receipt)/3600,8))
    if not runs:
        summary.update(measured_stage_s=None,stage_estimate=None)
    successful=[job for row in receipt.get("batches",[]) for job in row["shots"] if "sample_s" in job]
    if successful:
        device_seconds=sum(job["sample_s"] for job in successful)
        summary.update(sampler_device_seconds=round(device_seconds,4),
            sampler_only_equivalent=round(device_seconds*rate(receipt)/receipt["count"]/3600,8))
    if runs:
        summary.update(peak_board_mib=max(g["peak_mib"] for b in runs for g in b["boards"]),
            peak_cgroup_gib=round(max(b["peak_cgroup_bytes"] for b in runs)/1024**3,3),
            peak_c=max(g["peak_c"] for b in runs for g in b["boards"]),
            mean_driver_util=round(sum(g["mean_driver_util"]*b["samples"] for b in runs for g in b["boards"])/
                                   (sum(b["samples"] for b in runs)*receipt["count"]),2),
            mean_pinned_roundtrip_ms=round(statistics.mean(g["roundtrip_ms"] for g in receipt["transfer"]),4))
    return summary


def collect(root):
    runs={}
    for path in sorted(root.glob("rig*/trial.json")):
        data=json.loads(path.read_bytes())
        summary=summarize(data)
        media={}
        for filename,digest in data.get("artifacts",{}).items():
            if Path(filename).name!=filename:
                raise ValueError("Invalid artifact")
            file=path.parent/filename
            if hashlib.sha256(file.read_bytes()).hexdigest()!=digest:
                raise ValueError("Artifact mismatch")
            if file.suffix==".mp4":
                media[filename]=inspect(file)
        runs[path.parent.name]=dict(summary=summary,media=media,receipt=data)
    total=sum(x["summary"]["ready_estimate"] for x in runs.values())
    if total+.78789>3.49676915:
        raise ValueError("Exceeded campaign allowance")
    costs={}
    for movie,source_runs in {
        "casa-marea":["rig2-cinema","rig2-cinema2","rig2-cinema3"],
        "ambre":[],"the-blue-bowl":[],"director":["rig1-auto"]
    }.items():
        delivery=json.loads((root/(movie+".json")).read_bytes())
        sources=set(source_runs+["rig1-score"])
        sample_equivalent=0.
        for clip,digest in delivery["inputs"].items():
            rental,stem=clip.split("/")
            sources.add(rental)
            data=runs[rental]["receipt"]
            assert data["artifacts"][stem+".mp4"]==digest
            shot=next(j for group in data["batches"] for j in group["shots"] if j["output"]==stem+".mp4")
            sample_equivalent+=shot["sample_s"]*rate(data)/data["count"]/3600
        actual=inspect(root/(movie+".mp4"))
        assert actual["frames"]==delivery["frames"] and actual["fps"]==24
        assert delivery["audio_seconds"]==actual["seconds"]
        costs[movie]=dict(delivery=delivery,media=actual,source_rentals=sorted(sources),
                          selected_video_sampler_only=round(sample_equivalent,8),
                          shared_full_ready_equivalent=round(sum(runs[x]["summary"]["ready_estimate"] for x in sources),8))
    return dict(ready_estimate=round(total,8),runs=runs,productions=costs)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    args.out.write_text(json.dumps(collect(args.root),indent=2)+"\n")
