"""Read-only scheduler admission report. Use --private only for a protected operator file."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from commercial.service import CommercialService
from tools.live_qualification import ControlBridge, request_ok


def reason(host, gpu):
    if (
        host["status"] != "ONLINE"
        or not host["scheduling_enabled"]
        or host["operator_state"] != "NORMAL"
    ):
        return "Host " + host["status"] + " / " + host["operator_state"] + (
            " / scheduling disabled" if not host["scheduling_enabled"] else ""
        )
    if gpu.get("orphaned_local_claim"):
        return "Unreconciled local claim"
    if gpu.get("instance_id"):
        return "Allocation " + gpu["state"]
    if gpu.get("operator_quarantine"):
        return "Operator quarantine"
    sensor = gpu.get("thermal") or {}
    if sensor.get("blocked") is not False:
        return sensor.get("reason") or "Thermal status unverified"
    if not CommercialService._offer_gpu_available(gpu):
        return gpu.get("qualification_reason") or "Scheduler state " + gpu["state"]
    if gpu["uuid"] not in host["storage"].get("included_eligible_gpu_uuids", []):
        return "Outside scheduler capacity"
    return ""


def report(overview, private=False):
    hosts = {h["host_id"]: h for h in overview["hosts"]}
    for gpu in sorted(overview["gpus"], key=lambda g: (g["host_id"], g["pci_bus_id"] or "")):
        host = hosts[gpu["host_id"]]
        sensor = gpu.get("thermal") or {}
        uid = gpu["uuid"]
        hold = reason(host, gpu)
        at = sensor.get("sample_at")
        yield dict(
            host=host["host_id"],
            board=uid if private else hashlib.sha256(uid.encode()).hexdigest()[:12],
            model=gpu["model"].removeprefix("NVIDIA GeForce "),
            sampled_utc=datetime.fromtimestamp(at, timezone.utc).isoformat(timespec="seconds")
            if at
            else "",
            core_c=sensor.get("core"),
            headroom_c=sensor.get("margin"),
            baseline_w=sensor.get("baseline"),
            effective_w=sensor.get("enforced"),
            draw_w=sensor.get("draw"),
            fan_pct=sensor.get("fan"),
            status=sensor.get("status"),
            cooling_advisory=sensor.get("cooling_advisory"),
            workload=sensor.get("role"),
            allocation=gpu["state"]
            if gpu.get("instance_id") or gpu.get("orphaned_local_claim")
            else "Unclaimed",
            eligible=not hold,
            reason=hold,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--private", type=Path)
    args = parser.parse_args()
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        data = request_ok(bridge, "GET", "/api/v1/overview")[1]
    finally:
        bridge.close()
    for target, private in ((args.output, False), (args.private, True)):
        if target:
            rows = list(report(data, private))
            fd = os.open(target, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=rows[0].keys(), lineterminator="\n")
                writer.writeheader()
                writer.writerows(rows)
