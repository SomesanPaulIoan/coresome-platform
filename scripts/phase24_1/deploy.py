#!/usr/bin/env python3
"""Roll out catalog and telemetry changes, then browser assets on an idle gateway."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase16 import deploy_deployment_experience as commercial
from scripts.phase22 import deploy_creator_gateway as workspace, deploy_docs as site
from scripts.phase22.deploy_apps_compatibility import verify_catalog
from scripts.phase24.deploy import check_health

BASE_SHA256 = "4f997022428326c8e41cb13782138c61266b78658abf62527500cb1102b9b005"
OVERLAY = "commercial/service.py"


def verify(root):
    backup = site.verify_backup()
    health = check_health()
    site.docs.validate_config(json.loads(site.docs.CONFIG_PATH.read_text()))
    old = site.docs.CURRENT.resolve(strict=True)
    if old.name != "phase24-web-1950787c585a" or hashlib.sha256((old / OVERLAY).read_bytes()).hexdigest() != BASE_SHA256:
        raise RuntimeError("The reviewed commercial baseline has changed.")
    if Path("/opt/coresome-gateway/current").resolve(strict=True).name != "phase24-workspace-1950787c585a":
        raise RuntimeError("The reviewed gateway baseline has changed.")
    compile((root / OVERLAY).read_bytes(), OVERLAY, "exec")
    assets = sorted((root / "web/workspace-dist/assets").iterdir())
    if not {".js", ".css"}.issubset({path.suffix for path in assets}):
        raise RuntimeError("Incomplete workspace bundle.")
    workspace.FILES = (*workspace.FILES, "gateway/static/connect.html", "web/workspace-dist/index.html",
                       *(str(path.relative_to(root)) for path in assets))
    for name in workspace.FILES:
        if not (root / name).is_file() or (root / name).is_symlink():
            raise RuntimeError("Unexpected gateway bundle entry.")
    state = workspace.protected_state()
    if len(state[0]) < 4:
        raise RuntimeError("Check protected services.")
    catalog = verify_catalog()
    if any(site.docs.active_work().values()):
        raise RuntimeError("Wait for active workloads to finish without intervention.")
    workspace.require_idle_gateway()
    return state, {"services": health, "backup": backup, "catalog": catalog, "workloads": site.docs.active_work()}


def restart():
    commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=45)
    if not commercial.wait_health():
        raise RuntimeError("Commercial service health check failed.")


def deploy(root, revision, check_only):
    initial, evidence = verify(root)
    if check_only:
        return evidence
    release = commercial.install_release(root, "phase241-web-" + revision, activate=False,
                                          retain_assets=True, backend_overlay=(OVERLAY,))
    if workspace.protected_state() != initial:
        raise RuntimeError("Protected state changed while preparing the release.")
    workspace.require_idle_gateway()
    commercial.switch_release(release["release"])
    try:
        restart()
        public = site.docs.verify_public(root)
        catalog = verify_catalog()
        check_health()
        if workspace.protected_state() != initial:
            raise RuntimeError("Placement, financial state or protected containers changed.")
        # Gateway helper repeats the idle and state checks immediately before switching.
        # It restores its own symlink and service on any failure.
        gateway = workspace.deploy(root, "phase241-workspace-" + revision)
    except BaseException:
        commercial.switch_release(release["previous"])
        restart()
        raise
    return {"release": Path(release["release"]).name, "rollback_release": Path(release["previous"]).name,
            "workspace": gateway, "public": public, "catalog": catalog, "services": check_health(),
            "backup": evidence["backup"], "workloads": site.docs.active_work(),
            "protected_state_preserved": initial == workspace.protected_state()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a reviewed 12-character commit prefix on the VPS as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(deploy(Path(__file__).resolve().parents[2], args.revision, args.check), indent=2))
