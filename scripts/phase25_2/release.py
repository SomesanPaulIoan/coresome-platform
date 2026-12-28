"""Install the Studio canary with a checked inverse for catalog, policy and both services."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25_2 import qa_scope as qa, catalog
from scripts.phase25_1.release_browser import (CONFIG, EDGE, commercial, digest, idle, qa_policy,
                                                replace_config, restart, site, workspace)
from coresome import creator_capabilities as caps

FRONT=("gateway/static/application.html","gateway/static/creator-editor.js")
BACK=("commercial/service.py","coresome/creator_capabilities.py")


def profiles(scopes):
    return [dict(host=s.host,model=s.model_id,gpu_count=s.count) for s in scopes]


def policies():
    pair=qa_policy()
    cohort=json.loads(commercial.psql(qa.CAMPAIGN))
    original={role:(qa.SNAPSHOT/role).read_bytes() for role in qa.PATHS}
    trial=qa.scoped(original,cohort,pair)
    data=json.loads(trial["commercial"])
    for gate,scopes in (("creator_editor",caps.ESSENTIAL_16),("creator_portability",
                            (*caps.ESSENTIAL_16,caps.ESSENTIAL_4090,*caps.PRO_WORKSPACES))):
        if "canary" in data[gate]:
            raise RuntimeError("Other canary in progress.")
        data[gate]["canary"]=dict(allow_account_ids=pair["allow_account_ids"],profiles=profiles(scopes))
    return original,trial,{**trial,"commercial":(json.dumps(data,indent=2)+"\n").encode()}


def same(state):
    if any(path.read_bytes()!=state[k] for k,path in qa.PATHS.items()):
        raise RuntimeError("Review current Studio access.")


def switch_edge(target):
    EDGE.switch_gateway(target)
    commercial.run(["systemctl","restart",EDGE.GATEWAY_SERVICE],timeout=45)
    EDGE.wait_gateway()


def deploy(revision,activate):
    builds=qa.check_builds()
    original,trial,canary=policies()
    same(trial)
    previous=(EDGE.GATEWAY/"current").resolve(strict=True)
    if digest(previous/FRONT[0])!="3d1bdc538b0f95bbe1f5a0cce58386214fc1a427d62d2c3c108918a0716ae4b6":
        raise RuntimeError("Unexpected gateway page.")
    results=dict(rollback=builds,backup=site.verify_backup(),**qa.health(),sha256={
        name:digest(ROOT/name) for name in (*FRONT,*BACK,"web/dist/index.html")})
    sql=catalog.stage_sql()
    commercial.psql(sql.replace("COMMIT;","ROLLBACK;"))
    if not activate:
        return results
    idle()
    before=workspace.protected_state()
    if len(before[0])<4:
        raise RuntimeError("Verify the existing protected sites.")
    web_name,edge_name="phase252-web-"+revision,"phase252-workspace-"+revision
    release=commercial.install_release(ROOT,web_name,activate=False,retain_assets=True,backend_overlay=BACK)
    EDGE.GATEWAY_FILES=FRONT
    old,candidate=EDGE.install_gateway(ROOT,edge_name)
    if (old!=previous or Path(release["previous"]).name!=builds["web"] or workspace.protected_state()!=before
            or any(digest((candidate if name in FRONT else Path(release["release"]))/name)!=value
                   for name,value in results["sha256"].items())):
        raise RuntimeError("State or asset change during staging.")
    idle()
    same(trial)
    database=switched=settings=False
    try:
        switch_edge(candidate)
        idle()
        settings=True
        replace_config(trial["commercial"],canary["commercial"])
        switched=True
        commercial.switch_release(release["release"])
        restart()
        database=True
        commercial.psql(sql)
        results.update(qa.health())
        same(policies()[2])
        if workspace.protected_state()!=before:
            raise RuntimeError("Protected services or accounting changed.")
        return dict(**results,web=web_name,gateway=edge_name,temporary_qa=2,
                    protected_state_preserved=True,compact_access="QA only")
    except BaseException:
        try:
            if database:
                commercial.psql(catalog.disable_sql())
            if settings and CONFIG.read_bytes()==canary["commercial"]:
                replace_config(canary["commercial"],trial["commercial"])
            if switched:
                commercial.switch_release(release["previous"])
                restart()
        finally:
            switch_edge(previous)
        raise


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--activate",action="store_true")
    args=parser.parse_args()
    if os.geteuid() or sys.flags.optimize or not re.fullmatch("[a-f0-9]{12}",args.revision):
        parser.error("Use a reviewed release on the existing operator.")
    os.umask(0o077)
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        print(json.dumps(deploy(args.revision,args.activate),indent=2))
