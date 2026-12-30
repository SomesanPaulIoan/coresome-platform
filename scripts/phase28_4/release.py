"""Publish the editor gateway only. Leave the commercial site and policy untouched."""

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase28_1.release import (
    CONFIG,
    EDGE,
    activate,
    check_pages,
    digest,
    healthy,
    idle,
    protected,
    site,
)
from scripts.phase28_2.release import verify
from scripts.phase28_3.release import BASE, assets, check_live

LISTING = json.loads((ROOT / "docs/evidence/phase28-3/deployment.json").read_bytes())
PATCH = (
    "gateway/server.py",
    "gateway/static/image-studio.js",
    "gateway/static/image-export.js",
    "gateway/static/image-studio.css",
)


def run(action, revision):
    if (ROOT / "revision").read_text().strip() != revision:
        raise RuntimeError("Review staged revision")
    current = EDGE.GATEWAY / "current"
    previous = current.resolve(strict=True)
    web = site.docs.CURRENT.resolve(strict=True)
    release = "image284-workspace-" + revision[:12]
    baseline = EDGE.GATEWAY / "releases" / LISTING["gateway"]
    updated = {**BASE["sha256"], **{f: digest(ROOT / f) for f in PATCH}}
    rollback = action == "rollback"
    if (
        web.name != LISTING["release"]
        or assets(web / "web/dist") != LISTING["assets"]
        or previous != (baseline.parent / release if rollback else baseline)
    ):
        raise RuntimeError("Reconcile production baseline first")
    verify(web, baseline, BASE["sha256"])
    if rollback:
        verify(web, previous, updated)
    settings = CONFIG.read_bytes(), Path("/etc/coresome-gateway/config.json").read_bytes()
    if json.loads(settings[0])["image_studio"].get("temporary"):
        raise RuntimeError("Temporary access window in progress")
    check_pages()
    check_live(web / "web/dist", LISTING["assets"])
    idle()
    prior = protected()
    if len(healthy()) != 9 or len(prior[0][0]) < 4:
        raise RuntimeError("Check service health and protected containers")
    report = dict(
        action=action,
        source=revision,
        previous=previous.name,
        commercial=web.name,
        backup=site.verify_backup(),
        sha256=BASE["sha256"] if rollback else updated,
    )
    if action == "check":
        return report
    if rollback:
        target = baseline
    else:
        for i in range(1, 5):
            receipt = json.loads((ROOT / "agents" / f"rig{i}.json").read_bytes())
            if (
                receipt["source"] != revision
                or receipt["rig"] != f"rig{i}"
                or not receipt["activated"]
                or not receipt["agent_online"]
                or not receipt["uninterrupted_miners"]
            ):
                raise RuntimeError("Review agent readiness")
        EDGE.GATEWAY_FILES = PATCH
        old, target = EDGE.install_gateway(ROOT, release)
        if old != previous:
            raise RuntimeError("Gateway changed while staging")
        verify(web, target, updated)
        subprocess.run(
            [
                sys.executable,
                "-IB",
                "-c",
                "import sys;sys.path.insert(0,sys.argv[1]);import gateway.server",
                str(target),
            ],
            check=True,
        )

    def unchanged(expected):
        if (
            current.resolve() != expected
            or site.docs.CURRENT.resolve() != web
            or prior != protected()
            or settings != (CONFIG.read_bytes(), Path("/etc/coresome-gateway/config.json").read_bytes())
        ):
            raise RuntimeError("Production state changed")

    unchanged(previous)
    idle()
    try:
        activate(target)
        verify(web, target, report["sha256"])
        check_pages()
        check_live(web / "web/dist", LISTING["assets"])
        if len(healthy()) != 9:
            raise RuntimeError("Check service health")
        unchanged(target)
        return dict(
            report,
            gateway=target.name,
            services=9,
            protected_unchanged=True,
            settings_unchanged=True,
            listing_unchanged=True,
            restarts=[EDGE.GATEWAY_SERVICE],
            utc=datetime.now(timezone.utc).isoformat(),
        )
    except BaseException:
        if current.resolve() == target:
            activate(previous)
            unchanged(previous)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check", "deploy", "rollback"])
    parser.add_argument("revision")
    args = parser.parse_args()
    if os.geteuid() or ROOT.parent != Path("/root") or not re.fullmatch("[a-f0-9]{40}", args.revision):
        parser.error("Use the committed checkout and authorized release operator")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(run(args.action, args.revision), indent=2))
