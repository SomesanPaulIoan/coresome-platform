"""Small CPU sanity test on a held-out frame. Do not extrapolate to production."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import tempfile
import time

import av
import numpy as np
from PIL import Image
from ridge import ROOT, inference, media
from coresome.creator_enhancement import PRESETS


def psnr(a,b):
    mse = np.mean((np.array(a,dtype=float)-np.array(b,dtype=float))**2)
    return round(10*math.log10(255**2/mse),3)


def run(args):
    receipt = json.loads((ROOT/"docs/evidence/phase25-4/mountain-provenance.json").read_text())
    if hashlib.sha256(args.source.read_bytes()).hexdigest() != receipt["jobs"][0]["sha256"]:
        raise ValueError("Choose the verified opening take")
    with av.open(str(args.source)) as movie:
        frames = [f.to_image() for f in movie.decode(video=0)]
    model = lambda *pins: inference.Engine({pin:args.weights for pin in pins}, device="cpu", tile=320, check=lambda:None)
    flow = model(inference.RIFE)
    scale = model(inference.SPAN)
    both = model(inference.SPAN,inference.RIFE)
    stats = []
    for n in (1,19,37):
        a,b = frames[n-1], frames[n+1]
        truth = frames[n]
        low = [p.resize((208,117),Image.Resampling.LANCZOS) for p in (a,b)]
        start = time.perf_counter()
        x = both.render(*low,.5)
        first = time.perf_counter()-start
        start = time.perf_counter()
        y = flow.render(*(scale.render(p) for p in low), .5)
        second = time.perf_counter()-start
        stats.append(dict(index=n,flow_first_s=first,scale_first_s=second,
                          flow_first_db=psnr(x,truth),scale_first_db=psnr(y,truth),
                          nearest_lanczos_db=psnr(low[0].resize(truth.size,Image.Resampling.LANCZOS),truth),
                          rife_native_db=psnr(flow.render(a,b,.5),truth),hold_native_db=psnr(a,truth)))
    tiled = np.asarray(scale.render(frames[0]),dtype=np.int16)
    scale.tile = 1024
    diff = np.abs(tiled-np.asarray(scale.render(frames[0]),dtype=np.int16))
    assert diff.mean()<.05 and diff.max()<=3
    presets = {}
    with tempfile.TemporaryDirectory() as work:
        for name,(crf,cap) in PRESETS.items():
            dest=Path(work)/(name+".mp4")
            raw=(av.VideoFrame.from_image(f).reformat(format="yuv420p") for f in frames)
            result=media.encode_mp4([],dest,(832,468),16,lambda:None,
                                    edit=dict(crf=crf,max_mbps=cap),composition=(len(frames),raw))
            with av.open(str(dest)) as c:
                mean=np.mean([psnr(f.to_image(),frames[i]) for i,f in enumerate(c.decode(video=0))])
            presets[name]=dict(bytes=result["bytes"],seconds=result["encode_seconds"],mean_db=float(mean),crf=crf,cap=cap)
    print(json.dumps(dict(held_out=stats,tile_delta_mean=float(diff.mean()),tile_delta_max=int(diff.max()),
                          native_encode=presets),indent=2))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source",type=Path)
    parser.add_argument("weights",type=Path)
    if not __debug__:
        parser.error("Verification needs assertions")
    run(parser.parse_args())
