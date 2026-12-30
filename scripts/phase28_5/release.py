"""Release customer-facing product identity in a locked, idle commercial and gateway window."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase28_1.release import (
    CONFIG, EDGE, activate, check_pages, commercial, digest, healthy, idle, protected, restart, site,
)
from scripts.phase28_3.release import assets, check_live
from scripts.phase28_5.audit import audit

BASE = json.loads((ROOT / "docs/evidence/phase28-4/deployment.json").read_bytes())
LISTING = json.loads((ROOT / "docs/evidence/phase28-3/deployment.json").read_bytes())
BACK = ("commercial/service.py", "commercial/transactional_email.py")
FRONT = ("gateway/static/application.js", "gateway/static/image-studio.js")
INSTALLED = {**BASE["sha256"], BACK[1]:"86495e8c24a237aa567d712fe772669859c045ab25844de5af2cf69529ffce9b"}
DIST = Path("web/dist")
GATEWAY_CONFIG = Path("/etc/coresome-gateway/config.json")


def verify(web, gateway, expected):
    for name, value in expected.items():
        path = (gateway if name.startswith("gateway/") else web) / name
        if path.is_symlink() or digest(path) != value:
            raise RuntimeError("Review release file " + name)


def pages(dist):
    files = assets(dist)
    entry = next(k for k in files if k.startswith("assets/index-"))
    code = (dist / entry).read_text()
    for module in ("DashboardPages", "InstancePage", "workload", "DocsPortal", "DeployPage"):
        name = re.search(r"assets/" + module + r"-[\w-]+\.js", code)[0]
        files[name] = digest(dist / name)
    return files


def run(action, revision):
    if (ROOT / "revision").read_text().strip() != revision:
        raise RuntimeError("Review staged revision")
    current = site.docs.CURRENT
    edge = EDGE.GATEWAY / "current"
    baseline = current.parent / "releases" / BASE["commercial"]
    old_edge = edge.parent / "releases" / BASE["gateway"]
    release = "identity285-" + revision[:12]
    candidate, gateway = baseline.parent / release, old_edge.parent / release
    rollback = action == "rollback"
    before, previous = (candidate, gateway) if rollback else (baseline, old_edge)
    target, workspace = (baseline, old_edge) if rollback else (candidate, gateway)
    changed = {**INSTALLED, **{name:digest(ROOT / name) for name in BACK + FRONT}}
    if {k for k in INSTALLED if INSTALLED[k] != changed[k]} != set(BACK + FRONT):
        raise RuntimeError("Unexpected change set")
    conf = CONFIG.read_bytes(), GATEWAY_CONFIG.read_bytes()
    if json.loads(conf[0])["image_studio"].get("temporary"):
        raise RuntimeError("Temporary access window in progress")
    if current.resolve() != before or edge.resolve() != previous:
        raise RuntimeError("Concurrent release")
    verify(baseline, old_edge, INSTALLED)
    if rollback:
        verify(candidate, gateway, changed)
    old, new = pages(baseline / DIST), pages(ROOT / DIST)
    if assets(baseline / DIST) != LISTING["assets"] or old["index.html"] == new["index.html"]:
        raise RuntimeError("Review web bundle")
    if any(old[key] != new[key] for key in old.keys() & new.keys() if key != "index.html"):
        raise RuntimeError("A retained asset changed")
    check_live(before / DIST, new if rollback else old)
    check_pages()
    if action != "check":
        idle()
    prior = protected()
    if len(healthy()) != 9 or len(prior[0][0]) < 4:
        raise RuntimeError("Review service health and protected containers")
    report = dict(source=revision, action=action, previous=before.name, previous_gateway=previous.name,
                  backup=site.verify_backup(), assets=old if rollback else new,
                  sha256=INSTALLED if rollback else changed, saved_products=audit())
    if action == "check":
        return dict(report, work=site.docs.active_work())
    if not rollback:
        installed = commercial.install_release(ROOT, release, activate=False, retain_assets=True, backend_overlay=BACK)
        EDGE.GATEWAY_FILES = FRONT
        was, staged = EDGE.install_gateway(ROOT, release)
        if (was, staged, Path(installed["previous"]), Path(installed["release"])) != (previous, workspace, before, target):
            raise RuntimeError("Release pointers changed")
        subprocess.run([sys.executable, "-IB", "-c",
                        "import sys; sys.path.insert(0,sys.argv[1]); from commercial.service import CommercialService",
                        str(target)], check=True)
    verify(target, workspace, report["sha256"])
    if pages(target / DIST) != report["assets"]:
        raise RuntimeError("Unexpected installed bundle")

    def unchanged(web, gateway):
        if (current.resolve() != web or edge.resolve() != gateway or prior != protected()
                or conf != (CONFIG.read_bytes(), GATEWAY_CONFIG.read_bytes()) or audit() != report["saved_products"]):
            raise RuntimeError("Production invariants changed")

    unchanged(before, previous)
    idle()
    try:
        activate(workspace)
        idle()
        restart(target)
        verify(target, workspace, report["sha256"])
        check_pages()
        check_live(target / DIST, report["assets"])
        if len(healthy()) != 9:
            raise RuntimeError("Review service health")
        unchanged(target, workspace)
        return dict(report, release=target.name, gateway=workspace.name, protected_unchanged=True,
                    settings_unchanged=True, restarts=[EDGE.GATEWAY_SERVICE, commercial.SERVICE],
                    migrations=0, services=9, public_bytes_match=True, utc=datetime.now(timezone.utc).isoformat())
    except BaseException:
        try:
            if current.resolve() == target:
                restart(before)
        finally:
            if edge.resolve() == workspace:
                activate(previous)
        unchanged(before, previous)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check","deploy","rollback"])
    parser.add_argument("revision")
    args = parser.parse_args()
    if os.geteuid() or ROOT.parent != Path("/root") or not re.fullmatch("[a-f0-9]{40}", args.revision):
        parser.error("Use a committed release and the release operator")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(run(args.action, args.revision), indent=2))
