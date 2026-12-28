"""Limit single-GPU probes and include the shared Rig 3 video campaign."""
from decimal import Decimal
from tools.live_qualification import request_ok


def check_host(bridge, rig, timeout):
    if rig not in {"rig1", "rig3", "rig4"} or not 1 <= timeout <= 480:
        raise ValueError("This host has no single-device campaign allowance.")
    intervals = request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]
    previous = [i for i in intervals if i["name"].startswith("qual-phase243-") and "-" + rig + "-" in i["name"]]
    if any(i["stopped_at"] is None or i["instance_status"] != "TERMINATED"
           or i["owner"] != "customer:phase2b2-qualification" or (i["gpu_count"] != 1 and not (rig == "rig3" and i["gpu_count"] in (5, 6))) for i in previous):
        raise RuntimeError("Reconcile open or unexpected usage before proceeding.")
    # Conservative upper rate with a 15 minute cushion for cleanup.
    seconds = sum(Decimal(str(i["billable_seconds"])) for i in previous) + timeout + 900
    rate, cap = ("1.62", 4) if rig == "rig3" else ("0.35", 1)
    if seconds * Decimal(rate) > cap * 3600:
        raise RuntimeError("Host sublimit reached.")
