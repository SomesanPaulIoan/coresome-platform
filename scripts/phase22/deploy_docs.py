#!/usr/bin/env python3
"""Deploy the public documentation bundle without restarting Coresome services."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase8 import deploy_documentation_release as docs


BACKUP_STATUS = Path("/var/lib/coresome/backup-status.json")
REQUIRED_ROUTES = ("/docs/creator-studio-projects", "/docs/training-datasets")


def verify_backup(backup=None):
    if backup is None:
        backup = json.loads(BACKUP_STATUS.read_text())
    age = datetime.now(timezone.utc) - datetime.fromisoformat(backup["completed_at"])
    if not (timedelta(0) <= age < timedelta(minutes=45)
            and backup["integrity"] == backup["restore_drill"] == "ok"
            and backup["second_replica_verified"] is True):
        raise RuntimeError("The offsite encrypted backup must be fresh, restore-verified and replicated.")
    return {"verified_at": backup["completed_at"], "backup_sha256": backup["sha256"],
            "restore_verified": True, "replica_verified": True}


def retain_assets(source):
    previous = docs.CURRENT.resolve(strict=True) / "web/dist/assets"
    target = source / "web/dist/assets"
    if not previous.is_dir() or not target.is_dir():
        raise RuntimeError("The previous or candidate frontend asset directory is unavailable.")
    for path in previous.iterdir():
        if not path.is_file() or path.is_symlink():
            raise RuntimeError("An unexpected entry exists in the previous frontend bundle.")
        name = target / path.name
        if not name.exists():
            shutil.copyfile(path, name)
        elif hashlib.sha256(name.read_bytes()).digest() != hashlib.sha256(path.read_bytes()).digest():
            raise RuntimeError("Two frontend bundles contain different content under one asset name.")


def deploy(source, release_id):
    backup = verify_backup()
    docs.validate_config(json.loads(docs.CONFIG_PATH.read_text()))
    initial = (docs.protected_docker_ids(), docs.financial_snapshot(), docs.active_work())
    if len(initial[0]) < 4:
        raise RuntimeError("The protected containers are unavailable.")
    retain_assets(source)
    release = docs.install_static_release(source, release_id)
    try:
        if docs.run(["systemctl", "is-active", docs.SERVICE]) != "active":
            raise RuntimeError("The commercial service is unavailable.")
        checks = docs.verify_public(source)
        for route in REQUIRED_ROUTES:
            status, body, content_type = docs.fetch("https://coresome.eu" + route)
            if status != 200 or "text/html" not in content_type or not body:
                raise RuntimeError(f"The new documentation route {route} is not available.")
            checks[route] = {"http_status": status}
        status, sitemap, _ = docs.fetch("https://coresome.eu/sitemap.xml")
        if status != 200 or any(("https://coresome.eu" + route).encode() not in sitemap for route in REQUIRED_ROUTES):
            raise RuntimeError("The new guides are absent from the live sitemap.")
        if (docs.protected_docker_ids(), docs.financial_snapshot(), docs.active_work()) != initial:
            raise RuntimeError("Protected services, financial records or workload state changed during the rollout.")
    except BaseException:
        docs.restore_release(release["previous"])
        raise
    print(json.dumps({"release": release_id, "rollback_release": Path(release["previous"]).name,
                      "sites_and_financial_state_preserved": True, "service_restarts": [],
                      "backup": backup, "public_checks": checks}, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch(r"creator-training-docs-[a-f0-9]{7,16}", args.release_id):
        parser.error("Use a managed source revision and run on the production VPS as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        deploy(args.source, args.release_id)


if __name__ == "__main__":
    main()
