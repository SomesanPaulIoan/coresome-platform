"""Read-only, bounded sampling of internal qualification rentals only."""
import argparse
import hashlib
import json
from pathlib import Path
import time

from scripts.phase298.trials import Bridge
from scripts.phase29audit.trials import PREFIX


def sample(b,d,known,prefix=PREFIX):
    status,v=b.request("GET","/api/v1/overview")
    if status!=200:
        raise RuntimeError("Overview unavailable")
    rig=d["rig"]
    gpus={hashlib.sha256(g["uuid"].encode()).hexdigest()[:16]:g for g in v["gpus"] if g["host_id"]==rig}
    assert len(set(d["devices"]))==d["count"]
    selected=[gpus[k] for k in d["devices"]]
    if prefix not in (PREFIX,"video30hd-","video30profile-","longcat-dual-","video30parity-"):
        raise ValueError("Unrecognized study")
    active=[i for i in v["instances"] if i["host_id"]==rig and i["name"].startswith(prefix+rig+"-")
            and i["status"]=="READY" and all(g.get("instance_id")==i["id"] for g in selected)]
    if not active:
        return None
    inst,=active
    assert inst["gpu_count"]==d["count"]
    if known is not None and known!=inst["id"]:
        return None
    status,detail=b.request("GET","/api/v1/instances/"+inst["id"]+"/metrics")
    if status!=200:
        raise RuntimeError("Counters unavailable")
    fields=("collected_at","cpu_percent","memory_mb","storage_used_bytes")
    counters=[{k:m[k] for k in fields} for m in detail["metrics"] if m["running"]]
    return inst["id"],counters,dict(time=time.time(),boards=[{k:g.get(k) for k in
            ("temperature_c","vram_used_mb","power_draw_w","power_limit_w")} for g in selected])


def watch(folder,samples):
    src=folder/"trial.json"
    d=json.loads(src.read_bytes())
    prefix=d.get("billing_group")
    if prefix not in (PREFIX,"video30hd-","video30profile-","longcat-dual-","video30parity-") or not folder.name.startswith(d["rig"]+"-") or d.get("mining_restored"):
        raise ValueError("Require active trial")
    out=folder/"telemetry.jsonl"
    prev=0
    known=None
    with out.open("x") as stream:
        for i in range(samples):
            b=Bridge()
            try:
                result=sample(b,d,known,prefix)
            finally:
                b.close()
            if result is None:
                break
            known,ms,row=result
            row["counters"]=sorted([m for m in ms if m["collected_at"]>prev],key=lambda m:m["collected_at"])
            if row["counters"]:
                prev=row["counters"][-1]["collected_at"]
            print(json.dumps(row),file=stream,flush=True)
            print(i,[(g["temperature_c"],g["vram_used_mb"]) for g in row["boards"]],flush=True)
            time.sleep(42)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--samples",default=245,type=int)
    args=p.parse_args()
    watch(args.folder,args.samples)
