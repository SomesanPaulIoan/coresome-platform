#!/usr/bin/env python3
"""Read fleet, charging interval and mining health after Creator Studio qualification."""

import argparse
import json
import shlex
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.live_qualification import HOSTS, ControlBridge, request_ok, run, ssh_base, wait_for

HOST_PROBE = r"""
import json
import re
import subprocess
import sys

def output(args):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=20, check=True)
    return result.stdout

epoch = int(sys.argv[1])
miners = output(["docker", "ps", "--filter", "label=coresome.kind=miner", "--format", "{{.ID}}"]).splitlines()
if not miners:
    miners = output(["docker", "ps", "--filter", "name=coresome-pearl-", "--format", "{{.ID}}"]).splitlines()
accepted = 0
for miner in miners:
    logs = output(["docker", "logs", "--tail", "8000", miner])
    if re.search(r"share.{0,50}accepted|accepted.{0,50}share|result[ =:]+accepted", logs, re.I):
        accepted += 1
rows = output(["nvidia-smi", "--query-gpu=power.limit,temperature.gpu",
               "--format=csv,noheader,nounits"]).splitlines()
power, temperatures = zip(*([float(value.strip()) for value in row.split(",")] for row in rows))
kernel = output(["journalctl", "-k", "--since", f"@{epoch}", "--no-pager", "-o", "cat"])
print(json.dumps({
    "mining_cards": len(miners), "cards_with_accepted_share_in_current_miner": accepted,
    "power_limits_watts_sorted": sorted(power), "peak_current_temperature_c": max(temperatures),
    "new_xid_errors": len(re.findall(r"NVRM: Xid", kernel)),
}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    key = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        data = request_ok(bridge, "GET", "/api/v1/overview")[1]
        intervals = request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]
    finally:
        bridge.close()
    gpus = data["gpus"]
    active = [instance for instance in data["instances"] if instance["status"] not in ("TERMINATED", "FAILED")]
    test_instances = [instance for instance in data["instances"] if instance["name"].startswith("qual-phase21-")]
    test_intervals = [row for row in intervals if row["name"].startswith("qual-phase21-")]
    result = {
        "agent_versions": {host["host_id"]: host["agent_version"] for host in data["hosts"]},
        "online_hosts": sum(host["status"] == "ONLINE" for host in data["hosts"]),
        "mining_gpus": sum(row["state"] == "MINING" for row in gpus),
        "gpu_claims": sum(bool(row.get("instance_id")) for row in gpus),
        "orphan_claims": sum(bool(row.get("orphaned_local_claim")) for row in gpus),
        "active_instances": len(active),
        "test_instances": len(test_instances),
        "terminated_test_instances": sum(row["status"] == "TERMINATED" for row in test_instances),
        "test_storage_allocations_not_released": sum(row.get("storage_state") != "RELEASED" for row in test_instances),
        "open_test_usage_intervals": sum(row["stopped_at"] is None for row in test_intervals),
        "closed_test_usage_intervals": sum(row["stopped_at"] is not None for row in test_intervals),
        "duplicate_interval_starts": len(test_intervals) - len({
            (row["instance_id"], row["started_at"]) for row in test_intervals
        }),
    }

    def inspect(rig):
        args_to_run = ["sudo", "-n", "python3", "-", str(args.since)]
        if rig != "rig2":
            args_to_run = ssh_base(key, *HOSTS[rig]) + [shlex.join(args_to_run)]
        return json.loads(run(args_to_run, input_text=HOST_PROBE, timeout=55))

    def miners_ready():
        with ThreadPoolExecutor(max_workers=4) as pool:
            measurements = dict(zip(HOSTS, pool.map(inspect, HOSTS)))
        result["rigs"] = measurements
        if any(report["new_xid_errors"] for report in measurements.values()):
            raise RuntimeError("The kernel reported a new NVIDIA Xid during Phase 21.")
        return measurements if all(report["mining_cards"] == report["cards_with_accepted_share_in_current_miner"]
                                   for report in measurements.values()) else None

    wait_for(miners_ready, timeout=180, interval=8, label="an accepted share from every restored miner")
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    if result["gpu_claims"] or result["orphan_claims"] or result["open_test_usage_intervals"] or result["duplicate_interval_starts"]:
        raise RuntimeError("Fleet or usage interval recovery is incomplete.")


if __name__ == "__main__":
    main()
