"""Withhold the real middle picture. Test retiming separately from spatial enlargement."""
import argparse
from contextlib import ExitStack
from itertools import islice
import json
from pathlib import Path
import math

import cv2
import numpy as np
from PIL import Image
import torch

from coresome import creator_inference as inference, creator_timeline as timeline
from scripts.phase298.reference_test import digest, frames, luma, writing


def compare(source, start, out, engine, *, adapt=None):
    receipt = json.loads((source.parent/"trial.json").read_bytes())
    original = digest(source)
    if original != receipt["artifacts"][source.name]:
        raise ValueError("Check original source")
    out.mkdir(exist_ok=True, parents=True)
    stream = islice(frames(source), start, start+121)
    a = next(stream)
    h, w, _ = a.shape
    errors = {key:[] for key in ("hold", "blend", "motion")}
    if adapt:
        errors["adaptive"]=[]
    holds = []
    initial = engine.metrics.copy()
    with ExitStack() as stack:
        writers = {key:writing(stack, out/(key+".mp4"), (w,h), 12) for key in ("actual",*errors)}
        for i in range(0,120,2):
            true, b = next(stream), next(stream)
            left, right = Image.fromarray(a), Image.fromarray(b)
            if timeline.scene_cut(left, right) or np.array_equal(a,b):
                holds.append(i+1)
                prediction = a
            else:
                prediction = np.asarray(engine.render(left, right, .5))
            candidates = dict(actual=true, hold=a, blend=cv2.addWeighted(a,.5,b,.5,0), motion=prediction)
            if adapt:
                # The candidate only sees the two bracketing pictures and the
                # model prediction, never the withheld picture.
                candidates["adaptive"]=prediction if i+1 in holds else adapt(a,b,prediction,.5)
            target = luma(true).astype(np.float32)
            movement = cv2.absdiff(luma(a),luma(b))>=12
            for key, picture in candidates.items():
                writers[key](a,i)
                writers[key](picture,i+1)
                if key == "actual":
                    continue
                absolute = np.abs(luma(picture)-target)
                errors[key].append((float(np.mean(absolute**2)), float(absolute.mean()),
                                    float(absolute[movement].sum(dtype=np.float64)), int(movement.sum())))
            a = b
    scores = {}
    for key, values in errors.items():
        mse, mae, moving_l1, count = np.asarray(values).T
        scores[key] = dict(psnr_y_db=round(10*math.log10(65025/mse.mean()),3),
            mae_y=round(float(mae.mean()),4), p95_mae_y=round(float(np.percentile(mae,95)),4),
            moving_mae_y=round(float(moving_l1.sum()/max(1,count.sum())),4),
            worst_odd_frame=int(2*mae.argmax()+1), worst_mae_y=round(float(mae.max()),4))
    scores["motion"]["wins_over_hold"] = sum(x[0]<y[0] for x,y in zip(errors["motion"],errors["hold"]))
    scores["motion"]["wins_over_blend"] = sum(x[0]<y[0] for x,y in zip(errors["motion"],errors["blend"]))
    if adapt:
        for key in ("motion","blend"):
            scores["adaptive"]["wins_over_"+key]=sum(x[0]<y[0] for x,y in zip(errors["adaptive"],errors[key]))
    report = dict(source=source.name, source_sha256=original, start=start, frames=120, fps=24,
        width=w, height=h, hidden=60, guard_holds=holds, scores=scores,
        moving_fraction=round(float(count.sum()/(w*h*60)),4),
        checkpoint=inference.RIFE[4], motion_seconds=round(engine.metrics["motion_seconds"]-initial["motion_seconds"],3))
    for k in writers:
        path=out/(k+".mp4")
        assert sum(1 for _ in frames(path)) == 120
        report[k+"_sha256"]=digest(path)
    (out/"scores.json").write_text(json.dumps(report,indent=2)+"\n")
    print(source.name,scores["motion"],len(holds),flush=True)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("data",type=Path)
    p.add_argument("weights",type=Path)
    args=p.parse_args()
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    engine=inference.Engine({inference.RIFE:args.weights},device="cpu",tile=320,check=lambda:None)
    results={}
    for name,file,start in (("walk","phase298/rig1-campaign/walk.mp4",0),
                            ("pan","phase298/rig1-study/dpmpp_2m.mp4",8),
                            ("water","phase297/rig4-refine/lagoon.mp4",0)):
        results[name]=compare(args.data/file,start,args.data/"phase298/interpolation"/name,engine)
    (args.data/"phase298/interpolation.json").write_text(json.dumps(results,indent=2)+"\n")
