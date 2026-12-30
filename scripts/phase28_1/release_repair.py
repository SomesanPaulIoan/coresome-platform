"""Install only the reviewed repair compositor on an attested, idle Image Studio host."""
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase28_1 import release_agent as rollout
from scripts.phase28_1.release_agent import agent, old, HOSTS


def prepare(folder,rig,remote,commit,*,texture=False):
    base=ROOT/"docs/evidence/phase28-1/agents"
    proof=json.loads(((base/"repair" if texture else base)/(rig+".json")).read_bytes())
    previous=("0.4.70-repair-" if texture else "0.4.69-stills-")+rig
    if not proof["activated"] or proof["release"]!=previous or proof["rig"]!=rig:
        raise RuntimeError("Review predecessor.")
    agent.rollout.verify_remote(remote,previous,{})
    source=old.installed(folder,remote,previous)
    if old.digest(agent.package(source,folder,previous))!=proof["archive_sha256"]:
        raise RuntimeError("The installed agent package drifted.")
    files=("coresome/__init__.py","coresome/image_studio.py")
    before={n:old.digest(source/n) for n in files}
    if any(proof["changed_sha256"][n]!=before[n] for n in files):
        raise RuntimeError("Helper or version mismatch.")
    studio=old.git("show",commit+":"+files[1])
    if rig=="rig4":
        assert studio.count(b"creator_media as media")==2
        studio=studio.replace(b"creator_media as media",b"creator_image_media as media")
    (source/files[1]).write_bytes(studio)
    version=("0.4.71-texture-" if texture else "0.4.70-repair-")+rig
    agent.exact_replace(source/files[0],previous,version)
    old.verify_mounted_imports(folder,source/"coresome")
    subprocess.run([sys.executable,"-IB","-c","import sys; sys.path.insert(0,'.'); "
                    "import application_server; from image_studio import extension_blend, repair_context"],
                   cwd=folder/"runtime",check=True)
    after={n:old.digest(source/n) for n in files}
    return agent.package(source,folder,version),previous,version,before,after


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=HOSTS)
    p.add_argument("commit")
    p.add_argument("--texture",action="store_true")
    p.add_argument("--activate-reviewed-sha256")
    a=p.parse_args()
    if not __debug__ or not re.fullmatch("[a-f0-9]{40}",a.commit):
        p.error("Use a full committed revision and enabled assertions")
    from functools import partial
    package=partial(prepare,texture=a.texture)
    print(json.dumps(rollout.execute(a.rig,a.commit,a.activate_reviewed_sha256,package),indent=2))
