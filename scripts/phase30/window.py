"""One reviewed temporal window per signed session, with the frozen denoiser and global decoder."""
from dataclasses import dataclass
import hashlib
import math

from scripts.phase29audit.cases import read,replace
from scripts.phase30.history import pack
from scripts.phase30.native import HERE,archived,continue_worker,retain_endpoint
from scripts.phase30.trial import Trial,ROOT,PRO,OPEN,RESERVE,confirm_prior


@dataclass(frozen=True)
class Window:
    mode: str
    sources: tuple

    @property
    def first(self):
        return len(self.sources)

    @property
    def frames(self):
        return (self.first+1)*76 if self.first<5 else 450

    def folders(self,base,rig):
        if rig not in PRO:
            raise ValueError("Invalid Pro rig")
        return [base/(rig+"-"+s) for s in self.sources]


WALK=("opening","walk","walk")
TURN=WALK+("turn-scene",)
EXIT=TURN+("exit-scene",)
WINDOWS={w.mode:w for w in (Window("turn-scene",WALK),Window("exit-scene",TURN),Window("scene",EXIT))}


def programs(raw,w):
    """Only alter the stop point and the range of allowed inherited volumes."""
    if w!=WINDOWS.get(w.mode):
        raise ValueError("Unknown window")
    stop=w.first+1
    cells=114 if stop==6 else 1+19*stop
    code=continue_worker(raw).decode()
    code=replace(code,"len(pieces) not in (3,6)",f"len(pieces)!={stop}")
    code=replace(code,'    stop={"walk":3,"scene":6}[take]',
                 f'    assert take=="scene" and len(pieces)=={w.first}\n    stop={stop}\n    report["window"]={w.mode!r}')
    code=replace(code,"58 if stop==3 else 114",str(cells))
    code=replace(code,"228 if stop==3 else 450",str(w.frames))
    compile(code,"setup_case.py","exec")
    helper=replace((HERE/"history.py").read_text(),'not in ((1,"walk"),(3,"scene"))',f'!=({w.first},"scene")')
    compile(helper,"history.py","exec")
    return (retain_endpoint(code.encode()) if stop==6 else code.encode()),helper.encode()


def limit_for(rig,seconds):
    if not 0<seconds<math.inf:
        raise ValueError("Missing physical measurement")
    limit=math.ceil(seconds*1.22+2100)
    if limit+RESERVE>OPEN[rig]*1.5:
        raise ValueError("Check prior performance before continuing")
    return limit


class Checkpoint(Trial):
    def __init__(self,rig,mode):
        from scripts.phase30.verify import verify_stage
        super().__init__(rig)
        w=WINDOWS[mode]
        folders=w.folders(ROOT,rig)
        verified=verify_stage(folders[-1])
        if verified["video"]["repeats"] or verified["video"]["frames"]!=76*w.first:
            raise ValueError("Incomplete or duplicated preceding footage")
        self.mode=mode
        self.stage=mode
        self.files["setup_case.py"],self.files["history.py"]=programs(archived(ROOT,"inputs/setup_case.py"),w)
        prior=[]
        for i,source in enumerate(folders):
            data=read(source/"trial.json")
            if i==0 or source!=folders[i-1]:
                self.parents.extend(data["intervals"])
            name=f"latent{i}.npz"
            record=pack(source/name,self.files,i,data["artifacts"][name])
            record.update({k:data["segments"][i][k] for k in ("next_sha256","latent_sha256")})
            prior.append(record)
        self.params.update(take="scene",prior=prior)
        previous=read(folders[-1]/"trial.json")
        self.sample_time=sum(previous["segments"][-1]["step_s"])
        self.limit=limit_for(rig,self.sample_time)

    def reserve(self,rows,rig,count,limit):
        if self.mode not in WINDOWS or limit!=limit_for(rig,self.sample_time):
            raise ValueError("Changed interval limit")
        return confirm_prior(rows,rig,count,self.parents)


def validate_state(files,parts,folder):
    """Tie the inherited runtime input hashes to the exact reviewed source bytes."""
    expected={}
    for i,source in enumerate(parts):
        path=source/f"latent{i}.npz"
        packed={}
        info=pack(path,packed,i,read(source/"trial.json")["artifacts"][path.name])
        expected.update({k:hashlib.sha256(packed[k]).hexdigest() for k in info["chunks"]})
    if {k:v for k,v in files.items() if k.startswith("state")}!=expected:
        raise ValueError("Incorrect history blocks for "+folder.name)
