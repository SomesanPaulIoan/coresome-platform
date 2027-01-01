"""Reconcile private experiment topology, custody, usage and outcomes. Never award creative acceptance."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import math

from scripts.phase2912.quality import digest
from scripts.phase297.measure import charged
from scripts.phase298.reconcile import account
from scripts.phase29audit.cases import read
from scripts.phase29audit.trials import PRO,PREFIX


def execution(d):
    count=d["count"]
    setup=d.get("setup",{})
    active=[*d.get("batches",[])]
    if setup:
        active.append(setup)
    peaks=[max(b["boards"][i]["peak_mib"] for b in active) for i in range(count)] if active else None
    caps=[max(b["boards"][i]["peak_c"] for b in active) for i in range(count)] if active else None
    result=dict(mode=d["mode"],reserved=count,devices=d["models"],ready_s=d["ready_seconds"],
                equivalent_usd=charged(d),exact=d.get("exact_devices"),peak_mib=peaks,peak_c=caps,
                memory_peak_bytes=max([s["peak_cgroup_bytes"] for s in active]+[d.get("partial",{}).get("peak_cgroup_bytes",0)]) or None,
                recovered=d["mining_restored"] and d["storage_released"],guard=d.get("guard"),
                unaffected=d["unaffected_miners"],accepted=None,accepted_seconds=None,usd_per_accepted_second=None,
                challenge_cost_includes_all_ready_time=True)
    for k in ("downloads","transfer","checkpoint","vae","input_sha256","partial","request","requests","phase",
              "stages","execution","segments","cause","trace","frames","sample_s","fault","inputs",
              "anchor_sha256","volume_sha256","delivery","memory_events","retake"):
        if k in d:
            result[k]=d[k]
    result["observations"]=[{"seconds":s["wall_s"],"samples":s["samples"],"boards":s["boards"]} for s in active]
    if not d["closed_intervals"] or not d.get("exact_devices") or d.get("fault") or d.get("guard"):
        result.update(status="No Ready" if not d["closed_intervals"] else "Incomplete")
        return result
    assert len(set(d["devices"]))==count and len(d["models"])==1
    assert len(set(d["models"]))==1 and d["models"][0].endswith("4090" if d["rig"]=="rig2" else "5080")
    assert result["recovered"] and d["closed_intervals"]==1 and count in (1,PRO[d["rig"]])
    if d["mode"] in ("expert","aperture"):
        assert set(d["stages"])=={"high","low"} and d["phase"]=="returned"
        assert set(d["artifacts"])=={d["request"]["output"]}
        evaluations=0
        calls=[0]*count
        for key,stage in d["stages"].items():
            assert all((t>=900)==(key=="high") for t,sec in stage["evaluations"])
            assert len(stage["block_calls"])==count and min(stage["block_calls"])>0
            assert sum(stage["block_calls"])==40*len(stage["evaluations"])
            calls=[x+y for x,y in zip(calls,stage["block_calls"],strict=True)]
            if "order" in stage:
                assert stage["block_calls"]==[stage["order"].count(i)*len(stage["evaluations"]) for i in range(count)]
            evaluations+=len(stage["evaluations"])
        result.update(devices_per_sample=count,layout="contiguous sequential transformer shards with host transfers",
                      block_calls=calls,evaluations=evaluations,
                      trajectory_count=1,delivered=1,sample_s=d["sample_s"])
    elif d["mode"] in ("longcat","horizon","retake"):
        assert d["phase"]=="returned" and d["artifacts"] and len(d["execution"])==2
        inherited=2 if d["mode"]=="retake" else 0
        steps=sum(s["steps"] for s in d["requests"][inherited:])
        calls=[0]*count
        for tower in d["execution"]:
            assert tower["blocks"]==[tower["order"].count(i)*steps for i in range(count)]
            calls=[x+y for x,y in zip(tower["blocks"],calls,strict=True)]
        assert all(calls) and sum(calls)==steps*48*2
        result.update(devices_per_sample=count,layout="concurrent guidance branches on layer shards",
                      block_calls=calls,evaluations=steps*2,trajectory_count=len(d["requests"]),
                      delivered=len(d["artifacts"]),sample_s=sum(sum(s["step_s"]) for s in d["segments"]))
        if d["mode"] in ("horizon","retake"):
            assert len(d["segments"])==6 and set(d["artifacts"])=={"scene.mp4",*(f"latent{i}.npz" for i in range(inherited,6))}
            assert [len(s["step_s"]) for s in d["segments"]]==[0]*inherited+[50]*(6-inherited)
            assert d["delivery"]["target"]==[1280,720,450]
            result.update(trajectory_count=1,delivered=1,sampled_windows=6-inherited,inherited_windows=inherited)
    else:
        takes=[x for b in d.get("batches",[]) for x in b["shots"]]
        split=[s for s in takes if "branch" in s]
        faults=[s["output"] for s in takes if s.get("error")]
        logical=[s for s in takes if s.get("branch")!=1]
        complete=[s for s in logical if not s.get("error") and not ("branch" in s and any(v.get("error") for v in split))]
        result.update(devices_per_sample=1,layout="independent workers",trajectory_count=len(logical),delivered=len(complete),
                      failed_or_skipped=faults,sample_seconds=[x.get("sample_s") for x in logical])
        if d["mode"]=="memory":
            finished=sum(sum(s["lane"]==i for s in complete)==6 for i in range(count))
            result.update(trajectory_count=count,delivered=finished,scheduled_windows=6*count,
                          returned_windows=len(complete))
            if finished<count and not faults:
                raise ValueError("Missing window receipts")
        if split:
            assert {s["branch"] for s in split}=={0,1} and len(split)==2
            result.update(layout="independent workers plus one paired CFG sample",paired_devices=2)
            if all("error" not in s for s in split):
                x,y=[i["execution"] for i in split]
                assert x["transactions"]==y["transactions"]>0 and x["last_input"]==y["last_input"]
                result.update(matched_transactions=x["transactions"],paired_outputs_equal=split[0]["sha256"]==split[1]["sha256"])
    result["status"]="Returned" if not result.get("failed_or_skipped") else "Partial"
    return result


def summarize(path):
    d=read(path)
    if d["billing_group"]!=PREFIX or d["rig"]!=path.parent.name.partition("-")[0]:
        raise ValueError("Unexpected group")
    for f,sha in d.get("artifacts",{}).items():
        if Path(f).name!=f or digest(path.parent/f)!=sha:
            raise ValueError("Broken artifact link")
    r=execution(d)
    f=path.with_name("telemetry.jsonl")
    if f.exists():
        records=[json.loads(line) for line in f.read_text().splitlines()]
        metrics=[v for record in records for v in record["counters"]]
        assert all(len(s["boards"])==d["count"] for s in records)
        r["sampler"]=dict(polls=len(records),sha256=digest(f),counter_count=len(metrics),
            peak_memory_mb=max((x["memory_mb"] for x in metrics),default=None),
            peak_disk_bytes=max((x["storage_used_bytes"] for x in metrics),default=None))
    return r


def close(root,target,tranche,long_scene=False):
    limit=Decimal("11.00")*tranche+(Decimal("22.00") if long_scene else 0)
    readings={p.parent.name:summarize(p) for p in sorted(root.glob("rig*/trial.json"))}
    scenes={k:r for k,r in readings.items() if r["mode"] in ("horizon","retake")}
    assert set(scenes)<={rig+"-horizon" for rig in PRO}|{"rig2-retake"} and bool(scenes)==long_scene
    if "rig2-retake" in scenes:
        assert set(scenes)=={"rig2-horizon","rig4-horizon","rig2-retake"}
    spent=sum(r["equivalent_usd"] for r in scenes.values())
    assert spent<=22 and sum(r["equivalent_usd"] for r in readings.values())-spent<=11*tranche
    ledger=account(root,root/"before.json",prefix=PREFIX,opening=limit)
    assert set(ledger["runs"])==set(readings)
    total=sum(item["equivalent_usd"] for item in readings.values())
    assert math.isclose(total,float(ledger["internal_usd"]),abs_tol=1.e-6)
    assert ledger["fleet"]["all_mining"]
    for file,obj in [("accounting.json",ledger),("measurements.json",readings)]:
        path=target/file
        path.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n")
    print("Reconciled",len(readings),ledger["closed_board_intervals"],ledger["internal_usd"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--close",type=Path)
    p.add_argument("--tranche",type=int,choices=(1,2),default=1)
    p.add_argument("--long-scene",action="store_true")
    args=p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    if args.close:
        close(args.root,args.close,args.tranche,args.long_scene)
    else:
        for path in sorted(args.root.glob("rig*/trial.json")):
            if "closed_intervals" not in read(path):
                print(path.parent.name,"open or not reconciled")
                continue
            r=summarize(path)
            print(path.parent.name,r["status"],round(r["equivalent_usd"],6),r["peak_c"],r.get("block_calls"))
