#!/usr/bin/env python3
"""Read fleet, charging interval and mining health after Creator Studio qualification."""

import argparse
import json
import shlex
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.live_qualification import HOSTS, ControlBridge, miner_name, request_ok, run, ssh_base, wait_for

HOST_PROBE = r"""
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

def output(args):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=20, check=True)
    return result.stdout

epoch = int(sys.argv[1])
miners = output(["docker", "ps", "--filter", "name=coresome-pearl-", "--format", "{{.ID}}"]).splitlines()
observed = json.loads(Path("/run/coresome/gpu-status.json").read_text())
monitor = {row["container"]: row for row in observed.get("gpus", [])}
snapshot_age = datetime.now().astimezone() - datetime.fromisoformat(observed["captured_at"])
accepted = 0
miner_names = []
for miner in miners:
    inspected = json.loads(output(["docker", "inspect", miner]))[0]
    state = inspected["State"]
    name = inspected["Name"].lstrip("/")
    miner_names.append(name)
    probe = monitor.get(name, {})
    timestamp = probe.get("last_accepted_at")
    if (state["Running"] and probe.get("service_active") == "active" and timestamp
            and 0 <= snapshot_age.total_seconds() < 90
            and datetime.fromisoformat(timestamp) >= datetime.fromisoformat(state["StartedAt"])):
        accepted += 1
rows = output(["nvidia-smi", "--query-gpu=power.limit,temperature.gpu",
               "--format=csv,noheader,nounits"]).splitlines()
power, temperatures = zip(*([float(value.strip()) for value in row.split(",")] for row in rows))
kernel = output(["journalctl", "-k", "--since", f"@{epoch}", "--no-pager", "-o", "cat"])
print(json.dumps({
    "mining_cards": len(miners), "cards_with_accepted_share_in_current_miner": accepted,
    "miner_names": miner_names,
    "power_limits_watts_sorted": sorted(power), "peak_current_temperature_c": max(temperatures),
    "minimum_mining_hashrate_hs": min((row.get("hashrate_hs") or 0 for row in monitor.values()
                                       if row.get("service_active") == "active"), default=None),
    "pcie_links": sorted([str(row.get("pcie_gen")) + "x" + str(row.get("pcie_width")) for row in monitor.values()]),
    "new_xid_errors": len(re.findall(r"NVRM: Xid", kernel)),
}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--since", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--qualification-prefix", action="append", default=None)
    parser.add_argument("--qualification-since", type=int,
                        help="Include only qualification names with a Unix timestamp at or after this value.")
    parser.add_argument("--allow-customer-claims", action="store_true")
    parser.add_argument("--baseline", type=Path, help="Compare power limits against a recorded sanitized fleet baseline.")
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
    prefixes = tuple(args.qualification_prefix or ("qual-phase21-",))
    def included(name):
        if not name.startswith(prefixes):
            return False
        if args.qualification_since is None:
            return True
        suffix = name.rsplit("-", 1)[-1]
        return suffix.isdecimal() and int(suffix) >= args.qualification_since

    test_instances = [instance for instance in data["instances"] if included(instance["name"])]
    test_intervals = [row for row in intervals if included(row["name"])]
    instance_ids = {row["id"] for row in test_instances}
    latest_stop = {}
    overlaps = 0
    for interval in sorted(test_intervals, key=lambda row: row["started_at"]):
        instance = interval["instance_id"]
        if latest_stop.get(instance, 0) > interval["started_at"]:
            overlaps += 1
        latest_stop[instance] = max(latest_stop.get(instance, 0), interval["stopped_at"] or float("inf"))
    result = {
        "overlapping_test_usage_intervals": overlaps,
        "agent_versions": {host["host_id"]: host["agent_version"] for host in data["hosts"]},
        "online_hosts": sum(host["status"] == "ONLINE" for host in data["hosts"]),
        "mining_gpus": sum(row["state"] == "MINING" for row in gpus),
        "gpu_claims": sum(bool(row.get("instance_id")) for row in gpus),
        "test_gpu_claims": sum(row.get("instance_id") in instance_ids for row in gpus),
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
    expected_power = {}
    if args.baseline:
        for host in json.loads(args.baseline.read_text())["hosts"]:
            rig = str(host["rig"])
            if not rig.startswith("rig"):
                rig = f"rig{rig}"
            expected_power[rig] = sorted(gpu["power_limit_w"] for gpu in host["gpus"])
        if expected_power.keys() != HOSTS.keys():
            parser.error("The baseline must contain power limits for every managed rig.")

    def inspect(rig):
        args_to_run = ["sudo", "-n", "python3", "-", str(args.since)]
        if rig != "rig2":
            args_to_run = ssh_base(key, *HOSTS[rig]) + [shlex.join(args_to_run)]
        return json.loads(run(args_to_run, input_text=HOST_PROBE, timeout=55))

    def miners_ready():
        with ThreadPoolExecutor(max_workers=4) as pool:
            measurements = dict(zip(HOSTS, pool.map(inspect, HOSTS)))
        check_bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
        try:
            live = request_ok(check_bridge, "GET", "/api/v1/overview")[1]
        finally:
            check_bridge.close()
        for rig, report in measurements.items():
            cards = [gpu for gpu in live["gpus"] if gpu["host_id"] == rig]
            expected = {miner_name(gpu["uuid"]) for gpu in cards if gpu["state"] == "MINING" and not gpu.get("instance_id")}
            report["live_miner_placement_matches_scheduler"] = set(report.pop("miner_names")) == expected
            report["gpu_states"] = {state: sum(gpu["state"] == state for gpu in cards) for state in sorted({gpu["state"] for gpu in cards})}
            host = next(item for item in live["hosts"] if item["host_id"] == rig)
            storage = host.get("storage") or {}
            report["storage_above_mandatory_reserve"] = (
                storage.get("mandatory_reserve_bytes", 0) > 0
                and storage.get("physical_available_bytes", 0) >= storage["mandatory_reserve_bytes"]
            )
            if rig in expected_power:
                report["power_limits_match_baseline"] = report["power_limits_watts_sorted"] == expected_power[rig]
        result["gpu_claims"] = sum(bool(gpu.get("instance_id")) for gpu in live["gpus"])
        result["mining_gpus"] = sum(gpu["state"] == "MINING" for gpu in live["gpus"])
        result["rigs"] = measurements
        if any(report["new_xid_errors"] for report in measurements.values()):
            raise RuntimeError("The kernel reported a new NVIDIA Xid in the qualification window.")
        return measurements if all(
            report["mining_cards"] == report["cards_with_accepted_share_in_current_miner"]
            and report["live_miner_placement_matches_scheduler"] and report["storage_above_mandatory_reserve"]
            and report.get("power_limits_match_baseline", True) for report in measurements.values()
        ) else None

    wait_for(miners_ready, timeout=300, interval=10, label="an accepted share from every restored miner")
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    if (any(result[key] for key in ("test_gpu_claims", "orphan_claims", "open_test_usage_intervals",
                                    "duplicate_interval_starts", "overlapping_test_usage_intervals",
                                    "test_storage_allocations_not_released"))
            or result["gpu_claims"] and not args.allow_customer_claims):
        raise RuntimeError("Fleet or usage interval recovery is incomplete.")


if __name__ == "__main__":
    main()
