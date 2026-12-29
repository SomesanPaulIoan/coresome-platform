"""Private loopback playback lab. Use copied review assets, never a customer workspace."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25 import editor_test
from scripts.phase25.editor_test import CreatorQueue, Fixture, app


def uid():
    return str(uuid.uuid4())


def completed(queue, job):
    for _ in range(1200):
        job = queue.get_job(job["id"])
        if job["state"] == "completed":
            return job
        if job["state"] == "failed":
            raise ValueError(job["error"])
        time.sleep(.1)
    raise TimeoutError("Studio job")


def attach(queue, path, kind="video"):
    with av.open(str(path)) as movie:
        track = movie.streams.video[0]
        frames = track.frames or sum(1 for _ in movie.decode(video=0))
        out = dict(width=track.width, height=track.height, frames=frames, fps=int(track.average_rate))
    with queue.transaction():
        job = queue._enqueue(kind, dict(title=path.stem, width=out["width"], height=out["height"],
                                        length=frames, fps=out["fps"], renderer=queue.model))
        name = job["id"] + path.suffix
        shutil.copyfile(path, queue.outputs / name)
        job["output"] = dict(out, filename=name, url=f'api/creator/media/{job["id"]}/video',
                             bytes=path.stat().st_size, duration_seconds=frames / out["fps"])
        queue._finish(job, "completed")
    return job["id"]


def projects(queue, args):
    film = args.film
    takes = [attach(queue, film / f"scene-{n:02d}.mp4") for n in range(1, 7)]
    music = queue.base / "input" / "score.wav"
    shutil.copyfile(film / music.name, music)
    results = {}

    def save(name, clips):
        duration = max(c["at"] + c["duration"] for c in clips)
        clips.append(dict(track="music", at=0, duration=duration, file=music.name, gain=.8))
        doc = dict(schema=1, fps=16, clips=[dict(c, id=uid()) for c in clips], tracks={})
        p = queue.save_project(dict(title=name, request_id=uid(), scenes=[dict(id=uid())],
                                    canvas={"aspect": "16:9"}, timeline=doc))
        results[name] = p["id"]

    def shot(asset, at, duration=16, **opts):
        return dict(track="video", asset=asset, at=at, duration=duration, framing="contain", **opts)

    save("two", [shot(takes[0], 0, 24), shot(takes[1], 24, 24, offset=8)])
    if not args.baseline:
        save("five", [shot(takes[n], 24*n, 24, offset=n) for n in range(5)])
        save("thirty", [shot(takes[n % 6], 12*n, 12, offset=n) for n in range(30)])
        upload = queue.base / "input" / args.upload.name
        shutil.copyfile(args.upload, upload)
        job = completed(queue, queue.import_video(dict(id=results["two"], version=1, file=upload.name, request_id=uid())))
        vertical = attach(queue, ROOT / "docs/evidence/phase21-2/wan-i2v-physical-vertical.mp4")
        sources = [takes[0], job["id"], vertical, takes[1], takes[2]]
        save("ten", [shot(sources[n % 5], 16*n, offset=n, speed=(1, 1.5, 2, .5, 1)[n % 5]) for n in range(10)])
        save("edit", [shot(takes[0], 0, 24), shot(takes[0], 24, 18, offset=24),
                      shot(takes[3], 34, 24, dissolve=8), shot(takes[4], 66, 16, speed=0, offset=19),
                      shot(takes[5], 82, 16, offset=8),
                      dict(track="overlay", asset=vertical, at=12, duration=20, scale=30, x=25)])
        if args.uhd:
            uhd = attach(queue, args.uhd, "timeline")
            save("uhd", [shot(takes[1], 0, 32), shot(uhd, 32, 32, offset=60),
                         shot(uhd, 64, 32, offset=360), shot(takes[3], 96, 32)])
        if args.webm:
            vp9 = attach(queue, args.webm, "import")
            save("codecs", [shot(takes[0], 0, 24), shot(vp9, 24, 32, offset=5), shot(takes[1], 56, 24)])
    return results, music


def verify_exports(queue, ids, music, output):
    from scripts.phase25_1.verify_delivery import mix, score
    reference = score(music)
    reports = {}
    for name in ("two", "five", "ten", "thirty", "edit", "uhd"):
        if name not in ids:
            continue
        project = queue.project(ids[name])
        timeline = project["timeline"]
        job = completed(queue, queue.export_timeline(dict(id=project["id"], version=project["version"],
                                                         request_id=uid(), options={})))
        target = output / (name + ".mp4")
        shutil.copyfile(queue.outputs / job["output"]["filename"], target)
        assert timeline == queue.project(ids[name])["timeline"]
        length = max(c["at"] + c["duration"] for c in timeline["clips"])
        black, repeated = [], []
        with av.open(str(target)) as movie:
            track = movie.streams.video[0]
            assert track.codec_context.name == "h264" and track.average_rate == timeline["fps"]
            last = None
            for index, frame in enumerate(movie.decode(video=0)):
                assert frame.pts * frame.time_base * track.average_rate == index
                luma = frame.reformat(width=160, height=90, format="gray").to_ndarray()
                if luma.mean() < 2:
                    black.append(index)
                if last is not None and np.array_equal(last, luma):
                    repeated.append(index)
                last = luma
            assert index + 1 == length
        assert black == (list(range(58, 66)) if name == "edit" else [])
        if name in ("two", "five", "thirty", "uhd"):
            assert not repeated
        stats, audio = mix(target, dict(fps=timeline["fps"], seconds=length / timeline["fps"]))
        n = min(len(audio), length * 48000 // timeline["fps"])
        correlation = float(np.corrcoef(audio[:n].ravel(), reference[:n].ravel())[0, 1])
        assert correlation > .97
        reports[name] = dict(frames=length, clock=timeline["fps"], intentional_black=len(black),
                             audio_correlation=round(correlation, 5), audio_end_ms=round(stats["decoded_end_delta_ms"], 2))
        (output / "exports.json").write_text(json.dumps(reports, indent=2) + "\n")


def verify_recordings(output, music):
    """Check the encoded monitor stream independently from animation-frame observations."""
    from scripts.phase25_1.verify_delivery import score
    reference = score(music).mean(axis=1)
    report = json.loads((output / "report.json").read_text())
    for name, row in report["cases"].items():
        path = output / (name + ".webm")
        with av.open(str(path)) as movie:
            stamps, black = [], []
            for frame in movie.decode(video=0):
                stamps.append(frame.time)
                if frame.reformat(width=80, height=45, format="gray").to_ndarray().mean() < 2:
                    black.append(frame.time)
            assert all(a <= b for a, b in zip(stamps, stamps[1:]))
            assert abs(stamps[-1] - row["ms"] / 1000) < .15
            row.update(recorded_frames=len(stamps), recorded_black=len(black))
        if name == "baseline":
            assert len(black) > 10
            continue
        if name == "edit":
            assert black and min(black) > 3.5 and max(black) < 4.25
        else:
            assert not black
        if name == "stall":
            continue
        with av.open(str(path)) as movie:
            assert movie.streams.audio[0].rate == 48000
            audio = np.concatenate([f.to_ndarray() for f in movie.decode(audio=0)], axis=1).mean(axis=0)
        assert abs(len(audio) / 48 - row["ms"]) < 110
        # Compare 250 ms windows through the cuts, allowing one fixed recorder
        # startup offset. Center the first window at the first possible cut
        # (0.75 s), after the near-silent portion of this score's fade-in.
        lags, matches = [], []
        for i in range(30000, len(audio) - 12000, 6000):
            x = audio[i:i+12000]
            y = reference[i-4800:i+16800]
            energy = np.r_[0, np.cumsum(y*y)]
            cross = np.fft.irfft(np.fft.rfft(y, 32768) * np.fft.rfft(x, 32768).conj())[:len(y)-len(x)+1]
            normalized = cross / np.sqrt((energy[len(x):]-energy[:-len(x)]) * np.sum(x*x))
            lags.append(int(normalized.argmax()) - 4800)
            matches.append(float(normalized.max()))
        row.update(min_audio_correlation=round(min(matches), 4),
                   audio_offset_variation_ms=round((max(lags)-min(lags))/48, 3))
        assert min(matches) > .9 and max(lags) - min(lags) <= 48, (name, row)
    (output / "verified.json").write_text(json.dumps(report, indent=2) + "\n")


def run(args):
    editor_test.ROOT = args.client.resolve()
    args.output.mkdir(mode=0o700, parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory() as work:
        queue = CreatorQueue(Path(work) / "ComfyUI", None, None)
        app._creator = lambda: queue
        try:
            ids, music = projects(queue, args)
            if args.exports:
                verify_exports(queue, ids, music, args.output)
                return
            with app.Server(("127.0.0.1", 0), Fixture) as server:
                server.inputs = {"/ComfyUI/input/" + music.name: music}
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    subprocess.run(["node", "web/e2e/studio-playback.mjs", str(server.server_port),
                                    str(args.output.resolve()), json.dumps(ids), args.cases], check=True, cwd=ROOT)
                finally:
                    server.shutdown()
            if not args.cases or set(args.cases.split(",")) - {"controls", "stress"}:
                verify_recordings(args.output, music)
        finally:
            queue.close()


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run acceptance with assertions enabled")
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--client", type=Path, default=ROOT)
    parser.add_argument("--film", type=Path, required=True)
    parser.add_argument("--upload", type=Path, default=ROOT / "docs/evidence/phase21-2/wan-a14b-managed.mp4")
    parser.add_argument("--uhd", type=Path)
    parser.add_argument("--webm", type=Path)
    parser.add_argument("--cases", default="")
    parser.add_argument("--exports", action="store_true")
    parser.add_argument("--baseline", action="store_true")
    options = parser.parse_args()
    if options.baseline:
        options.cases = "baseline"
    run(options)
