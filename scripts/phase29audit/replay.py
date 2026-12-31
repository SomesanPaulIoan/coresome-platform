"""Refuse a non-matched baseline. Measure all decoded samples, including the first frame."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import math

import av
import numpy as np
from scripts.phase29audit.compare import original,read


def decoded(path):
    with av.open(str(path)) as clip:
        clip.streams.video[0].codec_context.thread_count=2
        for n,f in enumerate(clip.decode(video=0)):
            assert f.pts*f.time_base*24==n and (f.width,f.height)==(1920,1088)
            yield f.to_ndarray(format="yuv420p")


def compare(old,new):
    a,b=original(old),original(new)
    for k in ("seed","prompt","negative","reference_hash","target","steps","shift_used","guidance","sampler","scheduler","tiles"):
        if a[k]!=b[k]:
            raise ValueError(f"{old.name} differs on {k}")
    err=absolute=total=peak=changed=0
    hashes=[sha256(),sha256()]
    for idx,(left,right) in enumerate(zip(decoded(old),decoded(new),strict=True)):
        hashes[0].update(left)
        hashes[1].update(right)
        total+=left.size
        if not np.array_equal(left,right):
            delta=np.abs(left.astype(np.int16)-right)
            absolute+=int(delta.sum())
            err+=int(np.sum(np.square(delta,dtype=np.int32)))
            peak=max(peak,int(delta.max()))
            changed+=1
    assert idx==120 and total
    return dict(name=old.name,files=[a["sha256"],b["sha256"]],frames=idx+1,
                yuv420=[x.hexdigest() for x in hashes],different_frames=changed,peak=peak,
                mae=absolute/total,psnr=10*math.log10(255**2*total/err) if err else None,
                worker_s=[a["seconds"],b["seconds"]])


def report(root,rig):
    old=root.parent/"phase299"/(rig+"-first")
    new=root/(rig+"-replay")
    a,b=(read(f/"trial.json") for f in (old,new))
    for k in ("pins","count","models","manifest","probe_sha256","input_sha256","torch","cuda"):
        assert a[k]==b[k],k
    assert len(b["artifacts"])==a["count"] and set(a["artifacts"])==set(b["artifacts"])
    rows=[compare(old/name,new/name) for name in sorted(a["artifacts"])]
    doc=dict(rig=rig,probe=a["probe_sha256"],ready_s=[a["ready_seconds"],b["ready_seconds"]],shots=rows)
    (root/(rig+"-reproduction.json")).write_text(json.dumps(doc,indent=2)+"\n")
    for row in rows:
        print(row["name"],row["different_frames"],row["mae"],row["psnr"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("rig",choices=["rig2","rig4"])
    args=p.parse_args()
    report(args.root,args.rig)
