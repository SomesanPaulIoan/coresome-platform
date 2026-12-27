#!/usr/bin/env python3
"""Roll out reviewed browser assets only, retaining the previous release pair."""
import argparse
import contextlib
import fcntl
import io
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase22 import deploy_creator_gateway as workspace, deploy_docs as site

SERVICES = ("coresome-control-plane", "coresome-commercial", "coresome-gateway",
            "coresome-public-ssh", "coresome-public-proxyd@commercial",
            "coresome-public-proxyd@jupyter", "coresome-public-proxyd@public-edge-v4",
            "coresome-public-proxyd@public-jupyter-v4", "coresome-public-proxyd@public-jupyter-v6")


def check_health():
    services = site.docs.run(["systemctl", "is-active", *SERVICES]).splitlines()
    if services != ["active"] * len(SERVICES):
        raise RuntimeError("Coresome service health check failed.")
    workspace.gateway.wait_gateway()
    return dict(zip(SERVICES, services))


def deploy(root, revision, *, prefix="phase24"):
    check_health()
    site.verify_backup()
    workspace.require_idle_gateway()
    if any(site.docs.active_work().values()):
        raise RuntimeError("Wait for active workloads to drain.")
    current = site.docs.CURRENT.resolve(strict=True)
    dist = root / "web/workspace-dist"
    assets = sorted((dist / "assets").iterdir())
    if not any(path.suffix == ".js" for path in assets) or not any(path.suffix == ".css" for path in assets):
        raise RuntimeError("Workspace bundle is incomplete.")
    workspace.FILES = (*workspace.FILES, "gateway/static/connect.html", "web/workspace-dist/index.html",
                       *(str(path.relative_to(root)) for path in assets))
    for path in workspace.FILES:
        if not (root / path).is_file() or (root / path).is_symlink():
            raise RuntimeError("Unexpected gateway bundle entry.")
    public = io.StringIO()
    with contextlib.redirect_stdout(public):
        site.deploy(root, prefix + "-web-" + revision)
    try:
        if any(site.docs.active_work().values()):
            raise RuntimeError("Workload state changed before gateway rollout.")
        gateway = workspace.deploy(root, prefix + "-workspace-" + revision)
    except BaseException:
        site.docs.restore_release(str(current))
        raise
    print(json.dumps({"web": json.loads(public.getvalue()), "workspace": gateway,
                      "services": check_health()}, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision", help="Reviewed Git commit prefix")
    parser.add_argument("--check", action="store_true", help="Read-only service and drain preflight")
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a 12-character commit prefix on the release host as root.")
    if args.check:
        workspace.require_idle_gateway()
        print(json.dumps({"services": check_health(), "workloads": site.docs.active_work()}))
    else:
        with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            deploy(Path(__file__).resolve().parents[2], args.revision)
