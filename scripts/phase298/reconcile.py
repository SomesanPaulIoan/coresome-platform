"""Private read-only closeout. Match exact scheduler receipts before calculating internal usage."""
import argparse
from decimal import Decimal
import json
from pathlib import Path

from scripts.phase297.reconcile import audit
from scripts.phase297.measure import rate
from scripts.phase298.trials import Bridge, PREFIX


def account(root, before, *, prefix=PREFIX, opening=Decimal("0.431848863525639619388888889"), recovered=None):
    snapshot = audit(json.loads(before.read_bytes()), root, prefix=prefix, diagnose_inspection=True, recovered=recovered)
    bridge = Bridge()
    try:
        code, result = bridge.request("GET", "/api/v1/usage")
        assert code == 200
    finally:
        bridge.close()
    ledger = [i for i in result["intervals"] if i["name"].startswith(prefix)]
    files = sorted(root.glob("rig*/trial.json"))
    records = {f.parent.name:json.loads(f.read_bytes()) for f in files}
    assert sorted((r["started_at"], r["stopped_at"], r["gpu_count"], r["billable_seconds"]) for r in ledger) == sorted(
        (i["started_at"], i["stopped_at"], i["count"], i["seconds"]) for r in records.values() for i in r["intervals"])
    total = Decimal(0)
    attempts = {}
    for key, r in records.items():
        seconds = Decimal(str(r["ready_seconds"]))
        hourly = Decimal(str(round(rate(r), 4)))
        charge = seconds * hourly / 3600
        total += charge
        waves = []
        for b in r.get("batches", []):
            waves.append(dict(seconds=b["wall_s"], peak_mib=max(g["peak_mib"] for g in b["boards"]),
                mean_driver_util=round(sum(g["mean_driver_util"] for g in b["boards"])/r["count"], 3),
                peak_c=max(g["peak_c"] for g in b["boards"]), peak_cgroup_bytes=b["peak_cgroup_bytes"],
                jobs=b["shots"]))
        attempts[key] = dict(boards=r["count"], devices=r["models"], ready_seconds=float(seconds),
            hourly=str(hourly), internal_usd=str(charge), closed=r["closed_intervals"],
            unaffected=r["unaffected_miners"], restored=r["mining_restored"], storage_released=r["storage_released"],
            exact_devices=r.get("exact_devices"), guard=r.get("guard"),
            error=r.get("fault") if r["closed_intervals"] else "Did not reach Ready",
            batches=waves, setup=r.get("setup"), artifacts=r.get("artifacts", {}), pins=r["pins"],
            worker_sha256=r["input_sha256"].get("wan.py"),probe_sha256=r["probe_sha256"],
            references=r.get("references"), scores=r.get("scores"), assembly=r.get("assembly"),
            brief=r.get("brief"), plan=r.get("plan"), packages=r.get("packages"),
            image=r["manifest"], local_id=r["local"], input_sha256=r["input_sha256"])
    assert total < opening
    billed = sum(int(r["gpu_count"]) for r in ledger)
    return dict(opening_usd=str(opening), internal_usd=str(total), remaining_usd=str(opening-total),
                closed_board_intervals=billed, runs=attempts, fleet=snapshot)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("before", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    result = account(args.root, args.before)
    args.out.write_text(json.dumps(result, indent=2)+"\n")
    print({k:v for k,v in result.items() if k not in ("runs","fleet")})
    print({k:v for k,v in result["fleet"].items() if k not in ("before","after","fleet")})
    if not result["fleet"]["all_mining"]:
        raise SystemExit("HOLD — fleet below 20 active miners. Review the saved closeout without overriding safety holds.")
