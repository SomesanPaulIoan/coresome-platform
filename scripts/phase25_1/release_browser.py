"""Install the gated Studio client and authorize only the two previously verified QA customers."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase24.deploy import check_health, site, workspace
from scripts.phase16 import deploy_deployment_experience as commercial
from coresome import creator_capabilities as caps

WEB="phase25-web-db5a6fe828f1"
GATEWAY="phase243-workspace-457a060cd83e"
EDGE=workspace.gateway
FRONT=("gateway/server.py","gateway/static/application.html","gateway/static/creator-studio.js",
       "gateway/static/creator-editor.js")
BACK=("commercial/service.py","coresome/creator_capabilities.py","coresome/creator_wan_i2v.py")
CONFIG=Path("/etc/coresome-commercial/config.json")
ROLLBACK=CONFIG.with_name("config.before-studio-251")
BASELINES={
    "commercial/service.py":"2725a96a350ec7262d0848af3275d939fca201d0bde9df1fb186bf9f7a6f3990",
    "gateway/server.py":"da704ac126485dc5e6aeed2c3076a49184ade720576508d9e5bd1a24c3c6713a",
    "gateway/static/application.html":"44b9946387e08e44d786104efa001c8e55163c85487bcd88d0d76daa771f9c3c",
    "gateway/static/creator-studio.js":"dbec5077e193639a20150331fd3224b4673f55e3086aeedcc9be48def2c67d87",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def idle():
    if any(site.docs.active_work().values()):
        raise RuntimeError("Wait for active workloads to drain.")
    workspace.require_idle_gateway()


def qa_policy():
    ids=json.loads(commercial.psql("""
      SELECT json_agg(id ORDER BY id) FROM users WHERE role='customer' AND status='APPROVED' AND email_verified=1
      AND ((display_name='Coresome QA 243 A' AND email LIKE '%+coresome-qa243-a-%')
        OR (display_name='Coresome QA 243 B' AND email LIKE '%+coresome-qa243-b-%'));
    """))
    if not ids or len(ids)!=2 or len(set(ids))!=2:
        raise RuntimeError("Verify the designated QA identities.")
    profiles=[dict(host=s.host,model=s.model_id,gpu_count=s.count) for s in caps.VIDEO_SCOPES
              if s.host in ("rig2","rig3") and (s in caps.SWITCHING_RELEASES or s.model_id==caps.WAN_SCOPE)]
    return dict(release=caps.EDITOR_RELEASE,acceptance=True,allow_account_ids=ids,profiles=profiles)


def replace_config(previous,source):
    st=CONFIG.stat()
    if (CONFIG.is_symlink() or st.st_uid or not stat.S_ISREG(st.st_mode) or st.st_mode & 0o027
            or CONFIG.read_bytes()!=previous):
        raise RuntimeError("Commercial settings drifted.")
    with tempfile.NamedTemporaryFile(dir=CONFIG.parent,delete=False) as out:
        os.fchown(out.fileno(),st.st_uid,st.st_gid)
        os.fchmod(out.fileno(),stat.S_IMODE(st.st_mode))
        out.write(source)
        out.flush()
        os.fsync(out.fileno())
    os.replace(out.name,CONFIG)
    if CONFIG.read_bytes()!=source:
        raise RuntimeError("Settings verification failed.")


def verify():
    public=site.docs.CURRENT.resolve(strict=True)
    gateway=(EDGE.GATEWAY/"current").resolve(strict=True)
    if (public.name,gateway.name)!=(WEB,GATEWAY):
        raise RuntimeError("The live release baseline changed.")
    for name,value in BASELINES.items():
        base=public if name.startswith("commercial/") else gateway
        if digest(base/name)!=value:
            raise RuntimeError("Installed file changed: "+name)
    if digest(ROOT/"web/dist/index.html")!=digest(public/"web/dist/index.html"):
        raise RuntimeError("The deployed site build differs.")
    for file in (ROOT/"web/dist").rglob("*"):
        if file.is_symlink() or file.is_file() and digest(file)!=digest(public/file.relative_to(ROOT)):
            raise RuntimeError("Unexpected client asset change.")
    if "creator_editor" in json.loads(CONFIG.read_bytes()):
        raise RuntimeError("Review the existing editor gate.")
    for name in (*FRONT,*BACK):
        if name.endswith(".py"):
            compile((ROOT/name).read_bytes(),name,"exec")
    policy=qa_policy()
    return dict(services=check_health(),backup=site.verify_backup(),qa_accounts=len(policy["allow_account_ids"]),
                qa_profiles=policy["profiles"],sha256={name:digest(ROOT/name) for name in (*FRONT,*BACK)})


def restart():
    commercial.run(["systemctl","restart",commercial.SERVICE],timeout=45)
    if not commercial.wait_health():
        raise RuntimeError("Commercial health check failed.")


def deploy(revision):
    result=verify()
    idle()
    before=workspace.protected_state()
    if len(before[0])<4:
        raise RuntimeError("Protected services changed.")
    old=CONFIG.read_bytes()
    new=(json.dumps({**json.loads(old),"creator_editor":qa_policy()},indent=2)+"\n").encode()
    if ROLLBACK.exists():
        if ROLLBACK.is_symlink() or ROLLBACK.read_bytes()!=old:
            raise RuntimeError("Review existing rollback settings.")
    else:
        os.link(CONFIG,ROLLBACK)
    web_name,edge_name="phase251-web-"+revision,"phase251-workspace-"+revision
    release=commercial.install_release(ROOT,web_name,activate=False,retain_assets=True,backend_overlay=BACK)
    EDGE.GATEWAY_FILES=FRONT
    previous,candidate=EDGE.install_gateway(ROOT,edge_name)
    if (Path(release["previous"]).name,previous.name)!=(WEB,GATEWAY) or workspace.protected_state()!=before:
        raise RuntimeError("State changed during staging.")
    idle()
    activated=settings=switched=False
    try:
        EDGE.switch_gateway(candidate)
        switched=True
        commercial.run(["systemctl","restart",EDGE.GATEWAY_SERVICE],timeout=50)
        EDGE.wait_gateway()
        idle()
        replace_config(old,new)
        settings=True
        commercial.switch_release(release["release"])
        activated=True
        restart()
        result["services"]=check_health()
        for url in ("https://coresome.eu/apps/video","https://zecelaexamene.ro/","https://zecelainfo.ro/"):
            if site.docs.fetch(url)[0]!=200:
                raise RuntimeError("Public site check failed.")
        if workspace.protected_state()!=before:
            raise RuntimeError("Protected services, financial state or workload placement changed.")
        return dict(**result,web=web_name,workspace=edge_name,rollback_web=WEB,rollback_workspace=GATEWAY,
                    protected_state_preserved=True,qa_only=True)
    except BaseException:
        try:
            if settings:
                replace_config(new,old)
            if activated:
                commercial.switch_release(release["previous"])
                restart()
        finally:
            if switched:
                EDGE.switch_gateway(previous)
                commercial.run(["systemctl","restart",EDGE.GATEWAY_SERVICE],timeout=50)
                EDGE.wait_gateway()
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--activate",action="store_true")
    args=parser.parse_args()
    if os.geteuid()!=0 or not re.fullmatch("[a-f0-9]{12}",args.revision):
        parser.error("Use a reviewed 12-character commit prefix on the VPS as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(deploy(args.revision) if args.activate else verify(),indent=2))
