"""Measure the actual delivered join, retaining history as evidence, never as new footage."""
from collections import deque
import hashlib
import json
from pathlib import Path
import statistics

import av
import cv2
import numpy as np
from scripts.phase298.motion import track
from scripts.phase299.measure import direct


def movie(path, digest):
    with path.open("rb") as f:
        if hashlib.file_digest(f,"sha256").hexdigest()!=digest:
            raise ValueError("Unexpected history file")
    with av.open(str(path)) as clip:
        v=clip.streams.video[0]
        if v.average_rate!=24 or (v.width,v.height)!=(1920,1088):
            raise ValueError("Expected the original direct sample")
        v.codec_context.thread_count=2
        for i,frame in enumerate(clip.decode(video=0)):
            if frame.pts*frame.time_base*24!=i:
                raise ValueError("Unexpected timestamp")
            yield frame.reformat(width=480,height=272,format="gray").to_ndarray()[1:-1].copy()
        if i+1!=v.frames:
            raise ValueError("Truncated take")


def join(left, history, right):
    if len(left)<max(13,len(history)) or len(right)<24 or not history:
        raise ValueError("Insufficient frames")
    def error(a,b):
        return float(cv2.absdiff(a,b).mean())
    def changes(seq):
        return [error(a,b) for a,b in zip(seq,seq[1:])]
    def movement(a,b):
        out=track(a,b)
        return [round(float(z),4) for z in out] if out else None
    prior=statistics.median(changes(left[-13:]))
    after=statistics.median(changes(right[:13]))
    first=error(left[-1],right[0])
    residuals=[error(a,b) for a,b in zip(left[-len(history):],history,strict=True)]
    replay=np.array([[error(a,b) for a in left[-12:]] for b in right[:12]])
    j=int(np.argmin(replay[0]))
    return dict(history_error=round(statistics.mean(residuals),4), first_delta=round(first,4),
                median_before=round(prior,4),median_after=round(after,4),
                join_multiple=round(first/max(.01,(prior+after)/2),3),
                exact_repeat_pairs=int((replay==0).sum()), nearest_prior_offset=j-12,
                nearest_prior_delta=round(float(replay[0,j]),4),
                before=movement(left[-7],left[-1]),across=movement(left[-4],right[2]),
                after=movement(right[0],right[6]),
                change_per_second=[round(statistics.median(changes(right[k:k+24])),4)
                                   for k in range(0,len(right)-23,24)])


def measure(folder):
    cv2.setNumThreads(1)
    report=json.loads((folder/"trial.json").read_bytes())
    records={}
    for batch in report["batches"]:
        for shot in batch["shots"]:
            if "error" in shot or not shot.get("overlap"):
                continue
            start,end=direct(report,shot)
            src=shot["source"]
            if Path(src).name!=src:
                raise ValueError("Unexpected source")
            if src in report["artifacts"]:
                parent=folder
                source_sha=report["artifacts"][src]
            else:
                stage={"extend":"first","session":"extend"}[report["mode"]]
                parent=folder.parent/(report["rig"]+"-"+stage)
                prior=json.loads((parent/"trial.json").read_bytes())
                source_sha=report["input_sha256"][src]
                if not prior["storage_released"] or prior["artifacts"][src]!=source_sha:
                    raise ValueError("Unverified parent")
            left=list(deque(movie(parent/src,source_sha),maxlen=24))
            for name in (shot["output"],shot.get("control")):
                if not name:
                    continue
                clip=list(movie(folder/name,report["artifacts"][name]))
                if len(clip)!=end:
                    raise ValueError("Wrong length")
                records[name]=dict(parent=parent.name+"/"+src,skip=start,generated=end-start,
                                   **join(left,clip[:start],clip[start:end]))
    return records


if __name__=="__main__":
    import sys
    print(json.dumps(measure(Path(sys.argv[1])),indent=2))
