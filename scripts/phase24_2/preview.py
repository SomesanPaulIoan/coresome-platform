"""Encode a visually reviewed Coresome take for the silent Apps preview."""
import argparse
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import av


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def prepare(source, target):
    evidence = json.loads((source / "run.json").read_text())
    job = evidence["workload"]
    original = source / "sample.mp4"
    if (evidence["model_id"] != "comfyui-video-wan22-t2v-a14b-fp8" or not evidence["exact_gpu_scope"]
            or not evidence["terminated"] or digest(original) != job["sha256"]["sample.mp4"]
            or job["fps"] != 16 or job["encoded"] != [832, 468] or job["frames"] not in (49, 121)):
        raise ValueError("Check opening provenance.")
    # Cut the brief exposure change at the head of the 121-frame take.
    # These are source indices, exclusive of the stop frame. No retiming.
    start, stop = (17, 119) if job["frames"] == 121 else (0, 49)
    clip = target / "first-light.mp4"
    poster = clip.with_suffix(".jpg")
    with av.open(str(original)) as reader, av.open(str(clip), "w", format="mp4", options={
            "movflags": "+faststart", "movie_timescale": "48000"}) as writer:
        video = writer.add_stream("libx264", rate=16)
        video.codec_context.width, video.codec_context.height = job["encoded"]
        video.codec_context.pix_fmt = "yuv420p"
        video.codec_context.options = {"crf": "21", "preset": "slow", "threads": "2"}
        for index, frame in enumerate(reader.decode(video=0)):
            if not start <= index < stop:
                continue
            if index == start:
                frame.to_image().save(poster, quality=92, optimize=True)
            frame.pts = index - start
            frame.time_base = Fraction(1, 16)
            writer.mux(video.encode(frame))
        writer.mux(video.encode(None))
    with av.open(str(clip)) as reader:
        assert len(reader.streams) == 1
        assert [f.pts * f.time_base for f in reader.decode(video=0)] == [i / 16 for i in range(stop - start)]
    return {"source": digest(original), "source_range": [start, stop], "frames": stop - start, "fps": 16,
            "assets": {f.name: {"bytes": f.stat().st_size, "sha256": digest(f)} for f in (clip, poster)}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    parser.add_argument("--target", type=Path, default=Path("web/public/docs/benchmarks"))
    args = parser.parse_args()
    print(json.dumps(prepare(args.take, args.target), indent=2))
