"""Private 3 s direct Full HD comparison. No changes to the longer Masterpiece jobs or commercial scope."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import tempfile
from types import SimpleNamespace

from scripts.phase29 import qualify as q
from scripts.phase297 import trials as base
from scripts.phase298.trials import Bridge
from scripts.phase299.trials import shot
from scripts.phase299 import reuse
from scripts.phase29audit.cases import read,replace
from scripts.phase30.native import archived,controls
from scripts.phase30.trial import ROOT,PRO


OUT=ROOT/"Short"
PREFIX="video30short-"
LIMIT=1620
STEPS={"rig2":(8,12,16,20),"rig4":(8,12,16,20,10)}
SEEDS=(31100,31106)


def plan(rig,opening):
    if (opening["seed"]!=SEEDS[0] or opening["source"]!="cast0.png" or opening["target"]!=[1920,1088,77]
            or opening["fps"]!=15 or opening["steps"]!=50 or not opening["negative_prompt"]):
        raise ValueError("Require the frozen opening inputs")
    def take(steps,seed):
        return shot(f"n{steps:02d}-{seed}",opening["prompt"],opening["source"],seed,steps=steps,frames=73,
                    worker="repeat.py",negative_prompt=opening["negative_prompt"],stream_weights=False)
    return [dict(take(k,SEEDS[0]),following=take(k,SEEDS[1])) for k in STEPS[rig]]


def reserve(rows,rig,count,limit):
    if rig not in PRO or count!=PRO[rig] or limit!=LIMIT:
        raise ValueError("Wrong scope")
    for row in rows:
        if not row["name"].startswith(PREFIX):
            continue
        node=row["name"][len(PREFIX):].split("-")[0]
        if node not in PRO or node==rig or row["gpu_count"]!=PRO[node] or not row["stopped_at"]:
            raise ValueError("Unrecognized or repeated short trial")
    return 0


class Short(base.Trial):
    prefix=PREFIX
    reserve=staticmethod(reserve)
    mode="short-hd"
    limit=LIMIT

    def __init__(self,rig):
        self.pins=dict([q.caps.WAN_CACHE])
        prior=read(ROOT/(rig+"-opening")/"trial.json")
        if (prior["manifest"]!=q.caps.WAN_IMAGE or prior["pins"]!=self.pins
                or not prior["storage_released"] or not prior["mining_restored"]):
            raise ValueError("Wrong model pin or open original")
        self.params={}
        self.files={k:archived(ROOT,"inputs/"+k) for k in ("traffic.py","supervisor.py","wan.py","cast0.png")}
        self.batches=[plan(rig,controls(ROOT)["shots"][0])]
        self.add(Path(reuse.__file__).with_name("window.py"))
        self.add(Path(reuse.__file__).with_name("decode.py"))
        code=reuse.reuse(self.files["wan.py"],blend=True).decode()
        code=replace(code,'started = time.monotonic()\nsettings =','settings =')
        code=replace(code,'import av','started = time.monotonic()\nimport av')
        code=replace(code,'"jitter, sudden cut, distorted architecture, text, watermark, flicker"',
                     'settings["negative_prompt"]')
        code=replace(code,'[encoder.encode(clip, task["prompt"])[0] for task in pair]',
                     '[encoder.encode(clip, settings["prompt"])[0]]*2')
        code=replace(code,'pair = (first,second)','''pair = (first,second)
assert all(first[k]==second[k] for k in ("source","prompt","negative_prompt","target","steps","sampling","shift"))
assert first["target"]==[1920,1088,73] and first["seed"]!=second["seed"]''')
        self.files["repeat.py"]=code.encode()
        safety=archived(ROOT,"inputs/probe.py")
        if hashlib.sha256(safety).hexdigest()!=prior["probe_sha256"]:
            raise ValueError("Changed safety policy")
        self.probe=reuse.probe(safety.decode())
        if "for x in values.values()) < 80" not in self.probe:
            raise ValueError("Thermal guard absent")
        self.digest=hashlib.sha256(self.probe.encode()).hexdigest()


def dispatch(rig,task,target):
    if (ROOT.is_symlink() or target.parent.is_symlink() or target.is_symlink() or target.exists()
            or target.parent.parent!=ROOT or rig not in PRO):
        raise ValueError("Require a fresh destination")
    prior=read(ROOT/(rig+"-walk")/"trial.json")
    if not (prior.get("mining_restored") and prior.get("storage_released") and prior["closed_intervals"]==1
            and prior["phase"]=="returned" and not prior.get("guard") and not prior.get("fault")):
        raise ValueError("Previous render has not closed normally")
    task.script(["test"]*PRO[rig])
    a=SimpleNamespace(rig=rig,count=PRO[rig],output=target,mode=task.mode,base4080=False)
    def cancel(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
    signal.signal(signal.SIGINT,cancel)
    with (Path.home()/f".coresome-video29-{rig}.lock").open("a") as fence:
        fcntl.flock(fence,fcntl.LOCK_EX|fcntl.LOCK_NB)
        bridge=Bridge()
        try:
            status,view=bridge.request("GET","/api/v1/overview")
            if status!=200 or any(i["status"]!="TERMINATED" for i in view["instances"]
                    if i["name"].startswith(task.prefix) or i["host_id"]==rig):
                raise ValueError("Use only idle eligible hardware")
            target.mkdir(mode=0o700,parents=True)
            with tempfile.TemporaryDirectory() as work:
                q.run(a,bridge,Path(work),task)
        finally:
            bridge.close()


def execute(rig):
    dispatch(rig,Short(rig),OUT/(rig+"-short"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=PRO)
    p.add_argument("--attended-internal-short",action="store_true",required=True)
    args=p.parse_args()
    if not __debug__:
        p.error("Checks required")
    os.umask(0o077)
    execute(args.rig)
