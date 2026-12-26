#!/usr/bin/env python3
"""Roll out the cache agent on one idle rig, retaining its rollback release."""

from __future__ import annotations

import argparse
import json
import re
import shlex
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome.included_resources import filesystem_reserve
from tools.live_qualification import (
    HOSTS, ControlBridge, host_snapshot, request_ok, run, ssh_base, wait_for,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rig", choices=HOSTS, required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument("--version", default="0.4.16")
    parser.add_argument("--previous-version", default="0.4.15")
    parser.add_argument("--audit-key", type=Path, default=Path.home() / ".ssh/pcg-rig-audit-ed25519")
    parser.add_argument("--vps-key", type=Path, default=Path.home() / ".ssh/pcg-hostinger-edge-ed25519")
    parser.add_argument("--vps-host", required=True)
    args = parser.parse_args()
    if not re.fullmatch(r"[a-f0-9]{64}", args.sha256) or any(
        not re.fullmatch(r"0\.4\.[0-9]+", version) for version in (args.version, args.previous_version)
    ) or args.version == args.previous_version:
        parser.error("an immutable version and its SHA-256 are required")
    rig = args.rig
    bridge = ControlBridge(args.vps_key, args.vps_host)
    host_path = f"/api/v1/hosts/{rig}"
    previous = f"/opt/coresome/releases/{args.previous_version}"
    candidate = f"/opt/coresome/releases/{args.version}"
    commands = [] if rig == "rig2" else ssh_base(args.audit_key, *HOSTS[rig])

    def host_command(command: list[str], timeout: int = 20) -> str:
        root_command = ["sudo", "-n", *command]
        return run(commands + [shlex.join(root_command)] if commands else root_command, timeout=timeout)

    def state() -> tuple[dict, list[dict], list[dict]]:
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == rig)
        gpus = [item for item in overview["gpus"] if item["host_id"] == rig]
        instances = [item for item in overview["instances"] if item.get("host_id") == rig]
        return host, gpus, instances

    def idle(*, fenced: bool) -> dict:
        host, gpus, instances = state()
        if (
            host["status"] != "ONLINE" or host["scheduling_enabled"] == fenced
            or not gpus or any(
                gpu["state"] != "MINING" or gpu.get("instance_id") or gpu.get("orphaned_local_claim")
                for gpu in gpus
            )
            or any(item["status"] not in {"TERMINATED", "FAILED"} for item in instances)
        ):
            raise RuntimeError(f"{rig} is not safe for an idle agent rollout")
        return host

    def operator_state(value: str, reason: str) -> None:
        request_ok(bridge, "POST", host_path + "/operator-state", body={"state": value, "reason": reason})

    def latest_version(version: str) -> dict | None:
        host, _, _ = state()
        return host if host["status"] == "ONLINE" and host["agent_version"] == version else None

    try:
        baseline_host = idle(fenced=False)
        if baseline_host["operator_state"] != "NORMAL" or baseline_host["agent_version"] != args.previous_version:
            raise RuntimeError("an idle baseline agent at the expected previous version is required")
        if host_command(["readlink", "-f", "/opt/coresome/current"]).strip() != previous:
            raise RuntimeError("the managed rollback release is missing")
        auto_sync = host_command([
            "python3", "-c",
            "import json;from pathlib import Path;print(json.loads(Path('/etc/coresome-agent/config.json').read_bytes()).get('model_cache_auto_sync', True))",
        ])
        if auto_sync.strip() != "False":
            raise RuntimeError("production cache writes require the controlled maintenance procedure")
        baseline = host_snapshot(rig, args.audit_key)
        baseline_cache = {
            (entry["cache_id"], entry["revision"])
            for entry in baseline_host["model_cache"]["entries"] if entry["state"] == "ready"
        }
        operator_state("MAINTENANCE", "Phase 20.1 cache agent rollout")
        updated = False
        started = int(time.time())
        try:
            idle(fenced=True)
            # A request failure can be ambiguous after the controller queues
            # the update. Keep the scheduling fence until that outcome is known.
            updated = True
            request_ok(
                bridge, "POST", host_path + "/update",
                body={"version": args.version, "sha256": args.sha256},
            )
            host = wait_for(lambda: latest_version(args.version), timeout=120, label="updated agent heartbeat")
            idle(fenced=True)
            actual = host_snapshot(rig, args.audit_key)
            if actual != baseline:
                raise RuntimeError("miner identity or configured GPU power changed")
            cache = host["model_cache"]
            ready = {
                (entry["cache_id"], entry["revision"])
                for entry in cache["entries"] if entry["state"] == "ready"
            }
            if not baseline_cache.issubset(ready):
                raise RuntimeError("agent update lost an existing verified cache revision")
            free = cache["filesystem_available_bytes"]
            total = cache["filesystem_total_bytes"]
            floor = filesystem_reserve(total)
            if free < floor or cache["min_disk_headroom_bytes"] < floor:
                raise RuntimeError("the updated agent did not account for the 20% reserve")
            kernel = host_command(["journalctl", "-k", "--since", f"@{started}", "--no-pager", "-o", "cat"])
            if "NVRM: Xid" in kernel:
                raise RuntimeError("new NVIDIA Xid during agent rollout")
        except BaseException:
            if updated:
                current = host_command(["readlink", "-f", "/opt/coresome/current"]).strip()
                if current != candidate:
                    # An accepted update without an observed symlink switch may
                    # still become active. Keep scheduling fenced for inspection.
                    raise RuntimeError("agent update status uncertain, scheduling remains fenced")
                host_command([
                    "python3", "-c",
                    "import os,sys;from pathlib import Path;target=Path(sys.argv[1]);"
                    "assert (target/'agent-entrypoint.py').is_file();"
                    "link=Path('/opt/coresome/.phase20-1-rollback');"
                    "link.symlink_to(target);os.replace(link, '/opt/coresome/current')",
                    previous,
                ])
                host_command(["systemctl", "restart", "coresome-agent.service"], timeout=45)
                wait_for(lambda: latest_version(args.previous_version), timeout=90, label="rollback agent heartbeat")
                if host_snapshot(rig, args.audit_key) != baseline:
                    raise RuntimeError("rollback changed mining state, scheduling remains fenced")
            operator_state("NORMAL", "Phase 20.1 cache agent rollout reverted")
            raise
        operator_state("NORMAL", "Phase 20.1 cache agent verified")
        idle(fenced=False)
        print(json.dumps({
            "rig": rig, "version": args.version, "previous_version": args.previous_version,
            "archive_sha256": args.sha256, "fresh_agent_heartbeat": True,
            "scheduling_restored": True, "mining_container_ids_preserved": len(actual["miners"]),
            "power_limits_preserved": True, "new_xids": 0, "automatic_downloads": False,
            "ready_revisions_preserved": len(baseline_cache), "ready_revisions": len(ready),
            "cache_used_bytes": cache["used_bytes"], "filesystem_free_bytes": free, "reserve_floor_bytes": floor,
        }, indent=2))
    finally:
        bridge.close()


if __name__ == "__main__":
    main()
