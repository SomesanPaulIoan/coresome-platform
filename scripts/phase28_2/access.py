"""Time-limited QA overlay for the two existing test identities. Preserve the underlying policy byte-for-byte."""
import fcntl
import json
import os
from pathlib import Path
import sys
import time
from scripts.phase28_1.release import (CONFIG, EDGE, IMAGE_RELEASE, site, owner, cohort, qa_policy,
    check_pages, healthy, protected, replace_config, idle, restart, digest, FRONT, BACK)

BASE="image281-web-3524dc2eaa8a"
GATEWAY="image281-workspace-3524dc2eaa8a"
SNAPSHOT=CONFIG.with_name("config.before-image282-review")
INDEX="ebcdbbd13a8d72728bc6b430b89ba2fb4ca637b6fcee60aa0464b4a35f00adf1"


def check_baseline():
    web=site.docs.CURRENT.resolve(strict=True)
    gateway=(EDGE.GATEWAY/"current").resolve(strict=True)
    if web.name!=BASE or gateway.name!=GATEWAY or digest(web/"web/dist/index.html")!=INDEX:
        raise RuntimeError("Reconcile installed releases first")
    for path in FRONT+BACK:
        if digest((gateway if path in FRONT else web)/path)!=digest(Path.cwd()/path):
            raise RuntimeError("Installed file changed: "+path)
    return web


def change(action):
    incoming=CONFIG.read_bytes()
    settings=json.loads(incoming)
    policy=settings["image_studio"]
    original=owner()+cohort(settings)
    test=qa_policy()["allow_account_ids"]
    assert policy["release"]==IMAGE_RELEASE and not policy.get("previous")
    prior=site.docs.CURRENT.resolve(strict=True)
    if action=="open":
        assert set(policy["allow_account_ids"])==set(original) and not policy.get("temporary")
        check_baseline()
        if SNAPSHOT.exists():
            assert not SNAPSHOT.is_symlink() and SNAPSHOT.read_bytes()==incoming
        else:
            os.link(CONFIG,SNAPSHOT)
        policy["allow_account_ids"].extend(test)
        policy.update(temporary=test,expires=int(time.time())+5400)
        outgoing=(json.dumps(settings,indent=2)+"\n").encode()
    else:
        assert set(policy["allow_account_ids"])==set(original+test) and set(policy["temporary"])==set(test)
        assert not SNAPSHOT.is_symlink()
        outgoing=SNAPSHOT.read_bytes()
        restored=json.loads(outgoing)
        assert set(restored["image_studio"]["allow_account_ids"])==set(original)
        checked=dict(settings,image_studio=restored["image_studio"])
        assert checked==restored
        for key in set(policy)-{"expires","temporary","allow_account_ids"}:
            assert policy[key]==restored["image_studio"][key]
    proof=site.verify_backup() if action=="open" else None
    idle()
    before=protected()
    assert len(before[0][0])>=4
    services=len(healthy())
    assert prior==site.docs.CURRENT.resolve()
    idle()
    replace_config(incoming,outgoing)
    try:
        restart(prior)
        check_pages()
        assert len(healthy())==services and protected()==before and CONFIG.read_bytes()==outgoing
    except BaseException:
        if action=="open":
            replace_config(outgoing,incoming)
            restart(prior)
        raise
    return dict(action=action,release=prior.name,protected_unchanged=True,services=services,
                approved_unchanged=len(original),temporary=2 if action=="open" else 0,
                expires=policy["expires"] if action=="open" else None,backup=proof)


if __name__=="__main__":
    if not __debug__ or os.geteuid() or sys.argv[1:] not in (["open"],["close"],["check"]):
        raise SystemExit("Use the approved deployment host and action.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        if sys.argv[1]=="check":
            print(check_baseline().name)
            idle()
            print(site.verify_backup()["verified_at"])
        else:
            print(json.dumps(change(sys.argv[1]),indent=2))
