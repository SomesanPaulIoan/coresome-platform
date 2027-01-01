"""Summarize physical isolated operations without treating the work as video generation."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from statistics import median

from scripts.phase30profile.launch import OUT,Profile,RATE


def timing(rows):
    if len(rows)<3 or not all(0<r["ms"] and r["allocated"]>=r["base"] for r in rows):
        raise ValueError("Incomplete CUDA series")
    return dict(first_ms=rows[0]["ms"],warm_median_ms=median(r["ms"] for r in rows[1:]),
                ms=[r["ms"] for r in rows],wall_ms=[r["wall_ms"] for r in rows],
                peak_allocated_bytes=max(r["allocated"] for r in rows),
                peak_reserved_bytes=max(r["reserved"] for r in rows))


def verify(rig,n):
    raw=(OUT/f"{rig}-{n}-kernels/trial.json").read_bytes()
    d=json.loads(raw)
    c=Profile(rig,n,"kernels")
    expected={k:hashlib.sha256(v).hexdigest() for k,v in c.files.items()}
    if (d.get("fault") or d["guard"] or d["rig"]!=rig or d["count"]!=n or d["mode"]!="kernels"
            or d["input_sha256"]!=expected or d["probe_sha256"]!=c.digest or not d["exact_devices"]
            or d["phase"]!="returned" or d["setup"]["complete"]!=n or d["closed_intervals"]!=1
            or not d["mining_restored"] or not d["storage_released"] or d["ready_seconds"]<=0):
        raise ValueError("Inconsistent component trial")
    out={k:d[k] for k in ("torch","cuda","setup","scope","transfer","ready_seconds","closed_intervals",
                           "mining_restored","storage_released","unaffected_miners","input_sha256",
                           "probe_sha256","manifest","rig","count","memory_events","guard")}
    out.update(sha256=hashlib.sha256(raw).hexdigest(),rental_equivalent_usd=str(
        Decimal(str(d["ready_seconds"]))*n*RATE[rig]/3600),boards=[])
    if [b["slot"] for b in d["components"]]!=list(range(n)):
        raise ValueError("Slot mismatch")
    for board in d["components"]:
        slot={k:board[k] for k in ("slot","board","sm")}
        out["boards"].append(slot)
        slot.update(mm=[],attention=[])
        if [p["width"] for p in board["projection"]]!=[4096,5120]:
            raise ValueError("Missing dimension")
        for p in board["projection"]:
            if p.get("operands")!=["torch.float8_e4m3fn"]*2 or p["output"]!="torch.float32":
                raise ValueError("Missing FP8 operand evidence")
            slot["mm"].append({k:timing(v) if k in
                ("bf16","dequant_then_bf16","scaled_mm_including_pack","scaled_mm_only") else v for k,v in p.items()})
        for p in board["attention"]:
            if (p["queries"]!=3072 or p["frames"] not in (17,77)
                    or p["tokens"]!=8160*((p["frames"]-1)//4+1) or p["heads"]*128!=p["width"]):
                raise ValueError("Unexpected attention dimensions")
            slot["attention"].append({k:dict(v,times=timing(v["times"])) if isinstance(v,dict) and
                                      "times" in v else v for k,v in p.items()})
    return out


if __name__=="__main__":
    result=[verify("rig2",2),verify("rig3",3)]
    for trial in result:
        print(trial["rig"],trial["ready_seconds"],trial["rental_equivalent_usd"])
        for j in range(2):
            print([round(median(b["mm"][j][k]["warm_median_ms"] for b in trial["boards"]),4)
                   for k in ("bf16","scaled_mm_only","scaled_mm_including_pack","dequant_then_bf16")])
    Path("docs/evidence/phase30/matrix.json").write_text(json.dumps(result,indent=2)+"\n")
