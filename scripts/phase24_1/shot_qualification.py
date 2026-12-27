#!/usr/bin/env python3
"""Read-only native-shot qualification matrix and decode checks. Never requests a GPU."""
import argparse
import hashlib
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from coresome import creator_capabilities as caps


def matrix():
    cases = []
    for scope in caps.VIDEO_SCOPES:
        if scope.model_id not in (caps.A14B_SCOPE, caps.creator_wan_i2v.SCOPE, caps.WAN_SCOPE):
            continue
        limits = caps.capability(scope.renderer, studio=True)
        allowed = {tuple(x["size"]):x["frames"] for x in limits["native_sizes"]}
        for size in ((832,480),(1280,720),(1920,1080),(1080,1920)):
            # Full HD needs a distinct exact-canvas contract. Padding and
            # cropping a different latent canvas is not a measured native run.
            lengths = (49,) if 1080 in size else (161,193,241,321)
            cases.append({"profile":scope.renderer,"gpu":scope.gpu,"count":scope.count,
                          "base_registry_digest":scope.registry_digest,"revisions":dict(scope.caches),
                          "canvas":size,"fps":limits["fps"],"conditioning":"one image" if
                          limits["image_conditioning"] else "text only",
                          "current_frames":allowed.get(size,()), "candidates":[
                              {"frames":n,"seconds":round(n/limits["fps"],4),
                               "alignment":all(x%limits["alignment"]==0 for x in size),
                               "active":n in allowed.get(size,())} for n in lengths]})
    return cases


def baseline(directory):
    import av
    import numpy as np
    result=json.loads((directory / "benchmark.json").read_text())
    w=result["workload"]
    sample=directory / "sample.mp4"
    if hashlib.sha256(sample.read_bytes()).hexdigest()!=w["sha256"]:
        raise ValueError("Archived media checksum mismatch")
    with av.open(str(sample)) as reader:
        times,changes,prev=[],[],None
        for frame in reader.decode(video=0):
            times.append(frame.pts*frame.time_base)
            plane=frame.reformat(width=160,height=90,format="gray").to_ndarray().astype("float32")
            if prev is not None:
                changes.append(float(np.abs(plane-prev).mean()))
            prev=plane
    if len(times)!=w["native_frames"] or any(a>=b for a,b in zip(times,times[1:])):
        raise ValueError("Encoded frame count or timestamps disagree with the recorded benchmark")
    return {"source":str(sample.relative_to(ROOT)), "sample_sha256":w["sha256"],
            "native":[w["native_width"],w["native_height"]],"fps":w["native_fps"],
            "frames":len(times),"job_seconds":w["elapsed_seconds"],"steps":w["steps"],
            "driver_peak_mib_and_celsius":w["driver_peak_mib_and_celsius"],
            "cgroup_peak_bytes":w["container_peak_bytes"],
            "median_adjacent_luma_change":round(statistics.median(changes),4),
            "max_adjacent_luma_change":round(max(changes),4),"largest_change_at_frame":changes.index(max(changes))+2,
            "note":"Archived export. Luma differences flag frames for inspection and cannot certify continuous motion."}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decode",action="store_true",help="Verify two archived four-4090 benchmarks with PyAV and NumPy")
    args=parser.parse_args()
    evidence={"candidates":matrix(),"new_hardware_runs":0}
    if args.decode:
        evidence["historical"]= [baseline(ROOT / "docs/evidence/phase22/wan-native" / name)
                                 for name in ("832x480-121","1280x720-49")]
    print(json.dumps(evidence,indent=2))
