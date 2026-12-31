"""Private per-frame checks and planar-motion negative controls. Never infer identity from optical flow."""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import statistics

import av
import cv2
import numpy as np
from coresome.creator_media import ShotReview
from scripts.phase299.joins import join
from scripts.phase299.window import MODEL_SHA256
from scripts.phase298.trials import BRACKET


def digest(path):
    if path.is_symlink() or not path.is_file():
        raise ValueError("Check file identity")
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def baseline(folder):
    source = {"rig2":"rig2-coverage", "rig4":"rig4-second"}[folder.name.split("-")[0]]
    return folder.parent/source/"silk2.mp4"


def verified(path, record):
    if (path.parent.name.split("-")[0] != record["rig"] or record["closed_intervals"] != 1
            or not record["mining_restored"] or not record["storage_released"] or record.get("guard", True)
            or not record.get("exact_devices") or record.get("fault") or record["input_sha256"]["wan.py"] != BRACKET):
        raise ValueError("Incomplete trial")
    row, = [s for b in record["batches"] for s in b["shots"] if s["output"] == path.name]
    w,h,n = row["target"]
    if (row.get("error") or digest(path) != record["artifacts"][path.name] or row["sha256"] != record["artifacts"][path.name]
            or row["decoded"] != n or row["decoded_shape"] != [n,h,w,3] or row["native_fps"] != 24
            or row["latent"] != [1,48,(n-1)//4+1,h//16,w//16] or row["runtime_digest"] != MODEL_SHA256
            or row["context_frames"] != row["overlap"] or n%4 != 1):
        raise ValueError("Unverified take")
    if row.get("guide"):
        detail=row["enhancement"]
        if (record["mode"] not in ("guided","full") or detail["method"]!="motion guide"
                or detail["sha256"]!=record["input_sha256"][row["guide"]]
                or detail["sha256"]!=digest(path.parent.parent/"Guides"/row["guide"])
                or detail["denoise"]!=row["denoise"] or detail["input"]!=row["decoded_shape"]
                or detail["frozen_cells"]!=(5 if row["overlap"] else 0)):
            raise ValueError("Check guide provenance")
    elif row["enhancement"] is not None:
        raise ValueError("Unrecognised enhancement")
    if row.get("destination"):
        dest, = [s for b in record["batches"] for s in b["shots"] if s["output"] == row["destination"]]
        if dest["lane"] != row["lane"] or row["destination_sha256"] != dest["tail_sha256"]:
            raise ValueError("Incorrect destination")
    if row["overlap"] and row["source"] in record["input_sha256"]:
        src = baseline(path.parent)
        if (row["carry"] or row["source"] != src.name or digest(src) != row["history_sha256"]
                or record["input_sha256"][src.name] != row["history_sha256"]):
            raise ValueError("Invalid external history")
        verified(src,json.loads((src.parent/"trial.json").read_bytes()))
    elif row["overlap"]:
        parent, = [s for b in record["batches"] for s in b["shots"] if s["output"] == row["source"]]
        if (parent["sha256"] != row["history_sha256"] or parent["lane"] != row["lane"]
                or (row["carry"] and row["inherited_tail"] != parent["tail_sha256"])):
            raise ValueError("Incorrect history")
    return row


def perspective(a,b):
    # A homography explains pure pan/zoom and planar translations. Nonplanarity can also mean
    # moving people, water, model deformation or mismatches. It never certifies a camera path.
    corners = cv2.goodFeaturesToTrack(a, maxCorners=420, qualityLevel=.01, minDistance=6, blockSize=5)
    if corners is None or len(corners)<22:
        return None
    other, ok, _ = cv2.calcOpticalFlowPyrLK(a,b,corners,None)
    back, valid, _ = cv2.calcOpticalFlowPyrLK(b,a,other,None)
    keep = (ok[:,0]>0)&(valid[:,0]>0)&(np.linalg.norm(back-corners,axis=2)[:,0]<.8)
    x,y = corners[keep,0], other[keep,0]
    if len(x)<20 or np.ptp(x,axis=0).min()<.38*min(a.shape):
        return None
    matrix, mask = cv2.findHomography(x,y,cv2.RANSAC,1.3)
    if matrix is None or mask.sum()<12:
        return None
    residual = np.linalg.norm(cv2.perspectiveTransform(x[:,None],matrix)[:,0]-y,axis=1)
    shift = np.median((y-x)[mask[:,0]>0],axis=0)
    return dict(points=len(x), plane_support=float(mask.mean()), dx=float(shift[0]),dy=float(shift[1]),
                residual_p90=float(np.quantile(residual,.9)), outside_plane=float((residual>1.5).mean()))


def scan(path, row):
    width,height,count = row["target"]
    first = row["overlap"]
    review = ShotReview()
    black, duplicates, pairs, history, head, tail = [], [], [], [], [], deque(maxlen=17)
    previous = anchor = None
    with av.open(str(path)) as clip:
        stream, = clip.streams.video
        assert stream.average_rate == 24 and stream.frames == count
        stream.codec_context.thread_count = 2
        for i,frame in enumerate(clip.decode(video=0)):
            if (frame.width,frame.height,frame.pts*frame.time_base*24) != (width,height,i):
                raise ValueError("Unexpected timestamp")
            y = frame.reformat(width=480,height=270,format="gray").to_ndarray().copy()
            if i<first:
                history.append(y)
                continue
            review.observe(frame)
            if np.max(y)<10:
                black.append(i)
            if previous is not None and np.array_equal(y,previous):
                duplicates.append(i)
            if (i-first)%8==0:
                if anchor is not None:
                    pair = perspective(anchor,y)
                    if pair:
                        pairs.append(pair)
                anchor = y
            if len(head)<24:
                head.append(y)
            previous = y
            tail.append(y)
        if i+1 != count:
            raise ValueError("Truncated input")
    move = dict(windows=len(pairs),grid=[480,270])
    if pairs:
        move.update({key:round(float(statistics.median(p[key] for p in pairs)),4) for key in pairs[0]})
    return dict(checked=count,black=black,exact_small_repeats=duplicates,
                warnings=review.warnings(24),motion=move,peak=round(review.peak,4),
                mean_change=round(review.change/max(1,review.frames-1),4)),history,head,list(tail)


def study(folder):
    cv2.setNumThreads(1)
    record = json.loads((folder/"trial.json").read_bytes())
    checks, tails = {}, {}
    for batch in record["batches"]:
        for row in batch["shots"]:
            name = row["output"]
            if "error" in row:
                checks[name] = dict(error=row["error"],skipped=row.get("skipped",False))
                continue
            path = folder/name
            verified(path,record)
            result, context, head, tails[name] = scan(path,row)
            if context:
                if row["source"] not in tails:
                    src = baseline(folder)
                    parent = verified(src,json.loads((src.parent/"trial.json").read_bytes()))
                    tails[src.name] = scan(src,parent)[-1]
                result["junction"] = join(tails[row["source"]], context, head)
            checks[name] = result
    (folder/"quality.json").write_text(json.dumps(checks,indent=2)+"\n")
    print(folder.name,len(checks),sum(bool(c.get("warnings") or c.get("error")) for c in checks.values()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folders", type=Path,nargs="+")
    for folder in p.parse_args().folders:
        study(folder)
