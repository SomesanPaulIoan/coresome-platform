"""Verify that the managed video instance plans, edits and renders a scene locally."""

import json
import subprocess
import time
import urllib.request
import uuid


def request(path, body=None, timeout=15):
    payload = json.dumps({**body, "request_id": body.get("request_id") or str(uuid.uuid4())}).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(
        "http://127.0.0.1:8899" + path, data=payload, headers={"Content-Type": "application/json"},
    ), timeout=timeout) as response:
        return json.load(response)


meta = request("/api/meta")
assert meta["upstream_healthy"] and meta["creator_studio"]["local_storyboard"]
prefix = "/api/creator/"
prompt = ("A clay courier in a yellow raincoat cycles through an empty cobalt-blue market at dawn, "
          "delivers a glowing glass seed to a greenhouse keeper, and watches a tiny plant emerge.")
canvas = {"aspect": "9:16"}
plan_request = {"prompt": prompt, "canvas": canvas, "lengths": [49, 49, 49], "request_id": str(uuid.uuid4())}
started = time.monotonic()
plan = request(prefix + "storyboard/generate", plan_request, timeout=220)
elapsed = round(time.monotonic() - started, 3)
assert plan == request(prefix + "storyboard/generate", plan_request, timeout=3)
assert len(plan["scenes"]) == 3 and not request(prefix + "queue")["jobs"]
scenes = [dict(shot, id=str(uuid.uuid4()), length=49) for shot in plan["scenes"]]
scenes[0], scenes[1] = scenes[1], scenes[0]
scenes[0]["visual_prompt"] += " The camera holds on an amber street sign."
for index, scene in enumerate(scenes):
    scene["reference_strategy"] = "previous_frame" if index else "none"
guide = "Clay stop-motion, cobalt market at sunrise, a bright yellow raincoat and amber highlights."
project = request(prefix + "projects/save", {
    "canvas": canvas, "title": "The glass seed", "instruction": prompt, "visual_guide": guide, "scenes": scenes,
})
stored = request(prefix + "projects/" + project["id"])
assert stored["scenes"][0]["id"] == scenes[0]["id"] and stored["scenes"][0]["visual_prompt"].endswith("sign.")
assert stored["visual_guide"] == guide
queued = request(prefix + "projects/generate", {"id": project["id"], "version": project["version"], "scene_id": scenes[0]["id"]})
job_id, = queued["jobs"]
deadline = time.monotonic() + 180
while time.monotonic() < deadline:
    job = request(prefix + "jobs/" + job_id)
    if job["state"] == "completed":
        break
    if job["state"] in {"failed", "cancelled"}:
        raise RuntimeError(job.get("error", "Video production failed after storyboarding."))
    time.sleep(1)
else:
    raise TimeoutError("Video production did not complete after storyboarding.")
assert guide in job["settings"]["prompt"]
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "local_cpu_storyboard": True, "scene_count": len(scenes), "storyboard_seconds": elapsed,
    "scene_reordered_and_edited": True, "visual_guide_persisted": True, "scene_rendered": job["output"],
    "peak_container_memory_bytes": int(open("/sys/fs/cgroup/memory.peak").read()),
    "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True).split(),
}))
