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


def verify(*, docs_only=False):
    public = site.docs.CURRENT.resolve(strict=True)
    gateway = (workspace.gateway.GATEWAY / "current").resolve(strict=True)
    expected = (("phase242-web-afac0ebb43a8", "phase242-workspace-afac0ebb43a8") if docs_only else
                ("phase241-web-ed85d498fcec", "phase242-workspace-d3eb880118ba"))
    if (public.name, gateway.name) != expected:
        raise RuntimeError("The reviewed web or gateway baseline changed.")
    workspace.require_idle_gateway()
    if any(site.docs.active_work().values()):
        raise RuntimeError("Wait for active workloads to finish without intervention.")
    return {"services": check_health(), "backup": site.verify_backup(), "workloads": site.docs.active_work()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--docs-only", action="store_true", help="Update the guides after qualification. Leave the gateway untouched.")
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a reviewed 12-character commit prefix on the VPS as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        health = verify(docs_only=args.docs_only)
        if args.check:
            print(json.dumps(health, indent=2))
        elif args.docs_only:
            site.deploy(Path(__file__).resolve().parents[2], "phase242-web-" + args.revision)
        else:
            deploy(Path(__file__).resolve().parents[2], args.revision, prefix="phase242")
