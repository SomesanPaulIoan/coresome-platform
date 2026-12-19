#!/usr/bin/env python3
"""Promote a measured GPU from config quarantine with rollback protection."""

from __future__ import annotations

import argparse
import json
import os
import pwd
import secrets
import shutil
import sqlite3
import ssl
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


CONFIG_PATH = Path("/etc/coresome/config.json")
DATABASE_PATH = Path("/var/lib/coresome/control.db")
BACKUP_ROOT = Path("/var/backups/coresome-control")
SERVICE = "coresome-control-plane.service"


def validate_evidence(evidence: dict[str, Any], gpu_uuid: str) -> None:
    if evidence.get("gpu_uuid") != gpu_uuid or evidence.get("passed") is not True:
        raise ValueError("evidence does not describe a passed canary for this GPU")
    if int(evidence.get("duration_seconds") or 0) < 60:
        raise ValueError("canary duration is too short for commercial eligibility")
    stress = evidence.get("stress") or {}
    after = evidence.get("after") or {}
    baseline = evidence.get("baseline") or {}
    if stress.get("ok") is not True or stress.get("device_count") != 1:
        raise ValueError("CUDA stress evidence is incomplete")
    if int(stress.get("first_vram_round_trip_bytes") or 0) < 8 * 1024**3:
        raise ValueError("evidence lacks a large VRAM round trip")
    if after.get("remapped_rows") != baseline.get("remapped_rows"):
        raise ValueError("Remapped Rows changed during canary")
    if int(after.get("all_xid_events") or 0) > int(
        baseline.get("all_xid_events") or 0
    ) or int(after.get("gpu_xid_events") or 0) > int(
        baseline.get("gpu_xid_events") or 0
    ):
        raise ValueError("new Xid events were observed")
    if (
        after.get("power_limits_unchanged") is not True
        or after.get("unaffected_mining_containers_unchanged") is not True
        or after.get("target_miner_running") is not True
    ):
        raise ValueError("mining isolation or recovery evidence failed")


def run(command: list[str], *, timeout: float = 60, check: bool = True) -> subprocess.CompletedProcess[str]:
    result = subprocess.run(
        command,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        timeout=timeout,
        check=False,
    )
    if check and result.returncode != 0:
        raise RuntimeError(result.stderr[-1000:] or f"{command[0]} failed")
    return result


def snapshot_database(target: Path) -> None:
    source = sqlite3.connect(f"file:{DATABASE_PATH}?mode=ro", uri=True)
    backup = sqlite3.connect(target)
    try:
        source.backup(backup)
        backup.execute("PRAGMA wal_checkpoint(FULL)")
        integrity = backup.execute("PRAGMA integrity_check").fetchone()[0]
        if integrity != "ok":
            raise RuntimeError("database snapshot integrity check failed")
    finally:
        backup.close()
        source.close()
    os.chmod(target, 0o600)


def restore_database(backup_path: Path) -> None:
    source = sqlite3.connect(f"file:{backup_path}?mode=ro", uri=True)
    target = sqlite3.connect(DATABASE_PATH)
    try:
        source.backup(target)
        target.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        target.close()
        source.close()
    os.chmod(DATABASE_PATH, 0o600)
    owner = pwd.getpwnam("coresome")
    os.chown(DATABASE_PATH, owner.pw_uid, owner.pw_gid)
    for suffix in ("-wal", "-shm"):
        Path(str(DATABASE_PATH) + suffix).unlink(missing_ok=True)


def write_config(config: dict[str, Any]) -> None:
    owner = pwd.getpwnam("coresome")
    temporary = CONFIG_PATH.with_name(
        f".{CONFIG_PATH.name}.qualify-{secrets.token_hex(4)}"
    )
    temporary.write_text(
        json.dumps(config, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.chown(temporary, owner.pw_uid, owner.pw_gid)
    os.chmod(temporary, 0o600)
    temporary.replace(CONFIG_PATH)


def wait_healthy_and_qualified(
    config: dict[str, Any], gpu_uuid: str, timeout: float = 45
) -> bool:
    token = Path(config["admin_token_file"]).read_text(encoding="utf-8").strip()
    context = ssl.create_default_context(cafile=config["pki"]["ca_cert"])
    context.check_hostname = False
    base = f"https://{config['admin_bind']}:{config['admin_port']}"
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(base + "/healthz", context=context, timeout=2) as response:
                if response.status != 200:
                    continue
            request = urllib.request.Request(
                base + "/api/v1/overview",
                headers={"Authorization": "Bearer " + token},
            )
            with urllib.request.urlopen(request, context=context, timeout=5) as response:
                overview = json.loads(response.read().decode("utf-8"))
            gpu = next(
                (
                    item
                    for item in overview.get("gpus", [])
                    if item.get("uuid") == gpu_uuid
                ),
                None,
            )
            if gpu and bool(gpu.get("commercial_qualified")):
                return True
        except Exception:
            pass
        time.sleep(1)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpu-uuid", required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the VPS controller")
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    try:
        validate_evidence(evidence, args.gpu_uuid)
    except ValueError as error:
        raise SystemExit(f"evidence rejected: {error}") from error
    config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    quarantine = dict(config.get("quarantined_gpu_uuids") or {})
    if args.gpu_uuid not in quarantine:
        raise SystemExit("GPU is not currently quarantined in the control config")

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    BACKUP_ROOT.mkdir(parents=True, exist_ok=True, mode=0o700)
    short = args.gpu_uuid.removeprefix("GPU-")[:8]
    config_backup = BACKUP_ROOT / f"qualify-{short}-{timestamp}.json"
    database_backup = BACKUP_ROOT / f"qualify-{short}-{timestamp}.db"
    evidence_backup = BACKUP_ROOT / f"qualify-{short}-{timestamp}-evidence.json"
    if config_backup.exists() or database_backup.exists() or evidence_backup.exists():
        raise SystemExit("qualification backup target already exists")

    run(["systemctl", "stop", SERVICE], timeout=60)
    shutil.copy2(CONFIG_PATH, config_backup)
    os.chmod(config_backup, 0o600)
    snapshot_database(database_backup)
    shutil.copy2(args.evidence, evidence_backup)
    os.chmod(evidence_backup, 0o600)

    updated = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    updated_quarantine = dict(updated.get("quarantined_gpu_uuids") or {})
    updated_quarantine.pop(args.gpu_uuid, None)
    updated["quarantined_gpu_uuids"] = updated_quarantine
    write_config(updated)

    def rollback(reason: str) -> None:
        run(["systemctl", "stop", SERVICE], timeout=60, check=False)
        restore_database(database_backup)
        shutil.copy2(config_backup, CONFIG_PATH)
        owner = pwd.getpwnam("coresome")
        os.chown(CONFIG_PATH, owner.pw_uid, owner.pw_gid)
        os.chmod(CONFIG_PATH, 0o600)
        run(["systemctl", "start", SERVICE], timeout=60, check=False)
        raise SystemExit(f"qualification promotion rolled back: {reason}")

    started = run(["systemctl", "start", SERVICE], timeout=60, check=False)
    if started.returncode != 0:
        rollback("controller start failed")
    if not wait_healthy_and_qualified(updated, args.gpu_uuid):
        rollback("controller did not report the GPU as commercially qualified")
    print(
        json.dumps(
            {
                "qualified": True,
                "gpu_uuid": args.gpu_uuid,
                "config_backup": str(config_backup),
                "database_backup": str(database_backup),
                "evidence_backup": str(evidence_backup),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
