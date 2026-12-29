"""Publish availability explanations with unchanged grants, pricing and scheduler policy."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_3.release_studio import (
    CONFIG,
    commercial,
    digest,
    idle,
    restart,
    site,
    workspace,
    check_live,
    qa_policy,
    replace_config,
    inspect_catalog,
    approved_owner,
    load_config,
)

SERVICE = "commercial/service.py"
BASES = {
    "studio-hardware-90d576061f16": "e122a1b44cd10597ada810f56a0ff9deaa86ac6aaf8b5901a4d13eed01a5cbef",
    "studio-availability-e2b9dff5c7ca": "3ce8d0478a21e71294a582815192b4b5b9b1daf976e82fe61102fea2b38e728d",
}


def deploy(name, activate, owner):
    idle()
    prior = (commercial.APP_ROOT / "current").resolve(strict=True)
    if prior.name not in BASES or digest(prior / SERVICE) != BASES[prior.name]:
        raise RuntimeError("Review installed availability release")
    compile((ROOT / SERVICE).read_bytes(), SERVICE, "exec")
    assets = list((ROOT / "web/dist/assets").glob("*.js"))
    for marker in (b"hardware_reason", b"cooling_advisory", b"require_creator_studio"):
        if not any(marker in f.read_bytes() for f in assets):
            raise RuntimeError("Missing browser feature")
    original = CONFIG.read_bytes()
    protected = workspace.protected_state()
    if len(protected[0]) < 4:
        raise RuntimeError("Review protected services")
    report = dict(
        previous=prior.name,
        backup=site.verify_backup(),
        activated=False,
        sha256={k: digest(ROOT / k) for k in (SERVICE, "web/dist/index.html")},
        owner_catalog=inspect_catalog(load_config(CONFIG), owner),
        **check_live(),
    )
    if not activate:
        return report
    release = commercial.install_release(
        ROOT, name, activate=False, retain_assets=True, backend_overlay=(SERVICE,)
    )
    if (
        Path(release["previous"]) != prior
        or CONFIG.read_bytes() != original
        or workspace.protected_state() != protected
        or any(digest(Path(release["release"]) / f) != v for f, v in report["sha256"].items())
    ):
        raise RuntimeError("Staged release or protected service changed")
    idle()
    try:
        commercial.switch_release(release["release"])
        restart()
        report.update(check_live())
        report["owner_catalog"] = inspect_catalog(load_config(CONFIG), owner)
        if workspace.protected_state() != protected or CONFIG.read_bytes() != original:
            raise RuntimeError("Settings or protected services changed")
        return dict(report, activated=True, release=name, protected_state_preserved=True)
    except BaseException:
        commercial.switch_release(release["previous"])
        restart()
        raise


def qa_window(name, owner):
    """Time-bounded normal Studio entitlement for only the designated internal QA B account."""
    if (commercial.APP_ROOT / "current").resolve(strict=True).name != name:
        raise RuntimeError("Unexpected commercial release")
    idle()
    site.verify_backup()
    original = CONFIG.read_bytes()
    settings = json.loads(original)
    accounts = settings["creator_editor"]["allow_account_ids"]
    target = commercial.psql("""
      SELECT id FROM users WHERE role='customer' AND status='APPROVED' AND email_verified=1
      AND display_name='Coresome QA 243 B' AND email LIKE '%+coresome-qa243-b-%'
    """).strip()
    if (
        target not in qa_policy()["allow_account_ids"]
        or target in accounts
        or owner not in accounts
    ):
        raise RuntimeError("Review QA identity and current grants")
    accounts.append(target)
    transient = (json.dumps(settings, indent=2) + "\n").encode()
    finished = ROOT / "probe-finished"
    if finished.exists():
        raise RuntimeError("Use a fresh qualification directory")
    try:
        replace_config(original, transient)
        restart()
        print("QA window ready", flush=True)
        for _ in range(1200):
            if finished.exists():
                break
            time.sleep(1)
    finally:
        if CONFIG.read_bytes() == transient:
            replace_config(transient, original)
            restart()
        if CONFIG.read_bytes() != original:
            raise RuntimeError("Review policy drift")
    check_live()
    print("Original grants restored", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--activate", action="store_true")
    mode.add_argument("--qa-window", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a committed release on the control host")
    os.environ["CORESOME_DATABASE_URL_FILE"] = "/etc/coresome-commercial/postgres.dsn"
    name = "studio-availability-" + args.revision
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        owner = approved_owner(sys.stdin.readline().strip())
        if args.qa_window:
            qa_window(name, owner)
        else:
            print(json.dumps(deploy(name, args.activate, owner), indent=2))
