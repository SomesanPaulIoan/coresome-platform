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

WEB="refinement-web-8c01dd56fea3"
GATEWAY="studio-playback-4fde3e92f796"
BACK=("commercial/service.py","coresome/creator_capabilities.py")
FRONT=("gateway/server.py","gateway/static/application.js","gateway/static/image-studio.js",
       "gateway/static/image-render.js","gateway/static/image-studio.css")
PREVIOUS={
    BACK[0]:"6083d8cfb0ed614edf8af8477653c769451c47d7b72948974cd0b8c251ed3fcf",
    BACK[1]:"956628979566a574ef9678ff0f911db4454c5af1ad001fecbe7a0d918525a4aa",
    FRONT[0]:"0188eb9040cfdd28ab60a6d4ef1ee99e4fe1742f2b4dbf2e96cf270ee312c6f2",
    FRONT[1]:"d7df1b95b50cfb7185f278268cb4f65b4d34c6dcc9a0c60c04ca5716c6562983",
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
    if initial and digest(prev/"web/dist/index.html")!="60bc7ca1ada2822f895af51b8010bde2a6bc7ee35a9274e8b3dd038b190ee239":
        raise RuntimeError("The live frontend changed")
    hashes={k:digest(ROOT/k) for k in BACK+FRONT}
    for path,sha in (PREVIOUS if initial else hashes).items():
        if digest((prev if path in BACK else gateway)/path)!=sha:
            raise RuntimeError("Installed file changed: "+path)
    if digest(ROOT/"web/dist/licenses/sdxl-base-1.0.txt")!="604f4a75d1165e9d2f3de35a98b8f2b8a2e81c108b1fca1bb2618e1ddc5af732":
        raise RuntimeError("License drift")
    old=CONFIG.read_bytes()
    settings=json.loads(old)
    if initial and "image_studio" in settings:
        raise RuntimeError("Reconcile the existing policy")
    if not initial:
        current=settings.pop("image_studio")
        if current.get("release")!=IMAGE_RELEASE or set(current.get("temporary",[]))!=set(qa_policy()["allow_account_ids"]):
            raise RuntimeError("Unexpected policy change")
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
    p.add_argument("--features",nargs="+",choices=["inpaint","remove","expand","enhance"],default=[])
    a=p.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}",a.revision) or ROOT.parent!=Path("/root"):
        p.error("Use a committed release and the authorized release operator.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(a.revision,a.action,a.devices,a.features),indent=2))
