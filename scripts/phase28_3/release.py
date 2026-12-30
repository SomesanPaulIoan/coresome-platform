"""Publish only the signed-off static bundle, using the existing Coresome release lock."""
import argparse
from datetime import datetime, timezone
import fcntl
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase28_1.release import (
    CONFIG, EDGE, check_pages, digest, healthy, idle, protected, site,
)
from scripts.phase28_2.release import verify

DIST = ROOT / "web/dist"
BASE = json.loads((ROOT / "docs/evidence/phase28-2/stage3-deploy.json").read_bytes())
ORIGIN = "https://coresome.eu"


def assets(dist):
    index = (dist / "index.html").read_text()
    entry = re.search(r'src="/(assets/index-[\w-]+\.js)"', index)[1]
    bundle = (dist / entry).read_text()
    app = re.search(r"assets/AppsPages-[\w-]+\.js", bundle)[0]
    css = re.search(r"assets/AppsPages-[\w-]+\.css", bundle)[0]
    return {path: digest(dist / path) for path in (
        "index.html", entry, app, css, "studio282/alpine-680.webp", "licenses/sdxl-base-1.0.txt",
    )}


def check_live(dist, files):
    for path in files:
        route = "/apps/image" if path == "index.html" else "/" + path
        status, body, _ = site.docs.fetch(ORIGIN + route)
        if status != 200 or body != (dist / path).read_bytes():
            raise RuntimeError("Unexpected live response for " + route)


def run(action, revision):
    if (ROOT / "revision").read_text().strip() != revision:
        raise RuntimeError("Check the committed build revision")
    current = site.docs.CURRENT
    gateway = (EDGE.GATEWAY / "current").resolve(strict=True)
    prior = current.resolve(strict=True)
    release_id = "image283-web-" + revision[:12]
    previous = current.parent / "releases" / BASE["release"]
    expected = release_id if action == "rollback" else BASE["release"]
    if prior.name != expected or gateway.name != BASE["gateway"] or digest(previous / "web/dist/index.html") != BASE["index"]:
        raise RuntimeError("Reconcile installed releases before proceeding")
    verify(prior, gateway, BASE["sha256"])
    old = assets(previous / "web/dist")
    new = assets(DIST)
    if old["index.html"] == new["index.html"] or old.keys() & new.keys() != {
        "index.html", "studio282/alpine-680.webp", "licenses/sdxl-base-1.0.txt",
    } or any(old[key] != new[key] for key in old.keys() & new.keys() if key != "index.html"):
        raise RuntimeError("Unexpected bundle, preview or license change")
    code = (DIST / next(k for k in new if k.startswith("assets/AppsPages-") and k.endswith(".js"))).read_text()
    if "is-product" not in code or "image-hardware-list" in code or "Specialist model workspaces" in code:
        raise RuntimeError("Unexpected catalog component")
    config = CONFIG.read_bytes()
    settings = json.loads(config)
    if settings["static_dir"] != str(current / "web/dist"):
        raise RuntimeError("The live listener does not use the managed static directory")
    site.docs.validate_config(settings)
    check_live(prior / "web/dist", new if action == "rollback" else old)
    check_pages()
    idle()
    before = protected()
    if len(before[0][0]) < 4 or len(healthy()) != 9:
        raise RuntimeError("Protected services unavailable")
    report = dict(action=action, source=revision, previous=prior.name, gateway=gateway.name,
                  backup=site.verify_backup(), assets=new, previous_assets=old)
    if action == "check":
        return report
    if action == "deploy":
        site.retain_assets(ROOT)
    if current.resolve() != prior or CONFIG.read_bytes() != config or protected() != before:
        raise RuntimeError("Concurrent production change")
    idle()
    target = previous if action == "rollback" else current.parent / "releases" / release_id
    target_files = old if action == "rollback" else new
    try:
        if action == "rollback":
            site.docs.restore_release(str(previous))
        else:
            site.docs.install_static_release(ROOT, release_id)
        check_live(target / "web/dist", target_files)
        check_pages()
        verify(target, gateway, BASE["sha256"])
        idle()
        if (assets(target / "web/dist") != target_files or current.resolve() != target
                or (EDGE.GATEWAY / "current").resolve() != gateway or CONFIG.read_bytes() != config
                or len(healthy()) != 9 or protected() != before):
            raise RuntimeError("Production invariants changed")
        return dict(report, release=target.name, protected_unchanged=True, settings_unchanged=True,
                    runtime_hashes_unchanged=True, services=9, restarts=[], migrations=0,
                    public_bytes_match=True, utc=datetime.now(timezone.utc).isoformat())
    except BaseException:
        if current.resolve() == target:
            site.docs.restore_release(str(prior))
            check_live(prior / "web/dist", new if action == "rollback" else old)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "deploy", "rollback"])
    parser.add_argument("revision")
    args = parser.parse_args()
    if os.geteuid() or ROOT.parent != Path("/root") or not re.fullmatch("[a-f0-9]{40}", args.revision):
        parser.error("Use a committed release and the authorized release operator.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(run(args.action, args.revision), indent=2))
