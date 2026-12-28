"""Temporarily restore only the verified QA pair to the Studio and project-transfer gates."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_1.activate_editor import CAMPAIGN, GATEWAY_CONFIG, health, restricted_policy, check_builds
from scripts.phase25_1.release_browser import CONFIG, EDGE, commercial, idle, qa_policy, restart, site, workspace

SNAPSHOT = Path("/root/coresome-studio-252-before-qa")
PATHS = {"gateway": GATEWAY_CONFIG, "commercial": CONFIG}


def scoped(original, beta, qa):
    configs = {k: json.loads(v) for k, v in original.items()}
    policy = restricted_policy(configs["commercial"], configs["gateway"], beta, qa)
    if configs["commercial"]["creator_editor"] != policy:
        raise RuntimeError("The installed editor profile or approved accounts changed.")
    if configs["commercial"]["creator_portability"] != configs["gateway"]["creator_portability"]:
        raise RuntimeError("The two transfer policies differ.")
    for config in configs.values():
        for gate in ("creator_portability", "creator_editor"):
            if gate in config:
                config[gate]["allow_account_ids"] = sorted(beta + qa["allow_account_ids"])
    return {k: (json.dumps(v, indent=2)+"\n").encode() for k,v in configs.items()}


def install(role, before, after):
    path = PATHS[role]
    st = path.lstat()
    if (st.st_uid or not stat.S_ISREG(st.st_mode) or stat.S_IMODE(st.st_mode) != 0o640
            or path.read_bytes() != before):
        raise RuntimeError("Unexpected configuration ownership, mode or content.")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        os.fchown(out.fileno(), st.st_uid, st.st_gid)
        os.fchmod(out.fileno(), 0o640)
        out.write(after)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name, path)
    if role == "gateway":
        commercial.run(["systemctl", "restart", EDGE.GATEWAY_SERVICE], timeout=50)
        EDGE.wait_gateway()
    else:
        restart()


def release(action):
    qa = qa_policy()
    beta = json.loads(commercial.psql(CAMPAIGN))
    before = {k: path.read_bytes() for k,path in PATHS.items()}
    if action == "close":
        original = {role: (SNAPSHOT/role).read_bytes() for role in PATHS}
        if scoped(original, beta, qa) != before:
            raise RuntimeError("Unexpected changes since QA began. Review before closing.")
        target = original
    else:
        check_builds()
        target = scoped(before, beta, qa)
    result = dict(operation=action, backup=site.verify_backup(), **health())
    if action == "check":
        return result
    idle()
    protected = workspace.protected_state()
    if len(protected[0]) < 4:
        raise RuntimeError("Check protected services.")
    if action == "open":
        SNAPSHOT.mkdir(mode=0o700, exist_ok=True)
        for k, raw in before.items():
            f = SNAPSHOT/k
            if not f.exists():
                with f.open("xb") as out:
                    out.write(raw)
            if f.is_symlink() or f.read_bytes() != raw:
                raise RuntimeError("Existing rollback settings have changed.")
    changes = []
    try:
        for role in (list(PATHS) if action == "open" else list(reversed(PATHS))):
            idle()
            changes.append(role)
            install(role, before[role], target[role])
        result.update(health())
        if (any(path.read_bytes()!=target[k] for k,path in PATHS.items())
                or workspace.protected_state()!=protected or qa_policy()!=qa
                or json.loads(commercial.psql(CAMPAIGN)) != beta):
            raise RuntimeError("Review accounts, financial and service state.")
        return dict(**result, protected_state_preserved=True, approved_beta=2,
                    temporary_qa=2 if action=="open" else 0, inference_unchanged=True)
    except BaseException:
        for role in reversed(changes):
            if PATHS[role].read_bytes() == target[role]:
                install(role, target[role], before[role])
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["check","open","close"])
    args = parser.parse_args()
    if os.geteuid() or sys.flags.optimize:
        parser.error("Use the existing release operator.")
    os.umask(0o077)
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(release(args.action), indent=2))
