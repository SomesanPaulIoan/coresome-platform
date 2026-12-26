#!/usr/bin/env python3
"""Stage scheduler-managed cache imports without changing commercial policies."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome.cache_reservations import approved_cache_manifest
from scripts.legal.deploy_legal_package import write_config_atomic
from scripts.phase14 import deploy_control_release as control
from scripts.phase17.activate import CONTROL_CONFIG, control_sql
from scripts.phase19.deploy_catalog_experience import protected_state
from scripts.phase16.deploy_deployment_experience import public_checks

SCHEMA = "postgres:005_model_cache_storage_reservations"
AUTO_IMPORTS = {
    "rig1": ["qwen3-14b-awq"],
    "rig2": ["wan2.2-ti2v-5b", "qwen2.5-72b-instruct-awq"],
    "rig3": ["flux2-klein-4b-fp8"],
    "rig4": ["flux2-klein-4b-fp8"],
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-sha256", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch(r"phase20-2-cache-[a-f0-9]{7,12}", args.release_id):
        parser.error("run as root with the approved release identity")
    if not re.fullmatch(r"[a-f0-9]{64}", args.backup_sha256):
        parser.error("invalid backup SHA-256")
    manifests = args.source / "coresome/model_cache_manifests"
    for ids in AUTO_IMPORTS.values():
        for cache_id in ids:
            approved_cache_manifest(str(manifests.resolve()), cache_id)

    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backup = json.loads(control.BACKUP_STATUS.read_text())
        if not (
            backup["sha256"] == args.backup_sha256
            and backup["integrity"] == backup["restore_drill"] == "ok"
            and backup["second_replica_verified"] is True and backup["active_claims"] == 0
            and timedelta(0) <= datetime.now(timezone.utc) - datetime.fromisoformat(backup["completed_at"]) < timedelta(minutes=45)
        ):
            raise RuntimeError("fresh encrypted backup and restore evidence required")
        previous_config = json.loads(CONTROL_CONFIG.read_text())
        before = protected_state()
        wanted = {"hosts": 4, "gpus": 20, "mining": 20, "claims": 0, "active": 0}
        if control.snapshot() != wanted or len(before["docker"]) < 4:
            raise RuntimeError("the scheduler rollout requires a healthy idle fleet")
        if control_sql("SELECT count(*) FROM hosts WHERE agent_version = '0.4.16' AND status = 'ONLINE';") != "4":
            raise RuntimeError("all agents must be on the recorded previous release")
        if control_sql("SELECT count(*) FROM commands WHERE kind = 'model_cache_sync' AND state IN ('pending', 'inflight');") != "0":
            raise RuntimeError("a legacy model cache write is still queued")
        cache_jobs = control_sql(f"SELECT count(*) FROM schema_migrations WHERE version='{SCHEMA}';")
        if cache_jobs == "0":
            migration = (args.source / "migrations/postgres/005_model_cache_storage_reservations.sql").read_text()
            control_sql(
                "BEGIN; SET LOCAL lock_timeout='3s'; SET LOCAL ROLE coresome_control_owner;\n"
                + migration
                + f"\nINSERT INTO schema_migrations(version, applied_at) VALUES ('{SCHEMA}', EXTRACT(EPOCH FROM NOW())); COMMIT;"
            )
        elif control_sql("SELECT count(*) FROM model_cache_storage_reservations WHERE released_at IS NULL;") != "0":
            raise RuntimeError("unreconciled cache storage commitments prohibit an older-release rollback")
        state = None
        try:
            control.run(["systemctl", "stop", control.SERVICE])
            state = control.install(args.source, args.release_id)
            write_config_atomic(CONTROL_CONFIG, previous_config | {
                "model_cache_manifest_dir": "/opt/coresome/current/coresome/model_cache_manifests",
                "model_cache_auto_hosts": AUTO_IMPORTS,
            })
            restarted_at = time.time()
            control.run(["systemctl", "start", control.SERVICE])
            if not control.healthy():
                raise RuntimeError("the staged scheduler did not become healthy")
            for _ in range(25):
                if control_sql(
                    f"SELECT count(*) FROM hosts WHERE status='ONLINE' AND last_seen > {int(restarted_at)};"
                ) == "4":
                    break
                time.sleep(2)
            else:
                raise RuntimeError("fresh fleet heartbeats were not restored")
            if protected_state() != before or control.snapshot() != wanted:
                raise RuntimeError("the protected production state changed during scheduler rollout")
            checks = public_checks()
            if any(value.get("http_status") != 200 for url, value in checks.items() if url.startswith("https://")):
                raise RuntimeError("a protected public route failed the rollout health check")
        except BaseException:
            if state is not None:
                control.run(["systemctl", "stop", control.SERVICE])
                control.switch(state["previous"])
            write_config_atomic(CONTROL_CONFIG, previous_config)
            control.run(["systemctl", "start", control.SERVICE])
            if not control.healthy():
                raise RuntimeError("previous scheduler health check failed after rollback")
            raise
        print(json.dumps({
            "release": args.release_id, "previous_release": Path(state["previous"]).name,
            "backup_sha256": args.backup_sha256, "completed_at": datetime.now(timezone.utc).isoformat(),
            "fleet": wanted, "schema": SCHEMA, "automatic_approved_models_by_host": AUTO_IMPORTS,
            "protected_services_and_finance_preserved": True,
        }, indent=2))


if __name__ == "__main__":
    main()
