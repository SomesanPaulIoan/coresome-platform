"""Install the hardware selector and one explicitly approved Studio membership under the rollout lock."""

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
from commercial.config import load_config
from scripts.phase25_1.release_browser import (
    CONFIG,
    commercial,
    digest,
    idle,
    qa_policy,
    replace_config,
    restart,
    site,
    workspace,
)
from scripts.phase25_1.activate_editor import CAMPAIGN, health
from scripts.phase25_3.studio_audit import (
    approved_owner,
    inspect_catalog,
    owner_settings,
)

BASE = {
    "commercial/service.py": "4d719d45fc66a35c237402ebb32a3c0030b6c5c76c54e94c73a5b3853e5e5f2d",
    "commercial/server.py": "6cf097d42edc9091fa0bdcc9a682f4399d41b95d378420c49d6d6d287cb7e6b4",
    "coresome/creator_capabilities.py": "cab068ef675a35ec100b7aef62007135d85918246ec0703cde43cc907241c170",
}


def verified_health():
    # The edge and workspace proxies use socket activation and can exit cleanly
    # after idle time. Exercise HTTPS before requiring every serving unit active.
    commercial.run(["systemctl", "start", "coresome-public-monitor.service"], timeout=45)
    return health()


def check_live():
    for attempt in range(3):
        try:
            status = verified_health()
            for route in ("admin/thermal", "workspace/models?view=studio"):
                if site.docs.fetch("https://coresome.eu/api/v1/" + route)[0] != 401:
                    raise RuntimeError("Review private API protection")
            code, raw = site.docs.fetch(
                "https://coresome.eu/api/v1/public/models?view=studio"
            )[:2]
            if code != 200:
                raise RuntimeError("Public comparison is unavailable")
            rows = [c for m in json.loads(raw)["models"] for c in m["configurations"]]
            if len(rows) != 5 or any(
                c["available"] or c["creative_workspace"].get("editor") for c in rows
            ):
                raise RuntimeError("Review public comparison and grant separation")
            return status
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3)


def deploy(revision, activate, uid):
    prior = (commercial.APP_ROOT / "current").resolve(strict=True)
    for name, value in BASE.items():
        if digest(prior / name) != value:
            raise RuntimeError("Review current production baseline: " + name)
        compile((ROOT / name).read_bytes(), name, "exec")
    for marker in (
        b"/api/v1/admin/thermal",
        b"Launch Creator Studio",
        b"require_creator_studio",
    ):
        if not any(
            marker in f.read_bytes() for f in (ROOT / "web/dist/assets").glob("*.js")
        ):
            raise RuntimeError("Check browser release")
    idle()
    old = CONFIG.read_bytes()
    target = owner_settings(old, uid, json.loads(commercial.psql(CAMPAIGN)))
    settings = load_config(CONFIG)
    settings["creator_editor"] = json.loads(target)["creator_editor"]
    report = dict(
        previous=prior.name,
        backup=site.verify_backup(),
        activated=False,
        sha256={k: digest(ROOT / k) for k in [*BASE, "web/dist/index.html"]},
        approved_owner_packages=inspect_catalog(settings, uid),
        **verified_health(),
    )
    if not activate:
        return report
    protected = workspace.protected_state()
    if len(protected[0]) < 4:
        raise RuntimeError("Check protected services")
    name = "studio-hardware-" + revision
    rollback = CONFIG.with_name("config.before-" + name)
    release = commercial.install_release(
        ROOT, name, activate=False, retain_assets=True, backend_overlay=tuple(BASE)
    )
    if (
        Path(release["previous"]) != prior
        or workspace.protected_state() != protected
        or any(
            digest(Path(release["release"]) / f) != v
            for f, v in report["sha256"].items()
        )
    ):
        raise RuntimeError("Review staged release")
    idle()
    os.link(CONFIG, rollback)
    try:
        replace_config(old, target)
        commercial.switch_release(release["release"])
        restart()
        status = check_live()
        live = inspect_catalog(load_config(CONFIG), uid)
        if workspace.protected_state() != protected or CONFIG.read_bytes() != target:
            raise RuntimeError("Protected services, configuration or finances changed")
        report.update(
            status,
            activated=True,
            release=name,
            protected_state_preserved=True,
            owner_catalog=live,
            private_api_anonymous=401,
            temporary_qa=0,
            editor_members=3,
        )
        return report
    except BaseException:
        if CONFIG.read_bytes() == target:
            replace_config(target, old)
        commercial.switch_release(release["previous"])
        restart()
        raise


def verify_window(revision, uid):
    """Bound the previously designated QA identities to this attended, read-only browser check."""
    release = "studio-hardware-" + revision
    if (commercial.APP_ROOT / "current").resolve().name != release:
        raise RuntimeError("Review current version")
    previous = CONFIG.read_bytes()
    before = CONFIG.with_name("config.before-" + release).read_bytes()
    if previous != owner_settings(before, uid, json.loads(commercial.psql(CAMPAIGN))):
        raise RuntimeError("Membership changed")
    idle()
    settings = json.loads(previous)
    accounts = settings["creator_editor"]["allow_account_ids"]
    pair = qa_policy()["allow_account_ids"]
    if set(pair).intersection(accounts):
        raise RuntimeError("Review QA identities")
    accounts.extend(pair)
    transient = (json.dumps(settings, indent=2) + "\n").encode()
    try:
        replace_config(previous, transient)
        restart()
        print("Browser check ready", flush=True)
        for _ in range(240):
            if (ROOT / "browser-check-finished").exists():
                break
            time.sleep(1)
    finally:
        if CONFIG.read_bytes() == transient:
            replace_config(transient, previous)
            restart()
        if CONFIG.read_bytes() != previous:
            raise RuntimeError("Review changed policy")
    check_live()
    print("Original grants restored", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--activate", action="store_true")
    mode.add_argument("--browser-check", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a committed release on the control host")
    os.environ["CORESOME_DATABASE_URL_FILE"] = "/etc/coresome-commercial/postgres.dsn"
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        owner = approved_owner(sys.stdin.readline().strip())
        if args.browser_check:
            verify_window(args.revision, owner)
        else:
            print(json.dumps(deploy(args.revision, args.activate, owner), indent=2))
