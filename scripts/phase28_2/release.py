"""Install the app bundle and two gateway assets in a verified idle Coresome window."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase28_1.release import (CONFIG, EDGE, commercial, digest, idle,
    qa_policy, site, activate, restart, healthy, protected, check_pages,
    FRONT, BACK, owner, cohort)
from scripts.phase28_2.access import BASE, GATEWAY, INDEX, SNAPSHOT

PATCH=("gateway/static/image-studio.js","gateway/static/image-studio.css")


def verify(web,gateway,hashes):
    for name,value in hashes.items():
        path=(web if name in BACK else gateway)/name
        if path.is_symlink() or digest(path)!=value:
            raise RuntimeError("Unexpected release file "+name)


def run(revision,action):
    if (ROOT/"revision").read_text()[:12]!=revision:
        raise RuntimeError("Source revision changed")
    web=site.docs.CURRENT.resolve(strict=True)
    gateway=(EDGE.GATEWAY/"current").resolve(strict=True)
    prior=ROOT/"docs/evidence/phase28-2/stage2-deploy.json"
    baseline=json.loads(prior.read_bytes()) if prior.is_file() else None
    expected=(baseline["release"],baseline["gateway"],baseline["index"]) if baseline else (BASE,GATEWAY,INDEX)
    patch=("gateway/static/image-studio.js",) if baseline else PATCH
    if (web.name,gateway.name,digest(web/"web/dist/index.html"))!=expected:
        raise RuntimeError("Concurrent deployment, reconcile pointers")
    previous=baseline["sha256"] if baseline else json.loads((ROOT/"docs/evidence/phase28-1/stage1-promote.json").read_bytes())["sha256"]
    verify(web,gateway,previous)
    hashes={k:digest(ROOT/k) for k in BACK+FRONT}
    if set(k for k in hashes if hashes[k]!=previous[k])!=set(patch):
        raise RuntimeError("Unexpected change to shared modules")
    if digest(ROOT/"web/dist/licenses/sdxl-base-1.0.txt")!=digest(web/"web/dist/licenses/sdxl-base-1.0.txt"):
        raise RuntimeError("License change")
    config=CONFIG.read_bytes()
    settings=json.loads(config)
    scope=settings["image_studio"]
    if scope.get("temporary"):
        tests=qa_policy()["allow_account_ids"]
        if set(scope.pop("temporary"))!=set(tests) or scope.pop("expires")<time.time()+300:
            raise RuntimeError("Check existing QA window")
        if set(scope["allow_account_ids"])!=set(owner()+cohort(settings)+tests):
            raise RuntimeError("Review authorized identities")
        scope["allow_account_ids"]=[i for i in scope["allow_account_ids"] if i not in tests]
    if SNAPSHOT.is_symlink() or settings!=json.loads(SNAPSHOT.read_bytes()):
        raise RuntimeError("Reconcile original configuration")
    idle()
    before=protected()
    services=len(healthy())
    if len(before[0][0])<4 or services!=9:
        raise RuntimeError("Unexpected service state")
    index=digest(ROOT/"web/dist/index.html")
    state=dict(action=action,source=(ROOT/"revision").read_text(),previous=web.name,previous_gateway=gateway.name,
               backup=site.verify_backup(),services=services,sha256=hashes,index=index)
    if action=="check":
        return state
    installed=commercial.install_release(ROOT,"image282-web-"+revision,activate=False,retain_assets=True,backend_overlay=BACK)
    target=Path(installed["release"])
    EDGE.GATEWAY_FILES=patch
    old,candidate=EDGE.install_gateway(ROOT,"image282-workspace-"+revision)
    if old!=gateway or installed["previous"]!=str(web):
        raise RuntimeError("Concurrent release")
    verify(target,candidate,hashes)
    if digest(target/"web/dist/index.html")!=index:
        raise RuntimeError("Browser build changed")
    commercial.run([sys.executable,"-B","-c","import sys; sys.path.insert(0,sys.argv[1]); from commercial.service import CommercialService",str(target)])
    if (protected()!=before or site.docs.CURRENT.resolve()!=web or (EDGE.GATEWAY/"current").resolve()!=gateway
            or CONFIG.read_bytes()!=config):
        raise RuntimeError("Protected state changed while staging")
    idle()
    switched=False
    try:
        activate(candidate)
        idle()
        switched=True
        restart(target)
        check_pages()
        sample="/studio282/caribbean-680.webp"
        status,data,_=site.docs.fetch("https://coresome.eu"+sample)
        if status!=200 or data!=(ROOT/"web/dist"/sample[1:]).read_bytes():
            raise RuntimeError("Production preview did not match the reviewed file")
        if (len(healthy())!=services or protected()!=before or CONFIG.read_bytes()!=config
                or site.docs.CURRENT.resolve()!=target or (EDGE.GATEWAY/"current").resolve()!=candidate):
            raise RuntimeError("Post-release invariants failed")
        verify(target,candidate,hashes)
        return dict(state,release=target.name,gateway=candidate.name,public_checks=True,
                    protected_unchanged=True,configuration_unchanged=True,migrations=0,utc=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()))
    except BaseException:
        try:
            if switched:
                restart(web)
        finally:
            activate(gateway)
        raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("revision")
    p.add_argument("action",choices=["check","deploy"])
    a=p.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}",a.revision) or ROOT.parent!=Path("/root"):
        p.error("Use a committed release and the authorized release operator.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(a.revision,a.action),indent=2))
