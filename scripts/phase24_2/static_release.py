#!/usr/bin/env python3
"""Ship only browser assets from the reviewed Phase 24.2 service baseline."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase24.deploy import check_health, deploy, site, workspace


def verify():
    public = site.docs.CURRENT.resolve(strict=True)
    gateway = (workspace.gateway.GATEWAY / "current").resolve(strict=True)
    if (public.name, gateway.name) != ("phase241-web-ed85d498fcec", "phase242-workspace-d3eb880118ba"):
        raise RuntimeError("The reviewed web or gateway baseline changed.")
    workspace.require_idle_gateway()
    if any(site.docs.active_work().values()):
        raise RuntimeError("Wait for active workloads to finish without intervention.")
    return {"services": check_health(), "backup": site.verify_backup(), "workloads": site.docs.active_work()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a reviewed 12-character commit prefix on the VPS as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        health = verify()
        if args.check:
            print(json.dumps(health, indent=2))
        else:
            deploy(Path(__file__).resolve().parents[2], args.revision, prefix="phase242")
