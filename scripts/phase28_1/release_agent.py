"""Reproduce the exact CPU/Image predecessor. Deliver only the Image Studio delta on an idle rig."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase28 import release_agent as old
from scripts.phase28.qualify import AUDIT,CONTROL,KEY,ControlBridge,request_ok,miner_name,host_snapshot
from tools.live_qualification import HOSTS,ssh_base

agent=old.agent
BASE="92998605ad4cd8d88eaaf5f05621914e252d1412"
HELPERS=("creator_image_models","creator_resolve","creator_resolve_weights","creator_subject")
PREVIOUS={"rig1":"rig1-live","rig3":"rig3-live2"}


def prepare(folder,rig,remote,commit):
    files=("coresome/__init__.py",*old.FILES)
    if rig in PREVIOUS:
        receipts=json.loads((ROOT/"docs/evidence/phase28/operations.json").read_bytes())["deployments"]
        proof=receipts[PREVIOUS[rig]]
        previous=proof["release"]
        agent.rollout.verify_remote(remote,previous,{})
        source=old.installed(folder,remote,previous)
        if old.digest(agent.package(source,folder,previous))!=proof["archive_sha256"]:
            raise RuntimeError("The installed agent package drifted.")
        files=(*files,*old.HELPERS)
    else:
        source,previous=old.attest(folder,rig,remote)
    before={n:old.digest(source/n) for n in files}
    helpers=HELPERS
    if rig not in PREVIOUS:
        # These CPU releases predate different, unrelated video and chat edits.
        # Splice exact committed image-only blocks, never overlay another host.
        reference=old.git("show",commit+":"+old.FILES[0]).decode()
        app=source/old.FILES[0]
        def section(start,end,after=""):
            i=reference.index(start,reference.index(after))
            return reference[i:reference.index(end,i)]
        def prefix(anchor,payload):
            agent.exact_replace(app,anchor,payload+anchor)
        prefix("def _creator() -> CreatorQueue:",section("IMAGES = None","def _creator("))
        text=app.read_text()
        marker='    if _kind() == "comfyui":\n'
        pos=text.index(marker,text.index("def _meta()"))+len(marker)
        app.write_text(text[:pos]+section("        if _image_enabled():","        if _qwen_image_selected():","def _meta()")+text[pos:])
        for verb in ("get","post"):
            anchor="                self._"+verb+"_creator(parsed"+(".path" if verb=="post" else "")+")"
            prefix(anchor,section('                if parsed.path.startswith("/api/creator/image/"):',anchor,"def do_"+verb.upper()+"("))
        anchor="                self._post_creator(parsed.path)\n                return\n"
        agent.exact_replace(app,anchor,section(anchor,"            if _creator_selected()"))
        for anchor in ('            ("application_server.py", "application_server.py"),\n','                "application_server.py",\n'):
            agent.exact_replace(source/old.FILES[2],anchor,anchor.replace("application_server.py","image_studio.py")+anchor)
        for name in old.HELPERS[1:]:
            with (source/name).open("xb") as f:
                f.write(old.git("show",commit+":"+name))
        if rig=="rig4":
            # Use only the shared signed-envelope primitives, without importing
            # newer video dependencies that aren't part of this host release.
            portable=old.git("show",commit+":coresome/creator_portability.py").decode()
            media=old.git("show",commit+":coresome/creator_media.py").decode()
            with (source/"coresome/creator_portability.py").open("x") as f:
                f.write("import contextlib, hashlib, os, re, struct\n"+portable[portable.index("MAGIC ="):portable.index("FIELDS =")]
                        +portable[portable.index("def _copy("):portable.index("def _media_size(")]
                        +portable[portable.index("@contextlib.contextmanager\ndef _directory"):portable.index("def _create(")]
                        +portable[portable.index("def _envelope("):portable.index("def export(")])
            with (source/"coresome/creator_image_media.py").open("x") as f:
                f.write(media[:media.index("def fit_reference(")])
            helpers+=("creator_portability","creator_image_media")
    cap=source/old.FILES[1]
    new=old.git("show",commit+":"+old.FILES[1]).decode()
    text=cap.read_text()
    marker="\n\nIMAGE_RELEASE ="
    start="def runtime_config(host, spec):\n"
    if rig in PREVIOUS:
        assert text.count(marker)==1
        text=text[:text.index(marker)]
    else:
        assert marker not in text and text.count(start)==1
        text=text.replace(start,new[new.index(start):new.index("    scope = _qualified_scope(host, spec)",new.index(start))])
    cap.write_text(text+new[new.index(marker):])
    if rig in PREVIOUS:
        patch=old.git("diff",BASE,commit,"--",old.FILES[0])
        assert patch.count(b"diff --git ")==1
        subprocess.run(["git","apply","-"],input=patch,cwd=source,check=True)
    studio=old.git("show",commit+":coresome/image_studio.py")
    if rig=="rig4":
        assert studio.count(b"creator_media as media")==2
        studio=studio.replace(b"creator_media as media",b"creator_image_media as media")
    (source/"coresome/image_studio.py").write_bytes(studio)
    for name in HELPERS:
        file=f"coresome/{name}.py"
        with (source/file).open("xb") as f:
            f.write(old.git("show",commit+":"+file))
    for helper in (*(() if rig in PREVIOUS else ("creator_inference","creator_coefficients")),*helpers):
        name=helper+".py"
        for anchor in ('            ("image_studio.py", "image_studio.py"),\n','                "image_studio.py",\n'):
            agent.exact_replace(source/old.FILES[2],anchor,anchor.replace("image_studio.py",name)+anchor)
    version="0.4.69-stills-"+rig
    agent.exact_replace(source/"coresome/__init__.py",previous,version)
    subprocess.run([sys.executable,"-B","-c","from coresome import agent, workloads, image_studio, creator_capabilities as c; "
                    "assert c.runtime_config('rig1',{})=={} and c.IMAGE_PINS==dict(image_studio.PINS.values()) "
                    "and c.IMAGE_RELEASE=='image-28.2'"],cwd=source,check=True)
    old.verify_mounted_imports(folder,source/"coresome")
    subprocess.run([sys.executable,"-IB","-c","import sys; sys.path.insert(0,'.'); "
                    "import application_server, image_studio, creator_resolve, creator_subject, creator_image_models"],
                   cwd=folder/"runtime",check=True)
    after={n:old.digest(source/n) for n in (*files,*old.HELPERS,*(f"coresome/{m}.py" for m in helpers))}
    return agent.package(source,folder,version),previous,version,before,after


def verify_host(bridge,rig):
    host,busy=agent.rollout.status(bridge,rig)
    if busy or host["storage"]["cache_outstanding_bytes"] or host["operator_state"]!="NORMAL":
        raise RuntimeError("Wait for the host's reservation and cache work to close.")
    boards=agent.audit(rig)[1]["boards"]
    if not boards or not all(0<b["current_w"]<=b["mining_w"]<=320 and 0<b["rental_w"]<=320 for b in boards):
        raise RuntimeError("Unexpected power limits.")
    live=request_ok(bridge,"GET","/api/v1/overview")[1]
    gpus=[g for g in live["gpus"] if g["host_id"]==rig]
    expected=set()
    excluded=[]
    for g in gpus:
        if g.get("instance_id") or g.get("orphaned_local_claim"):
            raise RuntimeError("Claim changed during preflight.")
        t=g.get("thermal") or {}
        if g["state"]=="MINING" and not t.get("blocked"):
            expected.add(miner_name(g["uuid"]))
        elif (rig=="rig1" and g["state"]=="AVAILABLE" and not g["commercial_qualified"]
              and t.get("isolate") and t.get("blocked") and t.get("status")=="inspection"
              and hashlib.sha256(g["uuid"].encode()).hexdigest()[:16]=="cf1e9164e91a2844"):
            excluded.append("cf1e9164e91a2844")
        else:
            raise RuntimeError("Unexpected device state. Keep holds intact.")
    if (len(gpus)!=len(boards) or len(excluded)>1 or not expected
            or set(host_snapshot(rig,AUDIT)["miners"])!=expected):
        raise RuntimeError("Miner membership did not reconcile.")
    return len(expected),excluded


def execute(rig,commit,expected,prepare_package=prepare):
    remote=[] if rig=="rig2" else ssh_base(AUDIT,*HOSTS[rig])
    with tempfile.TemporaryDirectory(prefix="coresome-281-") as name:
        archive,previous,version,before,after=prepare_package(Path(name),rig,remote,commit)
        record=dict(rig=rig,source=commit,release=version,baseline=previous,archive_sha256=old.digest(archive),
                    changed_sha256=after,activated=False)
        if not expected:
            return record
        if expected!=record["archive_sha256"]:
            raise RuntimeError("Package changed since dry run")
        controller=ssh_base(KEY,"root",CONTROL)
        record["backup"]=agent.rollout.verify_agent_backup(controller)
        bridge=ControlBridge(KEY,CONTROL)
        try:
            count,excluded=verify_host(bridge,rig)
            record.update(agent.rollout.activate(bridge,remote,controller,AUDIT,archive,before,after,rig=rig,
                          baseline=previous,version=version,miner_count=count,feature="Image Studio 28.2"))
            if verify_host(bridge,rig)!=(count,excluded):
                raise RuntimeError("Reconcile hold and miner membership before proceeding.")
            record.update(activated=True,unchanged_inspection_holds=excluded)
            return record
        finally:
            bridge.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=HOSTS)
    p.add_argument("commit")
    p.add_argument("--activate-reviewed-sha256")
    a=p.parse_args()
    if not __debug__ or not re.fullmatch("[a-f0-9]{40}",a.commit):
        p.error("Use a full committed revision and enabled assertions")
    print(json.dumps(execute(a.rig,a.commit,a.activate_reviewed_sha256),indent=2))
