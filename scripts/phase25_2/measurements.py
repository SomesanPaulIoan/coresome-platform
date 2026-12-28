"""Aggregate the read-only board and cgroup samples inside measured browser job windows."""
import argparse
import json
from pathlib import Path


def summarize(directory,mode,rig):
    def load(file):
        return json.loads((directory / file).read_bytes())
    def samples(suffix):
        with (directory / (mode+"-"+suffix+".jsonl")).open() as records:
            return [json.loads(row) for row in records]

    start=load("thermal-trial.json")[rig]
    end=load("thermal-after.json")[rig]
    ids=lambda snap:{b["index"]:b["board"] for b in snap["boards"]}
    if start["boot"]!=end["boot"] or ids(start)!=ids(end):
        raise ValueError("Board enumeration changed. Review the individual samples.")
    board=ids(end)
    run=load(mode+"/receipt.json")
    jobs=run["jobs"]
    if not run["signed"] or run["launches"]!=1 or run["final_state"]!="TERMINATED":
        raise ValueError("Review termination and quote.")
    gpu=samples("sample")
    ram=samples("ram")
    if any(v[2]!=320 for v in gpu):
        raise ValueError("Unexpected power ceiling.")
    def window(job):
        return [v for v in gpu if job["started"]<=v[0]<=job["finished"]]
    active=[v for j in jobs for v in window(j)]
    # Only summarize boards observed with a substantial allocation. Ownership
    # itself comes from scheduler claims and the host's UUID check, never nvidia-smi.
    active_ids=sorted({v[1] for v in active if v[5]>1500})
    if len(active_ids)!=run["count"]:
        raise ValueError("Check simultaneous activity before attributing the measurements.")
    def peaks(rows):
        result=[]
        for i in active_ids:
            values=[v for v in rows if v[1]==i]
            if not values:
                result.append(None)
                continue
            result.append(dict(board=board[i],samples=len(values),peak_mib=max(v[5] for v in values),
                max_c=max(v[4] for v in values),peak_draw_w=max(v[3] for v in values),
                hw_thermal_samples=sum(int(v[7]) for v in values),
                sw_thermal_samples=sum(int(v[8]) for v in values),brake_samples=sum(int(v[9]) for v in values)))
        return result
    return dict(mode=mode,gpu=run["gpu"],count=run["count"],host=rig,peaks=peaks(active),
                container_memory_peak_bytes=max(r[1] for r in ram),workspace_peak_used_bytes=max(r[2] for r in ram),
                jobs=[dict(file=j["file"],elapsed=j["elapsed_seconds"],readings=peaks(window(j))) for j in jobs])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory",type=Path)
    parser.add_argument("runs",nargs="+",help="Browser run name and rig separated by a slash")
    args=parser.parse_args()
    print(json.dumps([summarize(args.directory,*s.split("/")) for s in args.runs],indent=2))
