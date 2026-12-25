#!/usr/bin/env python3
"""Stage and roll back a commercial web release with no schema changes."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase16 import deploy_deployment_experience as release


def protected_state() -> dict:
    return {
        "financial": release.financial_snapshot(),
        "legal_acceptances": int(release.psql("SELECT count(*) FROM legal_acceptances;")),
        "docker": release.protected_docker_ids(),
        "fleet": release.control_snapshot(),
    }


def verify_public(source: Path) -> dict:
    checks = release.public_checks()
    if any(item.get("http_status") != 200 for url, item in checks.items() if url.startswith("https://")):
        raise RuntimeError("Public or protected site health check failed")
    if checks["model_catalog"].get("error") or not checks["model_catalog"].get("deployable_count"):
        raise RuntimeError("The live model catalog did not return available configurations")
    frontend = (source / "web/dist/index.html").read_bytes()
    script = re.search(rb'<script type="module"[^>]+src="(/assets/[^"]+\.js)"', frontend)
    if script is None:
        raise RuntimeError("Release index is missing its production entry point")
    request = urllib.request.Request(
        "https://coresome.eu/docs/model-catalog",
        headers={"Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        if script[1] not in response.read():
            raise RuntimeError("Public model catalog did not serve the new frontend")
    with urllib.request.urlopen("https://coresome.eu" + script[1].decode("ascii"), timeout=15) as response:
        if response.status != 200:
            raise RuntimeError("Public frontend entry asset could not be loaded")
    return checks | {"entry_asset": script[1].decode("ascii"), "model_page_verified": True}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-sha256", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run as root on the commercial service host")
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]{0,80}", args.release_id):
        parser.error("invalid release ID")
    if not re.fullmatch(r"[a-f0-9]{64}", args.backup_sha256):
        parser.error("invalid backup SHA-256")

    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backup = json.loads(release.BACKUP_STATUS.read_text())
        finished = datetime.fromisoformat(backup["completed_at"])
        if (
            backup["sha256"] != args.backup_sha256
            or backup["integrity"] != "ok"
            or backup["restore_drill"] != "ok"
            or backup["second_replica_verified"] is not True
            or backup["active_claims"] != 0
            or not timedelta(0) <= datetime.now(timezone.utc) - finished < timedelta(minutes=45)
        ):
            raise RuntimeError("A fresh encrypted backup and verified restore are required")
        if not release.migration_applied():
            raise RuntimeError("Production deployment schema is below the required baseline")
        release.verify_schema()
        before = protected_state()
        fleet = before["fleet"]
        if fleet["gpu_claims"] or fleet["active_instances"] or not fleet["gpus"] or fleet["mining"] != fleet["gpus"]:
            raise RuntimeError("Commercial rollout requires a quiet fleet")
        if len(before["docker"]) < 4:
            raise RuntimeError("The protected containers must be running")
        for url, check in release.public_checks().items():
            if url.startswith("https://") and check.get("http_status") != 200:
                raise RuntimeError("Baseline public route checks failed")
        state = release.install_release(args.source, args.release_id, activate=False, retain_assets=True)
        if release.control_snapshot() != fleet:
            raise RuntimeError("Fleet changed while staging the release")
        release.switch_release(state["release"])
        try:
            release.run(["systemctl", "restart", release.SERVICE], timeout=60)
            if not release.wait_health():
                raise RuntimeError("Commercial service failed to become healthy")
            public = verify_public(args.source)
            if protected_state() != before:
                raise RuntimeError("Protected production state changed during rollout")
        except BaseException:
            release.switch_release(state["previous"])
            release.run(["systemctl", "restart", release.SERVICE], timeout=60)
            if not release.wait_health():
                raise RuntimeError("The previous commercial release failed its health check")
            raise

        print(json.dumps({
            "release": args.release_id,
            "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "backup_sha256": args.backup_sha256,
            "fleet": {
                key: fleet[key] for key in ("hosts_online", "gpus", "mining", "gpu_claims", "active_instances")
            },
            "protected_container_identities_preserved": True,
            "financial_and_legal_state_preserved": True,
            "public_checks": public,
        }, indent=2))


if __name__ == "__main__":
    main()
