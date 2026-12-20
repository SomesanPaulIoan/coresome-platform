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
    parser.add_argument("--gpu-count", type=int, default=1)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.gpu_count <= 4:
        raise SystemExit("--gpu-count must be between 1 and 4 for Rig 2")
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
            offer = public_offer(account, args.gpu_count)
            deployment_id, _ = deploy_instance(
                account,
                f"phase3d-public-ssh-mining-{args.gpu_count}g",
                offer["id"],
                gpu_count=args.gpu_count,
                template_id=(
                    "ubuntu-cuda" if args.gpu_count > 3 else "pytorch-cuda"
                ),
            )
            ready = wait_for_status(account, deployment_id, {"READY"})
            during = mining_containers()
            removed = sorted(set(baseline) - set(during))
            unchanged_names = sorted(
                name for name in set(baseline) & set(during) if baseline[name] == during[name]
            )
            expected_remaining = 5 - args.gpu_count
            if len(removed) != args.gpu_count or len(unchanged_names) != expected_remaining:
                raise RuntimeError(
                    "allocation did not preserve the expected unrelated miners"
                )
            known_hosts = temp / "known_hosts"
            scan_host_key(known_hosts)
            ssh_result = assert_ssh_ok(
                key_path,
                known_hosts,
                str(ready["ssh"]["route"]),
                "nvidia-smi -L",
            )
            if ssh_result.count("GPU ") != args.gpu_count:
                raise RuntimeError("public SSH workload did not expose the exact GPU count")
            terminate(account, deployment_id)
            deployment_id = ""
            restored = wait_mining_restored(account)
            final = mining_containers()
            if restored != 20 or len(final) != 5:
                raise RuntimeError("mining did not return to five Rig 2 containers")
            final_unchanged = sorted(
                name
                for name, container_id in baseline.items()
                if name not in removed and final.get(name) == container_id
            )
            if len(final_unchanged) != expected_remaining or any(
                name not in final for name in removed
            ):
                raise RuntimeError("unrelated miner identities changed after cleanup")
            evidence.update(
                {
                    "allocated_gpu_count": args.gpu_count,
                    "allocated_gpu_miners": removed,
                    "allocated_gpu_containers_restored": {
                        name: final[name] for name in removed if name in final
                    },
                    "unrelated_miners_preserved_during_allocation": expected_remaining,
                    "unrelated_miners_preserved_after_termination": expected_remaining,
                    "public_ssh_gpu_visible": args.gpu_count,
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
