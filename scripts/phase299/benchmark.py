"""Publish allowlisted, matched timing, decoding and continuation observations from closed experiments."""
import argparse
import json
from pathlib import Path
from statistics import median

from scripts.phase299.measure import direct
from scripts.phase299.trials import HOSTS


def reuse(takes,devices,wall_s):
    """Separate load-call savings from time spent on a longer second render."""
    if len(takes)!=devices*2:
        raise ValueError("Check session width")
    lanes=[]
    cold=[]
    warm=[]
    for n in range(devices):
        pair=[s for s in takes if s["lane"]==n]
        if len(pair)!=2 or [s["warm"] for s in pair]!=[False,True]:
            raise ValueError("Check cold/warm order")
        spans=[]
        for shot,group in zip(pair,(cold,warm),strict=True):
            timings=shot["preparation"]
            load=sum(timings[k] for k in ("vae_load_s","diffusion_load_s"))
            if not (0<=load<=shot["prep_s"]<=shot["seconds"]<=wall_s):
                raise ValueError("Unordered stage clock")
            group.append((load,timings["text_s"],shot["prep_s"],shot["seconds"]))
            spans.append(shot["seconds"])
        if sum(spans)>wall_s+1:
            raise ValueError("Lane exceeded the batch clock")
        lanes.append(round(sum(spans),3))
    def summary(rows):
        return {k:round(median(v),6) for k,v in zip(
            ("model_calls_s","text_s","preparation_s","shot_s"), zip(*rows),strict=True)}
    return dict(cold_medians=summary(cold),warm_medians=summary(warm),lane_times_s=lanes,
                accounted_lane_fraction=round(sum(lanes)/(devices*wall_s),5),
                earliest_to_last_finish_s=round(max(lanes)-min(lanes),3))


def rows(root, private):
    results={}
    for file in sorted(root.glob("rig*/trial.json")):
        name=file.parent.name
        r=json.loads(file.read_bytes())
        if not r.get("closed_intervals"):
            raise ValueError(f"{name} is still open")
        n,rate=HOSTS[r["rig"]]
        if (len(r["batches"])!=1 or r["count"]!=n or r["closed_intervals"]!=1
            or not r["mining_restored"] or not r["storage_released"] or r["unaffected_miners"]!=
                {"rig1":3,"rig2":1,"rig4":0}[r["rig"]]):
            raise ValueError(f"Check receipt for {name}")
        batch=r["batches"][0]
        ready=r["ready_seconds"]
        witness=json.loads((private/(name+"-measure.json")).read_bytes())
        continuity=json.loads((private/(name+"-joins.json")).read_bytes()) if r["mode"] in ("extend","session") else {}
        takes={}
        for i,s in enumerate(batch["shots"]):
            key=s["output"]
            lane=s.get("lane",i)
            if "error" in s:
                takes[key]={k:s[k] for k in ("error","oom","skipped") if k in s}
                continue
            if (direct(r,s)!=witness[key]["interval"] or witness[key]["motion"]["sha256"]!=s["sha256"]
                    or witness[key]["gpu"]!=batch["boards"][lane]):
                raise ValueError(f"Unmatched decode {name}/{key}")
            take={k:s[k] for k in ("target","latent","decoded_shape","native_fps","seed","steps","shift_used",
                "sampler","scheduler","guidance","prep_s","sample_s","seconds","stage_peak","preparation","warm",
                "context_frames","source","sha256","decoded","tiles","stream_weights","torch_peak_bytes","prompt")
                if k in s}
            take.update(lane=lane,delivery=witness[key]["interval"],device_sample=witness[key]["gpu"])
            take["motion"]={k:v for k,v in witness[key]["motion"].items() if k not in ("windows","sha256")}
            take["decode"]=witness[key]["decode"]
            if s.get("context_frames"):
                take["join"]=continuity[key]
            if "control" in witness[key]:
                old=witness[key]["control"]
                def summary(d):
                    return dict(median_ratio=round(median(x["ratio_to_local"] for x in d["joins"]),4),
                                max_step=d["max_step"],duplicates=len(d["exact_y_duplicates"]))
                take["decoder_pair"]=dict(original=summary(old["decode"]),overlap=summary(take["decode"]),
                                          original_sha256=old["motion"]["sha256"])
            takes[key]=take
        good=[v for v in takes.values() if "error" not in v]
        wall=batch["wall_s"]
        results[name]=dict(configuration=n,mode=r["mode"],ready_s=round(ready,4),hourly_usd=float(rate),
            internal_usd=round(ready*float(rate)/3600,8),batch_wall_s=round(wall,4),
            host_peak_gib=round(batch["peak_cgroup_bytes"]/2**30,3),samples=batch["samples"],
            peak_per_device_mib=max(v["peak_mib"] for v in batch["boards"]),
            finished=len(good),failed=len(takes)-len(good),
            delivered_seconds=sum(t["delivery"][1]-t["delivery"][0] for t in good)/24,
            completed_per_ready_hour=round(len(good)*3600/ready,3),takes=takes)
        if r["mode"]=="session" and len(good)==len(takes):
            results[name]["reuse"]=reuse(good,n,wall)
    return results


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("root","private","out"):
        p.add_argument(key,type=Path)
    args=p.parse_args()
    stats=rows(args.root,args.private)
    args.out.write_text(json.dumps(stats,indent=2,allow_nan=False)+"\n")
    for run,row in stats.items():
        print(run,row["finished"],row["failed"],row["ready_s"],row["internal_usd"],row["completed_per_ready_hour"])
