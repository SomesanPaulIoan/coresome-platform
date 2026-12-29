"""Install the public site and the commercial service overlay under one release lock."""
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
from scripts.phase16 import deploy_deployment_experience as commercial

PREVIOUS = "homepage-11cc5b9580f3"
BASE = {
    "web/dist/assets/index-BbFsCipZ.js": "1456a8620b48c3a1a9b5cdbd3cf587bccb38febf4b14e39064f59824c8fc7f84",
    "commercial/service.py": "3ce8d0478a21e71294a582815192b4b5b9b1daf976e82fe61102fea2b38e728d",
    "commercial/server.py": "734f34e47c857addb4fbef5a8714ffbadc82e6acf39f166a46522abbe9192498",
    "commercial/transactional_email.py": "6f257f236adb9bcb77087aa5c23ed3de9860a7a2149adbf1a12c3ac868638f10",
    "commercial/email_delivery.py": "803d36fa8b1ff5eced9b5d3b31ab2e15587c3088092b706688c6e9d20950c069",
    "commercial/promotions.py": "3211cb9032904703c9476986552a84a76384e1854416028d67cef0ca22888b53",
}
MIGRATION = "commercial/migrations/postgres/031_discovery.sql"
FILES = (*[k for k in BASE if k.startswith("commercial/")], "commercial/discovery.py",
         "commercial/gallery.py", "commercial/migrations/054_discovery.sql", MIGRATION)
ORIGIN = "https://coresome.eu"


def restart(release):
    commercial.switch_release(str(release))
    commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=45)
    if not commercial.wait_health():
        raise RuntimeError("Commercial service did not recover")


def public():
    routes = ("/", "/gpu-cloud", "/showcase", "/showcase/light-over-the-ridge", "/early-access")
    for path in routes:
        status, body, mime = site.docs.fetch(ORIGIN + path)
        if status != 200 or "text/html" not in mime or ('rel="canonical" href="' + ORIGIN + path + '"').encode() not in body:
            raise RuntimeError("Unexpected public page " + path)
    for path in ("https://zecelaexamene.ro/", "https://zecelainfo.ro/"):
        if site.docs.fetch(path)[0] != 200:
            raise RuntimeError("Protected site did not respond")
    if site.docs.fetch(ORIGIN + "/api/v1/admin/showcase")[0] != 401:
        raise RuntimeError("Expected anonymous admin rejection")
    projects = json.loads(site.docs.fetch(ORIGIN + "/api/v1/public/showcase")[1])["projects"]
    if len(projects) != 6:
        raise RuntimeError("Unexpected gallery size")
    dist = ROOT / "web/dist"
    files = [*sorted((dist / "home").glob("hero.*")), *sorted((dist / "home").glob("reel.*")),
             dist / "home/ridge.m4a", dist / "social/home.jpg", *sorted((dist / "assets").glob("index-*.js"))]
    for file in files:
        status, data, mime = site.docs.fetch(ORIGIN + "/" + str(file.relative_to(dist)))
        if status != 200 or "text/html" in mime or not data or data != file.read_bytes():
            raise RuntimeError("Unexpected asset " + file.name)
    return dict(pages=len(routes), projects=len(projects), assets=len(files), protected_sites=2, admin_denied=True)


def run(revision, activate):
    previous = site.docs.CURRENT.resolve(strict=True)
    if previous.name != PREVIOUS or any(hashlib.sha256((previous / k).read_bytes()).hexdigest() != v for k, v in BASE.items()):
        raise RuntimeError("Reconcile installed release before deploying")
    for name in FILES:
        path = ROOT / name
        if not path.is_file() or path.is_symlink():
            raise RuntimeError("Unexpected overlay entry")
        if name.endswith(".py"):
            compile(path.read_text(), name, "exec")
    backup = site.verify_backup()
    site.docs.validate_config(json.loads(site.docs.CONFIG_PATH.read_text()))
    workspace.require_idle_gateway()
    initial = workspace.protected_state()
    work = site.docs.active_work()
    if any(work.values()) or len(initial[0]) < 4:
        raise RuntimeError("Wait for idle workloads and healthy services")
    if commercial.psql("SELECT count(*) FROM users WHERE role='admin' AND status='APPROVED' "
                       "AND email_verified=1 AND mfa_enrolled_at IS NOT NULL;") != "1":
        raise RuntimeError("Owner pinning requires an unambiguous verified owner")
    report = dict(previous=previous.name, backup=backup, work=work, healthy_services=len(check_health()))
    if not activate:
        return dict(report, preflight=True)
    name = "discovery-" + revision
    commercial.MIGRATION = ("postgres:031_discovery", Path(MIGRATION))
    report["migration"] = commercial.apply_migration(ROOT, commercial.financial_snapshot())
    commercial.psql("REVOKE INSERT,UPDATE,DELETE,TRUNCATE ON discovery_owner FROM coresome_commercial_app;")
    if commercial.psql("SET ROLE coresome_commercial_app; SELECT count(*) FROM discovery_owner;").splitlines()[-1] != "1":
        raise RuntimeError("Owner pin validation failed")
    release = commercial.install_release(ROOT, name, activate=False, retain_assets=True, backend_overlay=FILES)
    if workspace.protected_state() != initial or site.docs.active_work() != work:
        raise RuntimeError("Protected state changed before activation")
    workspace.require_idle_gateway()
    try:
        restart(release["release"])
        checks = public()
        check_health()
        if workspace.protected_state() != initial or site.docs.active_work() != work:
            raise RuntimeError("Protected state changed during release")
        return dict(report, release=name, public=checks, protected_unchanged=True)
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
