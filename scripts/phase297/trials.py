"""Attended tests only. All provisioning, reconciliation and release remain in the signed canary."""
import argparse
import base64
import hashlib
import json
import os
import re
import sys
import tempfile
import signal
import fcntl
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0,str(ROOT))
from scripts.phase29 import qualify as q

# Max USD 2.58 total (per-board reference rates, rounded up board-seconds).
# Includes the full timeout and a shutdown margin before each dispatch.
CEILINGS = {"rig1":1100,"rig2":13000,"rig3":13300,"rig4":3300}
SHAPES = {"rig1":(1,), "rig2":(1,4), "rig3":(1,5), "rig4":(1,)}
PREFIX = "video297-"


def shots():
    return [
        ("approach","drone.png","Camera floats slowly down toward the white modern villa above the turquoise pool, palm fronds sway and rippled reflections travel across the glass facade. One smooth gimbal descent. Early summer sunlight."),
        ("bottle","Perfume-native.png","A single square glass perfume bottle of amber liquid on pale stone. Slow elegant camera push in. Sunlight refracts through the glass. Smooth moving caustic light across stone. Copper cap remains closed, silent studio, premium commercial cinematography."),
        ("potter","Portrait-native.png","The woman in the dark blue apron lowers her gaze to the workbench, a quiet smile. A few dark strands of hair move in the breeze. Imperceptible dolly back. Natural window light. Documentary film."),
        ("evening","night.png","The swimming pool shimmers in the foreground. Camera slowly glides to the right past the glowing modern villa at blue hour. Palm leaves sway, warm light dances on the water. Cinematic blue and gold."),
        ("lagoon","Caribbean-native.png","Smooth drone flight over the turquoise water toward a white sand beach and forested headland. Waves roll up on the beach. The camera descends as it flies forward.")]


class Trial:
    prefix = PREFIX
    scope = q.caps.WAN_SCOPE

    def __init__(self, args):
        self.pins = dict([q.caps.WAN_CACHE])
        self.files = {}
        self.batches = []
        self.params = {}
        self.mode = args.mode
        self.add(HERE/"supervisor.py")
        self.add(q.HERE/"wan.py")
        self.add(ROOT/"coresome/creator_media.py")
        self.add(ROOT/"coresome/creator_coefficients.py")
        self.add(ROOT/"coresome/creator_inference.py")
        self.add(ROOT/"docs/evidence/phase21-2/wan-a14b-managed.mp4","source.mp4")
        if args.mode=="matched":
            assert args.count in (4,5)
            self.limit = 1080
            jobs = []
            for i,(name,ref,prompt) in enumerate(shots()):
                self.ref(args,ref)
                target=[736,1280,121] if name=="bottle" else [1280,736,121]
                jobs.append(dict(output=name+".mp4",source=ref,seed=29701+i,steps=16,prompt=prompt,target=target))
            self.batches = [jobs[i:i+args.count] for i in range(0,len(jobs),args.count)]
        else:
            from scripts.phase297.cases import prepare
            prepare(self,args)
        self.probe = (HERE/"probe.py").read_text()
        self.digest = hashlib.sha256(self.probe.encode()).hexdigest()

    def add(self,path,name=None):
        assert path.is_file() and not path.is_symlink() and path.stat().st_size<=32*1024**2
        self.files[name or path.name] = path.read_bytes()

    def ref(self,args,name):
        directory = "coresome-phase28-1/Masters" if name[0].isupper() else "coresome-phase28-2/Villa"
        self.add(args.data/directory/name)

    def reserve(self, rows, rig, count, limit):
        import math
        prior = [r for r in rows if r["name"].startswith(PREFIX+rig+"-")]
        assert all(r["stopped_at"] for r in prior)
        used = sum(int(r["gpu_count"])*math.ceil(float(r["billable_seconds"])) for r in prior)
        assert count in SHAPES[rig] and 0 < limit and used+count*(limit+180)<=CEILINGS[rig], "Budget guard"
        return used

    def script(self, selected):
        for name,data in self.files.items():
            assert re.fullmatch(r"[a-zA-Z0-9_-]+\.[a-z0-9]+",name)
            if name.endswith(".py"):
                compile(data,name,"exec")
        payload={k:base64.b64encode(v).decode() for k,v in self.files.items()}
        code=(f"expected={selected!r}\npayload={payload!r}\nbatches={self.batches!r}\nlimit={self.limit}\n"
              f"params={self.params!r}\nmode={self.mode!r}\n"+self.probe)
        compile(code,"canary","exec")
        return code

    def collect(self,folder,result,media):
        assert set(media)==set(result["artifacts"])
        for name,encoded in media.items():
            assert re.fullmatch(r"[A-Za-z0-9_-]+\.(mp4|wav|png|json|npz)",name)
            data=base64.b64decode(encoded,validate=True)
            assert result["artifacts"][name]==hashlib.sha256(data).hexdigest()
            (folder/name).write_bytes(data)
        print("received",sorted(media),result.get("fault"),flush=True)
        for group in result["batches"]:
            print(group["wall_s"],[(s["output"],s.get("error")) for s in group["shots"]],flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig",choices=CEILINGS)
    parser.add_argument("count",type=int)
    parser.add_argument("mode")
    parser.add_argument("output",type=Path)
    parser.add_argument("--data",type=Path,default=Path("/mnt/data"))
    parser.add_argument("--attended-internal-trial",action="store_true",required=True)
    args=parser.parse_args()
    args.base4080=False
    if not __debug__ or args.count not in SHAPES[args.rig]:
        parser.error("Unapproved shape or disabled checks")
    os.umask(0o077)
    campaign=Trial(args)
    args.output.mkdir(mode=0o700)
    def interrupt(signum,frame):
        print("Trial interrupted by", signal.Signals(signum).name, flush=True)
        raise KeyboardInterrupt
    signal.signal(signal.SIGINT,interrupt)
    signal.signal(signal.SIGTERM,interrupt)
    with (Path.home()/(".coresome-video29-"+args.rig+".lock")).open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        bridge=q.ControlBridge(q.KEY,q.CONTROL)
        try:
            with tempfile.TemporaryDirectory() as work:
                q.run(args,bridge,Path(work),campaign)
        finally:
            bridge.close()


if __name__=="__main__":
    main()
