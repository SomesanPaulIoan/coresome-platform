"""Freeze the reviewed 720p source, signed-runtime recipe, exact worker inputs and latent history."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import zipfile

from scripts.phase29audit.cases import observe, read
from scripts.phase29audit.horizon import verify
from scripts.phase29audit.room import REFERENCES
from scripts.phase2912.quality import digest

ROOT=Path(__file__).resolve().parents[2]
REV="bc3f41f3aa75bec840b9cebb0b12137f570ef353"
SOURCE="580297fe0d2ca691d81abef737280b49fe793d7451d67ce5a214140aee8d2e2d"
WORKER="9dfd6a6c7507d1271890560ef2c1027a2034e38465b2bec8845d852f2739782c"


def original(file):
    return subprocess.check_output(["git","show",REV+":scripts/"+file],cwd=ROOT)


def inputs(data,trial):
    files={name:original(path) for name,path in (
        ("setup_case.py","phase29audit/longcat.py"),("traffic.py","phase29audit/traffic.py"),
        ("supervisor.py","phase297/supervisor.py"),("wan.py","phase29/wan.py"),
        ("weights.py","phase2912/weights.py"),("upstream.py","phase297/weights.py"))}
    for name in ("cast0.png","entrance.png","Perfume-native.png","trio-0.png"):
        files[name]=(data/REFERENCES[name]/name).read_bytes()
    probe=original("phase297/probe.py").decode().replace("for x in values.values()) < 82","for x in values.values()) < 80")
    obj=SimpleNamespace(probe=probe,add=lambda *args:None)
    observe(obj)
    if hashlib.sha256(obj.probe.encode()).hexdigest()!=trial["probe_sha256"]:
        raise ValueError("Guard mismatch")
    hashes={name:hashlib.sha256(raw).hexdigest() for name,raw in files.items()}
    if hashes!=trial["input_sha256"] or hashes["setup_case.py"]!=WORKER:
        raise ValueError("Changed worker or reference")
    files["probe.py"]=obj.probe.encode()
    return files


def freeze(data,dest):
    source=data/"phase29audit"/"rig2-horizon"
    trial=read(source/"trial.json")
    scene=verify(source)
    if scene["sha256"]!=SOURCE or scene!=json.loads(json.dumps(read(source/"scene.json")),object_hook=numeric):
        raise ValueError("Unrecognized source or changed analysis")
    if trial["checkpoint"]!=json.loads(original("phase29audit/longcat.json")):
        raise ValueError("Checkpoint mismatch")
    files=inputs(data,trial)
    params=dict(boards=4,scene=True,shots=trial["requests"],checkpoint=trial["checkpoint"],vae=trial["vae"])
    hashes={}
    dest.mkdir(mode=0o700)
    def store(name,raw):
        target=dest/name
        target.parent.mkdir(exist_ok=True)
        with target.open("xb") as f:
            f.write(raw)
        target.chmod(0o400)
        hashes[name]=digest(target)
    for name,blob in files.items():
        store("inputs/"+name,blob)
    for name in [*trial["artifacts"],"trial.json","scene.json","telemetry.jsonl"]:
        if Path(name).name!=name or (source/name).is_symlink():
            raise ValueError("Invalid source")
        store(name,(source/name).read_bytes())
    store("NOTICES",original("phase29audit/NOTICES"))
    store("README.md",(ROOT/"docs/PHASE_30_BASELINE.md").read_bytes())
    store("settings.json",json.dumps(params,indent=2).encode())
    if any(hashes[name]!=sha for name,sha in trial["artifacts"].items()):
        raise ValueError("Damaged copy")
    store("SHA256SUMS","".join(f"{sha}  {name}\n" for name,sha in sorted(hashes.items())).encode())
    path=dest.with_suffix(".zip")
    with zipfile.ZipFile(path,"x") as archive:
        for name in sorted(hashes):
            archive.write(dest/name,name)
    with zipfile.ZipFile(path) as archive:
        if set(archive.namelist())!=set(hashes) or archive.testzip() is not None:
            raise ValueError("Incomplete checkpoint")
        for name,sha in hashes.items():
            if hashlib.sha256(archive.read(name)).hexdigest()!=sha:
                raise ValueError("Archive content mismatch")
    path.chmod(0o400)
    return dict(worker_revision=REV,files=hashes,archive_sha256=digest(path),bytes=path.stat().st_size,
                latent_sha256=trial["volume_sha256"],anchor_sha256=trial["anchor_sha256"],
                original_sha256=SOURCE,settings=params)


def numeric(obj):
    return {int(k) if k.isdecimal() else k:v for k,v in obj.items()}


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("data",type=Path)
    p.add_argument("dest",type=Path)
    p.add_argument("evidence",type=Path)
    a=p.parse_args()
    if not __debug__:
        p.error("Verification requires assertions")
    os.umask(0o077)
    result=freeze(a.data,a.dest)
    with a.evidence.open("x") as f:
        json.dump(result,f,indent=2)
        f.write("\n")
    print(result["archive_sha256"],result["bytes"])
