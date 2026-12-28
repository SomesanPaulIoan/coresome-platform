"""Install only the admission, metering and telemetry changes on an idle production controller."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase23.deploy_numa_scheduler import (
    control,
    protected_docker_ids,
    protected_financial_snapshot,
    verify_backup,
)
from scripts.phase25_1.release_browser import digest

BASE = {
    "core": "be7b1d5dc15f683113b33d303d5222454fb2c8f0fb0d16949aa03b8b42f14ea3",
    "scheduler": "c82b5fcffd5b6aed529a265fc9a28f5ef914f1fd853012266e1377d124792de9",
    "control_plane": "c61e04c5bb189f566aa852111db5a93d8e0856b299e5b91f55c1bd68e32d3dfb",
    "alerting_store": "eb17f99a9fb2e504cfc82a3944502fcf8260e0ef20c8f5d18fcdad8a1def7a02",
}


def release(revision, activate):
    prior = (control.APP_ROOT / "current").resolve(strict=True)
    backup = json.loads(control.BACKUP_STATUS.read_text())
    proof = verify_backup(backup)
    before = control.snapshot()
    enrolled = int(
        control.run(
            [
                "docker",
                "exec",
                "coresome-postgres",
                "psql",
                "-XAt",
                "-U",
                "postgres",
                "-d",
                control.DATABASE,
                "-c",
                "SELECT COUNT(*) FROM hosts",
            ]
        )
    )
    protected = (protected_docker_ids(), protected_financial_snapshot())
    if (
        backup.get("active_claims") != 0
        or before["claims"]
        or before["active"]
        or not enrolled
        or before["hosts"] != enrolled
        or before["gpus"] < enrolled
        or before["mining"] != before["gpus"]
        or len(protected[0]) < 4
        or not control.healthy()
    ):
        raise RuntimeError("Verify idle fleet and site health before rollout.")
    report = dict(previous=prior.name, backup=proof, before=before, activated=False, sha256={})
    with tempfile.TemporaryDirectory(prefix="thermal-", dir="/var/tmp") as tmp:
        stage = Path(tmp)
        for directory in ("coresome", "migrations", "docs", "scripts"):
            shutil.copytree(
                prior / directory,
                stage / directory,
                ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
            )
        for mod in [*BASE, "thermal_policy"]:
            path = Path("coresome") / (mod + ".py")
            if (
                mod in BASE
                and digest(prior / path) != BASE[mod]
                or mod not in BASE
                and (prior / path).exists()
            ):
                raise RuntimeError("Controller baseline changed: " + mod)
            data = (ROOT / path).read_bytes()
            compile(data, str(path), "exec")
            (stage / path).write_bytes(data)
            report["sha256"][mod] = digest(stage / path)
        if not activate:
            return report
        if control.snapshot() != before:
            raise RuntimeError("Fleet changed")
        name = "thermal-" + revision
        installed = control.install(stage, name)
        try:
            control.run(["systemctl", "stop", control.SERVICE])
            control.run(["systemctl", "start", control.SERVICE])
            if (
                not control.healthy()
                or control.snapshot() != before
                or (protected_docker_ids(), protected_financial_snapshot()) != protected
            ):
                raise RuntimeError("Protected services, accounting or fleet changed")
            return dict(
                report,
                release=name,
                after=control.snapshot(),
                activated=True,
                protected_state_preserved=True,
            )
        except BaseException:
            control.switch(installed["previous"])
            control.run(["systemctl", "restart", control.SERVICE])
            if not control.healthy():
                raise RuntimeError("Controller rollback check failed")
            raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a committed release on the control host")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(release(args.revision, args.activate), indent=2))
