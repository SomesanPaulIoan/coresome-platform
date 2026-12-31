"""Verify direct grid provenance, chronology and decoder boundaries on every trial take."""
import argparse
import hashlib
import json
from pathlib import Path
import statistics
import av
import numpy as np
from scripts.phase298.motion import inspect
from scripts.phase298.trials import BRACKET
from scripts.phase299.window import MODEL_SHA256


def direct(receipt, shot):
    w, h, frames = shot["target"]
    worker = shot.get("worker","wan.py")
    if worker not in ("wan.py","bounded.py","paired.py","repeat.py") or receipt["input_sha256"]["wan.py"] != BRACKET:
        raise ValueError("Unrecognized worker")
    if (w != 1920 or h != 1088 or frames%4 != 1
        or shot["decoded_shape"] != [frames, h, w, 3] or shot["latent"] != [1,48,(frames-1)//4+1,68,120]
        or shot["decoded"] != frames or shot.get("enhancement") is not None
        or shot.get("refine") or shot["native_fps"] != 24 or shot["fps"] != 24
        or not shot.get("stream_decode") or not receipt["exact_devices"]
        or receipt.get("guard") or receipt.get("fault")
        or receipt["artifacts"][shot["output"]] != shot["sha256"]
        or (worker!="wan.py" and (shot.get("runtime_digest")!=MODEL_SHA256
                or min(shot["token_blocks"].values())<=0))):
        raise ValueError("Incomplete provenance")
    context = shot.get("context_frames", 0)
    if context != shot.get("overlap", 0) or frames - max(context,1) not in (120,240):
        raise ValueError("Incomplete generated interval")
    if worker=="repeat.py" and context:
        image=shot["source"]
        expected=receipt["artifacts"].get(image) or receipt["input_sha256"][image]
        if shot["history_sha256"]!=expected:
            raise ValueError("Unexpected history")
    return [context, context + frames - max(context,1)]


def boundary(path, shot):
    n = shot["decoded"]
    steps, previous = [], None
    with av.open(str(path)) as clip:
        v = clip.streams.video[0]
        if v.average_rate != 24 or v.frames != n or len(clip.streams.video)!=1:
            raise ValueError("Unexpected frame grid")
        v.codec_context.thread_count = 2
        for i, frame in enumerate(clip.decode(video=0)):
            if (frame.width,frame.height,frame.pts*frame.time_base*24) != (1920,1088,i):
                raise ValueError("Frame or timestamp mismatch")
            y = frame.to_ndarray(format="yuv420p")[:1088]
            if previous is not None:
                steps.append(float(np.abs(y.astype(np.int16)-previous).mean()))
            previous = y
    if len(steps)!=n-1:
        raise ValueError("Incomplete decode")
    # The pinned decoder emits [0,45) then strides of 36 pictures.
    rows = []
    for frame in range(45,n,36):
        j=frame-1
        adjacent = steps[j-4:j]+steps[j+1:j+5]
        ratio=steps[j]/max(.001,statistics.median(adjacent))
        rows.append(dict(frame=frame, luma_change=round(steps[j],4), ratio_to_local=round(ratio,3)))
    overlaps=[]
    for frame in range(33,n,28):
        zone=steps[frame-1:frame+11]
        overlaps.append(dict(start=frame, max_step=round(max(zone),4), peak_frame=frame+zone.index(max(zone))))
    return dict(joins=rows,overlaps=overlaps,peak_frame=1+steps.index(max(steps)),
                exact_y_duplicates=[i+1 for i,d in enumerate(steps) if not d],
                max_step=round(max(steps),4), mean_step=round(statistics.mean(steps),4))


def analyze(folder):
    receipt = json.loads((folder/"trial.json").read_bytes())
    report = {}
    for batch in receipt["batches"]:
        if receipt["mode"]=="session":
            if [x["lane"] for x in batch["shots"]]!=[i for i in range(len(batch["boards"])) for _ in range(2)]:
                raise ValueError("Unexpected lane pairing")
            boards=[batch["boards"][x["lane"]] for x in batch["shots"]]
        else:
            boards=batch["boards"]
        for shot, gpu in zip(batch["shots"],boards,strict=True):
            name=shot["output"]
            if Path(name).name!=name or name in report:
                raise ValueError("Invalid trial media")
            if "error" in shot:
                report[name]=dict(error=shot["error"],oom=shot.get("oom"))
                continue
            interval = direct(receipt,shot)
            path=folder/name
            with path.open("rb") as f:
                if hashlib.file_digest(f,"sha256").hexdigest()!=shot["sha256"]:
                    raise ValueError("Mismatched media")
            report[name]=dict(interval=interval,crop=[0,4,1920,1080],gpu=gpu,
                              decode=boundary(path,shot),motion=inspect(path))
            if shot.get("worker")=="paired.py":
                control=shot["control"]
                if Path(control).name!=control or control in report:
                    raise ValueError("Invalid control name")
                if receipt["artifacts"][control]!=shot["control_sha256"]:
                    raise ValueError("Invalid control receipt")
                older=folder/control
                baseline=inspect(older)
                if baseline["sha256"]!=shot["control_sha256"]:
                    raise ValueError("Mismatched control")
                report[name]["control"]=dict(name=control,decode=boundary(older,shot),motion=baseline)
    return report


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    data=analyze(a.folder)
    a.out.write_text(json.dumps(data,indent=2)+"\n")
    for take,d in data.items():
        if "error" in d:
            print(take,d["error"])
        else:
            print(take, d["interval"],d["motion"]["flow_xy_percent"],d["motion"]["expansion_percent"],
                  [j["ratio_to_local"] for j in d["decode"]["joins"]],d["decode"]["exact_y_duplicates"])
