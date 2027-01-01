"""Preserve a completed, in-flight continuation before the signed rental is released.

This module only validates and writes local evidence. It does not submit or
cancel an allocation and cannot authorize resumption or creative acceptance.
"""
import hashlib
import io
import json
import os
from pathlib import Path
import zipfile

import numpy as np


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def write_new(path,blob):
    with path.open("xb") as f:
        f.write(blob)
        f.flush()
        os.fsync(f.fileno())
    if digest(path.read_bytes())!=digest(blob):
        raise ValueError("Read-back mismatch")


def json_bytes(data):
    return (json.dumps(data,indent=2,sort_keys=True,allow_nan=False)+"\n").encode()


def read_latent(blob,cells):
    if not 0<len(blob)<=50*1024**2:
        raise ValueError("Invalid archive length")
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        if archive.namelist()!=["samples.npy"] or archive.getinfo("samples.npy").file_size>50*1024**2:
            raise ValueError("Unexpected archive")
    with np.load(io.BytesIO(blob),allow_pickle=False) as archive:
        x=archive["samples"]
    if x.dtype!=np.float32 or x.shape!=(1,16,cells,136,240) or not np.isfinite(x).all():
        raise ValueError("Invalid state")
    return x


def validate(parent,parent_receipt,child,remote_sha):
    if digest(parent)!=parent_receipt["artifacts"]["latent0.npz"] or digest(child)!=remote_sha:
        raise ValueError("Changed source or transport")
    a,b=read_latent(parent,20),read_latent(child,23)
    origin=a[:,:,:1]
    ctx=np.concatenate([origin,a[:,:,-3:]],axis=2)
    if (digest(a.tobytes())!=parent_receipt["segments"][0]["latent_sha256"] or
            digest(ctx.tobytes())!=parent_receipt["segments"][0]["next_sha256"] or
            digest(origin.tobytes())!=parent_receipt["anchor_sha256"] or
            ctx.tobytes()!=b[:,:,:4].tobytes()):
        raise ValueError("Conditioning cells do not match")
    next_context=np.concatenate([origin,b[:,:,-3:]],axis=2)
    combined=np.concatenate([a,b[:,:,4:]],axis=2)
    return dict(archive_sha256=remote_sha,latent_sha256=digest(b.tobytes()),context=4,
                context_sha256=digest(ctx.tobytes()),next_sha256=digest(next_context.tobytes()),
                anchor_sha256=digest(origin.tobytes()),combined_sha256=digest(combined.tobytes()),
                cells=combined.shape[2],native_motion_pictures=4*(combined.shape[2]-1))


def stage(root,task):
    if task.mode!="walk" or task.params["boards"]!=5 or task.params["take"]!="walk":
        raise ValueError("Expected the five-board walk")
    folder=root/"rig4-walk"
    d=json.loads((folder/"trial.json").read_bytes())
    inputs={k:digest(v) for k,v in task.files.items()}
    if (d["input_sha256"]!=inputs or d["probe_sha256"]!=task.digest or d.get("mining_restored")
            or d["rig"]!="rig4" or d["mode"]!="walk" or d["billing_group"]!="video30hd-"):
        raise ValueError("Require the original live qualification")
    dest=folder/"Recovery"
    dest.mkdir(mode=0o700)
    for k,data in task.files.items():
        if Path(k).name!=k:
            raise ValueError("Unexpected path")
        write_new(dest/k,data)
    write_new(dest/"probe.py",task.probe.encode())
    write_new(dest/"settings.json",json_bytes(task.params))
    write_new(dest/"admission.json",json_bytes(d))
    return inputs


def preserve(root,child,remote):
    parent=root/"rig4-opening"
    folder=root/"rig4-walk"
    path=folder/"latent1.npz"
    proof=validate((parent/"latent0.npz").read_bytes(),json.loads((parent/"trial.json").read_bytes()),
                   child,remote["sha256"])
    if remote["length"]!=len(child) or proof["cells"]!=39:
        raise ValueError("Invalid handoff")
    write_new(path,child)
    proof.update(remote=remote,next_window=2,next_seed=31102,completed_window_seed=31101,
                 status="checkpoint only, no final VAE decode or interpolation",
                 telemetry="external scheduler and extraction-time readings, no in-process step report")
    write_new(folder/"saved-window.json",json_bytes(proof))
    fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    return proof


def replay_inputs(root):
    """Build the exact two-window prefix, offline. A resume is a new allocation and decision."""
    from scripts.phase30.history import pack,unpack
    from scripts.phase29audit.cases import replace
    source=root/"rig4-opening"
    data=root/"rig4-walk"
    saved=data/"Recovery"
    settings=json.loads((saved/"settings.json").read_bytes())
    original=json.loads((source/"trial.json").read_bytes())
    admission=json.loads((saved/"admission.json").read_bytes())
    closed=json.loads((data/"trial.json").read_bytes())
    if (not closed.get("mining_restored") or not closed.get("storage_released") or
            closed["closed_intervals"]!=1 or closed["ready_seconds"]<=0 or
            any(closed.get(k)!=v for k,v in admission.items())):
        raise ValueError("Require completed release and unchanged admission")
    inputs={k:(saved/k).read_bytes() for k in admission["input_sha256"]}
    if ({k:digest(v) for k,v in inputs.items()}!=admission["input_sha256"] or
            digest((saved/"probe.py").read_bytes())!=admission["probe_sha256"]):
        raise ValueError("Changed worker")
    if (settings["shots"]!=original["requests"] or settings["checkpoint"]!=original["checkpoint"] or
            settings["vae"]!=original["vae"] or settings["boards"]!=5 or settings["take"]!="walk"):
        raise ValueError("Wrong launch parameters")
    r=json.loads((data/"saved-window.json").read_bytes())
    proof=validate((source/"latent0.npz").read_bytes(),original,(data/"latent1.npz").read_bytes(),r["archive_sha256"])
    if any(r[k]!=v for k,v in proof.items()) or r["next_window"]!=2 or r["next_seed"]!=settings["shots"][2]["seed"]:
        raise ValueError("Changed recovery record")
    record=pack(data/"latent1.npz",inputs,1,r["archive_sha256"])
    record.update(next_sha256=r["next_sha256"],latent_sha256=r["latent_sha256"])
    settings["prior"].append(record)
    inputs["history.py"]=replace(inputs["history.py"].decode(),'not in ((1,"walk"),(3,"scene"))',
                                 '!=(2,"walk")').encode()
    compile(inputs["history.py"],"history.py","exec")
    if len(settings["prior"])!=2:
        raise ValueError("Unexpected history length")
    for number,record in enumerate(settings["prior"]):
        import tempfile
        with tempfile.TemporaryDirectory() as work:
            for name in record["chunks"]:
                if Path(name).name!=name:
                    raise ValueError("Unexpected block path")
                write_new(Path(work)/name,inputs[name])
            array=unpack(record,number,Path(work))
            if digest(array.tobytes())!=record["latent_sha256"]:
                raise ValueError("Recovery test mismatch")
    return settings,inputs,proof


def package(root):
    """Publish a private recovery archive only after local state and billing reconciliation."""
    settings,inputs,proof=replay_inputs(root)
    source=root/"rig4-opening"
    data=root/"rig4-walk"
    names=["trial.json","telemetry.jsonl","latent0.npz","opening.mp4","native-1080.mp4",
           "native-1080.json","playback-symmetric-30.mp4","playback-symmetric-30.json"]
    files=[source/name for name in names]
    files.extend(data/name for name in ("trial.json","telemetry.jsonl","latent1.npz","saved-window.json"))
    files.extend(sorted((data/"Recovery").iterdir()))
    target=root/"Rig4-Resume.zip"
    table={}
    with zipfile.ZipFile(target,"x",compression=zipfile.ZIP_STORED) as out:
        for path in files:
            if not path.is_file() or path.is_symlink() or path.stat().st_size>128*1024**2:
                raise ValueError("Unexpected recovery file")
            key=str(path.relative_to(root))
            blob=path.read_bytes()
            out.writestr(key,blob)
            table[key]=digest(blob)
        out.writestr("resume/settings.json",json_bytes(settings))
        out.writestr("resume/history.py",inputs["history.py"])
        out.writestr("resume/program-hashes.json",json_bytes({k:digest(v) for k,v in inputs.items()}))
        out.writestr("checksums.json",json_bytes(table))
    with zipfile.ZipFile(target) as src:
        if src.testzip() is not None or any(digest(src.read(k))!=v for k,v in table.items()):
            raise ValueError("Recovery archive verification failed")
    return dict(checkpoint=proof,states_verified=2,files=len(table),size=target.stat().st_size,
                archive_sha256=digest(target.read_bytes()),next_window=2,next_seed=settings["shots"][2]["seed"])
