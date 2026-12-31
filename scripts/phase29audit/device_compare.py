"""Frame-complete same-recipe hardware comparisons. Pixel differences are not preference scores."""
import argparse
import hashlib
import json
from pathlib import Path
import math

import av
import numpy as np
from scripts.phase29audit.playback import shot,validate
from scripts.phase29audit.cases import read


def frame(src):
    with av.open(str(src)) as file:
        v=file.streams.video[0]
        v.codec_context.thread_count=2
        for n,f in enumerate(file.decode(video=0)):
            assert n==f.pts*f.time_base*v.average_rate
            yield f.to_ndarray(format="yuv420p")[:v.height]


def match(a,b):
    jobs=[shot(f) for f in (a,b)]
    validate(jobs,())
    for k in ("grid","fps","steps"):
        if jobs[0][k]!=jobs[1][k]:
            raise ValueError(f"Different {k}")
    x,y=[read(f.parent/"trial.json") for f in (a,b)]
    for k in ("checkpoint","vae","requests","request","pins"):
        if x.get(k)!=y.get(k):
            raise ValueError("Unmatched "+k)
    rows=[]
    total=0.
    sequence=[hashlib.sha256(),hashlib.sha256()]
    for l,r in zip(frame(a),frame(b),strict=True):
        sequence[0].update(l)
        sequence[1].update(r)
        err=np.abs(l.astype(np.int16)-r)
        rows.append(round(float(err.mean()),6))
        total+=np.square(err,dtype=np.int32).mean()
    assert len(rows)==jobs[0]["grid"][2]
    return dict(inputs=jobs,luma_sha256=[s.hexdigest() for s in sequence],mean_luma_error=float(np.mean(rows)),
        psnr_luma=10*math.log10(255**2*len(rows)/total) if total else None,
        max_frame_mae=max(rows),samples=rows)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("a",type=Path)
    p.add_argument("b",type=Path)
    p.add_argument("target",type=Path)
    a=p.parse_args()
    r=match(a.a,a.b)
    a.target.write_text(json.dumps(r,indent=2,allow_nan=False)+"\n")
    print([r[k] for k in ("mean_luma_error","psnr_luma","max_frame_mae")])
