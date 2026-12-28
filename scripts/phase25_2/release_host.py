"""Reproduce the installed per-host release and stage only Creator Studio helpers."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25_1.release_power import execute, exact_replace, package, rollout, wan
from scripts.phase22_3.release_agent import add_runtime_helper, functions, replace_functions, verify_mounted_imports

SOURCES = {"rig1":"release-rig1","rig2":"studio-rig2","rig3":"studio-rig3"}
MODULES = ("creator_queue","creator_portability","creator_capabilities")
NEW = ("creator_timeline","creator_portability","creator_music","creator_effects")


def install(source, commit, version, base, rig):
    root = source/"coresome"
    def read(name):
        return rollout.git_file(commit,"coresome/"+name+".py").decode()
    def file(name):
        return root/(name+".py")
    def digest(names):
        return {"coresome/"+name+".py":wan.digest(file(name)) for name in names if file(name).is_file()}
    modules = set(MODULES)
    if rig=="rig1":
        modules.update(NEW,("creator_media","creator_narration","creator_a14b","creator_wan_i2v",
                            "creator_storyboard","creator_storyboard_cpu"))
    names = sorted(modules|{"__init__","workloads","application_server"})
    before = digest(names)
    exact_replace(file("__init__"),base,version)
    for name in modules:
        if not file(name).is_file() and (rig!="rig1" or name not in NEW):
            raise RuntimeError("Unexpected baseline for "+name)
        file(name).write_text(read(name))
    app = file("application_server")
    old, new = app.read_text(),read("application_server")
    if rig=="rig1":
        workloads = file("workloads")
        for name in NEW:
            add_runtime_helper(workloads,"creator_queue",name)
        canonical=read("workloads")
        method=functions(canonical,"InstancesManager")["_prepare_creator_narration"]
        body="".join(canonical.splitlines(keepends=True)[method.lineno-1:method.end_lineno])
        exact_replace(workloads,'from .creator_capabilities import runtime_config as creator_runtime_config',
                      'from .creator_capabilities import NARRATION_BUNDLE, runtime_config as creator_runtime_config')
        exact_replace(workloads,"    def _prepare_runtime(\n",body+"\n\n    def _prepare_runtime(\n")
        marker="        if jupyter_enabled:\n            access_path_id = self._valid_access_path_id(access_path_id)"
        exact_replace(workloads,marker,'        if application_kind == "comfyui" and application_profile == "video" and (creator_config or {}).get("creator_studio"):\n            self._prepare_creator_narration(runtime)\n'+marker)
        imports = ("creator_narration","creator_music","creator_effects","creator_portability")
        old=old.replace("if __package__:\n","if __package__:\n    from . import "+", ".join(imports)+"\n",1)
        old=old.replace("        import creator_media\n","        import creator_media\n"+
                        "".join("        import "+name+"\n" for name in imports),1)
        point=old.index("def _creator_controls(")
        old=old[:point]+new[new.index("def _music_enabled("):new.index("def _creator_controls(")]+old[point:]
    old=replace_functions(old,new,("_get_creator","_post_creator"),class_name="Handler")
    old=replace_functions(old,new,("_creator_controls","_creator"))
    app.write_text(old)
    for marker in ("width, height, length = creator_capabilities.dimensions(model_id, body, studio=studio)",
                   "if _creator_selected() and _creator_model() != creator_capabilities.WAN and parsed.path in {"):
        updated = (marker.replace("studio=studio)",'studio=studio, device=_application_config().get("creator_device"))')
                   if marker.startswith("width") else marker.replace("_creator_model() != creator_capabilities.WAN",
                   '(_creator_model() != creator_capabilities.WAN or _application_config().get("creator_device"))'))
        if rig != "rig2":
            exact_replace(app,marker,updated)
    for name in names:
        compile(file(name).read_bytes(),name,"exec")
    subprocess.run([sys.executable,"-B","-c","from coresome import agent, application_server, workloads"],
                   cwd=source,check=True)
    return before,digest(names)


def prepare(directory,rig,remote,commit):
    proof=json.loads((ROOT/"docs/evidence/phase25-1"/(SOURCES[rig]+".json")).read_bytes())
    base=proof["release"]
    version="0.4.55-studio-"+rig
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
    before,after=install(source,commit,version,base,rig)
    verify_mounted_imports(directory,source/"coresome")
    test = """
from coresome import application_server as app, creator_capabilities as caps, creator_queue as queue
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import uuid
for scope in caps.ESSENTIAL_16:
    device = scope.gpu
    config=dict(creator_studio=True, creator_editor=caps.EDITOR_RELEASE, creator_device=device)
    with patch.object(app,'_application_config',return_value=config),patch.object(app,'_comfy_model_state',return_value={'state':'ready'}):
        info=app._creator_controls(scope.renderer)
        assert info['models'][0]['gpu']==device and info['timeline_schema']==1
        with TemporaryDirectory() as work:
            q=queue.CreatorQueue(Path(work)/'ComfyUI',None,None,start=False,device=device)
            try:
                for size in info['models'][0]['native_sizes']:
                    for n in size['frames']:
                        body=dict(aspect='custom',prompt='Water',width=size['size'][0],height=size['size'][1],length=n)
                        assert q._settings(body)['length']==n
            finally:
                q.close()
"""
    subprocess.run([sys.executable,"-B","-c",test],cwd=source,check=True)
    return package(source,directory,version),base,version,before,after


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig",choices=SOURCES)
    parser.add_argument("commit")
    parser.add_argument("--activate-reviewed-sha256")
    args=parser.parse_args()
    print(json.dumps(execute(args.rig,args.commit,args.activate_reviewed_sha256,prepare,"Creator Studio device profiles"),indent=2))
