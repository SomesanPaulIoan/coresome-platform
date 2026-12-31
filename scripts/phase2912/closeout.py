"""Private read-only accounting. Match every interval and keep transport failures visible."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import math
from statistics import median

from scripts.phase2912.quality import digest
from scripts.phase2912.trials import PREFIX
from scripts.phase297.measure import charged, rate
from scripts.phase298.reconcile import account

CAP=Decimal("10.74")
INTERRUPTED={"rig2-director","rig4-coverage","rig3-vace"}


def save(path,data):
    path.write_text(json.dumps(data,indent=2,allow_nan=False)+"\n")


def measure(root):
    """Pure local part. The authoritative account check below remains mandatory."""
    runs={}
    for path in sorted(root.glob("rig*/trial.json")):
        name=path.parent.name
        r=json.loads(path.read_bytes())
        assert r["billing_group"]==PREFIX and r["rig"]==name.partition("-")[0]
        if "closed_intervals" not in r:
            raise ValueError(f"{name} still needs a release receipt")
        assert r["closed_intervals"] in (0,1) and not r.get("guard")
        cost=charged(r)
        jobs=[s for b in r.get("batches",[]) for s in b["shots"]]
        for filename,sha in r.get("artifacts",{}).items():
            assert Path(filename).name==filename and digest(path.parent/filename)==sha
        if not r["closed_intervals"]:
            outcome="No Ready interval"
        elif not r.get("exact_devices"):
            assert name in INTERRUPTED
            outcome="Interrupted before return"
        elif r.get("fault"):
            outcome=f'{r.get("phase","setup")} · {r.get("transfer_failure") or r["fault"]}'
        elif any(s.get("error") for s in jobs):
            outcome="Worker error"
        elif r.get("neighbor_unchanged") is False:
            outcome="Takes returned, neighbour ended"
        else:
            assert r["artifacts"]
            outcome="Returned"
        segments=([r["setup"]] if r.get("setup") else [])+r.get("batches",[])
        boards=[g for seg in segments for g in seg["boards"]]
        def peak(field):
            return max((b[field] for b in boards),default=None)
        samples={}
        for warm in (False,True):
            subset=[j for j in jobs if j.get("warm") is warm and not j.get("error")]
            if subset:
                samples["warm" if warm else "cold"]=dict(n=len(subset),medians_s={
                    x:round(median(j[x] for j in subset),4) for x in ("prep_s","sample_s","seconds")})
        duration=sum(s["wall_s"] for s in segments)
        n=sum(not j.get("error") for j in jobs)
        row=dict(model=r["models"][0].removeprefix("NVIDIA GeForce "),boards=r["count"],outcome=outcome,
            rate=round(rate(r),4),ready_s=round(r["ready_seconds"],6),usd=round(cost,10),closed=r["closed_intervals"],
            unaffected=r["unaffected_miners"],returned=n,job_slots=len(jobs),peak_mib=peak("peak_mib"),
            peak_c=peak("peak_c"),peak_w=peak("peak_w"),wall_s=round(duration,4) if segments else None,
            jobs_per_hour=round(n*3600/duration,3) if n and duration else None,
            measured_host_peak_bytes=max((s["peak_cgroup_bytes"] for s in segments),default=None),
            samples=samples,intervals=r["intervals"],telemetry=r.get("transfer"),adaptive_changes=r["adaptive_changes"])
        for k in ("decoding","phase","warmup_s","download_s","flagged","edits","neighbor_ready_during",
                  "neighbor_unchanged","coexistence_gate","reconciliation","failure","drafts","planning_s","boat_track"):
            if k in r:
                row[k]=r[k]
        if "decoding" in row and r.get("phase")=="done":
            steps=row["decoding"]
            row["speedup"]=[round(steps["serial"]["wall_s"]/steps[k]["wall_s"],4) for k in ("parallel","repeat")]
        runs[name]=row
    return runs


def finish(root,output):
    if not __debug__:
        raise ValueError("Enabled assertions required")
    runs=measure(root)
    result=account(root,root/"before.json",prefix=PREFIX,opening=CAP)
    assert runs.keys()==result["runs"].keys()
    assert math.isclose(sum(row["usd"] for row in runs.values()),float(result["internal_usd"]),abs_tol=1e-8)
    for name,row in runs.items():
        assert abs(float(result["runs"][name]["internal_usd"])-row["usd"])<1e-9
    by_host={k:sum(math.ceil(r["ready_s"]) for n,r in runs.items() if n.startswith(k+"-")) for k in ("rig1","rig2","rig3","rig4")}
    assert max(by_host.values())<=12000
    ledger=dict(attempts=len(runs),rounded_ready_seconds=by_host,internal_usd=result["internal_usd"],
        internal_limit_usd=str(CAP),remaining_usd=result["remaining_usd"],customer_debits=0,
        physical_cost_basis="Internal Ready intervals at existing GPU rates. No metered energy or lost-mining valuation.",
        completed_returns=sum(r["outcome"].startswith(("Returned","Takes returned")) for r in runs.values()),
        returned_slots=sum(r["returned"] for r in runs.values()),reported_slots=sum(r["job_slots"] for r in runs.values()),
        fleet={k:v for k,v in result["fleet"].items() if k not in ("before","after")},runs=runs)
    output.mkdir(exist_ok=True,parents=True)
    save(output/"accounting.json",ledger)
    save(output/"reconciliation.json",result["fleet"])
    save(output/"receipts.json",result["runs"])
    print({k:v for k,v in ledger.items() if k not in ("runs","fleet")})
    print({k:v for k,v in ledger["fleet"].items() if k not in ("fleet","independent_inspection_holds")})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    finish(**vars(p.parse_args()))
