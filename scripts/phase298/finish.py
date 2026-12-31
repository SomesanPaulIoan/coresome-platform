"""Private CPU finishing using the real compositing, interpolation, inference and encoder paths."""
import argparse
import hashlib
import json
from pathlib import Path
import time
import uuid

import av
import torch

from coresome import creator_inference as inference, creator_media as media, creator_timeline as timeline
from scripts.phase297.measure import inspect


def render(source, dest, weights, edge, rate, speed, lanes=2, spatial=True):
    torch.set_num_threads(2)
    receipt = json.loads((source.parent/"trial.json").read_bytes())
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    if digest != receipt["artifacts"][source.name]:
        raise ValueError("Unexpected qualification source")
    with av.open(str(source)) as movie:
        v = movie.streams.video[0]
        fps = int(v.average_rate)
        assert v.average_rate == fps == 24 and v.frames >= 121
        output = dict(width=v.width, height=v.height, frames=v.frames, fps=fps, filename=source.name)
    uid = str(uuid.uuid4())
    job = dict(kind="video", id=uid, state="completed", output=output)
    # Use the same 120-frame interval for all versions. Leave the 121st conditioning endpoint in the raw take.
    clip = dict(id=str(uuid.uuid4()), asset=uid, at=0, duration=round(120/speed), track="video",
                speed=speed, sourceEnd=120)
    project = dict(id=uid, version=1, canvas=dict(output_width=1280, output_height=720),
                   timeline=dict(schema=1, fps=24, tracks={}, clips=[clip]))
    settings = timeline.render_settings(project, lambda _: job, "Coast",
        dict(quality="high", preset="landscape", resolution=edge, fps=rate, burn=True), enhanced=True)
    roots = {inference.DETAIL: None} if spatial else {}
    if rate > fps * speed:
        roots[inference.RIFE] = weights
    start = time.monotonic()
    engines = [inference.Engine(roots, device="cpu", tile=320, check=lambda: None) for _ in range(lanes)]
    stream = timeline.ordered_frames(settings, source.parent, source.parent, lambda: None, engines)
    recipe = dict(original_sha256=digest, source=output, trim=[0, 120], speed=speed, delivery_fps=rate,
                  models=[dict(name=p[2], sha256=p[4]) for p in roots],
                  framing="center crop to 16:9", native=False, lanes=lanes)
    edit = dict(settings["edit"], crf=16, max_mbps=48, provenance=json.dumps(recipe))
    size = settings["output_width"], settings["output_height"]
    try:
        result = media.encode_mp4([], dest, size, rate, lambda: None, edit=edit,
            composition=(settings["length"], stream),
            progress=lambda n, total: print(dest.name, n, total, flush=True) if n % 50 == 0 else None)
    finally:
        stream.close()
    recipe.update(encoded=result, processing_seconds=time.monotonic()-start,
                  verified=inspect(dest), counters=[e.metrics for e in engines])
    dest.with_suffix(".json").write_text(json.dumps(recipe, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("weights", type=Path)
    opts = parser.parse_args()
    opts.output.mkdir(exist_ok=True, parents=True)
    for name, edge, rate, speed, spatial in [
            ("coast-1080", 1080, 24, 1, True), ("coast-4k", 2160, 24, 1, True),
            ("coast-4k60", 2160, 60, 1, True), ("coast-half-60", 1080, 60, .5, False),
            ("coast-half-30", 1080, 30, .5, False)]:
        render(opts.source, opts.output/(name+".mp4"), opts.weights, edge, rate, speed, spatial=spatial)
