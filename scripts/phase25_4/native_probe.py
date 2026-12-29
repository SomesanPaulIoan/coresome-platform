"""One fixed research sample inside a fresh, isolated, signed Pro QA rental.

No changes to installed workers, queues, profiles or cache. This is separate
from product acceptance and its outputs never enter the demonstration.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

root = Path("/workspace/ComfyUI")
stage = Path("/workspace/research-720")
out = root / "output"
stage.mkdir(mode=0o700)
start = time.monotonic()


def publish(name, result):
    path = stage / name
    with path.open("x") as f:
        json.dump(result, f)
    os.link(path, out / name)


report = {"state": "input"}
try:
    import av
    with av.open(str(root / "input/sample.mp4")) as source:
        track = source.streams.video[0]
        assert (track.width, track.height, track.frames) == (1280, 720, 49)
        frames = 0
        for frame in source.decode(video=0):
            frames += 1
        assert frames == 49
        frame.to_image().save(stage / "reference.png")
    settings = dict(prompt="Continue the same slow camera movement with stable light and a steady horizon. Natural colors, detailed cinematic landscape.",
                    negative_prompt="cuts, text, watermarks, shake, artifacts", seed=325410)
    publish("started.json", settings)
    report["state"] = "worker"
    task = subprocess.run(
        [sys.executable, "-I", "-B", "/run/coresome/creator_wan_i2v.py", str(stage)],
        input=json.dumps(settings).encode(), cwd="/opt/ComfyUI", timeout=1750,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
    )
    if task.returncode:
        report.update(state="oom" if b"out of memory" in task.stderr.lower() else "worker failed",
                      code=task.returncode)
    else:
        report["state"] = "verify"
        metrics = json.loads((stage / "runtime.json").read_bytes())
        with av.open(str(stage / "native.mkv")) as c:
            stream = c.streams.video[0]
            assert (stream.width, stream.height, stream.average_rate) == (1280, 720, 16)
            from PIL import Image
            sheet = Image.new("RGB", (1440, 810))
            count = 0
            for i, frame in enumerate(c.decode(video=0)):
                if i % 6 == 0:
                    sheet.paste(frame.to_image().resize((480, 270)), (480*(i//6 % 3), 270*(i//18)))
                count += 1
            assert count == 49
            sheet.save(stage / "probe.png")
        os.link(stage / "probe.png", out / "probe.png")
        report.update(state="decoded", metrics=metrics)
except subprocess.TimeoutExpired:
    report["state"] = "timeout"
except Exception as error:
    report["failure"] = type(error).__name__
finally:
    report["wall_seconds"] = round(time.monotonic() - start, 3)
    publish("result.json", report)
