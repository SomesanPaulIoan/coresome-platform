"""Attended, budgeted precision profiles using the signed qualification path, with no catalog changes."""
import argparse
from decimal import Decimal
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import tempfile
from types import SimpleNamespace

from scripts.phase29 import qualify as q
from scripts.phase297.trials import Trial
from scripts.phase298.trials import Bridge
from scripts.phase30.native import archived,controls,worker
from scripts.phase29audit.cases import replace
from scripts.phase30.trial import ROOT
from scripts.phase30profile.instrument import augment

HERE=Path(__file__).parent
OUT=ROOT/"Profile"
PREFIX="video30profile-"
SHAPES={"rig2":(1,2,3,4),"rig3":(1,2,3,4,5),"rig4":(1,2,3,4,5)}
RATE={"rig2":Decimal(".35"),"rig3":Decimal(".27"),"rig4":Decimal(".27")}
LIMITS={"kernels":390,"cat-speed":8000,"cat-pair":21700,"cat-prefix":5400,"i2v-pair":22000,"t2v-pair":22000,
        "t2v-wave":6200,"i2v-replay":9900}
LONGER_5080=29400
# Per-host fences avoid races while an independent reservation is running.
ALLOWANCE={"rig2":Decimal("12"),"rig3":Decimal("14"),"rig4":Decimal("10")}
CEILING=sum(ALLOWANCE.values())


def budget(rows,rig,count,limit):
    if count not in SHAPES[rig] or limit not in LIMITS.values() and not (rig=="rig3" and count==3 and limit==LONGER_5080):
        raise ValueError("Invalid trial scope")
    seconds=0
    used=Decimal(0)
    for row in rows:
        if not row["name"].startswith(PREFIX):
            continue
        node=row["name"][len(PREFIX):].split("-")[0]
        if node not in SHAPES or row["gpu_count"] not in SHAPES[node]:
            raise ValueError("Reconcile open or unknown trial")
        if node!=rig:
            continue
        if not row["stopped_at"]:
            raise ValueError("Reconcile open trial on the selected rig")
        t=float(row["billable_seconds"])
        if not 0<t<math.inf:
            raise ValueError("Missing interval")
        unit=math.ceil(t)*row["gpu_count"]
        seconds+=unit
        used+=RATE[node]*unit/3600
    if used+RATE[rig]*count*(limit+180)/3600>ALLOWANCE[rig]:
        raise ValueError("Inspect the actual ledger before another experiment")
    return seconds


class Profile(Trial):
    prefix=PREFIX
    reserve=staticmethod(budget)

    def __init__(self,rig,count,mode):
        if count not in SHAPES[rig]:
            raise ValueError("Unknown group")
        if mode=="t2v-wave" and (rig,count)!=("rig4",3):
            raise ValueError("Require the matching T2V group")
        self.mode=mode
        self.limit=LONGER_5080 if (rig,count,mode)==("rig3",3,"cat-pair") else LIMITS[mode]
        self.params={"boards":count}
        self.pins=dict([q.caps.WAN_CACHE])
        self.batches=[]
        self.files={"traffic.py":archived(ROOT,"inputs/traffic.py")}
        self.probe=augment(archived(ROOT,"inputs/probe.py").decode())
        self.add(HERE/"precision.py")
        if mode=="kernels":
            self.add(HERE/"kernels.py","setup_case.py")
        elif mode in ("cat-pair","cat-speed","cat-prefix","i2v-pair","t2v-pair","t2v-wave","i2v-replay"):
            if mode=="cat-prefix" and (rig,count)!=("rig2",2):
                raise ValueError("The prefix control requires the same 4090 pair configuration")
            if mode=="i2v-replay":
                if (rig,count)!=("rig3",2):
                    raise ValueError("Require the original 5080 host for the FP8 replay")
            elif (rig,count) not in (("rig2",2),("rig3",3),("rig4",3)):
                raise ValueError("This BF16-first experiment requires the 48 GB group")
            receipt=json.loads(archived(ROOT,"trial.json"))
            if receipt["pins"]!=self.pins or receipt["manifest"]!=q.caps.WAN_IMAGE:
                raise ValueError("Signed image or cache pin changed")
            for name in ("weights.py","upstream.py","cast0.png"):
                self.files[name]=archived(ROOT,"inputs/"+name)
            self.add(HERE/"meters.py")
            if mode in ("cat-pair","cat-speed","cat-prefix"):
                self.params=dict(controls(ROOT),boards=count,seeds=[31100,72103])
                self.add(HERE/"cat.py","setup_case.py")
                self.add(HERE.parent/"phase30"/"dense.py")
                src=worker(archived(ROOT,"inputs/setup_case.py")).decode()
                self.files["core.py"]=replace(src,"x,y,clock=[v.cpu().to(device) for v in (x,y,clock)]",
                                              "x,y,clock=bridge((x,y,clock),device)").encode()
                if mode=="cat-speed":
                    from scripts.phase30profile.challenger import adapt
                    adapt(self)
                elif mode=="cat-prefix":
                    from scripts.phase30profile.prefix import prepare
                    prepare(self,ROOT)
            else:
                from scripts.phase30profile.wan_inputs import model
                task=mode.split("-")[0]
                opening=controls(ROOT)["shots"][0]
                source="cast0.png" if task=="i2v" else None
                if not source:
                    del self.files["cast0.png"]
                shot=dict(prompt=opening["prompt"],negative_prompt=opening["negative_prompt"],source=source,
                          target=[1920,1088,17],fps=15,steps=40,scheduler="Flow UniPC order 2 BH2")
                self.params=dict(boards=count,seeds=[31100,72103],task=task,shot=shot,checkpoint=model(task),
                                 precisions=["bf16","mixed","fp8"])
                for name in ("flow.py","umt5.py","transformer.py"):
                    self.add(HERE/name)
                self.add(HERE/"wan_case.py","setup_case.py")
                if mode=="t2v-wave":
                    from scripts.phase30profile.wave_case import adapt
                    adapt(self)
                elif mode=="i2v-replay":
                    from scripts.phase30profile.wan_replay import adapt
                    adapt(self)
            self.probe=replace(self.probe,"prepare(params,batches,report,artifact,check)",
                               "prepare(params,batches,report,artifact,check,measure,deadline)")
        else:
            raise ValueError("Require one fixed experiment")
        self.digest=hashlib.sha256(self.probe.encode()).hexdigest()
        if mode=="i2v-replay":
            from scripts.phase30profile.device_order import align
            align(self)


def execute(rig,count,mode,*,wait=False):
    task=Profile(rig,count,mode)
    if mode in ("cat-pair","i2v-pair","t2v-pair"):
        from scripts.phase30profile.device_order import align
        align(task)
    dest=OUT/f"{rig}-{count}-{mode}"
    if ROOT.is_symlink() or OUT.is_symlink() or dest.exists() or dest.is_symlink() or not (OUT/"before.json").is_file():
        raise ValueError("Check prior attempt and fleet record")
    task.script(["test"]*count)
    def cancel(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
    signal.signal(signal.SIGINT,cancel)
    a=SimpleNamespace(rig=rig,count=count,output=dest,mode=task.mode,base4080=False)
    with (Path.home()/f".coresome-video29-{rig}.lock").open("a") as fence:
        fcntl.flock(fence,fcntl.LOCK_EX|(0 if wait else fcntl.LOCK_NB))
        # A waiting study has no reservation. Recheck the target after any other
        # operator's cleanup and still require a fresh authoritative host view.
        if dest.exists() or dest.is_symlink():
            raise ValueError("A prior job has already created this evidence path")
        bridge=Bridge()
        try:
            status,view=bridge.request("GET","/api/v1/overview")
            if status!=200 or any(i["status"]!="TERMINATED" for i in view["instances"]
                    if i["name"].startswith(PREFIX+rig+"-") or i["host_id"]==rig):
                raise ValueError("Wait for the independent render to release the host")
            dest.mkdir(mode=0o700)
            with tempfile.TemporaryDirectory() as work:
                q.run(a,bridge,Path(work),task)
        finally:
            bridge.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=SHAPES)
    p.add_argument("count",type=int)
    p.add_argument("mode",choices=LIMITS)
    p.add_argument("--attended-profile",action="store_true",required=True)
    p.add_argument("--wait",action="store_true",help="Wait for this host's existing qualification lock")
    args=p.parse_args()
    if not __debug__:
        p.error("Checks required")
    os.umask(0o077)
    execute(args.rig,args.count,args.mode,wait=args.wait)
