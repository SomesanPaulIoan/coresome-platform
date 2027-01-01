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


def continue_worker(raw):
    """Use the verified denoiser and decode the entire accumulated scene as one volume."""
    s=worker(raw).decode()
    s=replace(s,'if len(pieces)!=6 or anchor.size(2)!=1:', 'if len(pieces) not in (3,6) or anchor.size(2)!=1:')
    s=replace(s,'(19,19,19,19,19,18),strict=True','(19,19,19,19,19,18)[:len(pieces)],strict=True')
    a=s.index('    with Image.open(s["source"])')
    b=s.index('    management.unload_all_models()',a)
    s=s[:a]+'''    from history import restore,emit
    report["segments"]=[]
    anchor,pieces,context=restore(sys.modules[__name__],params,report,check)
    assert anchor.shape==(1,16,1,136,240)
'''+s[b:]
    s=replace(s,'''    report["segments"]=[]
    pieces=[]
    context=anchor
    scene=params.get("scene",False)''','''    scene=params.get("scene",False)
    assert scene''')
    s=replace(s,'''    assert params["take"]=="opening"
    jobs=params["shots"][:1]
    for i,job in enumerate(jobs):''','''    take=params["take"]
    stop={"walk":3,"scene":6}[take]
    start_index=len(pieces)
    jobs=params["shots"][start_index:stop]
    for i,job in enumerate(jobs,start_index):''')
    a=s.index('    assert len(pieces)==1 and pieces[0]')
    b=s.index('    for job,(latent,count) in zip(jobs,pieces,strict=True):',a)
    s=s[:a]+'''    assert len(pieces)==stop
    combined=volume(anchor,pieces)
    assert combined.shape==(1,16,58 if stop==3 else 114,136,240)
    count=228 if stop==3 else 450
    length=4*(combined.size(2)-1)+1
    report["volume_sha256"]=latent_hash(combined)
    report["delivery"]=dict(output=take+".mp4",target=[w,h,count],fps=15,decoded=length,
        skip_start=1,skip_end=length-count-1,offsets=[76*i for i in range(stop)],origin="direct native diffusion")
    jobs=[dict(output=take+".mp4",target=[w,h,length])]
    pieces=[(combined,1)]
'''+s[b:]
    s=replace(s,'frames=frames[1:77]\n            length=76',
              'length=report["delivery"]["target"][2]\n            frames=frames[1:1+length]')
    s=replace(s,'        artifact(path)','        emit(path,report,artifact,check)')
    compile(s,"setup_case.py","exec")
    return s.encode()


def shared_field(code):
    """Change one input of the control worker, the initial random field. No reference video input."""
    s=replace(code.decode(),'''    rng=torch.Generator(device="cpu").manual_seed(s["seed"])
    x=torch.randn(1,16,1+(n-1)//4,h//8,w//8,generator=rng)''',
              '''    from coupling import generate
    assert (w,h)==(1920,1088)
    x=generate(s["seed"],1+(n-1)//4)''')
    s=replace(s,'        entry=dict(context=context.shape[2],step_s=[],seed=job["seed"])',
              '''        entry=dict(context=context.shape[2],step_s=[],seed=job["seed"],
                   detail_seed=job["seed"]+2**31,noise="orthogonal DCT per patch component")''')
    compile(s,"setup_case.py","exec")
    return s.encode()


def retain_endpoint(code):
    """Retain the next real decoded picture, only for the final half-step. No extra denoising."""
    if b'endpoint.npz' in code:
        raise ValueError("Endpoint already retained")
    s=replace(code.decode(),'''            frames=frames[1:1+length]''','''            assert take=="scene" and len(frames)==453 and length==450
            endpoint=frames[451]
            assert endpoint.shape==(1088,1920,3) and endpoint.isfinite().all()
            rgb=(endpoint*255).round().clamp(0,255).byte().numpy()
            np.savez("endpoint.npz",rgb=rgb)
            artifact("endpoint.npz")
            report["endpoint"]=dict(file="endpoint.npz",decode_index=451,at_seconds=30,
                sha256=hashlib.sha256(rgb.tobytes()).hexdigest())
            del endpoint,rgb
            frames=frames[1:1+length]''')
    compile(s,"setup_case.py","exec")
    return s.encode()
