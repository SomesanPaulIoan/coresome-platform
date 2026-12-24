#!/usr/bin/env python3
"""Deploy a control-plane-only Coresome release with rollback verification."""

from __future__ import annotations

import argparse
import grp
import json
import os
import pwd
import shutil
import ssl
import subprocess
import time
import urllib.request
from pathlib import Path


APP_ROOT = Path("/opt/coresome")
SERVICE = "coresome-control-plane.service"
SERVICE_USER = "coresome"
BACKUP_STATUS = Path("/var/lib/coresome/backup-status.json")
DATABASE = "coresome_control"


def run(args: list[str], timeout: int = 60) -> str:
    completed = subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        timeout=timeout,
        check=False,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"command failed ({completed.returncode}): {' '.join(args[:3])}")
    return completed.stdout.strip()


def snapshot() -> dict[str, int]:
    raw = run(
        [
            "docker",
            "exec",
            "coresome-postgres",
            "psql",
            "-X",
            "-A",
            "-t",
            "-v",
            "ON_ERROR_STOP=1",
            "-U",
            "postgres",
            "-d",
            DATABASE,
            "-c",
            "SELECT json_build_object('hosts',(SELECT count(*) FROM hosts WHERE status='ONLINE'),'gpus',(SELECT count(*) FROM gpus),'mining',(SELECT count(*) FROM gpus WHERE state='MINING'),'claims',(SELECT count(*) FROM gpu_claims),'active',(SELECT count(*) FROM instances WHERE status NOT IN ('FAILED','TERMINATED')));",
        ]
    )
    return {key: int(value) for key, value in json.loads(raw).items()}


def protected_ids() -> list[str]:
    raw = run(
        [
            "docker",
            "ps",
            "-q",
            "--filter",
            "name=zle-prod-",
            "--filter",
            "name=coresome-postgres",
        ]
    )
    return sorted(raw.splitlines())


def install(source: Path, release_id: str) -> dict[str, str]:
    current = APP_ROOT / "current"
    previous = current.resolve()
    if not previous.is_dir() or APP_ROOT / "releases" not in previous.parents:
        raise RuntimeError("current control-plane symlink is not a managed release")
    release = APP_ROOT / "releases" / release_id
    if release.exists():
        raise RuntimeError(f"control-plane release already exists: {release}")
    temporary = APP_ROOT / "releases" / f".{release_id}.{os.getpid()}"
    temporary.mkdir(parents=True, mode=0o750)
    try:
        for name in ("coresome", "migrations", "docs", "scripts"):
            shutil.copytree(
                source / name,
                temporary / name,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
            )
        pwd.getpwnam(SERVICE_USER)
        group = grp.getgrnam(SERVICE_USER)
        for path in [temporary, *temporary.rglob("*")]:
            os.chmod(path, 0o750 if path.is_dir() else 0o640)
            os.chown(path, 0, group.gr_gid)
        temporary.rename(release)
    except BaseException:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    replacement = APP_ROOT / "current.next"
    try:
        replacement.unlink()
    except FileNotFoundError:
        pass
    replacement.symlink_to(release)
    os.replace(replacement, current)
    return {"previous": str(previous), "release": str(release)}


def switch(path: str) -> None:
    replacement = APP_ROOT / "current.rollback"
    try:
        replacement.unlink()
    except FileNotFoundError:
        pass
    replacement.symlink_to(path)
    os.replace(replacement, APP_ROOT / "current")


def healthy() -> bool:
    context = ssl._create_unverified_context()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(
                "https://127.0.0.2:29444/healthz", context=context, timeout=2
            ) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.5)
    return False


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-sha256", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("run as root on the Coresome VPS")
    if len(args.backup_sha256) != 64 or any(ch not in "0123456789abcdef" for ch in args.backup_sha256):
        raise SystemExit("invalid backup SHA-256")
    status = json.loads(BACKUP_STATUS.read_text(encoding="utf-8"))
    if (
        status.get("sha256") != args.backup_sha256
        or status.get("integrity") != "ok"
        or status.get("restore_drill") != "ok"
        or status.get("second_replica_verified") is not True
        or int(status.get("active_claims") or 0) != 0
    ):
        raise SystemExit("verified backup gate is not satisfied")
    before = snapshot()
    if before != {"hosts": 4, "gpus": 20, "mining": 20, "claims": 0, "active": 0}:
        raise SystemExit(f"control-plane deployment precondition failed: {before}")
    before_ids = protected_ids()
    if len(before_ids) < 4:
        raise SystemExit("protected containers are missing")
    state = install(args.source, args.release_id)
    stopped = False
    try:
        run(["systemctl", "stop", SERVICE])
        stopped = True
        run(["systemctl", "start", SERVICE])
        if not healthy():
            raise RuntimeError("control-plane health check failed")
        if protected_ids() != before_ids:
            raise RuntimeError("protected container identities changed")
        if snapshot() != before:
            raise RuntimeError("fleet state changed during control-plane deployment")
        result = {
            "release_id": args.release_id,
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "state": state,
            "backup_sha256": args.backup_sha256,
            "fleet_before": before,
            "fleet_after": before,
            "protected_docker_ids": before_ids,
        }
        evidence = Path(f"/var/backups/coresome/phase14-control-{args.release_id}.json")
        evidence.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        os.chmod(evidence, 0o600)
        print(json.dumps(result, sort_keys=True))
        return 0
    except BaseException:
        if stopped:
            switch(state["previous"])
            subprocess.run(["systemctl", "start", SERVICE], check=False)
        raise


if __name__ == "__main__":
    raise SystemExit(main())
