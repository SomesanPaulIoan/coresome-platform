"""Screen the first 15 inserted pictures globally and near moving faces and feet.

Work only from the two native neighbors of each inserted picture. The midpoint
cannot choose its own inspection window. Slots describe screen order, not identity.
"""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

from scripts.phase30.midpoints import measure, y
from scripts.phase30.safepoint import json_bytes, write_new
from scripts.phase30profile.stride import REFERENCE, summarize


def windows(before, after):
    """Same crop in all three pictures, in original 1920 × 1080 coordinates."""
    if any(len(row["bodies"]) != 3 for row in (before, after)):
        return {}
    crops = {}
    for slot, pair in enumerate(zip(before["bodies"], after["bodies"], strict=True)):
        # RTMO uses 640 × 360 content before right/bottom padding.
        for part, indices in (("face", [0, 1, 2]), ("feet", [15, 16])):
            joints = np.array([person["joints"] for person in pair])[:, indices]
            if not np.isfinite(joints).all() or np.min(joints[:, :, 2]) < .4:
                continue
            points = joints[:, :, :2] * 3
            if np.any(points < 0) or np.any(points >= [1920, 1080]):
                continue
            # Do not silently link distant people across a jump or lost track.
            if np.max(np.linalg.norm(points[1] - points[0], axis=1)) > 128:
                continue
            left, top = np.floor(points.min(axis=(0, 1))).astype(int) - 72
            right, bottom = np.ceil(points.max(axis=(0, 1))).astype(int) + 72
            crops[f"{part}-{slot+1}"] = [int(max(0, left)), int(max(0, top)),
                                         int(min(1920, right)), int(min(1080, bottom))]
    return crops


def inspect(left, middle, right, crops):
    metrics = {"full": measure(left, middle, right)}
    for label, (x0, y0, x1, y1) in crops.items():
        metrics[label] = measure(*(p[y0:y1, x0:x1] for p in (left, middle, right)))
    return metrics


def review(native, play, observations, *, reference=False):
    if len(observations) < 16:
        raise ValueError("Missing real right neighbor")
    rows = []
    with av.open(str(native)) as source, av.open(str(play)) as target:
        # Wan preserves all 17 decoded pictures. Both families use index 15
        # as the right neighbor of the last inserted picture in this review.
        for clip, rate, counts in ((source, 15, (16, 17)), (target, 30, (30,))):
            stream, = clip.streams.video
            stream.codec_context.thread_count = 2
            if stream.average_rate != rate or (not reference and stream.frames not in counts):
                raise ValueError("Wrong source or presentation clock")
        if source.streams.video[0].frames != len(observations):
            raise ValueError("Pose observations do not cover the source")
        src, dst = source.decode(video=0), target.decode(video=0)
        a = y(next(src), 0, 15)
        for i in range(15):
            even = y(next(dst), i*2, 30)
            mid = y(next(dst), i*2+1, 30)
            b = y(next(src), i+1, 15)
            crops = windows(observations[i], observations[i+1])
            metrics = inspect(a, mid, b, crops)
            rows.append(dict(frame=i*2+1, retained_y_mae=float(cv2.absdiff(a, even).mean()),
                             windows=crops, metrics=metrics))
            a = b
    flags = [[r["frame"], name, alert] for r in rows for name, result in r["metrics"].items()
             for alert in result["inspect"] if alert != "little movement"]
    return dict(rows=rows, inspect=flags, possible_windows=90,
                visible_windows=sum(len(r["windows"]) for r in rows),
                moving_windows=sum("little movement" not in v["inspect"]
                                   for r in rows for k, v in r["metrics"].items() if k != "full"))


def audit(root, sample):
    cv2.setNumThreads(1)
    evidence = summarize(root, sample)
    results = {}
    for name, rates in [("opening", evidence["reference"]), *evidence["takes"].items()]:
        if name == "opening":
            folder, audit_dir = root / "rig2-opening", root / "Motion"
            files = [folder / REFERENCE[rate][0] for rate in (15, 30)]
        else:
            audit_dir = sample / "Audit"
            if evidence["recovery"]:
                files = [sample / "native.mp4", sample / "motion-30.mp4"]
            else:
                files = [sample / "Review" / f"{name}-{suffix}.mp4" for suffix in ("native", "play")]
        native, play = files
        pose = audit_dir / f"{native.parent.name}-{native.stem}.json"
        rows = json.loads(pose.read_bytes())["observations"]
        results[name] = dict(native=rates[15]["sha256"], play=rates[30]["sha256"],
                             **review(native, play, rows, reference=name == "opening"))
    return dict(samples=results, creative_acceptance=None,
                note="A local alert requests visual review. Regions with insufficient motion, missing "
                     "keypoints or fewer than three tracks do not support a quality conclusion.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference_root", type=Path)
    parser.add_argument("sample", type=Path)
    args = parser.parse_args()
    result = audit(args.reference_root, args.sample)
    write_new(args.sample / "Audit" / "contacts.json", json_bytes(result))
    for name, take in result["samples"].items():
        print(name, take["visible_windows"], take["moving_windows"], len(take["inspect"]))
