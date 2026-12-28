"""Install the reviewed browser pair and scoped workspace proxy, preserving configuration."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24.deploy import check_health, deploy, site, workspace

BASE = ("phase242-web-7838a1721062", "phase242-workspace-afac0ebb43a8")
GATEWAY_SHA256 = "a999320bb59a132ba91212a6b2fb4f5b041185d58cdf4fce2da1dad64fef0bb9"


def verify():
    public = site.docs.CURRENT.resolve(strict=True)
    gateway = (workspace.gateway.GATEWAY / "current").resolve(strict=True)
    if ((public.name, gateway.name) != BASE or
            hashlib.sha256((gateway / "gateway/server.py").read_bytes()).hexdigest() != GATEWAY_SHA256):
        raise RuntimeError("The reviewed web or gateway baseline changed.")
    workspace.require_idle_gateway()
    work = site.docs.active_work()
    if any(work.values()):
        raise RuntimeError("Wait for active workloads to finish without intervention.")
    compile((ROOT / "gateway/server.py").read_bytes(), "gateway/server.py", "exec")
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
            workspace.FILES = (*workspace.FILES, "gateway/server.py")
            deploy(ROOT, args.revision, prefix="phase243")
