"""Non-billable boundary tests on a moving calibration chart and timed audio pulses."""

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
from scripts.phase27.browser import Laboratory, uid


def recording(path, seconds):
    with av.open(str(path), "w") as out:
        video = out.add_stream("libx264", rate=24)
        video.width, video.height = 192, 108
        video.pix_fmt = "yuv420p"
        video.codec_context.thread_count = 1
        audio = out.add_stream("aac", rate=48000)
        audio.layout = "stereo"
        rng = np.random.default_rng(77)
        grid = np.indices((108, 192)).sum(axis=0).astype(np.uint8) // 3
        for i in range(24 * seconds):
            pattern = grid.copy()
            x = abs(156 - i * 2 % 312)
            pattern[16:92, x : x + 30] = 226
            f = av.VideoFrame.from_ndarray(pattern, format="gray")
            f.pts = i
            f.time_base = Fraction(1, 24)
            for packet in video.encode(f):
                out.mux(packet)
            data = np.zeros((2, 2000), np.float32)
            if i % 24 == 6:
                data[:, :512] = rng.uniform(-0.3, 0.3, (2, 512))
            a = av.AudioFrame.from_ndarray(data, format="fltp", layout="stereo")
            a.pts = i * 2000
            a.time_base = Fraction(1, 48000)
            a.sample_rate = 48000
            for packet in audio.encode(a):
                out.mux(packet)
        for stream in (audio, video):
            for packet in stream.encode():
                out.mux(packet)


def run(root, weights):
    queue = Laboratory(root / "ComfyUI", None, None, start=False)
    queue.weights = weights

    def execute():
        work = queue._take()
        started = time.monotonic()
        queue._execute(work)
        result = queue.get_job(work["id"])
        if result["state"] != "completed":
            raise ValueError(result.get("error"))
        return result, round(time.monotonic() - started, 3)

    try:
        project = queue.save_project(dict(title="Duration limits", request_id=uid(), scenes=[dict(id=uid())]))

        def current():
            return dict(id=project["id"], version=project["version"], request_id=uid())

        path = queue.base / "input" / "moving.mov"
        recording(path, 90)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        queue.import_video(dict(current(), file=path.name))
        source, elapsed = execute()
        assert source["output"]["frames"] == 2160
        data = dict(
            asset=source["id"],
            profile=queue._enhancement_profile().key,
            mode="motion",
            fps=60,
            resolution=0,
            preset="project",
            quality="balanced",
        )
        try:
            queue.export_timeline(dict(current(), options=data))
        except ValueError as error:
            assert "30 seconds" in str(error)
        else:
            raise AssertionError("Full-length job should have been rejected.")
        queue.export_timeline(dict(current(), options=dict(data, preview=True, preview_start=24 * 88)))
        sample, duration = execute()
        assert sample["output"]["frames"] == 120
        clips = [
            dict(id=uid(), at=0, duration=720, offset=1440, track="video", asset=source["id"]),
            dict(
                id=uid(), at=0, duration=720, offset=1440, track="music", file=source["output"]["audio_file"]
            ),
        ]
        project = queue.save_project(
            dict(project, request_id=uid(), timeline=dict(fps=24, clips=clips, tracks={}, schema=1))
        )
        del data["asset"]
        queue.export_timeline(dict(current(), options=dict(data, resolution=0, preset="project")))
        job, seconds = execute()
        m = job["output"]
        assert m["frames"] == 1800 and m["enhancement"]["metrics"]["intermediate_frames"] > 1000
        with av.open(str(queue.outputs / m["filename"])) as c:
            v, a = c.streams.video[0], c.streams.audio[0]
            assert v.duration * v.time_base == a.duration * a.time_base == 30
            v.codec_context.thread_count = 1
            for i, f in enumerate(c.decode(video=0)):
                assert f.pts * f.time_base == Fraction(i, 60)
            assert i == 1799
        with av.open(str(queue.outputs / m["filename"])) as c:
            signal = np.concatenate([a.to_ndarray()[0] for a in c.decode(audio=0)])
            errors = []
            for n in range(30):
                hit = np.flatnonzero(np.abs(signal[n * 48000 : (n + 1) * 48000]) > 0.04)
                assert hit.size > 0
                errors.append(abs(int(hit[0]) - 12000))
            assert max(errors) < 800
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        return dict(
            device="offline CPU",
            input_seconds=90,
            source_pixels=[192, 108],
            input_bytes=path.stat().st_size,
            import_seconds=elapsed,
            range_rejected=True,
            preview_from_second=88,
            preview_seconds=duration,
            edit_seconds=30,
            render_seconds=seconds,
            frames=1800,
            output_size=[m["width"], m["height"]],
            output_bytes=m["bytes"],
            synthesized=m["enhancement"]["metrics"]["intermediate_frames"],
            max_pulse_error_samples=max(errors),
            rate=48000,
            peak_process_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
        )
    finally:
        queue.close()


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Verification needs assertions.")
    with tempfile.TemporaryDirectory() as work:
        print(json.dumps(run(Path(work), Path(sys.argv[1])), indent=2))
