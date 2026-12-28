"""Measure short-range image displacement at actual conditioned shot boundaries."""
import argparse
import json
from pathlib import Path

import av
import numpy as np


def patches(before, after):
    # Compare textured patches away from the sky, at 320x180. Reject low
    # confidence, clipped and non-reciprocal matches, including featureless water.
    def match(a,b,x,y):
        template = a[y-6:y+7, x-6:x+7]
        if template.std() < 9:
            return None
        windows = np.lib.stride_tricks.sliding_window_view(b[y-16:y+17,x-16:x+17],(13,13))
        errors = np.abs(windows-template).mean(axis=(-2,-1))
        v,u = np.unravel_index(errors.argmin(),errors.shape)
        if max(abs(u-10),abs(v-10)) == 10 or errors[v,u] > 14:
            return None
        return int(u-10),int(v-10)
    flow = []
    for y in range(60,154,18):
        for x in range(28,293,18):
            delta = match(before,after,x,y)
            if delta is None:
                continue
            u,v = delta
            reverse = match(after,before,x+u,y+v)
            if reverse is not None and abs(reverse[0]+u)+abs(reverse[1]+v)<=1:
                flow.append((u,v))
    if not flow:
        return {"matched":0}
    return {"matched":len(flow), "median_xy_px":np.median(flow,axis=0).tolist(),
            "median_distance_px":round(float(np.median(np.linalg.norm(flow,axis=1))),3)}


def measure(path):
    with av.open(str(path)) as media:
        track = media.streams.video[0]
        assert track.average_rate.denominator == 1
        fps = track.average_rate.numerator
        frames = [f.reformat(width=320,height=180,format="gray").to_ndarray().astype(np.float32)
                  for f in media.decode(video=0)]
    assert fps in (16,24) and len(frames) % 49 == 0
    stride = fps//4
    comparisons = []
    for i in range(0,len(frames),49):
        ends = [(i,i+stride),(i+24-stride,i+24),(i+48-stride,i+48)]
        if i:
            ends.insert(0,(i-1,i))
        comparisons.append([dict(start=a,end=b,**patches(frames[a],frames[b])) for a,b in ends])
    return {"fps":fps,"frame_count":len(frames),"sample_size":[320,180],
            "scope":"Image displacement on matched textured regions. No inference of physical camera speed.",
            "per_clip":comparisons}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file",type=Path)
    print(json.dumps(measure(parser.parse_args().file),indent=2))
