"""Reconcile internal acceptance records with authoritative, closed READY intervals."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.live_qualification import ControlBridge, request_ok


def reconcile(records, intervals, *, incomplete=()):
    missing = set(incomplete)
    if len(missing) != len(incomplete):
        raise ValueError("An incomplete attempt was listed twice.")
    unmatched = {}
    for record in records:
        if not (record["exact_gpu_scope"] and record["terminated"] and record["power_limits_unchanged"]
                and record["customer_charge_usd"] == 0 and record["closed_intervals"] == 1):
            raise ValueError("Check allocation cleanup and evidence.")
        seconds = Decimal(str(record["ready_seconds"]))
        rate = Decimal(str(record["rate_usd"]))
        key = (record["suite"],record["gpu_count"],seconds)
        if key in unmatched or not 0 < rate <= Decimal("1.62"):
            raise ValueError("Check duplicate or invalid measurements.")
        unmatched[key] = (record,rate)
    total = Decimal(0)
    entries = []
    for interval in sorted(intervals, key=lambda row:row["started_at"]):
        name = interval["name"]
        if not name.startswith("qual-phase242-"):
            continue
        if (interval["stopped_at"] is None or interval["instance_status"] != "TERMINATED"
                or interval["owner"] != "customer:phase2b2-qualification"):
            raise ValueError("Check qualification ownership and termination.")
        suite,host,count,_ = name.removeprefix("qual-").rsplit("-",3)
        seconds = Decimal(str(interval["billable_seconds"]))
        n = int(count.removesuffix("g"))
        if interval["gpu_count"] != n or len(interval["gpu_models"]) != n or len(set(interval["gpu_models"])) != 1:
            raise ValueError("Unexpected qualification GPU count.")
        hardware = interval["gpu_models"][0].removeprefix("NVIDIA GeForce ")
        # Exact public offer snapshot on the run date, including unretained output.
        price = {("rig2","RTX 4090",1):"0.35", ("rig2","RTX 4090",4):"1.40",
                 ("rig3","RTX 5080",5):"1.35", ("rig3","RTX 5080",6):"1.62"}
        rate = Decimal(price[(host,hardware,n)])
        record = unmatched.pop((suite,n,seconds), (None,None))[0]
        if record is None:
            if suite not in missing:
                raise ValueError("Undeclared missing qualification record.")
            missing.remove(suite)
        elif record["gpu_model"] != interval["gpu_models"][0] or rate != Decimal(str(record["rate_usd"])):
            raise ValueError("Hardware or accepted rate differs from the snapshot.")
        if seconds <= 0:
            raise ValueError("Invalid READY interval.")
        cost = seconds * rate / 3600
        total += cost
        if record and round(cost,6) != Decimal(str(record["equivalent_usd"])):
            raise ValueError("Cost evidence differs from the accepted offer.")
        entries.append(dict(suite=suite, gpu=hardware, count=n, rate_usd=float(rate),
                            evidence_retained=record is not None,
                            ready_seconds=float(seconds), equivalent_usd=float(round(cost,6))))
    if missing or unmatched or total > 25 or not entries:
        raise ValueError("Unexpected ledger coverage or consumption.")
    return {"scope":"Internal scheduler qualification only", "closed_intervals":entries,
            "total_ready_seconds":round(sum(e["ready_seconds"] for e in entries),6),
            "total_usd":float(round(total,6)), "unconsumed_usd":float(round(25-total,6)),
            "ceiling_usd":25,"customer_charges_usd":0,"payments_initiated":0,"internal_funding_adjustments":0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("records",type=Path,nargs="+")
    parser.add_argument("--incomplete", action="append", default=[])
    args = parser.parse_args()
    bridge = ControlBridge(Path.home()/".ssh/pcg-hostinger-edge-ed25519","100.119.169.43")
    try:
        intervals = request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]
    finally:
        bridge.close()
    print(json.dumps(reconcile([json.loads(path.read_bytes()) for path in args.records],intervals,incomplete=args.incomplete),indent=2))
