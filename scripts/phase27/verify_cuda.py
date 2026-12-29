"""Reconcile local downloads from the one-shot signed Studio experiments."""
import argparse
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase25_1.verify_delivery import mix


def verify(folder, reference):
    result = json.loads((folder/"receipt.json").read_text())
    assert result["production"] and result["signed"] and result["launches"] == 1
    assert result["final_state"]=="TERMINATED" and result["logout"] and result["open_usage_usd"]==0
    data = result["probe"]
    assert data["state"]=="verified" and data["gpu"]==result["gpu"] and data["count"]==result["count"]
    assert data["metrics"]["intermediate_frames"]==998
    video = folder/"review.mp4"
    assert hashlib.sha256(video.read_bytes()).hexdigest()==data["sha256"]
    assert video.stat().st_size==data["output"]["bytes"]
    with av.open(str(video)) as c, av.open(str(reference)) as ref:
        v,a = c.streams.video[0],c.streams.audio[0]
        assert (v.width,v.height,v.average_rate,v.frames)==(3840,2160,60,1095)
        assert v.start_time==a.start_time==0 and v.duration*v.time_base==a.duration*a.time_base==Fraction(73,4)
        assert v.codec_context.name=="h264" and a.codec_context.name=="aac"
        assert json.loads(c.metadata["comment"])["research"]
        v.codec_context.thread_count = ref.streams.video[0].codec_context.thread_count = 2
        changes = []
        def luma(frame):
            return frame.reformat(width=160,height=90,format="gray").to_ndarray().astype(float)
        for n,(x,y) in enumerate(zip(c.decode(video=0),ref.decode(video=0),strict=True),1):
            assert x.pts*x.time_base==y.pts*y.time_base==Fraction(n-1,60)
            changes.append(float(np.abs(luma(x)-luma(y)).mean()))
        assert n==1095
    info=dict(seconds=18.25,fps=60)
    sound,x=mix(video,info)
    _,y=mix(reference,info)
    corr=float(np.corrcoef(x.ravel(),y.ravel())[0,1])
    assert corr>.99
    cost = Decimal(str(result["rate"]))*Decimal(str(data["seconds"]))/3600
    return dict(data,actual_internal_usd=result["internal_credit_delta_usd"],hourly_usd=result["rate"],
                render_equivalent_usd=round(float(cost),8),delivery_fps=1095/data["seconds"],
                decoded_frames=n,mean_luma_difference_from_cpu=float(np.mean(changes)),
                max_luma_difference_from_cpu=max(changes),audio=sound,mix_correlation=corr,
                av_pts_end_difference_seconds=0,provision_seconds=result["provision_wait_seconds"],
                final_state=result["final_state"],open_usage_usd=0,kit=result["experiment_sha256"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("reference",type=Path)
    args=parser.parse_args()
    if not __debug__:
        parser.error("Verification needs assertions")
    print(json.dumps(verify(args.folder,args.reference),indent=2))
