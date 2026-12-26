"""Remote probe payload for the qualified, unmodified ComfyUI runtime."""

import importlib.util
import json
import os
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import av
from PIL import Image, ImageDraw

# CREATIVE_MONITOR

module_spec = importlib.util.spec_from_file_location("baseline_app", "/run/coresome/application_server.py")
app = importlib.util.module_from_spec(module_spec)
module_spec.loader.exec_module(app)


def request(port, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    with urllib.request.urlopen(urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data, headers=headers,
    ), timeout=20) as response:
        return json.load(response)


deadline = time.monotonic() + 180
while time.monotonic() < deadline:
    try:
        meta = request(8899, "/api/meta")
        if meta["upstream_healthy"] and any(
            row["id"] == "wan22-ti2v-5b" and row["state"] == "ready" and row.get("source") == "shared-cache"
            for row in meta["models"]
        ):
            break
    except OSError:
        pass
    time.sleep(1)
else:
    raise RuntimeError("Qualified guided runtime did not become ready")

root = Path("/workspace/ComfyUI")
source = root / "input" / "native-probe.png"
source.parent.mkdir(parents=True, exist_ok=True)
background = Image.new("RGB", (480, 832), "#17364b")
draw = ImageDraw.Draw(background)
draw.polygon([(0, 695), (85, 440), (202, 652), (353, 480), (480, 660), (480, 832), (0, 832)], fill="#092736")
draw.ellipse((140, 212, 340, 412), fill="#e1ae79")
background.save(source)


def generate(name, width, height, length, reference=None, steps=20):
    prompt = "Slow, cinematic camera movement through a stylized alpine valley, amber sunlight over dark teal mountains, atmospheric layers and drifting fine mist."
    body = {"model_id": "wan22-ti2v-5b", "workflow": "image_to_video" if reference else "text_to_video",
            "image_name": reference, "prompt": prompt, "steps": steps, "seed": 4152 + len(results)}
    _, graph = app._comfy_workflow(body)
    graph["40"]["inputs"].update(width=width, height=height, length=length)
    graph["47"]["inputs"]["filename_prefix"] = "phase21-native-" + name
    start = time.monotonic()
    prompt_id = request(8188, "/prompt", {"prompt": graph})["prompt_id"]
    deadline = start + 115
    while time.monotonic() < deadline:
        record = request(8188, "/history/" + prompt_id).get(prompt_id)
        if record:
            break
        time.sleep(0.6)
    else:
        raise RuntimeError(name + " timed out")
    video = record.get("outputs", {}).get("47", {}).get("images", [])
    if not video:
        video = next(iter(record.get("outputs", {}).get("47", {}).values()), [])
    if not video:
        return {"name": name, "passed": False, "status": record.get("status", {}).get("status_str")}
    path = root / "output" / video[0]["filename"]
    with av.open(str(path)) as clip:
        stream = clip.streams.video[0]
        frames = sum(1 for frame in clip.decode(video=0) if (frame.width, frame.height) == (width, height))
        fps = float(stream.average_rate)
    return {"name": name, "width": width, "height": height, "frames": frames, "fps": fps,
            "seconds": round(time.monotonic() - start, 3), "bytes": path.stat().st_size,
            "passed": frames == length and fps == 24}


results = []
for case in [
    ("vertical-i2v", 480, 832, 49, source.name, 16),
    ("vertical-t2v", 480, 832, 49, None, 20),
    ("portrait-t2v", 672, 896, 49, None, 20),
    ("portrait-i2v", 672, 896, 49, source.name, 16),
    ("vertical-long-i2v", 480, 832, 81, source.name, 16),
    ("vertical-long-t2v", 480, 832, 81, None, 20),
]:
    results.append(generate(*case))
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({"native": results, **measurements()}))
