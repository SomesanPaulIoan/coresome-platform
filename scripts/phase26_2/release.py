"""Publish the Phase 26.2 commercial web distribution under the shared release lock."""
import argparse
from contextlib import redirect_stdout
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24.deploy import check_health, site, workspace

PREVIOUS = "refinement-web-b63a3864cf80"
ENTRY = "web/dist/assets/index-BzAwdVEu.js"
DIGEST = "077978cf3caaa5c42ba740f400d66e21767f56461d93369eba4355eec43852f2"
ORIGIN = "https://coresome.eu"


def public_snapshot():
    status, gallery, _ = site.docs.fetch(ORIGIN + "/api/v1/public/showcase")
    if status != 200 or not json.loads(gallery)["projects"]:
        raise RuntimeError("Published gallery unavailable")
    for route in ("/", "/gpu-cloud", "/showcase", "/early-access"):
        status, page, _ = site.docs.fetch(ORIGIN + route)
        if status != 200 or ('rel="canonical" href="' + ORIGIN + route + '"').encode() not in page:
            raise RuntimeError("Public document check failed for " + route)
    if site.docs.fetch(ORIGIN + "/api/v1/admin/showcase")[0] != 401:
        raise RuntimeError("Missing owner authorization boundary")
    return gallery


def run(revision, activate):
    previous = site.docs.CURRENT.resolve(strict=True)
    if previous.name != PREVIOUS or hashlib.sha256((previous / ENTRY).read_bytes()).hexdigest() != DIGEST:
        raise RuntimeError("Reconcile intervening production changes first")
    report = {"previous": previous.name, "backup": site.verify_backup(), "services": len(check_health())}
    workspace.require_idle_gateway()
    report["work"] = site.docs.active_work()
    if any(report["work"].values()):
        raise RuntimeError("Wait for the agreed idle release window")
    before = workspace.protected_state()
    gallery = public_snapshot()
    if not activate:
        return {**report, "preflight": True}
    name = "refinement-web-" + revision
    receipt = io.StringIO()
    try:
        with redirect_stdout(receipt):
            site.deploy(ROOT, name)
        report.update(json.loads(receipt.getvalue()))
        if (len(check_health()) != report["services"] or public_snapshot() != gallery
                or workspace.protected_state() != before):
            raise RuntimeError("Public gallery, services, finances or workloads changed")
        return {**report, "published_gallery_unchanged": True, "gateway_idle_at_start": True}
    except BaseException:
        if site.docs.CURRENT.resolve().name == name:
            site.docs.restore_release(str(previous))
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a committed release and the authorized release operator.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(run(args.revision, args.activate), indent=2))
