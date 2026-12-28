"""Reconcile dedicated scheduler canaries using authoritative READY intervals, never customer balances."""
import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.live_qualification import ControlBridge, request_ok

PREFIX = "qual-phase243-"
ALLOWANCE = Decimal("21.985417")
RATES = {("rig4", 1): "0.27", ("rig2", 4): "1.40", ("rig3", 5): "1.35",
         ("rig3", 6): "1.62", ("rig2", 1): "0.35", ("rig3", 1): "0.27", ("rig1", 1): "0.20"}


def reconcile(intervals, *, final=False):
    rows = []
    total = Decimal(0)
    for record in intervals:
        if not record["name"].startswith(PREFIX):
            continue
        suite, host, count, _ = record["name"].removeprefix(PREFIX).rsplit("-", 3)
        n = record["gpu_count"]
        if (record["owner"] != "customer:phase2b2-qualification" or count != f"{n}g"
                or (host, n) not in RATES):
            raise ValueError("Unexpected qualification owner or hardware.")
        rate = Decimal(RATES[host, n])
        elapsed = Decimal(str(record["billable_seconds"]))
        if not elapsed.is_finite() or elapsed < 0:
            raise ValueError("Invalid READY interval.")
        closed = record["stopped_at"] is not None
        terminated = record["instance_status"] == "TERMINATED"
        if final and not (closed and terminated):
            raise RuntimeError("Reconcile open qualification work before finalizing.")
        cost = elapsed * rate / 3600
        rows.append(dict(suite=suite, host=host, gpus=n, hourly_usd=float(rate),
                         ready_seconds=float(elapsed), closed=closed, terminated=terminated,
                         equivalent_usd=float(round(cost, 6))))
        total += cost
    if total > ALLOWANCE or (final and not rows):
        raise RuntimeError("Review qualification accounting.")
    return dict(samples=rows, total=float(round(total, 6)), remaining=float(round(ALLOWANCE - total, 6)),
                previous_phase=3.014583, cumulative=float(round(Decimal("3.014583") + total, 6)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--final", action="store_true")
    args = parser.parse_args()
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        records = request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]
        print(json.dumps(reconcile(records, final=args.final), indent=2))
    finally:
        bridge.close()
