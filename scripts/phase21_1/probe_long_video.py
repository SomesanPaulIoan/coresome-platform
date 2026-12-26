"""Remote payload for one scheduler-owned vertical production qualification."""

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
import uuid
from pathlib import Path

import av
sys.path.insert(0, "/run/coresome")
from creator_media import encode_mp4

# CREATIVE_MONITOR

base = "http://127.0.0.1:8899/api/creator/"
room = Path("/workspace")
directory = room / "ComfyUI" / "output" / "creator-studio"
staging = room / ".coresome-creator" / "staging"


def request(route, payload=None):
    if payload is not None:
        payload = json.dumps({**payload, "request_id": str(uuid.uuid4())}).encode()
    req = urllib.request.Request(base + route, payload, {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)


def wait(job_id, timeout=160):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        job = request(f"jobs/{job_id}")
        if job["state"] == "completed":
            return job
        if job["state"] in {"cancelled", "failed"}:
            raise RuntimeError(job.get("error") or job["state"])
        time.sleep(2)
    raise RuntimeError("The clip did not finish in its qualification window.")


beats = [
    "establishes a broad view above the still lagoon",
    "moves toward a low basalt arch",
    "drifts along the left edge of the basalt arch",
    "descends close to the calm surface",
    "passes under the first dark arch",
    "emerges and centers a distant amber lantern",
    "tracks the amber lantern from behind",
    "reveals a corridor of patterned rocks",
    "gently glides between two columns",
    "crosses into a misty open pool",
    "tracks the same lantern as it turns to the right",
    "follows the lagoon shoreline",
    "passes near small silver ripples",
    "rises past a low row of reeds",
    "looks forward toward a narrow inlet",
    "slowly approaches the far shore",
    "gently arcs inward beneath soft clouds",
    "reveals a last reflection of the amber glow",
    "settles into a wide still view of the lagoon",
]
lengths = [81, 81, 81, 81, 49, 81, 81, 81, 49, 49] + [81] * 9
scenes = [{
    "id": str(uuid.uuid4()), "title": f"Lagoon shot {index + 1}",
    "visual_prompt": f"A silent cut-paper miniature in a moonlit teal basalt lagoon. The camera {beat}. "
                     "Keep a single floating hexagonal amber lantern, silver mist, layered slate rocks and calm water.",
    "continuity": "Same golden lantern, teal lagoon, charcoal rocks and silver mist. No new subjects.",
    "reference_strategy": "previous_frame" if index else "none", "length": lengths[index],
} for index, beat in enumerate(beats)]
settings = request("projects/save", {
    "title": "Lantern over a basalt lagoon", "canvas": {"aspect": "9:16", "length": 81}, "scenes": scenes,
})
project = {"id": settings["id"], "version": settings["version"]}
started = time.monotonic()
batch = request("projects/generate", project)
jobs = [wait(job_id) for job_id in batch["jobs"]]
assert len(jobs) == len(scenes)
for index, job in enumerate(jobs):
    assert job["output"]["frames"] == lengths[index]
    assert (job["output"]["width"], job["output"]["height"]) == (468, 832)
    if index:
        previous = jobs[index - 1]["id"]
        assert job["settings"]["continue_from"] == previous
        assert (staging / previous / "last-frame.png").read_bytes() == (
            staging / job["id"] / "reference.png").read_bytes()
inference_wall = time.monotonic() - started
project["version"] = request(f"projects/{project['id']}")["version"]
full = wait(request("projects/assemble", project)["id"])
assert full["settings"]["clips"] == batch["jobs"]
clips = [directory / job["output"]["filename"] for job in jobs]
outputs = []
for target, count in [(15, 5), (30, 10), (60, 19)]:
    path = directory / f"vertical-{target}s.mp4"
    elapsed = time.monotonic()
    if target == 60:
        source = directory / full["output"]["filename"]
        path.write_bytes(source.read_bytes())
        result = {key: full["output"][key] for key in
                  ("width", "height", "frames", "fps", "duration_seconds", "bytes", "codec")}
        encoding = full["finished_at"] - full["started_at"]
    else:
        sources = [(clip, (468, 832), length, 24) for clip, length in zip(clips[:count], lengths)]
        result = encode_mp4(sources, path, (468, 832), 24, lambda: None)
        encoding = time.monotonic() - elapsed
    with av.open(str(path)) as container:
        result["decoded_frames"] = sum(1 for _ in container.decode(video=0))
    assert result["decoded_frames"] == sum(lengths[:count])
    outputs.append({
        "target_seconds": target, "scene_count": count, "encoding_seconds": encoding,
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), **result,
    })
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "outputs": outputs, "native_fps": 24, "connected_handoffs_verified": 18,
    "generation_wall_seconds": inference_wall,
    "scene_wall_seconds": [job["finished_at"] - job["started_at"] for job in jobs],
    "workspace_bytes_used": sum(path.stat().st_size for root in (directory, staging)
                                for path in root.rglob("*") if path.is_file()),
    "demo_files": {f"vertical-{target}s.mp4": base64.b64encode(
        (directory / f"vertical-{target}s.mp4").read_bytes()).decode() for target in (15, 30, 60)},
    **measurements(),
}))
