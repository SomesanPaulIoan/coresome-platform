#!/usr/bin/env python3
"""Deploy the isolated PostgreSQL readiness fix on the backup host."""

import argparse
import fcntl
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path("/opt/coresome-backup")
SERVICE = "coresome-control-plane-backup.service"
HELPER = Path("scripts/phase5/verify_postgres_backup.py")


def switch(destination):
    pending = ROOT / f".current-{os.getpid()}"
    pending.symlink_to(destination)
    os.replace(pending, ROOT / "current")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch(r"phase21-2-backup-[0-9a-f]{7,16}", args.release_id):
        parser.error("Use a managed Phase 21.2 backup release ID on the backup host.")
    with Path("/run/lock/coresome-backup-release.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if subprocess.run(["systemctl", "is-active", "--quiet", SERVICE], check=False).returncode == 0:
            raise RuntimeError("The scheduled backup is already running.")
        stage = ROOT / "releases" / args.release_id
        previous = (ROOT / "current").resolve(strict=True)
        if previous.parent != ROOT / "releases" or stage.exists():
            raise RuntimeError("The backup release layout is unexpected.")
        patched = args.source / HELPER
        content = patched.read_bytes()
        compile(content, str(HELPER), "exec")
        previous_helper = previous / HELPER
        if b'"pg_isready", "-h", "127.0.0.1"' not in content or previous_helper.is_symlink():
            raise RuntimeError("The PostgreSQL readiness fix or original helper is missing.")
        shutil.copytree(previous, stage, symlinks=True)
        (stage / HELPER).write_bytes(content)
        switch(stage)
        try:
            subprocess.run(["systemctl", "start", SERVICE], check=True, timeout=300)
        except BaseException:
            switch(previous)
            raise
        print(json.dumps({"release": stage.name, "rollback_release": previous.name,
                          "backup_and_restore_service_succeeded": True}, indent=2))


if __name__ == "__main__":
    main()
