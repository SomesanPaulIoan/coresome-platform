"""Install the reviewed browser adjustments while the canary still has its original scope."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25_2 import release as r
from scripts.phase25_2.promote import versions

FRONT=(*r.FRONT,"gateway/static/creator-studio.js")


def deploy(revision,activate):
    prior=versions("release-activate")
    current=r.policies()[2]
    r.same(current)
    previous=(r.EDGE.GATEWAY/"current").resolve(strict=True)
    if r.digest(previous/FRONT[-1])!="1edd1d28b8a799dd19a0fd14b00c28ccdcd258cc407df12c9fb779528ff677f7":
        raise RuntimeError("Unexpected storyboard code.")
    web=r.site.docs.CURRENT.resolve(strict=True)
    if any(r.digest(web/f)!=r.digest(ROOT/f) for f in r.BACK):
        raise RuntimeError("A browser update cannot change the active backend.")
    result=dict(rollback=prior,backup=r.site.verify_backup(),**r.qa.health(),
                sha256={f:r.digest(ROOT/f) for f in (*FRONT,*r.BACK,"web/dist/index.html")})
    if not activate:
        return result
    r.idle()
    before=r.workspace.protected_state()
    if len(before[0])<4:
        raise RuntimeError("Check protected services.")
    web_name,edge_name="phase252-web-"+revision,"phase252-workspace-"+revision
    release=r.commercial.install_release(ROOT,web_name,activate=False,retain_assets=True,backend_overlay=r.BACK)
    r.EDGE.GATEWAY_FILES=FRONT
    old,candidate=r.EDGE.install_gateway(ROOT,edge_name)
    if (old!=previous or Path(release["previous"])!=web or r.workspace.protected_state()!=before
            or any(r.digest((candidate if f in FRONT else Path(release["release"]))/f)!=v
                   for f,v in result["sha256"].items())):
        raise RuntimeError("State or asset change during staging.")
    r.idle()
    r.same(current)
    switched=False
    try:
        r.switch_edge(candidate)
        r.idle()
        switched=True
        r.commercial.switch_release(release["release"])
        r.restart()
        result.update(r.qa.health())
        r.same(r.policies()[2])
        if r.workspace.protected_state()!=before:
            raise RuntimeError("Protected services or accounting changed.")
        return dict(**result,web=web_name,gateway=edge_name,temporary_qa=2,protected_state_preserved=True)
    except BaseException:
        try:
            if switched:
                r.commercial.switch_release(release["previous"])
                r.restart()
        finally:
            r.switch_edge(old)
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
