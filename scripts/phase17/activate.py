#!/usr/bin/env python3
"""Activate the included-resources release after backup and fleet validation."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from commercial.config import load_config
from coresome.included_resources import RIG2_GPU_MODEL, RIG2_SYSTEM_RAM_GIB, SYSTEM_RAM_POLICY_KEY
from scripts.legal.deploy_legal_package import write_config_atomic
from scripts.phase14 import deploy_control_release as control
from scripts.phase16 import deploy_deployment_experience as commercial

CONTROL_CONFIG = Path("/etc/coresome/config.json")
LEGAL_MANIFEST = "docs/legal/manifest-phase17.json"


def request_json(url: str) -> dict:
    request = urllib.request.Request(url, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def control_sql(sql: str) -> str:
    return subprocess.check_output(
        ["docker", "exec", "-i", "coresome-postgres", "psql", "-XAt",
         "-v", "ON_ERROR_STOP=1", "-U", "postgres", "-d", control.DATABASE],
        input=sql, text=True, timeout=60, stderr=subprocess.PIPE,
    ).strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-sha256", required=True)
    parser.add_argument("--agent-version", required=True)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--adaptive-cpu", action="store_true")
    mode.add_argument("--included-system-ram", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0:
        raise SystemExit("Run release activation as root on the Coresome control host")

    backup = json.loads(control.BACKUP_STATUS.read_text())
    if (
        backup["sha256"] != args.backup_sha256 or backup["integrity"] != "ok"
        or backup["restore_drill"] != "ok" or not backup["second_replica_verified"]
    ):
        raise RuntimeError("The verified encrypted backup gate did not pass")

    before = commercial.control_snapshot()
    expected_hosts = int(before["hosts_online"])
    updated_agents = int(control_sql(
        "SELECT count(*) FROM hosts WHERE status='ONLINE' AND agent_version="
        + "'" + args.agent_version.replace("'", "''") + "';"
    ))
    if not expected_hosts or updated_agents != expected_hosts:
        raise RuntimeError("Every online agent must have the verified workspace telemetry release")
    if before["gpu_claims"] or before["active_instances"] or before["mining"] != before["gpus"]:
        raise RuntimeError("Activation requires a quiet rollout window for the control and commercial restarts")

    ids = commercial.protected_docker_ids()
    financial = commercial.financial_snapshot()
    acceptances = commercial.psql("SELECT count(*) FROM legal_acceptances;")
    policy_key = "adaptive_cpu_effective_at" if args.adaptive_cpu else "included_resources_effective_at"
    manifest_path = "docs/legal/manifest-phase17-1.json" if args.adaptive_cpu else LEGAL_MANIFEST
    if args.included_system_ram:
        policy_key = SYSTEM_RAM_POLICY_KEY
        manifest_path = "docs/legal/manifest-phase17-2.json"
    documents = json.loads((args.source / manifest_path).read_text())
    versions = {item["slug"]: item["version"] for item in documents["documents"]}
    previous_control = json.loads(CONTROL_CONFIG.read_text())
    previous_commercial = json.loads(commercial.CONFIG_PATH.read_text())
    effective = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if args.adaptive_cpu and not previous_control.get("included_resources_effective_at"):
        raise RuntimeError("Activate included resources before adaptive CPU")
    if args.included_system_ram and not previous_control.get("adaptive_cpu_effective_at"):
        raise RuntimeError("Activate adaptive CPU before the included system RAM policy")
    control_config = previous_control | {policy_key: effective}
    commercial_config = previous_commercial | {
        policy_key: effective,
        "billing": previous_commercial["billing"] | {"terms_version": versions["terms"]},
        "legal_operations": previous_commercial["legal_operations"] | {
            "package_version": documents["package_version"],
            "publication_date": documents["publication_date"],
            "effective_date": documents["effective_date"],
            "manifest_path": manifest_path,
            "document_versions": versions,
        },
    }
    backup_dir = Path("/var/backups/coresome") / args.release_id
    backup_dir.mkdir(mode=0o700)
    with tempfile.NamedTemporaryFile(mode="w", dir=backup_dir) as candidate:
        json.dump(commercial_config, candidate)
        candidate.flush()
        load_config(candidate.name)
    for name, old_path in (("control", CONTROL_CONFIG), ("commercial", commercial.CONFIG_PATH)):
        target = backup_dir / f"{name}.json"
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as stream:
            stream.write(old_path.read_bytes())

    migration = "004_workspace_filesystem_sample"
    schema_version = f"postgres:{migration}"
    if control_sql(f"SELECT count(*) FROM schema_migrations WHERE version='{schema_version}';") != "1":
        sql = (args.source / "migrations/postgres" / f"{migration}.sql").read_text()
        control_sql(
            "BEGIN;\nSET LOCAL ROLE coresome_control_owner;\n" + sql
            + f"\nINSERT INTO schema_migrations(version, applied_at) VALUES ('{schema_version}', "
              "EXTRACT(EPOCH FROM NOW()));\nCOMMIT;"
        )

    control_state = None
    commercial_state = None
    try:
        # Keep the older commercial app out of the brief policy transition.
        commercial.run(["systemctl", "stop", commercial.SERVICE], timeout=45)
        commercial.run(["systemctl", "stop", control.SERVICE], timeout=45)
        control_state = control.install(args.source, args.release_id)
        write_config_atomic(CONTROL_CONFIG, control_config)
        commercial.run(["systemctl", "start", control.SERVICE], timeout=45)
        if not control.healthy():
            raise RuntimeError("Control-plane health check failed")
        for _ in range(25):
            telemetry = control_sql(
                "SELECT count(*) FROM hosts WHERE status='ONLINE' "
                "AND workspace_filesystem_json IS NOT NULL AND "
                "last_seen > EXTRACT(EPOCH FROM NOW()) - 25;"
            )
            if int(telemetry) == expected_hosts:
                break
            time.sleep(2)
        else:
            raise RuntimeError("Fresh workspace filesystem telemetry is incomplete")
        commercial_state = commercial.install_release(args.source, args.release_id)
        write_config_atomic(commercial.CONFIG_PATH, commercial_config)
        commercial.run(["systemctl", "start", commercial.SERVICE], timeout=45)
        if not commercial.wait_health():
            raise RuntimeError("Commercial health check failed")

        pricing = request_json(f"https://coresome.eu/api/v1/public/pricing?v={time.time_ns()}")
        if pricing.get(policy_key) != effective:
            raise RuntimeError("Public pricing has not activated the included-resources policy")
        offers = request_json(f"https://coresome.eu/api/v1/public/offers?v={time.time_ns()}")
        if not any(item["deployable"] for item in offers["offers"]):
            raise RuntimeError("No online GPU offer satisfies the included-resources policy")
        if args.adaptive_cpu or args.included_system_ram:
            count = 5 if args.included_system_ram else 1
            offer = next(
                item for item in offers["offers"] if item["deployable"]
                and (not args.included_system_ram or item["model"] == RIG2_GPU_MODEL)
            )
            query = urllib.parse.urlencode({
                "offer_id": offer["id"], "template_id": "ubuntu-cuda", "gpu_count": count,
            })
            quote = request_json(f"https://coresome.eu/api/v1/public/pricing/quote?{query}")
            if (
                len(quote.get("quote_signature", "")) != 64
                or quote["configuration"]["vcpus"] != count * offer["standard_package"]["vcpus_per_gpu"]
                or quote["stopped_totals"]["per_hour_usd"] != 0
            ):
                raise RuntimeError("The live signed quote disagrees with the host offer")
            if args.included_system_ram and (
                quote["configuration"]["vcpus"] != 40
                or quote["configuration"]["memory_gib"] != count * RIG2_SYSTEM_RAM_GIB
                or offer["standard_package"]["nominal_vram_gib_per_gpu"] != 24
                or offers["fleet"]["available_gpu_count"] != 20
            ):
                raise RuntimeError("The live fleet did not quote all 20 GPUs with the approved system RAM")
        public = commercial.public_checks()
        failed_routes = {
            url: result for url, result in public.items()
            if url.startswith("https://") and result.get("http_status") != 200
        }
        if failed_routes:
            raise RuntimeError(f"Public route verification failed: {failed_routes}")
        if commercial.financial_snapshot() != financial:
            raise RuntimeError("Financial or invitation records changed during rollout")
        if commercial.psql("SELECT count(*) FROM legal_acceptances;") != acceptances:
            raise RuntimeError("Historical legal acceptances changed during rollout")
        if commercial.protected_docker_ids() != ids or commercial.control_snapshot() != before:
            raise RuntimeError("Protected services or fleet claims changed during rollout")

        frontend = args.source / "web/dist/index.html"
        evidence = {
            "release": args.release_id, "effective_at": effective, "policy": policy_key,
            "backup_sha256": args.backup_sha256, "agent_version": args.agent_version,
            "legal_package": documents["package_version"], "historical_acceptances": int(acceptances),
            "financial_preserved": True, "fleet": before, "protected_containers_preserved": True,
            "public": public, "frontend_index_sha256": hashlib.sha256(frontend.read_bytes()).hexdigest(),
            "control": control_state, "commercial": commercial_state,
        }
        (backup_dir / "evidence.json").write_text(json.dumps(evidence, indent=2) + "\n")
        print(json.dumps(evidence, sort_keys=True))
    except BaseException:
        for unit in (commercial.SERVICE, control.SERVICE):
            subprocess.run(["systemctl", "stop", unit], check=False, timeout=45)
        if commercial_state:
            commercial.switch_release(commercial_state["previous"])
        if control_state:
            control.switch(control_state["previous"])
        write_config_atomic(commercial.CONFIG_PATH, previous_commercial)
        write_config_atomic(CONTROL_CONFIG, previous_control)
        for unit in (control.SERVICE, commercial.SERVICE):
            subprocess.run(["systemctl", "start", unit], check=False, timeout=45)
        raise


if __name__ == "__main__":
    main()
