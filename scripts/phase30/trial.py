"""Attended full-rig HD trials. The signed canary owns all allocation and cleanup."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import signal
import tempfile

from scripts.phase29 import qualify as q
from scripts.phase297.trials import Trial as SignedTrial
from scripts.phase298.trials import Bridge
from scripts.phase29audit.trials import PRO
from scripts.phase30.native import HERE,archived,controls,worker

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


class Trial(SignedTrial):
    prefix=PREFIX

    def __init__(self,rig):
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

    def reserve(self,rows,rig,count,limit):
        return reserve(rows,rig,count,limit)


def execute(rig):
    from types import SimpleNamespace
    campaign=Trial(rig)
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
    p.add_argument("--attended-internal-opening",action="store_true",required=True)
    a=p.parse_args()
    if not __debug__:
        p.error("All qualification checks must be enabled")
    os.umask(0o077)
    execute(a.rig)
