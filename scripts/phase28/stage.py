"""Build only the reviewed delta against the deployed browser and capability modules."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase28.release_agent import BASE,git
from scripts.phase28.release import PREVIOUS,FRONT,BACK

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("installed",type=Path)
    parser.add_argument("directory",type=Path)
    args=parser.parse_args()
    output=args.directory
    output.mkdir(mode=0o700)
    commit=git("rev-parse","HEAD").decode().strip()
    if git("status","--porcelain","--","scripts/phase28","gateway","commercial","coresome","web/src","web/public"):
        raise RuntimeError("Stage only reviewed committed changes")
    subprocess.run(["tar","-xf","-","-C",str(output)],input=git("archive",commit,"scripts","coresome","commercial"),check=True)
    for name,value in PREVIOUS.items():
        path=args.installed/name
        if path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=value:
            raise RuntimeError("Reconcile installed source "+name)
        (output/name).parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(path,output/name)
    patch=git("diff",BASE,commit,"--",*PREVIOUS)
    if patch.count(b"diff --git ")!=len(PREVIOUS):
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
