"""Compose a separate, signed qualification program without editing any Masterpiece inputs."""
import hashlib
import json
from pathlib import Path

from scripts.phase29audit.cases import replace
from scripts.phase30profile.wan_inputs import INDEX

ROOT=Path(__file__).parent
REPO="meituan-longcat/LongCat-Video"
PIN="03b55529b1d1d4045f5fbe14d65c8c6e8116b278"
LORA="lora/cfg_step_lora.safetensors"


def pin_adapter(task):
    raw=INDEX.read_bytes()
    if INDEX.is_symlink() or hashlib.sha256(raw).hexdigest()!="0b5845f8e2101fe5b49612c8fa80489d7086a3785a30e70e439ede8cd7aed5d7":
        raise ValueError("Check adapter grant and checkpoint")
    repo=json.loads(raw)[REPO]
    if (task.params["boards"]!=2 or task.params["checkpoint"][:2]!=[REPO,PIN] or
            repo["declared"]!="mit" or repo["revision"]!=PIN):
        raise ValueError("Require the original publisher release and the two-board group")
    task.params["adapter"]=[REPO,PIN,{"step.safetensors":[LORA,*repo["files"][LORA]]}]


def adapt(task):
    pin_adapter(task)
    for name in ("speed.py","overlap.py","adapter.py"):
        task.add(ROOT/name)
    core=task.files["core.py"].decode()
    core=replace(core,'        for slot in dict.fromkeys(self.order):',
                 '''        from overlap import stages
        for first,end,slot in stages(self.order):
            start_stage()''')
    core=replace(core,'                    if g==slot:', '                    if first<=i<end:')
    core=replace(core,'                if slot==self.order[-1]:','                if end==len(self.order):')
    task.files["core.py"]=core.encode()
    s=task.files["setup_case.py"].decode()
    s=replace(s,'    core.placement=lambda n,role:[i*n//48 for i in range(48)]',
              '''    from overlap import placement
    core.placement=lambda n,role:placement(6)''')
    s=replace(s,'serial guided 48-layer tower, 77-frame single-step probe, 17-frame complete samples',
              'alternating six-block BF16 shards, paired scheduling then separate 16-step single-branch adapter')
    a=s.index('    pending=[]')
    b=s.index('    del tower',a)
    s=s[:a]+'''    from speed import challenge
    pending,stop=challenge(core,tower,emb,anchor,meter,params,check,deadline,measure,artifact,report)
'''+s[b:]
    task.files["setup_case.py"]=s.encode()
