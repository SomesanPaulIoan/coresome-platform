"""Install only the reviewed playback backport on a drained workspace gateway."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_4.release_browser import EDGE, PATHS, activate, check_live, digest, idle, site, workspace

BASE = "phase254-workspace-fc9403e470b4"
EDITOR = "gateway/static/creator-editor.js"
PINNED = {
    EDITOR: "8a0cdb18c7c21256b8de7ccce2100f584381e0913abc285d48869baf3aa75c48",
    "gateway/static/creator-studio.js": "a879e49bfa8195962301fafa044cf82d135fb73bf5c89be897767ca7138ac307",
    "gateway/static/application.html": "5102191817c227b64fe2ac16993eb5f4a8847574144b3b6656bc4c0a788ff0aa",
    "gateway/static/application.js": "d7df1b95b50cfb7185f278268cb4f65b4d34c6dcc9a0c60c04ca5716c6562983",
}


def hashes(root):
    return {name: digest(root / name) for name in PINNED}


def deploy(revision, expected, apply, availability=False):
    previous = (EDGE.GATEWAY / "current").resolve(strict=True)
    if previous.name != BASE or hashes(previous) != PINNED:
        raise RuntimeError("The installed editor changed. Rebase and repeat acceptance.")
    if expected == PINNED[EDITOR] or digest(ROOT / EDITOR) != expected:
        raise RuntimeError("The staged editor does not match the tested asset.")
    work = site.docs.active_work()
    if availability:
        quiet = not any(work.values())
        if quiet:
            try:
                workspace.require_idle_gateway()
            except RuntimeError as error:
                if "established customer connections" not in str(error):
                    raise
                quiet = False
        return dict(idle=quiet, **work)
    backup = site.verify_backup()
    result = dict(previous=previous.name, sha256=expected, work=work, backup=backup, activated=False)
    if any(work.values()):
        if apply:
            raise RuntimeError("Wait for active workloads to drain.")
        return result
    idle()
    protected = workspace.protected_state()
    if len(protected[0]) < 4:
        raise RuntimeError("Check protected services.")
    policies = {name: digest(path) for name, path in PATHS.items()}
    result.update(check_live())
    if not apply:
        return result
    EDGE.GATEWAY_FILES = (EDITOR,)
    prior, candidate = EDGE.install_gateway(ROOT, "studio-playback-" + revision)
    if prior != previous or hashes(candidate) != {**PINNED, EDITOR: expected}:
        raise RuntimeError("Gateway staging changed.")
    if workspace.protected_state() != protected:
        raise RuntimeError("Production changed during staging.")
    idle()
    try:
        activate(candidate)
        result.update(check_live())
        if ((EDGE.GATEWAY / "current").resolve(strict=True) != candidate or digest(candidate / EDITOR) != expected
                or workspace.protected_state() != protected or any(digest(PATHS[k]) != v for k, v in policies.items())):
            raise RuntimeError("Gateway, protected services, finances, grants or workloads changed.")
        return dict(result, activated=candidate.name, protected_state_preserved=True)
    except BaseException:
        activate(previous)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("sha256")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--deploy", action="store_true")
    mode.add_argument("--availability", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision) or not re.fullmatch("[a-f0-9]{64}", args.sha256):
        parser.error("Use a committed release and its tested editor digest as the release operator.")
    os.umask(0o077)
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(deploy(args.revision, args.sha256, args.deploy, args.availability), indent=2))
