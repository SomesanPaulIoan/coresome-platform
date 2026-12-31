"""Private in-rental CFG experiment. Two masked processes advance the same noisy latent."""
import hashlib
import fcntl
from pathlib import Path
import time

import numpy as np


def scratch_slot(folder,timeout=420):
    """Bound host-side tiled decoder scratch without reducing denoising precision or context."""
    deadline=time.monotonic()+timeout
    while True:
        for n in range(2):
            slot=(folder/f"decode-{n}.lock").open("a")
            try:
                fcntl.flock(slot,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:
                slot.close()
                continue
            return slot
        if time.monotonic()>=deadline:
            raise TimeoutError("Decoder slots occupied")
        time.sleep(.15)


def packet(directory,step,role,identity,prediction,timeout=100):
    """Atomic one-use message. Never deserialize executable data or accept a stale trajectory."""
    assert role in (0,1) and 0<=step<100 and prediction.dtype==np.float32
    mine=directory/f"cfg-{step}-{role}"
    peer=directory/f"cfg-{step}-{1-role}"
    temp=mine.with_suffix(".writing")
    with temp.open("xb") as f:
        f.write(identity)
        f.write(memoryview(prediction).cast("B"))
    temp.rename(mine)
    deadline=time.monotonic()+timeout
    while not peer.exists():
        if time.monotonic()>=deadline:
            raise TimeoutError("Missing partner")
        time.sleep(.005)
    with peer.open("rb") as f:
        if f.read(len(identity))!=identity:
            raise ValueError("Divergent latent or timestep")
        result=np.fromfile(f,dtype=np.float32,count=prediction.size).reshape(prediction.shape)
        if f.read(1):
            raise ValueError("Unexpected peer shape")
    peer.unlink()
    return result


def monitor(patcher,role):
    import comfy.samplers
    import torch
    info=dict(branch=role,transactions=0,bytes_sent=0,exchange_s=0.0,forwards=0)
    def observe(module,inputs):
        info["forwards"]+=1
        if "input_dtype" not in info:
            info["input_dtype"]=str(inputs[0].dtype)
            info["weight_dtype"]=str(module.weight.dtype)
            info["compute_device"]=inputs[0].device.type
    patcher.model.diffusion_model.blocks[0].self_attn.q.register_forward_pre_hook(observe)
    if role is None:
        return info
    original=comfy.samplers.calc_cond_batch
    def split(model,conds,x_in,timestep,model_options,*args,**kwargs):
        if len(conds)!=2 or any(c is None for c in conds):
            raise ValueError("Expected plain two-branch guidance")
        single=[None,None]
        single[role]=conds[role]
        pred=original(model,single,x_in,timestep,model_options,*args,**kwargs)[role]
        start=time.monotonic()
        sha=hashlib.sha256(x_in.detach().float().cpu().contiguous().numpy())
        sha.update(timestep.detach().float().cpu().contiguous().numpy().tobytes())
        x=pred.detach().float().cpu().contiguous().numpy()
        incoming=packet(Path.cwd(),info["transactions"],role,sha.digest(),x)
        pair=[None,None]
        pair[role]=pred
        pair[1-role]=torch.from_numpy(incoming).to(device=pred.device,dtype=pred.dtype)
        info["bytes_sent"]+=x.nbytes+32
        info["transactions"]+=1
        info["exchange_s"]+=time.monotonic()-start
        info["last_input"]=sha.hexdigest()
        return pair
    comfy.samplers.calc_cond_batch=split
    return info
