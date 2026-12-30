"""Reproduce the live CPU release and add only the Image Studio workspace helpers."""
import argparse
import json
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.cpu_capacity import release_agent as cpu
from scripts.phase22_3.release_agent import verify_mounted_imports

agent = cpu.agent
digest = agent.wan.digest
BASE = "d7baa30eeb7aa7bae5534fa49eb56df43dd2e297"
CPU = "aea5480"
FILES = ("coresome/application_server.py", "coresome/creator_capabilities.py", "coresome/workloads.py")
HELPERS = ("coresome/image_studio.py", "coresome/creator_coefficients.py", "coresome/creator_inference.py")


def installed(folder, remote, version):
    command = ["sudo", "-n", "tar", "-cf", "-", "-C", "/opt/coresome/releases/"+version, "coresome", "agent-entrypoint.py"]
    data = subprocess.check_output(remote+[shlex.join(command)] if remote else command, timeout=50)
    source = folder/version
    source.mkdir(mode=0o700)
    subprocess.run(["tar","-xf","-","-C",str(source)],input=data,check=True)
    (source/"packaging").mkdir()
    (source/"agent-entrypoint.py").rename(source/"packaging/agent-entrypoint.py")
    return source


def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT)


def attest(folder, rig, remote):
    proof = json.loads((ROOT/"docs/evidence"/cpu.RECEIPTS[rig]).read_bytes())
    base = proof["release"]
    current = "0.4.67-cpu-"+rig
    agent.rollout.verify_remote(remote, current, {})
    old = installed(folder, remote, base)
    if digest(agent.package(old,folder,base)) != proof["archive_sha256"]:
        raise RuntimeError("CPU predecessor package drift")
    patch = git("diff",cpu.BASE,CPU,"--","coresome/inventory.py","coresome/workloads.py","coresome/cpu_pressure.py")
    subprocess.run(["git","apply","-"],cwd=old,input=patch,check=True)
    agent.exact_replace(old/"coresome/__init__.py", base, current)
    expected = digest(agent.package(old,folder,current))
    live = installed(folder,remote,current)
    if digest(agent.package(live,folder,current))!=expected:
        raise RuntimeError("Live agent differs from the reproduced CPU rollout")
    return live,current


def prepare(folder, rig, remote, commit):
    source,previous = attest(folder,rig,remote)
    files = ("coresome/__init__.py",*FILES)
    before = {name:digest(source/name) for name in files}
    patch = git("diff",BASE,commit,"--",FILES[0],FILES[2])
    if patch.count(b"diff --git ")!=2:
        raise RuntimeError("Unexpected Image Studio delta")
    subprocess.run(["git","apply","-"],cwd=source,input=patch,check=True)
    # The installed capability module predates unrelated video changes on main.
    caps = source/FILES[1]
    new = git("show",commit+":"+FILES[1]).decode()
    text = caps.read_text()
    start = "def runtime_config(host, spec):\n"
    if text.count(start)!=1 or "IMAGE_RELEASE =" in text:
        raise RuntimeError("Check capability module")
    caps.write_text(text.replace(start,new[new.index(start):new.index("    scope = _qualified_scope(host, spec)",new.index(start))])
                    +new[new.index('\n\nIMAGE_RELEASE ='):])
    for name in HELPERS:
        with (source/name).open("xb") as f:
            f.write(git("show",commit+":"+name))
    workload = source/FILES[2]
    for name in ("creator_inference.py","creator_coefficients.py"):
        agent.exact_replace(workload,'            ("image_studio.py", "image_studio.py"),\n',
                            f'            ("{name}", "{name}"),\n            ("image_studio.py", "image_studio.py"),\n')
        agent.exact_replace(workload,'                "image_studio.py",\n',
                            f'                "{name}",\n                "image_studio.py",\n')
    version = "0.4.68-images-"+rig
    agent.exact_replace(source/"coresome/__init__.py",previous,version)
    subprocess.run([sys.executable,"-B","-c","from coresome import agent, workloads, image_studio, creator_capabilities as c; "
                    "assert c.runtime_config('rig1',{})=={} and c.IMAGE_PINS==dict(image_studio.PINS.values())"],
                   cwd=source,check=True)
    verify_mounted_imports(folder,source/"coresome")
    return (agent.package(source,folder,version),previous,version,before,
            {name:digest(source/name) for name in (*files,*HELPERS)})


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig",choices=["rig1","rig3"])
    parser.add_argument("commit")
    parser.add_argument("--activate-reviewed-sha256")
    args=parser.parse_args()
    if not __debug__ or not re.fullmatch("[a-f0-9]{40}",args.commit):
        parser.error("Use a full committed revision and enabled assertions")
    print(json.dumps(agent.execute(args.rig,args.commit,args.activate_reviewed_sha256,workspace_prepare=prepare),indent=2))
