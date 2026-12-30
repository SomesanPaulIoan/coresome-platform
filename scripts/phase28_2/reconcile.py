"""Reconcile the signed browser receipts, per-account balances and closed controller intervals."""
from decimal import Decimal
import json
from pathlib import Path
import sys
from scripts.phase28_1.reconcile import RATES,sha,TRIALS


def reconcile(folder):
    def read(name):
        return json.loads((folder/(name+".json")).read_bytes(),parse_float=Decimal)
    prior=Decimal(json.loads((TRIALS/"operations.json").read_bytes())["remaining_usd"])
    ledger=read("ledger-final")
    usage=read("usage-final")
    charges={}
    for a,b in zip(read("budget"),read("budget-final"),strict=True):
        assert a["owner"]==b["owner"] and a["approval_verified"] and b["approval_verified"]
        assert a["unclosed"]==b["unclosed"]==a["open_usage"]==b["open_usage"]==0
        paid=sum(r["cost_usd"] or 0 for r in ledger if r["qa"].lower()==a["owner"])
        assert paid==a["balance"]-b["balance"]
        charges[a["owner"]]=paid
    total=sum(charges.values())
    assert set(charges)=={"a","b"} and 0<total<prior
    assert len(usage)==len({r["started_at"] for r in usage})
    for row in ledger:
        assert row["status"]=="TERMINATED"
        if not row["cost_usd"]:
            # The ledger also carries zero-charge storage components.
            if row["started_at"] is not None:
                assert row["billed"]==1 and row["stopped_at"] is not None
            continue
        assert row["billed"]==1
        interval,=[r for r in usage if r["started_at"]==row["started_at"]]
        assert interval["instance_status"]=="TERMINATED" and "charged" not in interval
        gpu,=interval["gpu_models"]
        assert [gpu]==json.loads(row["gpu_models_json"])
        assert interval["stopped_at"]==row["stopped_at"]
        elapsed=interval["billable_seconds"]
        assert abs(interval["stopped_at"]-interval["started_at"]-elapsed)<Decimal("0.0001")
        rate=Decimal(str(RATES[gpu.removeprefix("NVIDIA GeForce ")]))
        assert abs(rate*elapsed/3600-row["cost_usd"])<Decimal("0.0000001")
        interval.update(charged=row["cost_usd"],hourly_usd=rate)
    assert sum(r["charged"] for r in usage)==total
    runs={}
    for path in folder.glob("*/receipt.json"):
        d=json.loads(path.read_bytes(),parse_float=Decimal)
        if not d.get("production") or not d.get("launches"):
            continue
        assert d["logout"] and d["signed"] and d["decision"]==202 and d["launches"]==1
        separate=d.get("reconcile_required",False)
        if separate:
            assert d.get("failed_stage") and path.parent.name in ("tour","masters")
            recovery=read(path.parent.name+"/verified-close")
            assert recovery["all_closed"] and recovery["closed_intervals"]==1
            assert any(r["charged"]==recovery["internal_credit_delta_usd"] and
                       r["gpu_models"]==["NVIDIA GeForce RTX "+d["gpu"]] for r in usage)
            d.update(recovery)
        assert d["final_state"]=="TERMINATED" and not d["open_usage_usd"]
        assert d["rate"]==Decimal(str(RATES["RTX "+d["gpu"]]))==d["package"]["price"]
        for file in d["files"]:
            p=path.parent/file["name"]
            assert p.parent==path.parent and p.stat().st_size==file["bytes"] and sha(p)==file["sha256"]
        runs[path.parent.name]=dict(gpu=d["gpu"],internal_usd=d["internal_credit_delta_usd"],
                                    interrupted=d.get("failed_stage"),separate_close=separate,stop_start=d.get("recovered",False))
    assert sum(v["internal_usd"] for v in runs.values())==total
    assert len(usage)==sum(1+v["stop_start"] for v in runs.values())
    return dict(opening_usd=prior,internal_usd=total,remaining_usd=prior-total,customer_funds_usd=0,
                ready_seconds=sum(r["billable_seconds"] for r in usage),sessions=runs,intervals=usage)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(reconcile(Path(sys.argv[1])),indent=2,default=str))
