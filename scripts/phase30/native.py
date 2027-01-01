"""Rebuild the pinned worker with only the declared HD changes. No gallery or shared model writes."""
import hashlib
import json
from pathlib import Path

from scripts.phase29audit.cases import replace
from scripts.phase30.checkpoint import WORKER,SOURCE

HERE=Path(__file__).resolve().parent
RECORD=HERE.parents[1]/"docs/evidence/phase30/baseline.json"
GRID=[1920,1088]


def archived(root,relative):
    evidence=json.loads(RECORD.read_bytes())
    if evidence["original_sha256"]!=SOURCE:
        raise ValueError("Wrong baseline")
    path=root/"Baseline"/relative
    data=path.read_bytes()
    if path.is_symlink() or hashlib.sha256(data).hexdigest()!=evidence["files"][relative]:
        raise ValueError("Changed baseline component")
    return data


def controls(root):
    params=json.loads(archived(root,"settings.json"))
    if params!=json.loads(RECORD.read_bytes())["settings"]:
        raise ValueError("Settings changed")
    for i,job in enumerate(params["shots"]):
        if (job["target"][:2]!=[1280,720] or job["fps"]!=15 or job["steps"]!=50 or
                job["seed"]!=31100+i or job["source"]!="cast0.png"):
            raise ValueError("Unexpected baseline")
        job["target"][:2]=GRID
    return params


def worker(raw):
    if hashlib.sha256(raw).hexdigest()!=WORKER:
        raise ValueError("Unknown denoiser")
    s=raw.decode()
    # Two equal branches. With five devices the last immutable sixteen layers are shared.
    s=replace(s,"span=24 if n==4 else 19","span=24 if n==4 else 16")
    s=replace(s,"for j in range(38,48)","for j in range(32,48)")
    a=s.index("    q,k,v=[torch.empty")
    b=s.index("    a,b=linear(y,p,",a)
    s=s[:a]+'''    from dense import attend_in_place
    attend_in_place(sys.modules[__name__],x,rope,context_tokens,area,p,bias,scale,gate)
'''+s[b:]
    s=replace(s,'    report["segments"]=[]','''    from dense import validate_capacity
    report["phase"]="maximum context block"
    validate_capacity(sys.modules[__name__],pair,check,report)
    report["segments"]=[]''')
    s=replace(s,'j["target"][:2]==[1280,720]','j["target"][:2]==[1920,1088]')
    s=replace(s,'    for i,job in enumerate(params["shots"]):','''    assert params["take"]=="opening"
    jobs=params["shots"][:1]
    for i,job in enumerate(jobs):''')
    s=replace(s,'sum(q["steps"] for q in params["shots"])','sum(q["steps"] for q in jobs)')
    a=s.index('    jobs=params["shots"]\n')
    b=s.index('    for job,(latent,count) in zip(jobs,pieces,strict=True):',a)
    s=s[:a]+'''    assert len(pieces)==1 and pieces[0][0].shape==(1,16,20,136,240)
    report["delivery"]=dict(output="opening.mp4",target=[w,h,76],fps=15,decoded=77,
        skip_start=1,skip_end=0,offsets=[0],origin="direct native diffusion")
    jobs=[dict(output="opening.mp4",target=[w,h,77])]
'''+s[b:]
    s=replace(s,"frames=frames[1:451]\n            length=450","frames=frames[1:77]\n            length=76")
    compile(s,"setup_case.py","exec")
    return s.encode()
