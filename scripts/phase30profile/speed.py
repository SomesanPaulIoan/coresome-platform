"""Private speed challenger. Compare exact BF16 scheduling before testing a separate distilled arm."""
import time

import torch
import numpy as np

import adapter
from meters import clear,memory,memory_host,stream
from overlap import Pair,placement


def sample(shape,seed,anchor):
    g=torch.Generator(device="cpu").manual_seed(seed)
    x=torch.randn(1,16,1+(shape-1)//4,136,240,generator=g)
    x[:,:,:1]=anchor
    return x


def one(core,tower,emb,anchor,base,frames,meter,check,measure,pair):
    """Measure serial and overlapped CFG with the same physical placements and initial state."""
    x=sample(frames,base["seed"],anchor)
    step,end=core.step_schedule(base["steps"],base["shift"])[:2]
    def branch(i):
        return tower.predict(x,step*1000,1,emb[i],check)
    def run():
        pos,neg=pair.run(branch) if pair else [branch(0),branch(1)]
        out=core.guidance(pos,neg,base["guidance"])
        x[:,:,1:]+=(step-end)*out[:,:,1:]
        return dict(done=True)
    check()
    initial=core.latent_hash(x)
    prior=tower.calls.copy()
    meter.live=False
    memory(True)
    detail=measure(run)
    slots=memory()
    hops=meter.collect()["hops"]
    calls=[a-b for a,b in zip(tower.calls,prior,strict=True)]
    assert calls==[48,48] and len(hops)==14
    assert x.isfinite().all() and torch.equal(x[:,:,:1],anchor)
    return dict(frames=frames,initial_sha256=initial,latent_sha256=core.latent_hash(x),blocks=calls,
                hops=hops,measure=detail,memory=slots,overlap=pair is not None)


def inspect(core,tower,emb,anchor,base,meter,check,measure,report):
    pair=Pair()
    core.start_stage=pair.start_stage
    report["schedule_tests"]=[]
    try:
        # Uninstrumented warm-up then reverse paired order to separate allocator effects.
        for frames,order in [(17,(False,)),(17,(True,False)),(17,(False,True)),(77,(False,True))]:
            if frames==77:
                tower.rope.clear()
                clear()
            for concurrent in order:
                report["phase"]="schedule "+str((frames,concurrent))
                receipt=one(core,tower,emb,anchor,base,frames,meter,check,measure,pair if concurrent else None)
                report["schedule_tests"].append(receipt)
                same=[(d["initial_sha256"],d["latent_sha256"]) for d in report["schedule_tests"] if d["frames"]==frames]
                if len(set(same))!=1:
                    raise ValueError("Non-equivalent scheduling")
    finally:
        pair.close()


def take(core,tower,emb,anchor,meter,job,check,deadline,measure,artifact):
    x=sample(job["target"][2],job["seed"],anchor)
    entry=dict(job=job,initial_sha256=core.latent_hash(x),pre=memory(True),host_start=memory_host(),steps=[])
    prior=tower.calls.copy()
    def process():
        schedule=adapter.schedule(job["steps"],job["shift"])
        for i,(sigma,end) in enumerate(zip(schedule[:-1],schedule[1:],strict=True)):
            check()
            if time.monotonic()>deadline-360:
                return dict(complete=False)
            meter.live=i<2
            start=time.monotonic()
            v=tower.predict(x,sigma*1000,1,emb[0],check)
            x[:,:,1:]+=(sigma-end)*v[:,:,1:]
            assert x.isfinite().all()
            row=meter.collect()
            if i>=2:
                del row["cuda"]
            entry["steps"].append(dict(wall_s=time.monotonic()-start,sigma=sigma,**row))
        return dict(complete=True)
    entry["measure"]=measure(process)
    entry["post"]=memory()
    entry["host_end"]=memory_host()
    entry["blocks"]=[a-b for a,b in zip(tower.calls,prior,strict=True)]
    if not entry["measure"]["complete"]:
        return None,entry
    assert entry["blocks"]==[16*24]*2 and torch.equal(x[:,:,:1],anchor)
    entry["latent_sha256"]=core.latent_hash(x)
    path=job["output"]+".npz"
    np.savez(path,samples=x.numpy())
    artifact(path)
    return x,entry


def challenge(core,tower,emb,anchor,meter,params,check,deadline,measure,artifact,report):
    base=params["shots"][0]
    assert len(tower.calls)==2 and tower.order==placement(6)
    inspect(core,tower,emb,anchor,base,meter,check,measure,report)
    report["phase"]="adapter"
    tower.rope.clear()
    clear()
    file=stream(params["adapter"],"step.safetensors",check,report["downloads"],report)
    t=time.monotonic()
    report["adapter_layers"],original=adapter.install(core,tower,file,check)
    report["adapter_s"]=time.monotonic()-t
    report["adapter"]=params["adapter"]
    pending=[]
    try:
        runs=[]
        report["profiles"].append(dict(precision="BF16 publisher CFG step adapter",runs=runs))
        for seed in params["seeds"]:
            check()
            name="step16-"+str(seed)
            report["phase"]=name
            job=dict(base,seed=seed,output=name,target=[1920,1088,17],guidance=1.,steps=16,
                     negative_prompt_used=False,scheduler="publisher 50-grid distillation indices")
            x,entry=take(core,tower,emb,anchor,meter,job,check,deadline,measure,artifact)
            runs.append(entry)
            if x is None:
                return pending,True
            pending.append((x,entry))
    finally:
        core.linear=original
    return pending,False
