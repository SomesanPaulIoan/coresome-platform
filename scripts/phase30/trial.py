"""Attended full-rig HD trials. The signed canary owns all allocation and cleanup."""
import argparse
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import signal
import tempfile

from scripts.phase29 import qualify as q
from scripts.phase297.trials import Trial as SignedTrial
from scripts.phase298.trials import Bridge
from scripts.phase29audit.trials import PRO
from scripts.phase30.native import HERE,archived,controls,worker,continue_worker,shared_field,retain_endpoint

ROOT=Path("/mnt/data/phase30")
PREFIX="video30hd-"
OPEN={"rig2":16500,"rig4":23700}
RESERVE=180


def reserve(rows,rig,count,limit):
    if rig not in PRO or count!=PRO[rig] or limit+RESERVE!=OPEN[rig]:
        raise ValueError("Check opening scope and budget")
    for row in rows:
        if not row["name"].startswith(PREFIX):
            continue
        host=row["name"][len(PREFIX):].split("-")[0]
        if host not in PRO or row["gpu_count"]!=PRO[host]:
            raise ValueError("Unexpected internal trial")
        if host==rig:
            raise ValueError("Opening already attempted")
    return 0


def next_limit(rig,mode,sample_seconds):
    # The first measurement covers 20 cells. Later middle windows have 23 cells and 4 clean cells.
    windows={"walk":2,"scene":3}[mode]
    factor=1.56 if mode=="walk" else 1.22
    if not 0<sample_seconds<math.inf:
        raise ValueError("Invalid measured time")
    seconds=math.ceil(1800+sample_seconds*factor*windows)
    if seconds+RESERVE>OPEN[rig]*windows*1.5:
        raise ValueError("Investigate performance before extending")
    return seconds


def confirm_prior(rows,rig,count,parents):
    if rig not in PRO or count!=PRO[rig] or not 1<=len(parents)<=5:
        raise ValueError("Invalid continuation")
    previous=[]
    for r in rows:
        if not r["name"].startswith(PREFIX):
            continue
        host=r["name"][len(PREFIX):].split("-")[0]
        if host not in PRO or r["gpu_count"]!=PRO[host]:
            raise ValueError("Unknown placement")
        if host==rig:
            if not r["stopped_at"] or not 0<float(r["billable_seconds"])<math.inf:
                raise ValueError("Unreconciled parent")
            previous.append((r["started_at"],r["stopped_at"],r["billable_seconds"]))
    expected=[(r["started_at"],r["stopped_at"],r["seconds"]) for r in parents]
    if sorted(previous)!=sorted(expected):
        raise ValueError("Unexpected internal usage")
    return count*sum(math.ceil(t) for _,_,t in previous)


class Trial(SignedTrial):
    prefix=PREFIX

    def __init__(self,rig,mode="opening",*,field=False):
        self.mode="opening"
        self.limit=OPEN[rig]-RESERVE
        self.files={}
        self.batches=[]
        self.pins=dict([q.caps.WAN_CACHE])
        receipt=json.loads(archived(ROOT,"trial.json"))
        if receipt["pins"]!=self.pins or receipt["manifest"]!=q.caps.WAN_IMAGE:
            raise ValueError("Signed image or cache pin changed")
        for name in ("traffic.py","weights.py","upstream.py","cast0.png"):
            self.files[name]=archived(ROOT,"inputs/"+name)
        self.files["setup_case.py"]=worker(archived(ROOT,"inputs/setup_case.py"))
        self.add(HERE/"dense.py")
        self.params=dict(controls(ROOT),boards=PRO[rig],take=self.mode)
        self.probe=archived(ROOT,"inputs/probe.py").decode()
        self.digest=hashlib.sha256(self.probe.encode()).hexdigest()
        if self.digest!=receipt["probe_sha256"] or 'for x in values.values()) < 80' not in self.probe:
            raise ValueError("Thermal or telemetry guard changed")

        from scripts.phase297.measure import charged
        self.branch="field-" if field else ""
        self.stage=mode
        self.parents=[]
        if mode!="opening":
            self.extend(rig,mode)
        if field:
            from scripts.phase30.verify import verify_opening
            verify_opening(ROOT/(rig+"-opening"))
            self.add(HERE/"coupling.py")
            self.files["setup_case.py"]=shared_field(self.files["setup_case.py"])
        if mode=="scene":
            self.files["setup_case.py"]=retain_endpoint(self.files["setup_case.py"])
        self.mode=self.branch+mode
        # Include the alternate branch in the per-rig usage comparison, never in the latent chain.
        if field or mode!="opening":
            for stage in ("opening","walk","scene"):
                other=("" if field else "field-")+stage
                receipt=ROOT/(rig+"-"+other)/"trial.json"
                if receipt.exists():
                    d=json.loads(receipt.read_bytes())
                    if (d["mode"]!=other or d["rig"]!=rig or d["billing_group"]!=PREFIX
                            or d.get("closed_intervals")!=1 or not charged(d)>0):
                        raise ValueError("Unverified alternate usage")
                    self.parents.extend(d["intervals"])

    def extend(self,rig,mode):
        from scripts.phase30.verify import verify_stage,STAGES
        from scripts.phase30.history import pack
        self.mode=mode
        first=STAGES[mode][0]
        parent=ROOT/(rig+"-"+self.branch+("opening" if first==1 else "walk"))
        verified=verify_stage(parent)
        if verified["video"]["repeats"]:
            raise ValueError("Repeated picture in parent")
        self.add(HERE/"history.py")
        self.files["setup_case.py"]=continue_worker(archived(ROOT,"inputs/setup_case.py"))
        prior=[]
        for i in range(first):
            source=ROOT/(rig+"-"+self.branch+("opening" if i==0 else "walk"))
            data=json.loads((source/"trial.json").read_bytes())
            if i<2:
                self.parents.extend(data["intervals"])
            name=f"latent{i}.npz"
            record=pack(source/name,self.files,i,data["artifacts"][name])
            record.update({k:data["segments"][i][k] for k in ("next_sha256","latent_sha256")})
            prior.append(record)
        self.params.update(take=mode,prior=prior)
        self.sample_time=verified["sample_seconds"]/(1 if first==1 else 2)
        self.limit=next_limit(rig,mode,self.sample_time)

    def reserve(self,rows,rig,count,limit):
        if self.mode=="opening":
            return reserve(rows,rig,count,limit)
        expected=OPEN[rig]-RESERVE if self.stage=="opening" else next_limit(rig,self.stage,self.sample_time)
        if limit!=expected:
            raise ValueError("Duration mismatch")
        return confirm_prior(rows,rig,count,self.parents)


def execute(rig,mode="opening",*,field=False,checkpoint=False):
    from types import SimpleNamespace
    if checkpoint:
        from scripts.phase30.window import Checkpoint
        if field:
            raise ValueError("Checkpoints require the approved baseline")
        campaign=Checkpoint(rig,mode)
    else:
        campaign=Trial(rig,mode,field=field)
    target=ROOT/(rig+"-"+campaign.mode)
    if ROOT.is_symlink() or target.exists() or not (ROOT/"before.json").is_file():
        raise ValueError("Missing starting witness or reused directory")
    state=json.loads((ROOT/"before.json").read_bytes())["boards"]
    if len(state)!=20 or len({b["miner"] for b in state.values() if b["miner"]})!=20:
        raise ValueError("Unreconciled opening witness")
    a=SimpleNamespace(rig=rig,count=PRO[rig],output=target,mode=campaign.mode,base4080=False)
    campaign.script(["test"]*a.count)
    def cancel(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,cancel)
    signal.signal(signal.SIGINT,cancel)
    with (Path.home()/f".coresome-video29-{rig}.lock").open("a") as fence:
        fcntl.flock(fence,fcntl.LOCK_EX|fcntl.LOCK_NB)
        bridge=Bridge()
        try:
            code,view=bridge.request("GET","/api/v1/overview")
            if code!=200 or any(i["status"]!="TERMINATED" for i in view["instances"]
                               if i["name"].startswith(PREFIX+rig+"-")):
                raise ValueError("Unreconciled trial")
            target.mkdir(mode=0o700)
            with tempfile.TemporaryDirectory() as work:
                q.run(a,bridge,Path(work),campaign)
        finally:
            bridge.close()


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=PRO)
    flags=p.add_mutually_exclusive_group(required=True)
    flags.add_argument("--attended-internal-opening",action="store_true")
    flags.add_argument("--continue-reviewed",choices=("walk","scene"))
    flags.add_argument("--reviewed-window",choices=("turn-scene","exit-scene","scene"))
    p.add_argument("--shared-noise-field",action="store_true")
    a=p.parse_args()
    if not __debug__:
        p.error("All qualification checks must be enabled")
    os.umask(0o077)
    execute(a.rig,a.reviewed_window or a.continue_reviewed or "opening",field=a.shared_noise_field,
            checkpoint=bool(a.reviewed_window))
