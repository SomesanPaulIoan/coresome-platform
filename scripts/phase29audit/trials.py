"""Read-only input checks and attended internal trials. No customer deployment path."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import tempfile
from types import SimpleNamespace
from scripts.phase299 import trials as baseline
from scripts.phase298.trials import Bridge
from scripts.phase29 import qualify as q

PREFIX = "video29audit-"
PRO = {"rig2":4, "rig4":5}
SCENE_SECONDS = {"rig2":24000, "rig4":32000}  # Includes shutdown, one trailing trial per rig.
HERE = Path(__file__).resolve().parent


def reserve(rows, rig, count, limit, *, tranche=1,scene=False):
    if type(tranche)!=int or tranche not in (1,2):
        raise ValueError("Invalid quality campaign tranche")
    if rig not in PRO or count not in (1,PRO[rig]) or type(limit)!=int or limit <= 0:
        raise ValueError("Check authorized shape or time")
    seconds = boards = 0
    for row in rows:
        if not row["name"].startswith(PREFIX+rig+"-"):
            continue
        t = float(row["billable_seconds"])
        if not row["stopped_at"] or not math.isfinite(t) or t < 0 or row["gpu_count"] not in (1,PRO[rig]):
            raise ValueError("Reconcile open and unknown intervals")
        seconds += math.ceil(t)
        boards += math.ceil(t)*row["gpu_count"]
    if scene and (tranche!=2 or count!=PRO[rig] or limit+180!=SCENE_SECONDS[rig]):
        raise ValueError("Invalid long-scene reservation")
    if seconds+limit+180 > 14400*tranche+(SCENE_SECONDS[rig] if scene else 0):
        raise ValueError("Time ceiling including shutdown reserve")
    return boards


class Trial(baseline.Trial):
    prefix = PREFIX
    def reserve(self,rows,rig,count,limit):
        if self.mode=="retake":
            from scripts.phase29audit.retake import admit
            return admit(rows,self.root,rig,count,limit)
        return reserve(rows,rig,count,limit,tranche=self.tranche,scene=self.mode=="horizon")

    def __init__(self,a):
        old = SimpleNamespace(rig=a.rig, count=PRO[a.rig], data=a.data, mode="first")
        super().__init__(old)
        self.mode = a.mode
        self.tranche=getattr(a,"tranche",1)
        if self.tranche==2 and self.mode not in ("longcat","cross","solo","memory","optics","framing","polish","pickup","finishing","aperture","horizon","retake"):
            raise ValueError("Second tranche only for declared comparisons")
        if getattr(a,"long_scene",False)!=(self.mode=="horizon"):
            raise ValueError("Require explicit long-scene selection")
        if getattr(a,"repair_turn",False)!=(self.mode=="retake"):
            raise ValueError("Require explicit turn repair")
        if self.mode=="retake" and (a.rig!="rig2" or a.count!=4 or self.tranche!=2 or a.output.exists()
                or a.output.resolve()!=Path("/mnt/data/phase29audit/rig2-retake")):
            raise ValueError("One turn repair using the protected 4090 opening")
        if self.mode=="horizon" and (a.output.name!=a.rig+"-horizon" or self.tranche!=2
                                      or a.count!=PRO[a.rig] or a.output.exists()):
            raise ValueError("One dedicated full-rig scene per host")
        record = json.loads((a.data/"phase299"/(a.rig+"-first")/"trial.json").read_bytes())
        assert record["closed_intervals"]==1 and record["mining_restored"] and record["storage_released"]
        assert self.digest == record["probe_sha256"] and self.pins==record["pins"]
        assert record["input_sha256"] == {k:hashlib.sha256(v).hexdigest() for k,v in self.files.items()}
        for s,j in zip(self.batches[0],record["batches"][0]["shots"],strict=True):
            assert all(j[k]==v for k,v in s.items()) and not j.get("error")
        if a.mode=="replay":
            assert a.count==PRO[a.rig]
        else:
            from scripts.phase29audit.cases import prepare
            prepare(self,a)
        self.digest=hashlib.sha256(self.probe.encode()).hexdigest()


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig",choices=PRO)
    parser.add_argument("mode")
    parser.add_argument("output",type=Path)
    parser.add_argument("--single",action="store_true")
    parser.add_argument("--tranche",type=int,choices=(1,2),default=1)
    parser.add_argument("--long-scene",action="store_true")
    parser.add_argument("--repair-turn",action="store_true")
    parser.add_argument("--attended-internal-trial",action="store_true",required=True)
    a=parser.parse_args()
    a.base4080=False
    a.count=1 if a.single else PRO[a.rig]
    a.data=a.output.parent.parent
    if not __debug__ or not a.output.name.startswith(a.rig+"-") or a.output.parent.name!="phase29audit":
        parser.error("Use enabled assertions and a new trial directory")
    os.umask(0o077)
    campaign=Trial(a)
    campaign.script(["test"]*a.count)
    def cancel(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
    signal.signal(signal.SIGINT,cancel)
    with (Path.home()/f".coresome-video29-{a.rig}.lock").open("a") as fence:
        fcntl.flock(fence,fcntl.LOCK_EX|fcntl.LOCK_NB)
        bridge=Bridge()
        try:
            code,view=bridge.request("GET","/api/v1/overview")
            assert code==200 and all(i["status"]=="TERMINATED" for i in view["instances"]
                                     if i["name"].startswith(PREFIX+a.rig+"-"))
            a.output.mkdir(mode=0o700)
            with tempfile.TemporaryDirectory() as work:
                q.run(a,bridge,Path(work),campaign)
        finally:
            bridge.close()


if __name__=="__main__":
    main()
