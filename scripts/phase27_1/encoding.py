"""Measure compression and optional denoising with the real Studio H.264 path."""

from collections import defaultdict
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time

import av
import numpy as np
import torch

from coresome import creator_inference as inference, creator_media as media
from coresome.creator_enhancement import PRESETS
from scripts.phase27_1.quality import scores


def frames(path, count):
    with av.open(str(path)) as clip:
        v = clip.streams.video[0]
        v.codec_context.thread_count = 1
        for n, frame in enumerate(clip.decode(video=0)):
            if n == count:
                break
            if frame.pts * frame.time_base != Fraction(n, 16):
                raise ValueError("Unexpected frame time")
            yield frame


def study(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("Baseline changed")
    results = {}
    denoise = inference.Engine({inference.NOISE: None}, device="cpu", tile=192, check=lambda: None)
    for name, (crf, cap) in {**PRESETS, "degraded": (38, 1)}.items():
        with tempfile.TemporaryDirectory() as work:
            target = Path(work) / "sample.mp4"
            started = time.monotonic()
            output = media.encode_mp4(
                [],
                target,
                (832, 468),
                16,
                lambda: None,
                edit=dict(crf=crf, max_mbps=cap),
                composition=(32, frames(path, 32)),
            )
            elapsed = time.monotonic() - started
            values = defaultdict(list)
            history = {}
            for n, (a, b) in enumerate(zip(frames(path, 32), frames(target, 33), strict=True)):
                original, compressed = a.to_image(), b.to_image()
                for kind, im in [("encoded", compressed), ("filtered", denoise.render(compressed))]:
                    for key, v in scores(original, im, history, kind).items():
                        values[kind + "_" + key].append(v)
            if n != 31 or output["frames"] != 32:
                raise ValueError("Incomplete decode")
            results[name] = dict(
                crf=crf,
                cap_mbps=cap,
                bytes=target.stat().st_size,
                seconds=round(elapsed, 4),
                **{k: round(float(np.mean(v)), 6) for k, v in values.items()},
            )
    return results


if __name__ == "__main__":
    torch.set_num_threads(2)
    root = Path(sys.argv[1])
    items = json.loads(Path("docs/evidence/phase25-4/mountain-provenance.json").read_bytes())["jobs"]
    tests = {
        row["file"]: study(root / row["file"], row["sha256"])
        for row in items
        if row["file"].startswith("scene-") and row["file"].endswith(".mp4")
    }
    tests["first-light.mp4"] = study(
        Path("web/public/docs/benchmarks/first-light.mp4"),
        "f8671fc28b84420ad7c9efcfa7883447391d7d17732c1b3635a605810ec864f5",
    )
    if len(tests) != 7:
        raise ValueError("Require six original scenes and the public coast film.")
    print(
        json.dumps(
            dict(
                samples=tests,
                frames_per_sample=32,
                device="CPU",
                size=[832, 468],
                mean={
                    mode: {
                        k: round(float(np.mean([row[mode][k] for row in tests.values()])), 5) for k in params
                    }
                    for mode, params in next(iter(tests.values())).items()
                },
            ),
            indent=2,
        )
    )
