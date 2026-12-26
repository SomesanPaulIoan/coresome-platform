"""Verify Creator Studio image upload, previous-frame continuation and MP4 export."""

import base64
import hashlib
import io
import json
import subprocess
import time
import urllib.request
import uuid

import av
from PIL import Image, ImageDraw


def request(path, body=None):
    headers = {"Content-Type": "application/json"}
    if isinstance(body, bytes):
        data = body
        headers["Content-Type"] = "image/png"
    elif body is not None:
        data = json.dumps({**body, "request_id": str(uuid.uuid4())}).encode()
    else:
        data = None
    with urllib.request.urlopen(urllib.request.Request(
        "http://127.0.0.1:8899" + path, data=data, headers=headers,
    ), timeout=20) as result:
        return json.load(result) if result.headers.get_content_type() == "application/json" else result.read()


def wait_job(job_id, timeout=360):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = request("/api/creator/jobs/" + job_id)
        if job["state"] == "completed":
            return job
        if job["state"] in {"failed", "cancelled"}:
            raise RuntimeError(job.get("error", "Image-to-video did not complete."))
        time.sleep(1)
    raise TimeoutError("The image-to-video job exceeded its acceptance deadline.")


meta = request("/api/meta")
assert meta["upstream_healthy"] and meta["selected_model_id"] == "wan22-i2v-a14b-fp8"
assert meta["creator_studio"]["image_required"] and meta["creator_studio"]["local_storyboard"]
assert meta["workflows"] == ["image_to_video"]
seed_image = Image.new("RGB", (480, 832), "#21364d")
draw = ImageDraw.Draw(seed_image)
draw.polygon([(0, 832), (117, 236), (224, 832), (480, 832)], fill="#263741")
draw.regular_polygon((240, 396, 68), 6, fill="#ecaf4f")
with io.BytesIO() as data:
    seed_image.save(data, format="PNG")
    asset = request("/api/creator/references/upload", data.getvalue())
    source_sha = hashlib.sha256(data.getvalue()).hexdigest()
preview = request("/" + asset["url"])
with Image.open(io.BytesIO(preview)) as image:
    assert image.size == seed_image.size
prompt = "A silent stop-motion miniature of an amber hexagonal lantern over a blue diorama."
project = request("/api/creator/projects/save", {
    "canvas": {"aspect": "9:16"}, "title": "Lantern passage", "visual_guide": "Keep the amber lantern and deep blue palette.",
    "scenes": [
        {"id": str(uuid.uuid4()), "title": "Rising lantern", "visual_prompt": prompt + " The camera rises slowly.",
         "length": 49, "reference_strategy": "upload", "reference": asset["id"]},
        {"id": str(uuid.uuid4()), "title": "Into the mist", "visual_prompt": prompt + " The lantern moves through mist.",
         "length": 49, "reference_strategy": "previous_frame"},
    ],
})
generation = request("/api/creator/projects/generate", {"id": project["id"], "version": project["version"]})
first, second = [wait_job(job_id) for job_id in generation["jobs"]]
assert second["settings"]["continue_from"] == first["id"]
last = request("/" + first["output"]["last_frame_url"])
prepared = request(f"/api/creator/media/{second['id']}/prepared")
with Image.open(io.BytesIO(last)) as original, Image.open(io.BytesIO(prepared)) as transferred:
    assert original.size == transferred.size == (480, 832)
    reference_sha = hashlib.sha256(original.tobytes()).hexdigest()
    assert reference_sha == hashlib.sha256(transferred.tobytes()).hexdigest()
stored = request("/api/creator/projects/" + project["id"])
assembled = request("/api/creator/projects/assemble", {"id": stored["id"], "version": stored["version"]})
final = wait_job(assembled["id"], timeout=45)
output = final["output"]
payload = request("/" + output["url"])
with av.open(io.BytesIO(payload)) as video:
    frames = list(video.decode(video=0))
    assert video.streams.video[0].average_rate == 16
assert len(frames) == 98 and {(frame.width, frame.height) for frame in frames} == {(468, 832)}
runtime_root = "/workspace/.coresome-creator/staging"
results = []
for job in (first, second):
    with open(f"{runtime_root}/{job['id']}/runtime.json", encoding="utf-8") as file:
        record = json.load(file)
    record["elapsed_job_seconds"] = round(job["finished_at"] - job["started_at"], 3)
    results.append(record)
metrics = {
    "reference_uploaded": True, "reference_sha256": source_sha, "continued_final_frame_sha256": reference_sha,
    "fully_decoded_frames": len(frames), "output": output, "output_sha256": hashlib.sha256(payload).hexdigest(),
    "clips": results, "peak_container_memory_bytes": int(open("/sys/fs/cgroup/memory.peak").read()),
    "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True).split(),
    "files": {"wan-i2v-managed-vertical.mp4": base64.b64encode(payload).decode()},
}
print("CORESOME_QUALIFICATION_JSON=" + json.dumps(metrics))
