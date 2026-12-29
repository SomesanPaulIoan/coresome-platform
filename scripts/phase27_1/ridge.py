"""Private offline comparison using only the verified original six shots and two stems."""

import argparse
import hashlib
import multiprocessing as mp
import json
import os
from pathlib import Path
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_inference as inference, creator_media as media, creator_timeline as timeline
from scripts.phase27.ridge import project

MODES = {
    "baseline": (),
    "fullhd": (inference.DETAIL,),
    "spatial": (inference.DETAIL,),
    "motion": (inference.RIFE,),
    "combined": (inference.RIFE, inference.DETAIL),
}


def lane(channel, index, workers, settings, work, weights):
    engine = inference.Engine(
        {pin: weights for pin in MODES["combined"]}, device="cpu", tile=320, check=lambda: None
    )
    indices = range(index, settings["length"], workers)
    for frame in timeline.composite(settings, work, work, lambda: None, engine=engine, indices=indices):
        channel.put(frame.to_ndarray())
    channel.put(engine.metrics)


def parallel(settings, work, weights, workers, data):
    """Bound CPU QA to two queued YUV frames per lane, with one continuous final encode."""
    import av

    ctx = mp.get_context("spawn")
    queues = [ctx.Queue(maxsize=2) for _ in range(workers)]
    processes = [
        ctx.Process(target=lane, args=(q, n, workers, settings, work, weights)) for n, q in enumerate(queues)
    ]
    try:
        for proc in processes:
            proc.start()
        for i in range(settings["length"]):
            yield av.VideoFrame.from_ndarray(queues[i % workers].get(timeout=100), format="yuv420p")
        data["workers"] = [q.get(timeout=30) for q in queues]
    finally:
        for proc in processes:
            if proc.pid:
                if proc.is_alive():
                    proc.terminate()
                proc.join()
        for q in queues:
            q.close()


def run(args):
    with tempfile.TemporaryDirectory(dir=args.output) as temp:
        work = Path(temp)
        p, assets = project(work, args.source)
        pins = MODES[args.mode]
        rate = 60 if inference.RIFE in pins else 16
        edge = 0 if args.mode == "motion" else 1080 if args.mode == "fullhd" else 2160
        options = dict(resolution=edge, fps=rate, quality="high", preset="project", burn=True)
        settings = timeline.render_settings(
            p, assets.__getitem__, "Light over the Ridge", options, enhanced=True
        )
        if args.frames:
            settings["length"] = min(args.frames, settings["length"])
        started = time.monotonic()
        engine = (
            inference.Engine({pin: args.weights for pin in pins}, device="cpu", tile=320, check=lambda: None)
            if pins and args.workers == 1
            else None
        )
        name = args.mode + (f"-{args.frames}frames" if args.frames else "")
        target = args.output / (name + ".mp4")
        if target.exists():
            raise ValueError("Choose a fresh output.")
        data = dict(
            mode=args.mode,
            offline=True,
            source="832x468 at 16 fps",
            device="CPU",
            revisions=[pin[1] for pin in pins],
            fps=rate,
            crf=16,
            max_mbps=48,
        )
        frames = timeline.composite(settings, work, work, lambda: None, engine=engine)
        if args.workers > 1:
            if args.mode != "combined":
                raise ValueError("Parallel evaluation requires combined mode.")
            frames = parallel(settings, work, args.weights, args.workers, data)
        result = media.encode_mp4(
            [],
            work / "out.mp4",
            (settings["output_width"], settings["output_height"]),
            rate,
            lambda: None,
            edit=dict(settings["edit"], crf=16, max_mbps=48, provenance=json.dumps(data)),
            audio_root=work,
            composition=(settings["length"], frames),
            progress=lambda n, total: (
                print(n, total, round(time.monotonic() - started, 2), flush=True) if n % 25 == 0 else None
            ),
        )
        data.update(result, metrics=engine.metrics if engine else {}, seconds=time.monotonic() - started)
        with (work / "out.mp4").open("rb") as f:
            data["sha256"] = hashlib.file_digest(f, "sha256").hexdigest()
        os.link(work / "out.mp4", target)
        target.with_suffix(".json").write_text(json.dumps(data, indent=2) + "\n")
        print(data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("source", "weights", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("mode", choices=MODES)
    parser.add_argument("--frames", type=int)
    parser.add_argument("--workers", type=int, choices=range(1, 7), default=1)
    if not __debug__:
        parser.error("The source verification requires assertions.")
    os.umask(0o077)
    run(parser.parse_args())
