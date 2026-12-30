"""Locked Coresome-only release. Restricted editor and exact placements only."""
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
from coresome.creator_capabilities import IMAGE_PRIMARY,IMAGE_RELEASE,IMAGE_PREVIOUS,IMAGE_DEVICES
from scripts.phase28_1.catalog import transaction

WEB="image28-web-92998605ad4c"
GATEWAY="image28-workspace-92998605ad4c"
BACK=("commercial/service.py","coresome/creator_capabilities.py")
FRONT=("gateway/server.py","gateway/static/application.js","gateway/static/image-studio.js",
       "gateway/static/image-render.js","gateway/static/image-studio.css")
PREVIOUS={
    "commercial/service.py": "f069af9438ab16170930bbc59c575c47d4b7f4f35e12ffb942175606049cc0db",
    "coresome/creator_capabilities.py": "7455633de61e9dd99cbdba2b5004198336df93fc3ad4642228c26447fa18cb90",
    "gateway/server.py": "17c90651f31671468bd638dab016036e0a377f8f3c13378719027822c0d28717",
    "gateway/static/application.js": "30f934b7ec1b5f2f3b2cb58d53f1e8e1bba51e826d3b3ed53f8acdaa8d853495",
    "gateway/static/image-studio.js": "a56102eb5bb09630673a83d8f8147e97c3f82243baa645487197426753d73b57",
    "gateway/static/image-render.js": "714ccfbb6f204f1efec35157f142e4cb04352c5e878893e4ec09947ba71dbdcd",
    "gateway/static/image-studio.css": "1abc74877db60756b40933d7c58b5172f38435b6c84d9a1d6e5b42ecd468e1dc"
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


CORE=["inpaint","remove","expand","enhance","large","photo","ultra","segment","resolve"]
FEATURES=CORE+["zimage","base"]
ROWS={host+"/"+gpu:list(CORE if host=="rig1" else FEATURES) for host,gpu in IMAGE_DEVICES}


def cohort(settings):
    ids=json.loads(commercial.psql("""
      SELECT json_agg(DISTINCT u.id ORDER BY u.id) FROM users u JOIN promotional_credit_grants g ON u.id=g.user_id
      WHERE g.campaign_id='founding-beta-001' AND u.role='customer' AND u.status='APPROVED' AND u.email_verified=1;
    """)) or []
    gateway=json.loads(Path("/etc/coresome-gateway/config.json").read_bytes())
    for config in (settings,gateway):
        for name in ("inference_api","creator_portability"):
            policy=config[name]
            if policy.get("enabled") is not True or set(policy["allow_account_ids"])!=set(ids):
                raise RuntimeError("Reconcile the approved beta cohort")
    if len(ids)!=2 or set(ids)&set(qa_policy()["allow_account_ids"]+owner()):
        raise RuntimeError("Unexpected commercial membership")
    return ids


def grant(action,current,settings,rows):
    qa=qa_policy()["allow_account_ids"]
    founder=owner()
    if set(qa)&set(founder):
        raise RuntimeError("Check owner and QA separation")
    if action=="close":
        return current["previous"]
    scope=dict(release=IMAGE_RELEASE,allow_account_ids=founder+(qa if action=="deploy" else cohort(settings)),
               profiles=[dict(host=h,model=IMAGE_PRIMARY,gpu_count=1) for h in sorted({k.split("/")[0] for k in rows})],
               devices=sorted({k.split("/")[1] for k in rows}),
               features=FEATURES,qualified=rows,signed_projects=True)
    if action=="deploy":
        scope.update(previous=current,temporary=qa,expires=int(time.time())+5400)
    return scope


def check_pages():
    if site.docs.fetch("https://coresome.eu/api/v1/workspace/models")[0]!=401:
        raise RuntimeError("Private catalog access changed")
    for route in ("/","/apps/image","/apps/video","/docs","/api/v1/public/models"):
        if site.docs.fetch("https://coresome.eu"+route)[0]!=200:
            raise RuntimeError("Public site check failed")
    if site.docs.fetch("https://coresome.eu/licenses/sdxl-base-1.0.txt")[1]!=(ROOT/"web/dist/licenses/sdxl-base-1.0.txt").read_bytes():
        raise RuntimeError("SDXL license is unavailable")


def run(revision,action,accept):
    if (ROOT/"revision").read_text()[:12]!=revision:
        raise RuntimeError("Source revision changed")
    prev=site.docs.CURRENT.resolve(strict=True)
    gateway=(EDGE.GATEWAY/"current").resolve(strict=True)
    web="image281-web-"+revision
    edge="image281-workspace-"+revision
    initial=action in ("check","deploy")
    if (prev.name,gateway.name)!=((WEB,GATEWAY) if initial else (web,edge)):
        raise RuntimeError("Reconcile the production release first")
    if initial and digest(prev/"web/dist/index.html")!="7a41e74ff0cd6f113ecc11e4bb7a4695a5968e3d95828c8c7ea028746035955c":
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
    if initial:
        if (current["release"]!=IMAGE_PREVIOUS or current.get("temporary") or current["allow_account_ids"]!=owner()
                or set(current["features"])!={"inpaint","large","photo","enhance"}):
            raise RuntimeError("Founder scope drifted")
        cohort(settings)
        transaction(ROOT,True)
    elif (current.get("release")!=IMAGE_RELEASE or set(current.get("temporary",[]))!=set(qa_policy()["allow_account_ids"])
            or set(current.get("allow_account_ids",[]))!=set(current["temporary"]+owner())
            or current.get("qualified")!=ROWS or current["previous"]["allow_account_ids"]!=owner()):
        raise RuntimeError("Unexpected policy change")
    rows=ROWS
    if action=="promote":
        if not accept or not re.fullmatch("[a-f0-9]{64}",accept):
            raise RuntimeError("Review authenticated acceptance first")
        receipt=ROOT/"acceptance.json"
        if digest(receipt)!=accept:
            raise RuntimeError("Acceptance changed")
        summary=json.loads(receipt.read_bytes())
        rows=summary["qualified"]
        if (summary["revision"]!=revision or not summary["billing_closed"] or not summary["isolation_verified"]
                or not rows or any(k not in ROWS or not isinstance(row,list) or not set(row)<=set(ROWS[k])
                                   or not {"inpaint","enhance","large","photo"}<=set(row) for k,row in rows.items())
                or not {"rig1/NVIDIA GeForce RTX 4080","rig1/NVIDIA GeForce RTX 4080 SUPER",
                        "rig3/NVIDIA GeForce RTX 5080"}<=set(rows)):
            raise RuntimeError("Review scope, evidence and existing access")
    if (settings.get("creator_portability") or {}).get("enabled") is not True:
        raise RuntimeError("Portable project gate closed")
    scope=grant("deploy" if initial else action,current,settings,rows)
    if scope:
        settings["image_studio"]=scope
    new=(json.dumps(settings,indent=2)+"\n").encode()
    report=dict(action=action,sha256=hashes,services=len(healthy()),previous=prev.name,previous_gateway=gateway.name,
                backup=site.verify_backup(),devices=scope["devices"],features=scope["features"],qualified=scope.get("qualified",{}),scope="internal QA" if initial else action,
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
    switched=configured=published=False
    try:
        if initial:
            switched=True
            activate(candidate)
        idle()
        replace_config(old,new)
        configured=True
        restart(target)
        if initial or action=="close":
            idle()
            commercial.psql(transaction(ROOT,initial))
            published=True
        check_pages()
        if len(healthy())!=report["services"] or protected()!=before or CONFIG.read_bytes()!=new:
            raise RuntimeError("Post-release invariants failed")
        return dict(report,release=target.name,gateway=edge,protected_unchanged=True,public_checks=True,
                    migrations=0,qa_grants=2 if initial else 0,active_beta_accounts=2 if action=="promote" else 0)
    except BaseException:
        try:
            if published:
                commercial.psql(transaction(ROOT,not initial))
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
    p.add_argument("action",choices=["check","deploy","promote","close"])
    p.add_argument("--reviewed-acceptance-sha256")
    a=p.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}",a.revision) or ROOT.parent!=Path("/root"):
        p.error("Use a committed release and the authorized release operator.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(run(a.revision,a.action,a.reviewed_acceptance_sha256),indent=2))
