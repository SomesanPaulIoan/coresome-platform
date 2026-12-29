"""Install only Studio client assets. Time-box the two internal QA grants separately."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_1.release_browser import EDGE, commercial, digest, idle, qa_policy, site, workspace
from scripts.phase25_2.qa_scope import PATHS, install
from scripts.phase25_3.release_studio import check_live

BASE = "phase252-workspace-485340185bf0"
FILES = {
    "gateway/static/application.html": "4ae6cfbbeb00fc44890d9c4cb5702edc59914a79fee613a34f8fe23d052258a5",
    "gateway/static/creator-studio.js": "e8b687fb7be5d951d1442e564ab99a7801510fdb8b587839c46f436af7270b98",
    "gateway/static/creator-editor.js": "e14d88015c574fb13c4fe5e1c8c8b32d88f69b8471824bd3e7997666e133c00b",
}


def hashes(root):
    return {f: digest(root/f) for f in FILES}


def activate(target):
    EDGE.switch_gateway(target)
    commercial.run(["systemctl", "restart", EDGE.GATEWAY_SERVICE], timeout=50)
    EDGE.wait_gateway()


def scoped(original, ids):
    contents = {role: json.loads(raw) for role, raw in original.items()}
    if len(set(ids)) != 2 or contents["gateway"]["creator_portability"] != contents["commercial"]["creator_portability"]:
        raise RuntimeError("Review account or portability policy.")
    for role, config in contents.items():
        for name in (["creator_portability", "creator_editor"] if role == "commercial" else ["creator_portability"]):
            allowed = config[name]["allow_account_ids"]
            if set(allowed).intersection(ids):
                raise RuntimeError("QA was already entitled. Inspect the prior policy.")
            allowed.extend(ids)
    return {k: (json.dumps(v, indent=2)+"\n").encode() for k,v in contents.items()}


def close(snapshot):
    # Expiry must not depend on a working DB, a fresh backup or an idle QA session.
    for role in reversed(PATHS):
        prior = (snapshot/role).read_bytes()
        current = PATHS[role].read_bytes()
        if current == prior:
            continue
        if current != (snapshot/(role+".temporary")).read_bytes():
            raise RuntimeError("Review configuration drift before restoring.")
        install(role, current, prior)
    if any(path.read_bytes() != (snapshot/k).read_bytes() for k,path in PATHS.items()):
        raise RuntimeError("Check grant restoration.")
    return dict(temporary_qa=0, restored=True, **check_live())


def review(rev, action):
    snapshot = ROOT/("prior-settings-"+rev)
    release = "phase254-workspace-"+rev
    if action == "close":
        return close(snapshot)
    idle()
    previous = (EDGE.GATEWAY/"current").resolve(strict=True)
    protected = workspace.protected_state()
    if len(protected[0]) < 4:
        raise RuntimeError("Review protected services.")
    before = {k: path.read_bytes() for k,path in PATHS.items()}
    ids = qa_policy()["allow_account_ids"]
    target = scoped(before, ids)
    result = dict(backup=site.verify_backup(), previous=previous.name, sha256=hashes(ROOT), **check_live())
    if action in ("check","deploy"):
        if previous.name != BASE or hashes(previous) != FILES:
            raise RuntimeError("Installed Studio changed.")
        if action == "check":
            return result
        EDGE.GATEWAY_FILES = tuple(FILES)
        old, candidate = EDGE.install_gateway(ROOT,release)
        if old != previous or hashes(candidate) != hashes(ROOT):
            raise RuntimeError("Staging mismatch.")
        idle()
        try:
            activate(candidate)
            result.update(check_live())
            if workspace.protected_state()!=protected or any(path.read_bytes()!=before[k] for k,path in PATHS.items()):
                raise RuntimeError("Protected state changed.")
            return dict(result, activated=release, protected_state_preserved=True)
        except BaseException:
            activate(previous)
            raise
    if previous.name!=release or hashes(previous)!=hashes(ROOT) or ROOT.parent!=Path("/root"):
        raise RuntimeError("Verify release and staging path first.")
    snapshot.mkdir(mode=0o700)
    for k,raw in before.items():
        (snapshot/k).write_bytes(raw)
        (snapshot/(k+".temporary")).write_bytes(target[k])
    unit="coresome-qa254-"+rev
    commercial.run(["systemd-run", "--unit="+unit, "--on-active=90min", "--timer-property=AccuracySec=1s",
                    "--property=Restart=on-failure", "--property=RestartSec=15s",
                    sys.executable, "-B", str(Path(__file__).resolve()), rev, "close"], timeout=20)
    commercial.run(["systemctl","is-active","--quiet",unit+".timer"], timeout=10)
    try:
        for k in PATHS:
            idle()
            install(k,before[k],target[k])
        result.update(check_live())
        if workspace.protected_state()!=protected or any(path.read_bytes()!=target[k] for k,path in PATHS.items()):
            raise RuntimeError("Review protected state.")
        return dict(result,temporary_qa=2,expires_minutes=90,protected_state_preserved=True)
    except BaseException:
        close(snapshot)
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("action",choices=("check","deploy","open","close"))
    args=parser.parse_args()
    if os.geteuid() or sys.flags.optimize or not re.fullmatch("[a-f0-9]{12}",args.revision):
        parser.error("Use a committed release and the authorized release operator.")
    os.umask(0o077)
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        print(json.dumps(review(args.revision,args.action),indent=2))
