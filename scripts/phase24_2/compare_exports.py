"""Decode the archived native 720p take and compare CPU-only Studio deliveries."""
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import resource
import sys
import tempfile
import time

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.creator_media import encode_mp4


def inspect(path, size):
    luma = []
    with av.open(str(path)) as clip:
        assert len(clip.streams) == 1 and clip.streams.video[0].average_rate == 16
        for index, frame in enumerate(clip.decode(video=0)):
            assert (frame.width, frame.height) == size and frame.pts * frame.time_base == Fraction(index, 16)
            luma.append(frame.reformat(width=640, height=360, format="gray").to_ndarray())
    assert len(luma) == 49
    return np.array(luma, dtype=np.float32)


def compare():
    folder = ROOT / "docs/evidence/phase22/wan-native/1280x720-49"
    source = folder / "sample.mp4"
    report = json.loads((folder / "benchmark.json").read_text())["workload"]
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert digest == report["sha256"]
    native = (1280, 720)
    original = inspect(source, native)
    results = []
    with tempfile.TemporaryDirectory() as directory:
        for size in (native, (1920, 1080), (3840, 2160)):
            data = original
            elapsed = None
            if native != size:
                output = Path(directory) / f"{size[1]}p.mp4"
                before = time.monotonic()
                encode_mp4([(source, native, 49, 16)], output, size, 16, lambda: None)
                elapsed = round(time.monotonic() - before, 3)
                data = inspect(output, size)
            changes = np.abs(np.diff(data, axis=0)).mean(axis=(1, 2))
            results.append({"delivery": size, "upscaled": size != native, "cpu_export_seconds": elapsed,
                            "decoded_native_rate_frames": len(data), "fps": 16,
                            "mean_luma_error_vs_source": round(float(np.abs(data - original).mean()), 4),
                            "median_adjacent_luma_change": round(float(np.median(changes)), 4),
                            "max_adjacent_luma_change": round(float(changes.max()), 4)})
    return {"source_sha256": digest, "native_size": native, "native_steps": report["steps"],
            "prior_generation_and_validation_seconds": report["elapsed_seconds"],
            "prior_driver_peak_mib_and_celsius": report["driver_peak_mib_and_celsius"],
            "prior_cgroup_peak_bytes": report["container_peak_bytes"], "results": results,
            "comparison_process_peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            "notes": "CPU-only re-encode. No new GPU rental. Luma compared at 640x360 for cadence and fidelity, not new detail."}


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
