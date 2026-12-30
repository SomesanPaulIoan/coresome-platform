"""Install only the welcome flow and commercial assets under the shared release lock."""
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
from scripts.phase24.deploy import check_health, site, workspace
from scripts.phase26_1.release import commercial, restart, public

PREVIOUS = "refinement-web-92f1ee3f008c"
BASE = {
    "commercial/service.py": "0155fd5d7c44d5b32a8cb7e3eaf1297b0001dff8424444fd2ec623faeda2216b",
    "commercial/discovery.py": "15b0fb7096d76cf99249196ca3a7dcbb6e24a82704b4d728677715d03955554b",
    "commercial/promotions.py": "ada9edc55471efb872bf8cc9d17d061192a45a4f15675f7f500d2d818dd44b88",
    "commercial/transactional_email.py": "1bade7ce0838bb9a1b3b46b0d64c7690fc668f84cd26276b176cfc27cb7e7b0f",
    "commercial/email_delivery.py": "5d2cf465632f0ba3d0be229edd9ef764ecc49a0425a1cb7bc353ed8404f491fd",
    "commercial/gallery.py": "37a800e508b54090552e2fec388172d7821edc9582647ec23b117a03129df9aa",
    "web/dist/index.html": "e241c899be0cdd0c3fac402c1a7a2035e19ff2917b42bdc7a8a76986d0975e06",
}
FILES = tuple(k for k in BASE if k.startswith("commercial/"))


def protected():
    # Keep customer records and financial totals in memory only.
    return (workspace.protected_state(), commercial.financial_snapshot(),
            commercial.psql("SELECT count(*) FROM users; SELECT count(*) FROM early_requests; "
                            "SELECT count(*) FROM legal_acceptances; "
                            "SELECT count(*),sum(amount_units) FROM real_credit_ledger;"),
            site.docs.fetch("https://coresome.eu/api/v1/public/showcase")[1])


def run(revision, activate):
    previous = site.docs.CURRENT.resolve(strict=True)
    if previous.name != PREVIOUS or any(
        hashlib.sha256((previous / k).read_bytes()).hexdigest() != v for k, v in BASE.items()
    ):
        raise RuntimeError("Reconcile the current production release first")
    for name in FILES:
        path = ROOT / name
        if not path.is_file() or path.is_symlink():
            raise RuntimeError("Unexpected commercial overlay")
        compile(path.read_text(), name, "exec")
    site.docs.validate_config(json.loads(site.docs.CONFIG_PATH.read_text()))
    report = dict(previous=previous.name, backup=site.verify_backup(), services=len(check_health()),
                  work=site.docs.active_work())
    workspace.require_idle_gateway()
    initial = protected()
    if any(report["work"].values()) or len(initial[0][0]) < 4:
        raise RuntimeError("Wait for idle workloads and healthy protected containers")
    if not activate:
        return dict(report, preflight=True)
    name = "welcome-" + revision
    installed = commercial.install_release(ROOT, name, activate=False, retain_assets=True, backend_overlay=FILES)
    if site.docs.CURRENT.resolve() != previous or protected() != initial or any(site.docs.active_work().values()):
        raise RuntimeError("Production state changed while staging")
    workspace.require_idle_gateway()
    try:
        restart(installed["release"])
        checks = public()
        status, page, _ = site.docs.fetch("https://coresome.eu/early-access")
        if status != 200 or b"Your first $10 are on us." not in page:
            raise RuntimeError("Welcome metadata missing")
        for path in (ROOT / "web/dist/assets").glob("EarlyAccess-*"):
            if site.docs.fetch("https://coresome.eu/assets/" + path.name)[1] != path.read_bytes():
                raise RuntimeError("Unexpected welcome asset")
        if len(check_health()) != report["services"] or protected() != initial or any(site.docs.active_work().values()):
            raise RuntimeError("Protected state changed during release")
        return dict(report, release=name, public=checks, protected_unchanged=True,
                    service_restarts=[commercial.SERVICE], migrations=0)
    except BaseException:
        restart(previous)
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
