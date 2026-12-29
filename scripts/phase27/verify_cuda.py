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
    closure = result
    if result.get("reconcile_required"):
        # Keep the original browser failure. Cross-check this separate owner
        # confirmation against the trial number and charges in reconcile.py.
        closure = json.loads((folder/"closure.json").read_bytes())
        assert closure["source"]=="reauthenticated owner and closed usage ledger"
        assert isinstance(closure["ledger_trial"],int) and closure["ledger_trial"] > 0
    assert closure["final_state"]=="TERMINATED" and result["logout"] and closure["open_usage_usd"]==0
    data = result["probe"]
    assert data["state"]=="verified" and data["gpu"]==result["gpu"] and data["count"]==result["count"]
    endurance = data.get("lanes",1)>1 and not data.get("trials")
    length = 1800 if endurance else 1095
    assert (data["metrics"]["intermediate_frames"]>998 if endurance else data["metrics"]["intermediate_frames"]==998)
    if endurance:
        assert data["lanes"] == data["count"] and set(data["timings"]) == {"300","900","1095","1800"}
    video = folder/"review.mp4"
    assert hashlib.sha256(video.read_bytes()).hexdigest()==data["sha256"]
    assert video.stat().st_size==data["output"]["bytes"]
    with av.open(str(video)) as c, av.open(str(reference)) as ref:
        v,a = c.streams.video[0],c.streams.audio[0]
        assert (v.width,v.height,v.average_rate,v.frames)==(3840,2160,60,length)
        assert v.start_time==a.start_time==0 and v.duration*v.time_base==a.duration*a.time_base==Fraction(length,60)
        assert v.codec_context.name=="h264" and a.codec_context.name=="aac"
        assert json.loads(c.metadata["comment"])["research"]
        v.codec_context.thread_count = ref.streams.video[0].codec_context.thread_count = 2
        changes = []
        def luma(frame):
            return frame.reformat(width=160,height=90,format="gray").to_ndarray().astype(float)
        from itertools import chain, islice
        expected = ref.decode(video=0)
        if endurance:
            # The first edit ends with a fade, then a fresh shot begins.
            # Compare the repeated prefix to the same original timecodes.
            with av.open(str(reference)) as tail:
                tail.streams.video[0].codec_context.thread_count = 2
                expected = chain(expected,islice(tail.decode(video=0),length-1095))
                for n,(x,y) in enumerate(zip(c.decode(video=0),expected,strict=True),1):
                    assert x.pts*x.time_base==Fraction(n-1,60)
                    assert y.pts*y.time_base==Fraction((n-1)%1095,60)
                    changes.append(float(np.abs(luma(x)-luma(y)).mean()))
        else:
            for n,(x,y) in enumerate(zip(c.decode(video=0),expected,strict=True),1):
                assert x.pts*x.time_base==y.pts*y.time_base==Fraction(n-1,60)
                changes.append(float(np.abs(luma(x)-luma(y)).mean()))
        assert n==length and max(changes)<5
    info=dict(seconds=length/60,fps=60)
    sound,x=mix(video,info)
    _,y=mix(reference,dict(seconds=18.25,fps=60))
    corr=float(np.corrcoef(x[:len(y)].ravel(),y.ravel())[0,1])
    assert corr>.99
    cost = Decimal(str(result["rate"]))*Decimal(str(data["seconds"]))/3600
    return dict(data,actual_internal_usd=closure["internal_credit_delta_usd"],hourly_usd=result["rate"],
                render_equivalent_usd=round(float(cost),8),delivery_fps=length/data["seconds"],
                decoded_frames=n,mean_luma_difference_from_cpu=float(np.mean(changes)),
                max_luma_difference_from_cpu=max(changes),audio=sound,mix_correlation=corr,
                av_pts_end_difference_seconds=0,provision_seconds=result["provision_wait_seconds"],
                final_state=closure["final_state"],reconciled_trial=closure.get("ledger_trial"),open_usage_usd=0,kit=result["experiment_sha256"])


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("reference",type=Path)
    args=parser.parse_args()
    if not __debug__:
        parser.error("Verification needs assertions")
    print(json.dumps(verify(args.folder,args.reference),indent=2))
