#!/usr/bin/env python3
"""Install reviewed Creator Studio browser assets in an idle workspace gateway."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase8 import deploy_documentation_release as docs
from scripts.phase16.deploy_deployment_experience import protected_financial_snapshot, stable_workload_placement
from scripts.phase21 import deploy_studio as gateway
from scripts.phase22.deploy_docs import verify_backup


FILES = (
    "gateway/static/application.html",
    "gateway/static/application.js",
    "gateway/static/creator-studio.js",
)


def protected_state():
    return docs.protected_docker_ids(), protected_financial_snapshot(), stable_workload_placement()


def require_idle_gateway():
    config = json.loads(Path("/etc/coresome-gateway/config.json").read_text())
    listeners = [int(config.get(key, default)) for key, default in
                 (("workspace_port", 29481), ("jupyter_port", 29482))]
    connections = docs.run(["ss", "-Htn", "state", "established",
                            "( " + " or ".join(f"sport = :{port}" for port in listeners) + " )"], timeout=10)
    if connections:
        raise RuntimeError("The workspace gateway has established customer connections. Wait for them to drain.")


def deploy(source, release_id):
    backup = verify_backup()
    initial = protected_state()
    if len(initial[0]) < 4:
        raise RuntimeError("Creator Studio rollout needs healthy protected containers.")
    gateway.wait_gateway()
    require_idle_gateway()
    gateway.GATEWAY_FILES = FILES
    previous, candidate = gateway.install_gateway(source, release_id)
    if protected_state() != initial:
        raise RuntimeError("Production state changed while staging Creator Studio.")
    require_idle_gateway()
    gateway.switch_gateway(candidate)
    try:
        docs.run(["systemctl", "restart", gateway.GATEWAY_SERVICE], timeout=60)
        gateway.wait_gateway()
        if protected_state() != initial:
            raise RuntimeError("Workloads, financial records or protected container identities changed during rollout.")
        for url in ("https://coresome.eu/apps", "https://zecelaexamene.ro/", "https://zecelainfo.ro/"):
            status, _, _ = docs.fetch(url)
            if status != 200:
                raise RuntimeError("An existing public route failed verification.")
    except BaseException:
        gateway.switch_gateway(previous)
        docs.run(["systemctl", "restart", gateway.GATEWAY_SERVICE], timeout=60)
        gateway.wait_gateway()
        raise
    return {"release": release_id, "rollback_release": previous.name, "gateway_role_health": True,
            "protected_sites_and_financial_state_preserved": True,
            "backup": backup, "asset_sha256": {name: hashlib.sha256((candidate / name).read_bytes()).hexdigest()
                                              for name in FILES}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch(r"creator-studio-pro-[a-f0-9]{7,16}", args.release_id):
        parser.error("Use a source revision and run on the production gateway host as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(deploy(args.source, args.release_id), indent=2))


if __name__ == "__main__":
    main()
