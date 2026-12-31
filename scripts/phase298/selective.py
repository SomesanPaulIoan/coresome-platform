"""Restrict a real Bernini-R instruction edit to one tracked subject in the archived two-boat shot."""
import argparse
import json
from pathlib import Path

import av
import cv2
import numpy as np

from coresome.creator_media import encode_mp4
from scripts.phase298.production import digest


def hull(image, point):
    """Select the bright hull nearest the click. Reject jumps, occlusion and loss of contrast."""
    h, w = image.shape[:2]
    x, y = point
    if not (32 <= x < w-32 and 45 <= y < h-26):
        raise ValueError("Selection outside the tracking area")
    crop = image[y-22:y+22, x-24:x+24]
    bright = ((crop.min(axis=2) > 118) & (crop.mean(axis=2) > 160)).astype(np.uint8)
    _, _, stats, centers = cv2.connectedComponentsWithStats(bright)
    possible = []
    for (_, _, width, height, area), (cx, cy) in zip(stats[1:], centers[1:]):
        if 28 <= area <= 540 and width >= 8 and height >= 4:
            possible.append((float(np.hypot(cx-24, cy-22)), x-24+cx, y-22+cy))
    if not possible or min(possible)[0] > 9:
        raise ValueError("Hull lost. Review the selection before compositing.")
    _, x, y = min(possible)
    return int(round(x)), int(round(y))


def composite(original, clean, point):
    if original.shape != clean.shape:
        raise ValueError("Mismatched plates")
    x, y = hull(original, point)
    mask = np.zeros(original.shape[:2], np.uint8)
    # Include the mast and reflection. A short feather protects the original water.
    cv2.ellipse(mask, (x, y+2), (21, 14), 28, 0, 360, 255, -1)
    cv2.line(mask, (x, y), (x+3, y-31), 255, 7)
    alpha = cv2.GaussianBlur(mask, (13, 13), 2.2)
    a = alpha.astype(np.float32)[..., None]/255
    edited = np.rint(original*(1-a)+clean*a).astype(np.uint8)
    if np.any(edited[alpha == 0] != original[alpha == 0]):
        raise AssertionError("Unselected pixel changed")
    return edited, alpha, (x, y)


def deliver(root, folder):
    cv2.setNumThreads(1)
    report = json.loads((root/"trial.json").read_bytes())
    inputs = []
    for name in ("empty-input.mp4", "empty.mp4"):
        if report["artifacts"][name] != digest(root/name):
            raise ValueError("Unexpected source")
        with av.open(str(root/name)) as clip:
            v = clip.streams.video[0]
            assert (v.width, v.height, v.frames) == (544, 320, 33)
            rate = v.average_rate
            assert rate == int(rate)
            inputs.append([f.to_ndarray(format="rgb24") for f in clip.decode(video=0)])
    original, clean = inputs
    assert len(original) == len(clean) == 33
    point = (381, 256)
    trajectory, selected, mattes, areas, before, after = [], [], [], [], [], []
    for src, dst in zip(original, clean):
        out, mask, point = composite(src, dst, point)
        trajectory.append(point)
        selected.append(out)
        mattes.append(np.repeat(mask[..., None], 3, axis=2))
        areas.append(float((mask > 0).mean()))
        x, y = point
        for items, image in ((before, src), (after, out)):
            items.append(int((image[y-5:y+5, x-8:x+8].mean(axis=-1)>160).sum()))
    assert max(areas) < .02 and sum(after) < .1*sum(before)
    folder.mkdir(exist_ok=True)
    records = {}
    for name, sequence in (("one-boat", selected), ("selection", mattes)):
        def frames():
            for rgb in sequence:
                yield av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(format="yuv420p")
        target = folder/(name+".mp4")
        records[name] = encode_mp4([], target, (544, 320), int(rate), lambda: None,
            composition=(len(sequence), frames()), edit=dict(crf=12, max_mbps=24, audio=[]))
        records[name]["sha256"] = digest(target)
    records.update(centers=trajectory, initial_click=[381, 256], changed_outside_before_encode=0,
                   max_mask_fraction=max(areas), bright_hull_pixels_before=sum(before),
                   bright_hull_pixels_after=sum(after))
    (folder/"selection.json").write_text(json.dumps(records, indent=2)+"\n")
    print(trajectory[0], trajectory[-1], max(areas), sum(before), sum(after))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("folder", type=Path)
    opts = p.parse_args()
    deliver(opts.root, opts.folder)
