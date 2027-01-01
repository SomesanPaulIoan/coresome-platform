"""Lossless transfer of native motion state between signed qualification sessions."""
import hashlib
import io
from pathlib import Path

import numpy as np


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def pack(path,files,number,digest):
    """Split for transport only. No temporal slicing or arithmetic on the array."""
    if path.is_symlink() or path.name!=f"latent{number}.npz" or not 0<path.stat().st_size<=50*1024**2:
        raise ValueError("Invalid source archive")
    raw=path.read_bytes()
    if sha(raw)!=digest:
        raise ValueError("Unrecognized input")
    chunks=[]
    block=24*1024**2
    for start in range(0,len(raw),block):
        name=f"state{number}_{len(chunks)}.bin"
        if name in files:
            raise ValueError("Duplicate prefix")
        files[name]=raw[start:start+block]
        chunks.append(name)
    return dict(sha256=digest,chunks=chunks)


def unpack(entry,i,work=Path(".")):
    raw=b""
    if not 1<=len(entry["chunks"])<=3:
        raise ValueError("Invalid chunk count")
    for j,key in enumerate(entry["chunks"]):
        if key!=f"state{i}_{j}.bin" or (work/key).is_symlink():
            raise ValueError("Unexpected history block")
        raw+=(work/key).read_bytes()
    if sha(raw)!=entry["sha256"]:
        raise ValueError("Lost or changed history")
    with np.load(io.BytesIO(raw),allow_pickle=False) as archive:
        x=archive["samples"]
        if archive.files!=["samples"] or x.dtype!=np.float32 or not np.isfinite(x).all():
            raise ValueError("Invalid trajectory")
    return x


def restore(core,params,report,check):
    """Carry the actual original reference cell and all generated cells, including inherited context."""
    entries=params["prior"]
    if (len(entries),params["take"]) not in ((1,"walk"),(3,"scene")):
        raise ValueError("Unexpected handoff")
    pieces=[]
    for i,record in enumerate(entries):
        check()
        x=core.torch.from_numpy(unpack(record,i))
        count=4 if i else 1
        if x.shape!=(1,16,count+19,136,240):
            raise ValueError("Invalid inherited dimensions")
        if not i:
            anchor=x[:,:,:1].clone()
            context=anchor
            report["anchor_sha256"]=core.latent_hash(anchor)
        if not core.torch.equal(x[:,:,:count],context):
            raise ValueError("Original prefix missing")
        entry=dict(seed=params["shots"][i]["seed"],context=count,step_s=[],context_sha256=core.latent_hash(context),
                   latent_sha256=core.latent_hash(x),inherited=record["sha256"])
        pieces.append((x,count))
        context=core.history(anchor,x,keep=3)
        entry["next_sha256"]=core.latent_hash(context)
        if entry["next_sha256"]!=record["next_sha256"] or entry["latent_sha256"]!=record["latent_sha256"]:
            raise ValueError("Altered temporal memory")
        report["segments"].append(entry)
    return anchor,pieces,context


def emit(path,report,artifact,check):
    """Carry large encoded files through the existing per-artifact channel and verify bytes end to end."""
    info=report["delivery"]
    filename=Path(path)
    if filename.name!=info["output"] or not 0<filename.stat().st_size<=512*1024**2:
        raise ValueError("Unexpected encoded payload")
    digest=hashlib.sha256()
    info["pieces"]=[]
    with filename.open("rb") as stream:
        while blob:=stream.read(64*1024**2):
            check()
            digest.update(blob)
            name=f"part{len(info['pieces'])}.npz"
            np.savez(name,payload=np.frombuffer(blob,dtype=np.uint8))
            info["pieces"].append(name)
            artifact(name)
    info["sha256"]=digest.hexdigest()


def recover(folder,report):
    """Join file bytes only after a successful release. Do not edit the encoded presentation."""
    info=report["delivery"]
    dest=folder/info["output"]
    if info["output"] not in ("walk.mp4","scene.mp4") or not 0<len(info["pieces"])<=8:
        raise ValueError("Unrecognized payload")
    digest=hashlib.sha256()
    with dest.open("xb") as stream:
        for i,k in enumerate(info["pieces"]):
            if k!=f"part{i}.npz" or (folder/k).is_symlink() or sha((folder/k).read_bytes())!=report["artifacts"][k]:
                raise ValueError("Missing or damaged encoded block")
            with np.load(folder/k,allow_pickle=False) as archive:
                a=archive["payload"]
                if a.ndim!=1 or a.dtype!=np.uint8 or not 0<a.size<=64*1024**2:
                    raise ValueError("Invalid media block")
                stream.write(a)
                digest.update(a)
    if digest.hexdigest()!=info["sha256"]:
        raise ValueError("Media changed in transit")
