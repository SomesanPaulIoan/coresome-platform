"""Locked Coresome-only release. No migration, payment, entitlement or public-access change."""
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
from scripts.phase25_1.release_browser import (CONFIG, EDGE, commercial, digest, idle,
                                              qa_policy, replace_config, site, workspace)
from scripts.phase25_4.release_browser import activate
from scripts.phase26_1.release import restart
from scripts.phase26_4.release import healthy, protected
from coresome.creator_capabilities import IMAGE_PRIMARY,IMAGE_RELEASE

WEB="image28-web-e052809f7f57"
GATEWAY="image28-workspace-e052809f7f57"
BACK=("commercial/service.py","coresome/creator_capabilities.py")
FRONT=("gateway/server.py","gateway/static/application.js","gateway/static/image-studio.js",
       "gateway/static/image-render.js","gateway/static/image-studio.css")
PREVIOUS={
    "commercial/service.py":"f069af9438ab16170930bbc59c575c47d4b7f4f35e12ffb942175606049cc0db",
    "coresome/creator_capabilities.py":"e5938f89253066af0d11656cf35b531d0714c9ed568c6cbee6afbf1c97e32338",
    "gateway/server.py":"17c90651f31671468bd638dab016036e0a377f8f3c13378719027822c0d28717",
    "gateway/static/application.js":"30f934b7ec1b5f2f3b2cb58d53f1e8e1bba51e826d3b3ed53f8acdaa8d853495",
    "gateway/static/image-studio.js":"71a1f79baf6b1c2d49613a54b01adf996a03f1d7ca5079eb54c360b0bdf430b8",
    "gateway/static/image-render.js":"714ccfbb6f204f1efec35157f142e4cb04352c5e878893e4ec09947ba71dbdcd",
    "gateway/static/image-studio.css":"568160702be3455b5a3f2aed1f6086401abc5d2b8331a002146f5899ed2bb8f2",
}


def owner():
    ids=json.loads(commercial.psql("""
      SELECT json_agg(u.id) FROM discovery_owner o JOIN users u ON u.id=o.user_id
      JOIN founder_notification_settings f ON f.id=1 AND lower(f.recipient_email)=lower(u.email)
      WHERE u.role='admin' AND u.status='APPROVED' AND u.email_verified=1
      AND u.mfa_enrolled_at IS NOT NULL AND f.enabled=1;
    """))
    if not ids or len(ids)!=1:
        raise RuntimeError("Cannot verify the founder identity")
    return ids


def grant(action,devices,features):
    if action=="close":
        return None
    qa=qa_policy()["allow_account_ids"]
    founder=owner()
    if set(qa)&set(founder) or not devices:
        raise RuntimeError("Scope verification failed")
    hosts=set("rig3" if d=="5080" else "rig1" for d in devices)
    scope=dict(release=IMAGE_RELEASE,allow_account_ids=qa if action=="deploy" else founder,
               profiles=[dict(host=h,model=IMAGE_PRIMARY,gpu_count=1) for h in sorted(hosts)],
               devices=["NVIDIA GeForce RTX "+d.replace("s"," SUPER") for d in devices],
               features=features,signed_projects=True)
    if action=="deploy":
        scope.update(temporary=qa,expires=int(time.time())+3600)
    return scope


def check_pages():
    if site.docs.fetch("https://coresome.eu/api/v1/workspace/models")[0]!=401:
        raise RuntimeError("Private catalog access changed")
    for route in ("/","/apps/image","/apps/video","/docs","/api/v1/public/models"):
        if site.docs.fetch("https://coresome.eu"+route)[0]!=200:
            raise RuntimeError("Public site check failed")
    if site.docs.fetch("https://coresome.eu/licenses/sdxl-base-1.0.txt")[1]!=(ROOT/"web/dist/licenses/sdxl-base-1.0.txt").read_bytes():
        raise RuntimeError("SDXL license is unavailable")


def validate_scope(revision,action,devices,features,current):
    if action=="founder":
        # The four 2048 production scenes and the 1536 portrait, landscape
        # and square trials apply only to this build's Rig 3 Klein workflow.
        if revision!="92998605ad4c":
            raise RuntimeError("Review the installed Image Studio build before promotion")
        requested={"NVIDIA GeForce RTX "+d.replace("s"," SUPER") for d in devices}
        if not requested.issubset(current["devices"]) or not set(features).issubset(
                set(current["features"]) & {"inpaint","enhance","large","photo"}):
            raise RuntimeError("Promotion exceeds the reviewed QA scope")
    if "large" in features and "5080" not in devices:
        raise RuntimeError("Large native canvases require the qualified 5080 profile")
    if "ultra" in features and (action=="founder" or "photo" not in features):
        raise RuntimeError("8K is restricted to the reviewed QA workflow")
    if "photo" in features and ("5080" not in devices or "enhance" not in features):
        raise RuntimeError("The new enhancement runtime requires its own qualified host")


def run(revision,action,devices,features):
    if (ROOT/"revision").read_text()[:12]!=revision:
        raise RuntimeError("Source revision changed")
    prev=site.docs.CURRENT.resolve(strict=True)
    gateway=(EDGE.GATEWAY/"current").resolve(strict=True)
    web="image28-web-"+revision
    edge="image28-workspace-"+revision
    initial=action in ("check","deploy")
    if (prev.name,gateway.name)!=((WEB,GATEWAY) if initial else (web,edge)):
        raise RuntimeError("Reconcile the production release first")
    if initial and digest(prev/"web/dist/index.html")!="69032c8b9f74358325359f8250f81710ae801999728ecb205e7ce5796429746b":
        raise RuntimeError("The live frontend changed")
    hashes={k:digest(ROOT/k) for k in BACK+FRONT}
    for path,sha in (PREVIOUS if initial else hashes).items():
        if digest((prev if path in BACK else gateway)/path)!=sha:
            raise RuntimeError("Installed file changed: "+path)
    if digest(ROOT/"web/dist/licenses/sdxl-base-1.0.txt")!="604f4a75d1165e9d2f3de35a98b8f2b8a2e81c108b1fca1bb2618e1ddc5af732":
        raise RuntimeError("License drift")
    old=CONFIG.read_bytes()
    settings=json.loads(old)
    current=settings.pop("image_studio")
    if (current.get("release")!=IMAGE_RELEASE or set(current.get("temporary",[]))!=set(qa_policy()["allow_account_ids"])
            or set(current.get("allow_account_ids",[]))!=set(current["temporary"])):
        raise RuntimeError("Unexpected policy change")
    validate_scope(revision,action,devices,features,current)
    if (settings.get("creator_portability") or {}).get("enabled") is not True:
        raise RuntimeError("Portable project gate closed")
    scope=grant("deploy" if initial else action,devices,features)
    if scope:
        settings["image_studio"]=scope
    new=(json.dumps(settings,indent=2)+"\n").encode()
    report=dict(action=action,sha256=hashes,services=len(healthy()),previous=prev.name,previous_gateway=gateway.name,
                backup=site.verify_backup(),devices=devices,features=features,scope="internal QA" if initial else action,
                expires=scope.get("expires") if scope else None)
    idle()
    before=protected()
    if len(before[0][0])<4:
        raise RuntimeError("Protected services unavailable")
    if action=="check":
        return report
    rollback=CONFIG.with_name("config.before-"+web+"-"+action)
    if rollback.exists():
        if rollback.is_symlink() or rollback.read_bytes()!=old:
            raise RuntimeError("Settings rollback conflict")
    else:
        os.link(CONFIG,rollback)
    target=prev
    if initial:
        installed=commercial.install_release(ROOT,web,activate=False,retain_assets=True,backend_overlay=BACK)
        target=Path(installed["release"])
        EDGE.GATEWAY_FILES=FRONT
        old_edge,candidate=EDGE.install_gateway(ROOT,edge)
        if old_edge!=gateway or installed["previous"]!=str(prev):
            raise RuntimeError("Concurrent release")
        for path,sha in hashes.items():
            if digest((target if path in BACK else candidate)/path)!=sha:
                raise RuntimeError("Staging mismatch")
        commercial.run([sys.executable,"-B","-c",
                        "import sys; sys.path.insert(0,sys.argv[1]); from commercial.service import CommercialService",str(target)])
    if protected()!=before or site.docs.CURRENT.resolve()!=prev or CONFIG.read_bytes()!=old:
        raise RuntimeError("Protected state changed while staging")
    idle()
    switched=configured=False
    try:
        if initial:
            switched=True
            activate(candidate)
        idle()
        replace_config(old,new)
        configured=True
        restart(target)
        check_pages()
        if len(healthy())!=report["services"] or protected()!=before or CONFIG.read_bytes()!=new:
            raise RuntimeError("Post-release invariants failed")
        return dict(report,release=target.name,gateway=edge,protected_unchanged=True,public_checks=True,
                    migrations=0,qa_grants=2 if initial else 0)
    except BaseException:
        try:
            if configured:
                replace_config(new,old)
                restart(prev)
        finally:
            if switched:
                activate(gateway)
        raise


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("revision")
    p.add_argument("action",choices=["check","deploy","founder","close"])
    p.add_argument("--devices",nargs="+",choices=["4080","4080s","5080"],default=[])
    p.add_argument("--features",nargs="+",choices=["inpaint","remove","expand","enhance","large","photo","ultra"],default=[])
    a=p.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}",a.revision) or ROOT.parent!=Path("/root"):
        p.error("Use a committed release and the authorized release operator.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(a.revision,a.action,a.devices,a.features),indent=2))
