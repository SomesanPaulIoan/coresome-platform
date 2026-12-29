"""Private copies only. Never write into a public, serving or release directory."""

import hashlib
import json
from pathlib import Path
import sys
import uuid

import av
from coresome import creator_inference as inference, creator_media as media, creator_timeline as timeline


def inventory():
    results = {}
    for path in sorted(Path("web/public").rglob("*")):
        if path.suffix not in (".webm", ".mp4"):
            continue
        with av.open(str(path)) as clip:
            v = clip.streams.video[0]
            v.codec_context.thread_count = 2
            n = 0
            for n, frame in enumerate(clip.decode(video=0), 1):
                if frame.pts is None or (frame.width, frame.height) != (v.width, v.height):
                    raise ValueError("Invalid public picture.")
            if not n:
                raise ValueError("Empty file.")
            results[str(path)] = dict(
                sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                bytes=path.stat().st_size,
                frames=n,
                fps=float(v.average_rate),
                width=v.width,
                height=v.height,
                video=v.codec_context.name,
                audio=bool(clip.streams.audio),
                duration_us=clip.duration,
            )
    return results


def render(weights, output):
    path = Path("web/public/docs/benchmarks/first-light.mp4")
    if (
        hashlib.sha256(path.read_bytes()).hexdigest()
        != "f8671fc28b84420ad7c9efcfa7883447391d7d17732c1b3635a605810ec864f5"
    ):
        raise ValueError("Recheck public approval.")
    key = str(uuid.uuid4())
    item = dict(
        id=key,
        state="completed",
        kind="import",
        output=dict(filename=path.name, width=832, height=468, fps=16, frames=102),
    )
    clips = [dict(id=str(uuid.uuid4()), track="video", at=0, duration=102, asset=key)]
    project = dict(
        id=str(uuid.uuid4()),
        version=1,
        canvas=dict(output_width=832, output_height=468),
        timeline=dict(schema=1, fps=16, tracks={}, clips=clips),
    )
    settings = timeline.render_settings(
        project,
        lambda _: item,
        "First Light",
        dict(resolution=1080, fps=60, quality="high", burn=True, preset="project"),
        enhanced=True,
    )
    engine = inference.Engine(
        {inference.RIFE: weights, inference.DETAIL: None}, device="cpu", tile=320, check=lambda: None
    )
    frames = timeline.composite(settings, path.parent, path.parent, lambda: None, engine=engine)
    target = output / "first-light-review.mp4"
    if target.exists():
        raise FileExistsError(target)
    result = media.encode_mp4(
        [],
        target,
        (1920, 1080),
        60,
        lambda: None,
        edit=dict(
            crf=18,
            max_mbps=10,
            provenance="Private review of published First Light · Coresome Detail 1 + RIFE 4.26",
        ),
        composition=(settings["length"], frames),
    )
    result.update(metrics=engine.metrics, sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        print(json.dumps(inventory(), indent=2))
    else:
        render(*map(Path, sys.argv[1:]))
