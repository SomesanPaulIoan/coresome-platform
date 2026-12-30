"""Install only Early Access onboarding and commercial assets under the shared release lock."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase24.deploy import check_health, site, workspace
from scripts.phase26_1.release import commercial, restart, public
from scripts.phase26_3.release import protected

PREVIOUS = "welcome-mail-3e5eb3b73ca3"
BASE = {
    "commercial/service.py": "30476cb1e5426e64f9fe39f7e8045069361fadf8cac53c605d810c797e566326",
    "commercial/server.py": "f4754febb5a13bc3f7e846b3870ba3c54caa7b62e35942c8c9f7b779277d6aed",
    "commercial/discovery.py": "abbb0aa9a0ae4436276e7b57e09fd2d8cfd532ff93c3505450de2b008a2ad6a1",
    "commercial/promotions.py": "f2ba8cd8c56ea89ba7f57b4a4da3b083468b901c7cba51d80249a02fc23452bf",
    "commercial/email_delivery.py": "698fe8a45fd7314d9047642bcbb23ef22894f5f46f5cd9feffbed85d669e1082",
    "commercial/transactional_email.py": "c646f234e6b277d183c735dd6f5c05eb147eb7cec3451b2c67f559511c5f937a",
    "web/dist/index.html": "2b6bf4cc47e4e3a3cccb6fe0b9944dc972694788ba89afb7824f19f93f7599e5",
}
FILES = tuple(k for k in BASE if k.startswith("commercial/"))


def healthy():
    # Allow socket-activated proxy workers to finish an idle transition.
    # Require the full set of services in one successful observation.
    for attempt in range(10):
        try:
            return check_health()
        except RuntimeError:
            if attempt == 9:
                raise
            time.sleep(3)


def run(revision, activate):
    previous = site.docs.CURRENT.resolve(strict=True)
    if previous.name != PREVIOUS or any(
        hashlib.sha256((previous / k).read_bytes()).hexdigest() != v for k, v in BASE.items()
    ):
        raise RuntimeError("Reconcile the current production release first")
    if commercial.psql(
        """SELECT count(*) FROM discovery_owner o JOIN users u ON u.id=o.user_id
           JOIN founder_notification_settings f ON f.id=1 AND lower(f.recipient_email)=lower(u.email)
           WHERE u.role='admin' AND u.status='APPROVED' AND u.email_verified=1
           AND u.mfa_enrolled_at IS NOT NULL AND f.enabled=1;"""
    ) != "1":
        raise RuntimeError("Check the verified notification owner")
    for name in FILES:
        path = ROOT / name
        if not path.is_file() or path.is_symlink():
            raise RuntimeError("Unexpected commercial overlay")
        compile(path.read_text(), name, "exec")
    assets = []
    for prefix in ("EarlyAccess", "Owner", "AuthPages", "AdminPage"):
        matches = list((ROOT / "web/dist/assets").glob(prefix + "-*"))
        if not any(path.suffix == ".js" for path in matches):
            raise RuntimeError("Incomplete onboarding bundle")
        assets.extend(matches)
    site.docs.validate_config(json.loads(site.docs.CONFIG_PATH.read_text()))
    report = dict(previous=previous.name, backup=site.verify_backup(), services=len(healthy()),
                  work=site.docs.active_work())
    workspace.require_idle_gateway()
    initial = protected()
    if any(report["work"].values()) or len(initial[0][0]) < 4:
        raise RuntimeError("Wait for idle workloads and healthy protected containers")
    if not activate:
        return dict(report, preflight=True)
    name = "onboarding-" + revision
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
        for path in assets:
            if site.docs.fetch("https://coresome.eu/assets/" + path.name)[1] != path.read_bytes():
                raise RuntimeError("Unexpected onboarding asset")
        if len(healthy()) != report["services"] or protected() != initial or any(site.docs.active_work().values()):
            raise RuntimeError("Protected state changed during release")
        return dict(report, release=name, public=checks, onboarding_assets=len(assets), protected_unchanged=True,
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
