#!/usr/bin/env python3
"""Prove one public SSH GPU allocation preserves every unrelated Rig 2 miner."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.phase3d_public_ssh_validation import (  # noqa: E402
    RemoteAdmin,
    assert_ssh_ok,
    create_approved_account,
    deploy_instance,
    generate_key,
    public_offer,
    register_key,
    revoke_key,
    scan_host_key,
    set_account_status,
    wait_mining_restored,
)
from tools.phase3c_live_validation import terminate, wait_for_status  # noqa: E402


def mining_containers() -> dict[str, str]:
    completed = subprocess.run(
        [
            "sudo",
            "-n",
            "docker",
            "ps",
            "--format",
            "{{.ID}} {{.Names}}",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=15,
        check=True,
    )
    result: dict[str, str] = {}
    for line in completed.stdout.splitlines():
        parts = line.split(None, 1)
        if len(parts) == 2 and parts[1].startswith("coresome-pearl-"):
            result[parts[1]] = parts[0]
    return result


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--admin-account", type=Path, required=True)
    parser.add_argument("--vps-ssh-key", type=Path, required=True)
    parser.add_argument("--vps-host", default="100.119.169.43")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    admin_raw = json.loads(args.admin_account.read_text(encoding="utf-8"))
    admin = RemoteAdmin(
        args.vps_ssh_key,
        args.vps_host,
        admin_raw["email"],
        admin_raw["password"],
    )
    baseline = mining_containers()
    if len(baseline) != 5:
        raise RuntimeError("expected five Rig 2 mining containers before test")
    account = None
    user_id = ""
    deployment_id = ""
    evidence: dict[str, Any] = {
        "phase": "3D-public-ssh-mining-preservation",
        "credentials_recorded": False,
        "baseline_miner_count": len(baseline),
    }
    try:
        account, user_id = create_approved_account(admin, "mining")
        with tempfile.TemporaryDirectory(prefix="coresome-phase3d-mining-") as temp_text:
            temp = Path(temp_text)
            key_path, public_key, _ = generate_key(temp, "mining")
            key = register_key(account, "Phase 3D mining test", public_key)
            offer = public_offer(account, 1)
            deployment_id, _ = deploy_instance(
                account, "phase3d-public-ssh-mining", offer["id"]
            )
            ready = wait_for_status(account, deployment_id, {"READY"})
            during = mining_containers()
            removed = sorted(set(baseline) - set(during))
            unchanged_names = sorted(
                name for name in set(baseline) & set(during) if baseline[name] == during[name]
            )
            if len(removed) != 1 or len(unchanged_names) != 4:
                raise RuntimeError(
                    "one-GPU allocation did not preserve exactly four unrelated miners"
                )
            known_hosts = temp / "known_hosts"
            scan_host_key(known_hosts)
            ssh_result = assert_ssh_ok(
                key_path,
                known_hosts,
                str(ready["ssh"]["route"]),
                "nvidia-smi -L",
            )
            if ssh_result.count("GPU ") != 1:
                raise RuntimeError("public SSH workload did not expose exactly one GPU")
            terminate(account, deployment_id)
            deployment_id = ""
            restored = wait_mining_restored(account)
            final = mining_containers()
            if restored != 20 or len(final) != 5:
                raise RuntimeError("mining did not return to five Rig 2 containers")
            allocated_name = removed[0]
            final_unchanged = sorted(
                name
                for name, container_id in baseline.items()
                if name != allocated_name and final.get(name) == container_id
            )
            if len(final_unchanged) != 4 or allocated_name not in final:
                raise RuntimeError("unrelated miner identities changed after cleanup")
            evidence.update(
                {
                    "allocated_gpu_miner": allocated_name,
                    "allocated_gpu_container_restored": final[allocated_name],
                    "unrelated_miners_preserved_during_allocation": 4,
                    "unrelated_miners_preserved_after_termination": 4,
                    "public_ssh_gpu_visible": 1,
                    "final_miner_count": len(final),
                    "fleet_available_gpus": restored,
                    "passed": True,
                }
            )
            try:
                revoke_key(account, key["id"])
            except Exception:
                pass
    finally:
        if account is not None and deployment_id:
            try:
                terminate(account, deployment_id)
            except Exception:
                pass
        if user_id:
            try:
                set_account_status(
                    admin,
                    user_id,
                    "SUSPENDED",
                    "Phase 3D mining preservation acceptance complete",
                )
            except Exception:
                pass
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(evidence, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
    print(json.dumps({"passed": evidence.get("passed"), "output": str(args.output)}))
    return 0 if evidence.get("passed") else 1


if __name__ == "__main__":
    raise SystemExit(main())
