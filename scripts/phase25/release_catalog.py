"""Install the qualified catalog UI only. Keep the existing services, accounts and runtime allowlists."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24.deploy import check_health, site, workspace

BASE = ("phase243-web-0384be731c82", "phase243-workspace-457a060cd83e")


def verify():
    public = site.docs.CURRENT.resolve(strict=True)
    gateway = (workspace.gateway.GATEWAY / "current").resolve(strict=True)
    if (public.name, gateway.name) != BASE:
        raise RuntimeError("The reviewed service baseline changed.")
    workspace.require_idle_gateway()
    work = site.docs.active_work()
    if any(work.values()):
        raise RuntimeError("Wait for active workloads to finish without intervention.")
    return {"services": check_health(), "backup": site.verify_backup(), "workloads": work}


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
            site.deploy(ROOT, "phase25-web-" + args.revision)
