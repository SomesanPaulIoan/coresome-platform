"""Verify the managed Wan queue and signed-image GPU workload on Blackwell."""

import base64
import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
import uuid
from pathlib import Path

import av


SERVER = """
import application_server as app
from creator_capabilities import A14B_BLACKWELL

app.APP_PORT = 8901
app._application_config = lambda: {"creator_studio": True, "creator_model": A14B_BLACKWELL[GPU_COUNT]}
app.main()
"""
STATE = Path("/workspace/.coresome-creator")


def request(path, body=None, *, decode=True):
    data = json.dumps({"request_id": str(uuid.uuid4()), **body}).encode() if body is not None else None
    with urllib.request.urlopen(urllib.request.Request(
        "http://127.0.0.1:8901/" + path, data=data, headers={"Content-Type": "application/json"},
    ), timeout=10) as response:
        return json.load(response) if decode else response.read(32 * 1024**2)


def driver_sample():
    cards = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid,memory.used,temperature.gpu", "--format=csv,noheader,nounits"],
        text=True, timeout=5,
    )
    return {gpu.strip(): (int(memory), int(temperature))
            for gpu, memory, temperature in (row.split(",") for row in cards.splitlines())}


def wait_until(test, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if result := test():
            return result
        time.sleep(1)
    raise RuntimeError("The managed Wan check exceeded its deadline.")


def check_jobs(server, root):
    def ready():
        if server.poll() is not None:
            raise RuntimeError("The managed candidate server exited.")
        try:
            meta = request("api/meta")
        except OSError:
            return None
        native = meta.get("creator_studio", {}).get("native_sizes")
        return meta["upstream_healthy"] and native == [{"size": [832, 480], "frames": [49]}]

    wait_until(ready, 90)
    visible = driver_sample()
    if len(visible) != GPU_COUNT or max(temperature for _, temperature in visible.values()) >= 82:
        raise RuntimeError("The GPU count or temperature is outside the qualification boundary.")
    canvas = {"aspect": "16:9"}
    project = request("api/creator/projects/save", {
        "title": "Amber lighthouse", "instruction": PROMPT, "canvas": canvas, "target_duration": 15,
        "scenes": [{"id": str(uuid.uuid4()), "title": "Approach", "prompt": PROMPT, "length": 49}],
    })
    if len(project.get("scenes", [])) != 1:
        raise RuntimeError("The project did not persist its scene.")

    def submit(title):
        return request("api/creator/jobs", {"title": title, "prompt": PROMPT, "negative_prompt": NEGATIVE,
                                            **canvas, "length": 49, "seed": SEED})["id"]

    cancelled = submit("Cancellation check")
    children = Path(f"/proc/{server.pid}/task")

    def launched_worker():
        for task in children.iterdir():
            try:
                child_ids = (task / "children").read_text().split()
                for child in child_ids:
                    command = (Path("/proc") / child / "cmdline").read_bytes()
                    if b"creator_a14b.py" in command and cancelled.encode() in command:
                        return child
            except FileNotFoundError:
                continue
        return None

    pid = wait_until(launched_worker, 45)
    followup = submit("Amber lighthouse")
    request(f"api/creator/jobs/{cancelled}/cancel", {})
    wait_until(lambda: request(f"api/creator/jobs/{cancelled}")["state"] == "cancelled", 45)
    if (Path("/proc") / pid).exists():
        raise RuntimeError("The cancelled worker remained alive after queue release.")

    peaks = driver_sample()

    def complete():
        for gpu, sample in driver_sample().items():
            peaks[gpu] = tuple(map(max, zip(peaks[gpu], sample)))
        if max(temperature for _, temperature in peaks.values()) >= 82:
            raise RuntimeError("A GPU reached the temperature safety limit.")
        status = request(f"api/creator/jobs/{followup}")
        if status["state"] in {"cancelled", "failed"}:
            raise RuntimeError(status.get("error") or status["state"])
        return status if status["state"] == "completed" else None

    job = wait_until(complete, 850)
    output = job["output"]
    output_path = root / "sample.mp4"
    payload = request(output["url"], decode=False)
    output_path.write_bytes(payload)
    with av.open(str(output_path)) as container:
        channel = container.streams.video[0]
        timestamps = [frame.pts for frame in container.decode(channel)]
        if (len(timestamps) != 49 or channel.average_rate != 16
                or (channel.width, channel.height) != (832, 468)
                or any(a >= b for a, b in zip(timestamps, timestamps[1:]))):
            raise RuntimeError("Full MP4 decoding did not reproduce the requested media contract.")
    for key in ("start_frame_url", "last_frame_url"):
        if not request(output[key], decode=False).startswith(b"\x89PNG\r\n\x1a\n"):
            raise RuntimeError("The frame preview could not be downloaded.")
    report_file = next(STATE.rglob(f"{followup}/runtime.json"))
    report = json.loads(report_file.read_text())
    return {
        "visible_gpu_ids": list(visible),
        "native_width": 832, "native_height": 480, "native_frames": 49, "native_fps": 16,
        "steps": 20, "seed": SEED, "runtime": report,
        "elapsed_seconds": round(job["finished_at"] - job["started_at"], 3),
        "driver_peak_mib_and_celsius": list(peaks.values()),
        "sha256": hashlib.sha256(payload).hexdigest(),
        "artifact": base64.b64encode(payload).decode("ascii"),
        "creator_routes": True, "cancelled_worker_reaped": True, "export_full_decode": True,
        "frame_previews": True,
    }


def main():
    with tempfile.TemporaryDirectory(prefix="wan-managed-", dir="/workspace") as temporary:
        root = Path(temporary)
        for name, content in MODULES.items():
            (root / f"{name}.py").write_text(content)
        with subprocess.Popen(
            [sys.executable, "-B", "-c", f"GPU_COUNT = {GPU_COUNT}\n" + SERVER],
            cwd=root, stdout=subprocess.DEVNULL, start_new_session=True, env={
                **os.environ, "CORESOME_APPLICATION_KIND": "comfyui", "CORESOME_COMFY_PROFILE": "video",
                "CORESOME_UPSTREAM_PORT": "8188", "CORESOME_SELECTED_MODEL_ID": "comfyui-video-wan22-t2v-a14b-fp8",
            },
        ) as server:
            try:
                result = check_jobs(server, root)
            finally:
                try:
                    os.killpg(server.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    os.killpg(server.pid, signal.SIGKILL)
                    server.wait()
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps(result))


main()
