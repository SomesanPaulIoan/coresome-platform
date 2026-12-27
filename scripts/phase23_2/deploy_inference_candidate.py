#!/usr/bin/env python3
"""Ship the validated inference candidate with the customer endpoint gated off."""

import argparse
import fcntl
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase8 import deploy_documentation_release as docs
from scripts.phase16 import deploy_deployment_experience as commercial
from scripts.phase21 import deploy_studio as gateway
from scripts.phase22 import deploy_creator_gateway as protected
from scripts.phase22.deploy_docs import verify_backup

COMMERCIAL_FILES = (
    "commercial/inference.py", "commercial/server.py", "commercial/service.py",
    "commercial/migrations/053_inference_access.sql", "commercial/migrations/postgres/030_inference_access.sql",
    "coresome/inference_profiles.py",
)
GATEWAY_FILES = ("gateway/clients.py", "gateway/inference.py", "gateway/server.py", "gateway/ssh.py",
                 "coresome/inference_profiles.py")
MIGRATION = "postgres:030_inference_access"
MIGRATION_PATH = "commercial/migrations/postgres/030_inference_access.sql"


def apply_migration(source):
    applied = commercial.psql(f"SELECT count(*) FROM schema_migrations WHERE version='{MIGRATION}';")
    if applied == "1":
        return False
    if applied != "0":
        raise RuntimeError("The inference migration's previous state is invalid.")
    sql = (source / MIGRATION_PATH).read_text()
    commercial.psql(
        f"BEGIN; SET LOCAL ROLE {commercial.OWNER_ROLE};\n" + sql
        + f"\nINSERT INTO schema_migrations(version, applied_at) VALUES ('{MIGRATION}', EXTRACT(EPOCH FROM NOW()));\nCOMMIT;",
        timeout=120,
    )
    return True


def verify_gates():
    application = json.loads(commercial.CONFIG_PATH.read_text()).get("inference_api", {})
    edge = json.loads(Path("/etc/coresome-gateway/config.json").read_text()).get("inference_api", {})
    if application.get("origin") or application.get("managed_profiles") or edge.get("enabled"):
        raise RuntimeError("The candidate deployment requires the commercial inference gate to be disabled.")


def activate(source, release_id):
    backup = verify_backup()
    verify_gates()
    before = protected.protected_state()
    if len(before[0]) < 4:
        raise RuntimeError("Protected services must be healthy.")
    gateway.wait_gateway()
    protected.require_idle_gateway()
    database_changed = apply_migration(source)
    previous = commercial.install_release(source, release_id, activate=False, retain_assets=True,
                                          backend_overlay=COMMERCIAL_FILES)
    gateway.GATEWAY_FILES = GATEWAY_FILES
    old_gateway, candidate = gateway.install_gateway(source, release_id)
    if protected.protected_state() != before:
        raise RuntimeError("Protected state changed while preparing the candidate.")
    protected.require_idle_gateway()
    application_switched = gate_switched = False
    try:
        commercial.switch_release(previous["release"])
        application_switched = True
        commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=30)
        if not commercial.wait_health():
            raise RuntimeError("Commercial health check failed after the additive migration.")
        protected.require_idle_gateway()
        gateway.switch_gateway(candidate)
        gate_switched = True
        commercial.run(["systemctl", "restart", gateway.GATEWAY_SERVICE], timeout=30)
        gateway.wait_gateway()
        public = commercial.public_checks()
        docs.verify_public(source)
        settings = json.loads(Path("/etc/coresome-gateway/config.json").read_text())
        public_origins = [
            origin.rstrip("/") for origin in settings.get("jupyter_origins", ())
            if origin.rstrip("/") == "https://jupyter.coresome.eu"
        ]
        if len(public_origins) != 1:
            raise RuntimeError("The existing production Jupyter origin differs from the release boundary.")
        status, content, content_type = docs.fetch(public_origins[0] + "/inference/dep-00000000-0000-4000-8000-000000000001/v1/models")
        if (status != 404 or "application/json" not in content_type
                or json.loads(content).get("error", {}).get("code") != "unsupported_endpoint"):
            raise RuntimeError("The disabled inference route failed its production TLS check.")
        public["inference_route_tls"] = {"status": status, "candidate_disabled": True}
        verify_gates()
        if protected.protected_state() != before:
            raise RuntimeError("Protected placements, financial records or services changed during rollout.")
    except BaseException:
        if gate_switched:
            gateway.switch_gateway(old_gateway)
            commercial.run(["systemctl", "restart", gateway.GATEWAY_SERVICE], timeout=30)
            gateway.wait_gateway()
        if application_switched:
            commercial.switch_release(previous["previous"])
            commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=30)
            if not commercial.wait_health():
                raise RuntimeError("The restored application requires immediate operator verification.")
        raise
    return {"release": release_id, "migration_applied": database_changed, "customer_inference_enabled": False,
            "commercial_rollback_release": Path(previous["previous"]).name,
            "gateway_rollback_release": old_gateway.name, "gateway_role_health": True,
            "public_checks": public, "backup": backup, "protected_state_preserved": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch(r"inference-candidate-[a-f0-9]{7,16}", args.release_id):
        parser.error("Use a committed source revision in the managed production operator context.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(activate(args.source, args.release_id), indent=2))


if __name__ == "__main__":
    main()
