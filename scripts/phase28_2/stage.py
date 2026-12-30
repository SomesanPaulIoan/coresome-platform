"""Build only the reviewed delta against the deployed browser and capability modules."""
import argparse
import json
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase28.release_agent import git
BASE="e5cf30495370cba2e3701f99041203fdf7f32efc"
from scripts.phase28_1.release import FRONT,BACK
PREVIOUS=json.loads((ROOT/"docs/evidence/phase28-1/stage1-promote.json").read_bytes())["sha256"]

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed",type=Path)
    parser.add_argument("directory",type=Path)
    parser.add_argument("--followup",action="store_true")
    args=parser.parse_args()
    output=args.directory
    if args.followup:
        prior=json.loads((ROOT/"docs/evidence/phase28-2/stage2-deploy.json").read_bytes())
        PREVIOUS=prior["sha256"]
        BASE=prior["source"]
    output.mkdir(mode=0o700)
    commit=git("rev-parse","HEAD").decode().strip()
    if git("status","--porcelain","--","scripts/phase28_2","gateway","commercial","coresome","web/src","web/public"):
        raise RuntimeError("Stage only reviewed committed changes")
    subprocess.run(["tar","-xf","-","-C",str(output)],input=git("archive",commit,"scripts","coresome","commercial","docs/evidence/phase28-1",*(["docs/evidence/phase28-2/stage2-deploy.json"] if args.followup else []),"docs/evidence/phase21-2/comfy-image-assessment.json","docs/evidence/phase21-2/comfy-signature-sbom.json"),check=True)
    for name,value in PREVIOUS.items():
        path=args.installed/name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=value:
            raise RuntimeError("Reconcile installed source "+name)
        (output/name).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(path,output/name)
    changed={"gateway/static/image-studio.js"} if args.followup else {"gateway/static/image-studio.js","gateway/static/image-studio.css"}
    if set(git("diff","--name-only",BASE,commit,"--",*PREVIOUS).decode().splitlines())!=changed:
        raise RuntimeError("Review the exact workspace changes first")
    patch=git("diff",BASE,commit,"--",*PREVIOUS)
    if patch.count(b"diff --git ")!=len(changed):
        raise RuntimeError("Unexpected browser delta")
    subprocess.run(["git","apply","-"],input=patch,cwd=output,check=True)
    for name in FRONT+BACK:
        if name not in PREVIOUS:
            (output/name).write_bytes(git("show",commit+":"+name))
        if name.endswith(".py"):
            compile((output/name).read_text(), name, "exec")
        elif name.endswith(".js"):
            subprocess.run(["node","--input-type=module","--check"],input=(output/name).read_bytes(),check=True)
    shutil.copytree(ROOT/"web/dist",output/"web/dist")
    subprocess.run([sys.executable,"-B","-c","from commercial.service import CommercialService; "
                    "from coresome.creator_capabilities import image_access, image_contract"], cwd=output,check=True)
    (output/"revision").write_text(commit)
    print(commit[:12])
