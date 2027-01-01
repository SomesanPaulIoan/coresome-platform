"""Private matched fifteen-second takes. One uninterrupted latent trajectory per independent GPU."""
import argparse
import hashlib
import os

from scripts.phase29 import qualify as q
from scripts.phase2912 import lanes
from scripts.phase297.trials import Trial
from scripts.phase299.trials import shot
from scripts.phase29audit.cases import read,replace
from scripts.phase29audit.memory import anchor_worker
from scripts.phase30.native import archived,controls
from scripts.phase30 import rapid
from scripts.phase30.trial import ROOT,PRO
from scripts.phase30profile.instrument import augment


OUT=ROOT/"Quick"
PREFIX="video30quick-"
# The slowest observed 4090 lane spent 365 s sampling 19 temporal cells.
# Bound the 31/36/36-cell sweep including both context decodes and the final VAE.
LIMITS={"rig2":5400,"rig4":7200}


def reserve(rows,rig,count,limit):
    if rig not in PRO or count!=PRO[rig] or limit!=LIMITS[rig]:
        raise ValueError("Wrong scope")
    for row in rows:
        if not row["name"].startswith(PREFIX):
            continue
        node=row["name"][len(PREFIX):].split("-")[0]
        if node not in PRO or node==rig or row["gpu_count"]!=PRO[node] or not row["stopped_at"]:
            raise ValueError("Unrecognized or repeated comparison")
    return 0


def plan(rig,shots):
    if len(shots)!=3 or any(s["seed"]!=31100+i or s["fps"]!=15 or s["source"]!="cast0.png"
                          or s["target"]!=[1920,1088,89 if i else 77] or s["steps"]!=50 or not s["prompt"]
                          or not s["negative_prompt"] or s["negative_prompt"]!=shots[0]["negative_prompt"]
                          for i,s in enumerate(shots)):
        raise ValueError("Expected the three approved conditioning windows")
    jobs=[]
    for steps in rapid.STEPS[rig]:
        group=[]
        for i,s in enumerate(shots):
            src=group[-1]["output"] if i else s["source"]
            group.append(shot(f"n{steps:02d}-{i}",s["prompt"],src,s["seed"],steps=steps,
                              frames=137 if i else 121,negative_prompt=s["negative_prompt"],worker="quick.py",
                              overlap=17 if i else 0,carry=bool(i),persistent=True,
                              release_denoiser=i==2,stream_weights=rig=="rig4"))
        jobs.append(group)
    return jobs


def append_cells(trajectory,samples,number):
    """The first cell is an anchor. Every later window contributes only 120 new pictures."""
    import torch

    if (number!=len(trajectory) or number not in (0,1,2)
            or tuple(samples.shape)!=(1,48,35 if number else 31,68,120)):
        raise ValueError("Wrong temporal grid")
    added=samples[:,:,5:] if number else samples
    trajectory.append(added.detach().float().cpu().contiguous().clone())
    if number==2:
        sequence=torch.cat(trajectory,dim=2)
        if tuple(sequence.shape)!=(1,48,91,68,120):
            raise ValueError("Incomplete trajectory")
        return sequence
    return samples


def quick_worker(raw,negative):
    import inspect

    code=anchor_worker(raw).decode()
    if not negative or code.count('"'+negative+'"')!=1:
        raise ValueError("Different negative conditioning")
    code=replace(code,"def render():",inspect.getsource(append_cells)+"\n\ndef render():")
    mark='    Path(settings["output"]+".stage").write_text("decoding")'
    code=replace(code,mark,'''    step_grid=list(samples.shape)
    samples=append_cells(cache.setdefault("trajectory",[]),samples,number)
    volume_sha=None
    if number==2:
        length=361
        volume_sha=hashlib.sha256(samples.numpy().tobytes()).hexdigest()
'''+mark)
    code=replace(code,"return dict(initial_sha=","return dict(step_grid=step_grid,volume_sha=volume_sha,initial_sha=")
    compile(code,"quick.py","exec")
    return code.encode()


class Quick(Trial):
    prefix=PREFIX
    reserve=staticmethod(reserve)
    mode="wan-hd-walk"

    def __init__(self,rig):
        self.pins=dict([q.caps.WAN_CACHE])
        prior=read(ROOT/(rig+"-opening")/"trial.json")
        self.params={}
        self.limit=LIMITS[rig]
        self.files={k:archived(ROOT,"inputs/"+k) for k in ("traffic.py","supervisor.py","wan.py","cast0.png")}
        self.probe=archived(ROOT,"inputs/probe.py").decode()
        if (prior["manifest"]!=q.caps.WAN_IMAGE or prior["pins"]!=self.pins
                or hashlib.sha256(self.probe.encode()).hexdigest()!=prior["probe_sha256"]
                or not prior["storage_released"] or not prior["mining_restored"]):
            raise ValueError("Wrong model pin or open original")
        jobs=plan(rig,controls(ROOT)["shots"][:3])
        lanes.schedule(self,jobs)
        self.probe=augment(self.probe)
        self.files["quick.py"]=quick_worker(self.files["wan.py"],jobs[0][0]["negative_prompt"])
        if "for x in values.values()) < 80" not in self.probe:
            raise ValueError("Thermal guard absent")
        self.digest=hashlib.sha256(self.probe.encode()).hexdigest()


def closed_receipt(data,rig,task):
    """The Wan probe records a batch receipt, not the LongCat worker's phase field."""
    intervals=data.get("intervals",[])
    return (data.get("rig")==rig and data.get("mode")==task.mode and data.get("count")==PRO[rig]
            and data.get("billing_group")==task.prefix and data.get("probe_sha256")==task.digest
            and data.get("manifest")==q.caps.WAN_IMAGE and data.get("pins")==task.pins
            and data.get("input_sha256")=={k:hashlib.sha256(v).hexdigest() for k,v in task.files.items()}
            and not data.get("fault") and data.get("guard") is False and data.get("exact_devices") is True
            and len(set(data.get("devices",[])))==PRO[rig] and data.get("storage_released") is True
            and data.get("mining_restored") is True and data.get("closed_intervals")==len(intervals)==1
            and intervals[0].get("count")==PRO[rig] and bool(intervals[0].get("stopped_at"))
            and len(data.get("batches",[]))==1 and bool(data["batches"][0].get("shots")))


def execute(rig):
    from scripts.phase30.sync import playback

    short=read(rapid.OUT/(rig+"-short")/"trial.json")
    if (not closed_receipt(short,rig,rapid.Short(rig)) or len(short["batches"][0]["shots"])!=PRO[rig]*2
            or any("error" in s for s in short["batches"][0]["shots"])):
        raise ValueError("Resolve the short test first")
    if playback(ROOT/(rig+"-walk"))[1]!=450:
        raise ValueError("Finish the matching Masterpiece control first")
    rapid.dispatch(rig,Quick(rig),OUT/(rig+"-quick"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig",choices=PRO)
    p.add_argument("--attended-internal-comparison",action="store_true",required=True)
    args=p.parse_args()
    if not __debug__:
        p.error("Checks required")
    os.umask(0o077)
    execute(args.rig)
