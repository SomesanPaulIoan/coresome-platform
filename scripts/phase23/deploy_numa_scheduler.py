#!/usr/bin/env python3
"""Install the qualified scheduling fix over the exact production controller."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase14 import deploy_control_release as control
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot
from scripts.phase22.deploy_docs import verify_backup


def deploy(source, release_id, baseline_hash):
    encrypted_backup = json.loads(control.BACKUP_STATUS.read_text())
    backup = verify_backup(encrypted_backup)
    if encrypted_backup.get("active_claims") != 0:
        raise RuntimeError("The controller rollout requires a verified backup taken with zero GPU claims.")
    current = (control.APP_ROOT / "current").resolve(strict=True)
    if hashlib.sha256((current / "coresome/scheduler.py").read_bytes()).hexdigest() != baseline_hash:
        raise RuntimeError("The installed scheduler differs from the verified baseline.")
    replacement = source.read_bytes()
    compile(replacement, "scheduler.py", "exec")
    if hashlib.sha256(replacement).hexdigest() == baseline_hash:
        raise RuntimeError("The scheduler source matches the currently installed file.")

    before = control.snapshot()
    protected = (protected_docker_ids(), protected_financial_snapshot())
    if before != {"hosts": 4, "gpus": 20, "mining": 20, "claims": 0, "active": 0} or len(protected[0]) < 4:
        raise RuntimeError("The controller maintenance window requires a healthy, idle fleet and protected services.")
    with tempfile.TemporaryDirectory(prefix="coresome-numa-controller-", dir="/var/tmp") as temp:
        state = Path(temp)
        for directory in ("coresome", "migrations", "docs", "scripts"):
            shutil.copytree(current / directory, state / directory, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (state / "coresome/scheduler.py").write_bytes(replacement)
        if control.snapshot() != before:
            raise RuntimeError("Fleet placement changed while staging the controller.")
        release = control.install(state, release_id)
        try:
            control.run(["systemctl", "stop", control.SERVICE])
            control.run(["systemctl", "start", control.SERVICE])
            if not control.healthy() or control.snapshot() != before:
                raise RuntimeError("The controller or fleet failed post-release verification.")
            if (protected_docker_ids(), protected_financial_snapshot()) != protected:
                raise RuntimeError("Protected services or financial records changed during rollout.")
        except BaseException:
            control.switch(release["previous"])
            subprocess.run(["systemctl", "restart", control.SERVICE], check=True, timeout=60)
            if not control.healthy():
                raise RuntimeError("The rollback controller health check failed.")
            raise

    return {
        "release": release_id,
        "rollback_release": current.name,
        "scheduler_sha256": hashlib.sha256(replacement).hexdigest(),
        "fleet_before": before,
        "fleet_after": control.snapshot(),
        "backup": backup,
        "protected_services_and_financial_state_preserved": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scheduler", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--baseline-sha256", required=True)
    args = parser.parse_args()
    if (os.geteuid() != 0 or not re.fullmatch(r"numa-restart-[a-f0-9]{7,16}", args.release_id)
            or not re.fullmatch(r"[a-f0-9]{64}", args.baseline_sha256)):
        parser.error("Use a verified source and release identifier from the production controller context.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(deploy(args.scheduler, args.release_id, args.baseline_sha256), indent=2))


if __name__ == "__main__":
    main()
