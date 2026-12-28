"""Reproduce the installed power release, then update only the signed-image Studio helpers and their file checks."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25_1.release_power import execute, exact_replace, package, rollout, wan
from scripts.phase22_3.release_agent import replace_functions, verify_mounted_imports

EXTRA = ("creator_timeline", "creator_music", "creator_effects")
REPLACE = ("creator_queue", "creator_capabilities", "creator_media", "creator_a14b", "creator_wan_i2v", "creator_portability")


def update(source, commit, version, base):
    top=source/"coresome"
    files=["coresome/"+s+".py" for s in ("__init__","workloads","application_server",*REPLACE)]
    before={n:wan.digest(source/n) for n in files}
    exact_replace(top/"__init__.py",base,version)
    for pattern in ('            ("{0}.py", "{0}.py"),','                "{0}.py",'):
        marker=pattern.format("creator_queue")
        exact_replace(top/"workloads.py",marker,marker+"\n"+"\n".join(pattern.format(n) for n in EXTRA))
    for module in (*EXTRA,*REPLACE):
        relative="coresome/"+module+".py"
        if module in EXTRA:
            files.append(relative)
        with (source/relative).open("xb" if module in EXTRA else "wb") as target:
            target.write(rollout.git_file(commit,relative))
    path=top/"application_server.py"
    old=path.read_text()
    new=rollout.git_file(commit,"coresome/application_server.py").decode()
    old=replace_functions(old,new,("_get_creator","_post_creator"),class_name="Handler")
    old=replace_functions(old,new,("_creator_controls","_creator"))
    point=old.index("def _creator_controls(")
    old=old[:point]+new[new.index("def _music_enabled("):new.index("def _creator_controls(")]+old[point:]
    extra=["creator_music","creator_effects"]
    if "        import creator_wan_i2v\n" not in old:
        extra.append("creator_wan_i2v")
    old=old.replace("if __package__:\n","if __package__:\n    from . import "+", ".join(extra)+"\n",1)
    old=old.replace("        import creator_media\n","        import creator_media\n"+
                    "".join("        import "+name+"\n" for name in extra),1)
    path.write_text(old)
    for file in files:
        compile((source/file).read_bytes(),file,"exec")
    subprocess.run([sys.executable,"-B","-c","from coresome import agent, application_server, workloads"],
                   cwd=source,check=True)
    return before,{n:wan.digest(source/n) for n in files}


def prepare(directory,rig,remote,commit):
    proof=json.loads((ROOT/"docs/evidence/phase25-1"/("release-"+rig+".json")).read_bytes())
    base=proof["release"]
    version="0.4.54-studio-"+rig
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
    before,after=update(source,commit,version,base)
    verify_mounted_imports(directory,source/"coresome")
    return package(source,directory,version),base,version,before,after


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig",choices=["rig2","rig3"])
    parser.add_argument("commit")
    parser.add_argument("--activate-reviewed-sha256")
    args=parser.parse_args()
    print(json.dumps(execute(args.rig,args.commit,args.activate_reviewed_sha256,prepare,"Creator Studio"),indent=2))
