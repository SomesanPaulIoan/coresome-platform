"""Reconcile private Phase 30 receipts with read-only scheduler intervals. No billing writes."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from scripts.phase297.measure import charged, rate
from scripts.phase30.safepoint import json_bytes, write_new

GROUPS = {"video30hd-": "phase30", "video30short-": "phase30/Short", "video30quick-": "phase30/Quick",
          "video30profile-": "phase30/Profile", "longcat-dual-": "LongCatDual"}


def validate(ok):
    if not ok:
        raise ValueError("Reconcile group, reservation, interval and cleanup before reporting")


def receipts(data):
    for prefix, root in GROUPS.items():
        parent = data / root
        validate(not parent.is_symlink())
        for folder in sorted(parent.glob("*")):
            if not (folder.name.startswith("rig") or (prefix == "longcat-dual-" and folder.name == "preflight")):
                continue
            path = folder / "trial.json"
            if not path.is_file():
                continue
            validate(not folder.is_symlink() and not path.is_symlink())
            raw = path.read_bytes()
            d = json.loads(raw)
            validate(d["billing_group"] == prefix)
            yield d, hashlib.sha256(raw).hexdigest()


def reconcile(records, intervals):
    """Match closed work by prefix, rig and exact interval, including aborted jobs."""
    found = {}
    open_rows = []
    active_hosts = set()
    for row in intervals:
        groups = [prefix for prefix in GROUPS if row["name"].startswith(prefix)]
        if not groups:
            continue
        prefix, = groups
        rig = row["name"][len(prefix):].split("-")[0]
        n, seconds = row["gpu_count"], row["billable_seconds"]
        models = row["gpu_models"]
        validate(rig in ("rig1", "rig2", "rig3", "rig4") and 1 <= n <= 5 and
                 len(models) == n and len(set(models)) == 1 and math.isfinite(seconds) and
                 seconds >= 0 and math.isclose(n * seconds, row["billable_gpu_seconds"], abs_tol=.001))
        if row["stopped_at"] is None:
            validate(rig not in active_hosts and row["instance_status"] != "TERMINATED")
            active_hosts.add(rig)
            open_rows.append(dict(rig=rig, count=n, group=prefix, elapsed_s=seconds,
                                  accrued_equivalent=rate(dict(models=models, count=n)) * seconds / 3600))
            continue
        key = (prefix, rig, row["started_at"], row["stopped_at"])
        validate(row["instance_status"] == "TERMINATED" and key not in found)
        found[key] = row
    closed = []
    for d, sha in records:
        prefix, rig = d["billing_group"], d["rig"]
        if not d.get("closed_intervals"):
            validate(any((r["rig"], r["count"], r["group"]) == (rig, d["count"], prefix) for r in open_rows))
            continue
        validate(d["closed_intervals"] == len(d["intervals"]) == 1)
        event, = d["intervals"]
        key = (prefix, rig, event["started_at"], event["stopped_at"])
        validate(key in found)
        actual = found.pop(key)
        validate(d["count"] == actual["gpu_count"] and set(d["models"]) == set(actual["gpu_models"]) and
                 d["ready_seconds"] == actual["billable_seconds"] > 0 and d["unaffected_miners"] >= 0)
        cost = charged(d)
        meters = [b.get("profile", {}) for b in d.get("setup", {}).get("boards", [])]
        measured = len(meters) == d["count"] and all("observed_joules" in m for m in meters)
        energy = sum(m["observed_joules"] for m in meters) / 3600000 if measured else None
        closed.append(dict(receipt=sha, group=prefix, rig=rig, mode=d["mode"], count=d["count"],
                           model=d["models"][0], ready_s=d["ready_seconds"], equivalent_usd=cost,
                           reported_return=d.get("phase") == "returned", observed_gpu_kWh=energy,
                           unaffected_miners=d["unaffected_miners"]))
    validate(not found and bool(closed or open_rows))
    return dict(closed=closed, open_snapshot=open_rows, closed_intervals=len(closed),
                closed_equivalent_usd=math.fsum(r["equivalent_usd"] for r in closed),
                accrued_open_equivalent_usd=math.fsum(r["accrued_equivalent"] for r in open_rows),
                missing_energy_intervals=sum(r["observed_gpu_kWh"] is None for r in closed),
                observed_closed_gpu_kWh=math.fsum(r["observed_gpu_kWh"] or 0 for r in closed),
                note="Internal equivalents only. All closed intervals include storage release and mining restoration. "
                     "Energy covers observed board samples only. A returned worker does not imply creative approval.")


def snapshot():
    from scripts.phase298.trials import Bridge
    b = Bridge()
    try:
        status, data = b.request("GET", "/api/v1/usage")
        validate(status == 200)
        return reconcile(receipts(Path("/mnt/data")), data["intervals"])
    finally:
        b.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    result = snapshot()
    write_new(args.destination, json_bytes(result))
    print("Closed", result["closed_intervals"], result["closed_equivalent_usd"])
    print("Open", len(result["open_snapshot"]), result["accrued_open_equivalent_usd"])
