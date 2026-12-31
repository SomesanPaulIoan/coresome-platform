"""Private full-decode motion and temporal checks. No external weights or customer data."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import av
import cv2
import numpy as np

from coresome.creator_media import ShotReview


def track(a, b):
    # Fit the perimeter first, reducing foreground bias. This estimates image flow,
    # never the physical pose of an uncalibrated camera.
    h, w = a.shape
    mask = np.full((h, w), 255, np.uint8)
    mask[h//4:3*h//4, w//4:3*w//4] = 0
    p = cv2.goodFeaturesToTrack(a, 260, .01, 5, mask=mask)
    if p is None or len(p) < 12:
        return None
    q, ok, _ = cv2.calcOpticalFlowPyrLK(a, b, p, None)
    back, valid, _ = cv2.calcOpticalFlowPyrLK(b, a, q, None)
    use = ((ok[:, 0] == 1) & (valid[:, 0] == 1) &
           (np.linalg.norm(back[:, 0]-p[:, 0], axis=1) < 1.0))
    if use.sum() < 12:
        return None
    matrix, keep = cv2.estimateAffinePartial2D(p[use], q[use], ransacReprojThreshold=1.6)
    if matrix is None or keep.sum() < 12 or keep.mean() < .5:
        return None
    center = np.array([w/2, h/2])
    dx, dy = matrix[:, :2] @ center + matrix[:, 2] - center
    return (dx/w*100, dy/h*100, math.log(math.hypot(*matrix[0, :2])),
            math.degrees(math.atan2(matrix[1, 0], matrix[0, 0])), keep.sum()/len(p))


def inspect(path, interval=None):
    cv2.setNumThreads(1)
    review = ShotReview()
    flow, energy, change, reversals, jumps = [], [], [], [], []
    previous = residual = anchor = None
    with av.open(str(path)) as clip:
        v = clip.streams.video[0]
        v.codec_context.thread_count = 2
        fps = v.average_rate
        w, h = ((320, 180) if v.width >= v.height else (180, 320))
        for i, frame in enumerate(clip.decode(video=0)):
            if abs(float(frame.pts*frame.time_base*fps)-i) > .02:
                raise ValueError(f"Bad timestamp at frame {i}")
            if interval is not None:
                if i < interval[0]:
                    continue
                if i >= interval[1]:
                    break
            review.observe(frame)
            y = frame.reformat(width=w, height=h, format="gray").to_ndarray()
            energy.append(float(abs(cv2.Laplacian(y, cv2.CV_32F)).mean()))
            if previous is not None:
                d = y.astype(np.float32)-previous
                change.append(float(abs(d).mean()))
                jumps.append(float(abs(d.mean())))
                if residual is not None:
                    reversals.append(float(np.maximum(0, -d*residual).mean())**.5)
                residual = d
            previous = y
            if i % max(1, round(fps/8)) == 0:
                if anchor is not None:
                    flow.append(track(anchor, y))
                anchor = y
    expected = interval[1]-interval[0] if interval else v.frames
    if len(change) < 2 or expected and expected != len(energy):
        raise ValueError("Incomplete footage")
    def stat(seq):
        return [round(float(x), 3) for x in (np.median(seq), np.percentile(seq, 95), max(seq))]
    usable = [x for x in flow if x is not None]
    dx, dy, zoom, angle, _ = np.sum(usable, axis=0) if usable else [0]*5
    support = len(usable)/max(1, len(flow))
    with path.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    return dict(sha256=digest, frames=len(energy), fps=float(fps), warnings=review.warnings(fps),
                luma_delta=stat(change), worst_frame=int(np.argmax(change))+1, luma_flash=stat(jumps),
                texture=stat(energy), texture_first=round(energy[0], 3), reversal=stat(reversals),
                usable_windows=len(usable), windows=len(flow), reliable_fraction=round(support, 3),
                flow_xy_percent=[round(dx, 2), round(dy, 2)] if support >= .75 else None,
                expansion_percent=round(100*math.expm1(zoom), 2) if support >= .75 else None,
                roll_degrees=round(angle, 2) if support >= .75 else None)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("videos", nargs="+", type=Path)
    p.add_argument("--director-pairs",action="store_true")
    args = p.parse_args()
    report = {}
    for path in args.videos:
        label = path.parent.name+"/"+path.name
        assert label not in report
        if args.director_pairs:
            # Compare exactly the same windows, excluding titles, fades and cuts.
            report[label] = []
            for start,stop in ((16,232),(248,472),(488,630)):
                row = inspect(path,(start,stop))
                report[label].append(dict(start=start,stop=stop,**row))
                print(label,start,stop,row["flow_xy_percent"],row["expansion_percent"],row["reliable_fraction"],flush=True)
            continue
        row = report[label] = inspect(path)
        print(label, row["luma_delta"], row["texture_first"], row["texture"], row["reversal"],
              row["flow_xy_percent"], row["expansion_percent"], row["warnings"], flush=True)
    args.out.write_text(json.dumps(report, indent=2)+"\n")
