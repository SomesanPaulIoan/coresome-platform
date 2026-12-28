"""Install only the backward-compatible transfer helper on an idle Studio host."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25_2.release_host import (SOURCES, exact_replace, execute, package, rollout,
                                             verify_mounted_imports, wan)


def prepare(directory,rig,remote,commit):
    proof=json.loads((ROOT/"docs/evidence/phase25-2"/("live-"+rig+".json")).read_bytes())
    base=proof["release"]
    version="0.4.56-studio-"+rig
    rollout.verify_remote(remote,base,{})
    fetch=["sudo","-n","tar","-cf","-","-C","/opt/coresome/releases/"+base,"coresome","agent-entrypoint.py"]
    data=subprocess.check_output(remote+[shlex.join(fetch)] if remote else fetch,timeout=45)
    source=directory/"source"
    source.mkdir(mode=0o700)
    subprocess.run(["tar","-xf","-","-C",str(source)],input=data,check=True)
    (source/"packaging").mkdir()
    (source/"agent-entrypoint.py").rename(source/"packaging/agent-entrypoint.py")
    if wan.digest(package(source,directory,base))!=proof["archive_sha256"]:
        raise RuntimeError("The installed agent package drifted.")
    init,helper="coresome/__init__.py","coresome/creator_portability.py"
    before={n:wan.digest(source/n) for n in (init,helper)}
    exact_replace(source/init,base,version)
    (source/helper).write_bytes(rollout.git_file(commit,helper))
    after={n:wan.digest(source/n) for n in (init,helper)}
    subprocess.run([sys.executable,"-B","-c","from coresome import agent, application_server, creator_portability"],
                   cwd=source,check=True)
    verify_mounted_imports(directory,source/"coresome")
    return package(source,directory,version),base,version,before,after


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig",choices=SOURCES)
    parser.add_argument("commit")
    parser.add_argument("--activate-reviewed-sha256")
    args=parser.parse_args()
    print(json.dumps(execute(args.rig,args.commit,args.activate_reviewed_sha256,prepare,"Studio project transfer"),indent=2))
