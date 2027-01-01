"""Audit all six latent prefixes and the complete unretimed 15 fps scene."""
import argparse
import hashlib
import json
from pathlib import Path

import av
import cv2
import numpy as np
from scripts.phase2912.quality import digest
from scripts.phase29audit.cases import read


def sha(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def verify(folder):
    d=read(folder/"trial.json")
    repair=d["mode"]=="retake"
    assert d["mode"] in ("horizon","retake") and d["phase"]=="returned" and d["closed_intervals"]==1
    assert not d["guard"] and d["mining_restored"] and d["storage_released"]
    if repair:
        from scripts.phase29audit.retake import PARENT,MOVES
        parent=folder.parent/"rig2-horizon"
        prior=read(parent/"trial.json")
        spec=d["retake"]
        assert prior["mode"]=="horizon" and d["rig"]==prior["rig"]=="rig2"
        assert spec["parent"]==prior["artifacts"]["scene.mp4"]==PARENT==digest(parent/"scene.mp4")
        assert spec["anchor"]==d["anchor_sha256"]==prior["anchor_sha256"]
        assert all(d[k]==prior[k] for k in ("checkpoint","vae","delivery","count","pins"))
        assert d["input_sha256"]["cast0.png"]==prior["input_sha256"]["cast0.png"]
        assert set(spec["locked"])=={"latent0.npz","latent1.npz"}
        expected=[dict(s) for s in prior["requests"]]
        for i,prompt in enumerate(MOVES,2):
            expected[i]["prompt"]=prompt
        assert d["requests"]==expected
    delivery=d["delivery"]
    assert delivery==dict(output="scene.mp4",target=[1280,720,450],fps=15,decoded=453,
                          skip_start=1,skip_end=2,offsets=[0,76,152,228,304,380])
    previous=None
    for i,(job,receipt,n) in enumerate(zip(d["requests"],d["segments"],(20,23,23,23,23,22),strict=True)):
        inherited=repair and i<2
        file=(parent if inherited else folder)/f"latent{i}.npz"
        assert receipt.get("inherited",False)==inherited and job["output"]==file.name
        if inherited:
            assert file.name not in d["artifacts"]
            assert prior["artifacts"][file.name]==spec["locked"][file.name]==d["input_sha256"][file.name]==digest(file)
            assert prior["segments"][i]["latent_sha256"]==receipt["latent_sha256"]
        else:
            assert d["artifacts"][file.name]==digest(file)
        with np.load(file,allow_pickle=False) as storage:
            x=storage["samples"]
        assert x.dtype==np.float32 and x.shape==(1,16,n,90,160) and np.isfinite(x).all()
        assert sha(x)==receipt["latent_sha256"] and job["seed"]==receipt["seed"]==31100+i
        assert receipt["context"]==(4 if i else 1) and job["steps"]==50
        assert len(receipt["step_s"])==(0 if inherited else 50)
        if not i:
            origin=x[:,:,:1].copy()
            assert sha(origin)==d["anchor_sha256"]
            previous=origin
        assert np.array_equal(previous,x[:,:,:receipt["context"]]) and sha(previous)==receipt["context_sha256"]
        previous=np.concatenate((origin,x[:,:,-3:]),axis=2)
        assert sha(previous)==receipt["next_sha256"]
        if not i:
            pieces=[origin]
        pieces.append(x[:,:,receipt["context"]:])
    volume=np.concatenate(pieces,axis=2)
    assert volume.shape==(1,16,114,90,160) and sha(volume)==d["volume_sha256"]
    path=folder/"scene.mp4"
    source=digest(path)
    assert d["artifacts"][path.name]==source
    repeats=[]
    seen={}
    last=None
    changes=[]
    with av.open(str(path)) as clip:
        v,=clip.streams.video
        assert (v.width,v.height,v.average_rate,v.frames)==(1280,720,15,450)
        assert v.duration*v.time_base==30
        for i,pic in enumerate(clip.decode(video=0)):
            assert i==pic.pts*pic.time_base*15
            signature=sha(pic.to_ndarray(format="yuv420p"))
            if signature in seen:
                repeats.append([seen[signature],i])
            seen[signature]=i
            thumb=pic.reformat(width=480,height=270,format="gray").to_ndarray()
            if last is not None:
                changes.append(float(cv2.absdiff(thumb,last).mean()))
            last=thumb
        assert i==449
    ratios={i:round(changes[i-1]/max(.01,float(np.median(changes[i-9:i-1]+changes[i:i+8]))),4)
            for i in delivery["offsets"][1:]}
    result=dict(sha256=source,source=folder.name,latent_sha256=d["volume_sha256"],frames=450,fps=15,
                boundaries=ratios,inspect=[i for i,x in ratios.items() if x>2],duplicates=repeats,
                luma_change=changes,note="Six conditional windows, one global latent decode. Anchor and two excess samples removed. No interpolation or transition. Inspect the joins in motion.")
    if repair:
        from itertools import islice
        from scripts.phase29audit.device_compare import frame
        maes=[float(np.abs(a.astype(np.int16)-b).mean()) for a,b in
              zip(islice(frame(parent/"scene.mp4"),152),islice(frame(path),152),strict=True)]
        assert len(maes)==152
        result.update(parent=PARENT,protected_latent_cells=39,opening_luma_mae=maes,
            note="Two protected windows and four regenerated windows. Camera instructions changed in windows three to five. One global decode. Check the first 152 pictures for encoding and decode differences.")
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    folder=p.parse_args().folder
    result=verify(folder)
    (folder/"scene.json").write_text(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(result["source"],result["boundaries"],len(result["duplicates"]))
