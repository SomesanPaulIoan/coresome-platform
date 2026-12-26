"""Verify the premium image profile from guided submission through PNG download."""

import base64
import hashlib
import io
import json
import subprocess
import time
import urllib.error
import urllib.request

from PIL import Image


def request(path, body=None):
    payload = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(
        "http://127.0.0.1:8899" + path, data=payload, headers={"Content-Type": "application/json"},
    ), timeout=15) as result:
        return json.load(result) if result.headers.get_content_type() == "application/json" else result.read()


meta = request("/api/meta")
assert meta["name"] == "Creator Studio" and meta["selected_model_id"] == "qwen-image-2512-fp8"
assert meta["upstream_healthy"] and meta["models"][0]["state"] == "ready"
assert meta["workflows"] == ["text_to_image"] and meta["models"][0]["resolution"]["fixed_steps"] == 28
body = {
    "workflow": "text_to_image", "model_id": "qwen-image-2512-fp8", "width": 1024, "height": 1024,
    "steps": 28, "seed": 621731,
    "prompt": "Photorealistic studio photograph of a cobalt-blue glass perfume bottle with a brass cap "
              "on wet dark basalt, tiny beads of water on the glass, a soft amber rim light and blue "
              "window reflections. Behind it a minimal paper card printed 'BLUE HOUR' in clean lettering.",
}
try:
    request("/api/generate", {**body, "workflow": "image_to_image"})
    raise AssertionError("The image edit workflow was incorrectly accepted.")
except urllib.error.HTTPError as error:
    assert error.code == 400
job = request("/api/generate", body)
deadline = time.monotonic() + 390
while time.monotonic() < deadline:
    job = request("/api/jobs/" + job["id"])
    if job["state"] == "succeeded":
        break
    if job["state"] == "failed":
        raise RuntimeError(job["error"])
    time.sleep(0.5)
else:
    raise TimeoutError("The premium image job timed out.")
output, = job["outputs"]
payload = request("/" + output["url"])
with Image.open(io.BytesIO(payload)) as decoded:
    decoded.load()
    assert decoded.size == (1024, 1024) and decoded.format == "PNG"
assert hashlib.sha256(payload).hexdigest() == job["metrics"]["sha256"]
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "guided_png_verified": True, "unsupported_workflow_rejected": True, "job": job["metrics"],
    "elapsed_job_seconds": round(job["finished_at"] - job["created_at"], 3),
    "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True).split(),
    "files": {"qwen-image-2512-managed.png": base64.b64encode(payload).decode()},
}))
