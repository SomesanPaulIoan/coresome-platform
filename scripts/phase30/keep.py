"""Private, byte-verified checkpoint of the two first native takes and their exact input programs."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read
from scripts.phase30.native import archived,controls,worker,HERE
from scripts.phase30.verify import verify_opening


SELECTED="87821bd5a45b4034a2f04690828363587fb9e6e1edb430e638aff35382e6c0f6"


def save(root,dest):
    common={k:archived(root,"inputs/"+k) for k in ("traffic.py","weights.py","upstream.py","cast0.png","probe.py")}
    common.update({"setup_case.py":worker(archived(root,"inputs/setup_case.py")),"dense.py":(HERE/"dense.py").read_bytes()})
    hashes={}
    selected={}
    with zipfile.ZipFile(dest,"x") as z:
        def add(key,content):
            if key in hashes:
                raise ValueError("Duplicate key")
            z.writestr(key,content)
            hashes[key]=hashlib.sha256(content).hexdigest()
        for name,value in common.items():
            add("inputs/"+name,value)
        add("NOTICES",archived(root,"NOTICES"))
        for rig in ("rig2","rig4"):
            group=rig+"-opening"
            folder=root/group
            check=verify_opening(folder)
            d=read(folder/"trial.json")
            src=read(folder/"native-1080.json")
            if (src["source_sha256"]!=check["video"]["sha256"] or src["sha256"]!=digest(folder/"native-1080.mp4")
                    or (rig=="rig2" and src["sha256"]!=SELECTED)):
                raise ValueError("Source changed")
            if {"inputs/"+k:v for k,v in {**d["input_sha256"],"probe.py":d["probe_sha256"]}.items()}!={
                    k:v for k,v in hashes.items() if k.startswith("inputs/")}:
                raise ValueError("Worker differs from actual trial")
            selected[rig]=dict(presentation=src["sha256"],latent=d["segments"][0]["latent_sha256"],
                               next_context=d["segments"][0]["next_sha256"],anchor=d["anchor_sha256"])
            params=dict(controls(root),boards=d["count"],take="opening")
            add(group+"/settings.json",json.dumps(params,indent=2).encode())
            for name in ("trial.json","opening.json","native-1080.json","native-1080.mp4","opening.mp4",
                         "latent0.npz","telemetry.jsonl"):
                add(group+"/"+name,(folder/name).read_bytes())
        key="Openings/comparison"
        info=read(root/(key+".json"))
        if info["inputs"]!=[selected[k]["presentation"] for k in ("rig2","rig4")]:
            raise ValueError("Wrong pairing")
        for name,expected in [(key+".mp4",info["sha256"]),*[("Openings/Frames/"+k,v) for k,v in info["prints"].items()]]:
            add(name,(root/name).read_bytes())
            if hashes[name]!=expected:
                raise ValueError("Changed comparison")
        add(key+".json",(root/(key+".json")).read_bytes())
        add("README.txt",b"""Shore | Opening performances

The founder reviewed rig2-opening/native-1080.mp4. It is the four-4090 take.
The five-5080 control is in rig4-opening. Each is 76 pictures at 15 fps.
Openings/comparison.mp4 plays the two takes in sync. Frames contains 1:1 stills.
Each raw opening.mp4 holds the full 1088-line generation. The 1080-line
presentation hides four lines per edge and keeps every other sample.
The two latent0.npz files contain independent, uncompressed FP32 trajectories.
Keep each with its own trial.json and settings.json. Never mix their motion states.
The remaining five prompts in settings are the planned continuation, not footage in this archive.
No checkpoint weights, credentials or customer data are included.
From this directory on a Mac, run shasum -a 256 -c SHA256SUMS to verify the contents.
""")
        add("SHA256SUMS","".join(f"{sha}  {name}\n" for name,sha in sorted(hashes.items())).encode())
    with zipfile.ZipFile(dest) as z:
        if sorted(z.namelist())!=sorted(hashes) or z.testzip() is not None:
            raise ValueError("Corrupt archive")
        for k,v in hashes.items():
            if hashlib.sha256(z.read(k)).hexdigest()!=v:
                raise ValueError("Archive content changed")
    dest.chmod(0o400)
    return dict(preferred=SELECTED,takes=selected,entries=hashes,sha256=digest(dest),size=dest.stat().st_size)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    result=save(a.root,a.root/"Openings.zip")
    with a.output.open("x") as stream:
        json.dump(result,stream,indent=2)
        stream.write("\n")
    print(result["sha256"],result["size"])
