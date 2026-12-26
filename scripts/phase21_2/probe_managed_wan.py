"""Exercise the actual guided application in an internal four-GPU allocation."""

import base64
import hashlib
import json
import subprocess
import threading
import time
import urllib.request
import uuid
from pathlib import Path

import av


def request(path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        "http://127.0.0.1:8899" + path, data=data,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=10) as response:
        if response.headers.get_content_type() == "application/json":
            return json.load(response)
        return response.read()


def wait(job_id, state, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = request("/api/creator/jobs/" + job_id)
        if job["state"] == state:
            return job
        if job["state"] in {"completed", "failed", "cancelled"}:
            raise RuntimeError(f"Unexpected job result {job['state']}: {job.get('error', '')}")
        time.sleep(0.5)
    raise TimeoutError(f"Creator Studio did not reach {state}.")


def samples():
    command = ["nvidia-smi", "--query-gpu=uuid,memory.used,utilization.gpu,temperature.gpu",
               "--format=csv,noheader,nounits"]
    for row in subprocess.check_output(command, text=True, timeout=5).splitlines():
        gpu, memory, utilization, temperature = row.split(",")
        yield gpu, tuple(map(int, (memory, utilization, temperature)))


def main():
    meta = request("/api/meta")
    assert meta["upstream_healthy"] and meta["selected_model_id"] == "wan22-t2v-a14b-fp8"
    assert meta["models"][0]["state"] == "ready" and meta["models"][0]["source"] == "shared-cache"
    assert meta["creator_studio"]["image_conditioning"] is False
    assert meta["workflows"] == ["text_to_video"]
    prompt = (
        "An original silent stop-motion miniature. A single amber hexagonal lantern floats slowly "
        "above a moonlit teal basalt lagoon. Soft silver mist drifts left. The camera glides forward "
        "just above the water toward a dark arch, holding the lantern in frame."
    )

    def submit():
        body = {"request_id": str(uuid.uuid4()), "prompt": prompt, "aspect": "custom", "seed": 27101,
                "negative_prompt": "blur, clutter, distorted shapes, text, watermark"}
        job = request("/api/creator/jobs", body)
        assert job["id"] == request("/api/creator/jobs", body)["id"]
        return job["id"]

    done = threading.Event()
    peaks = dict(samples())
    abort = threading.Event()

    def monitor():
        while not done.is_set():
            for gpu, measured in samples():
                peaks[gpu] = tuple(map(max, zip(peaks[gpu], measured)))
                if measured[2] >= 82:
                    abort.set()
            done.wait(1)

    thread = threading.Thread(target=monitor, daemon=True)
    thread.start()
    pending = None
    try:
        active = submit()
        wait(active, "generating", 30)
        request("/api/creator/jobs/" + active + "/cancel", {})
        cancelled = wait(active, "cancelled", 30)
        pending = submit()
        deadline = time.monotonic() + 390
        while not abort.is_set() and time.monotonic() < deadline:
            try:
                complete = wait(pending, "completed", 2)
                break
            except TimeoutError:
                pass
        else:
            raise RuntimeError("Managed generation hit its thermal or elapsed-time limit.")
        assert cancelled["finished_at"] <= complete["started_at"]
        output = complete["output"]
        assert (output["width"], output["height"], output["frames"], output["fps"]) == (832, 480, 49, 16)
        assert "last_frame_url" not in output
        path = "/" + output["url"]
        payload = request(path)
        assert request(path, headers={"Range": "bytes=0-31"}) == payload[:32]
        assert len(payload) == output["bytes"] and payload[4:8] == b"ftyp"
        with av.open(str(Path("/workspace/ComfyUI/output/creator-studio") / output["filename"])) as video:
            assert video.streams.video[0].average_rate == 16
            decoded = sum(1 for _ in video.decode(video=0))
        assert decoded == 49
        report = Path("/workspace/.coresome-creator/staging", pending, "runtime.json")
        result = {
            "runtime": json.loads(report.read_text()), "capability": meta["creator_studio"],
            "output": output, "output_sha256": hashlib.sha256(payload).hexdigest(),
            "full_decode_frames": decoded, "visible_gpu_ids": list(peaks),
            "driver_peaks_by_visible_order": list(peaks.values()),
            "peak_container_memory_bytes": int(Path("/sys/fs/cgroup/memory.peak").read_text()),
            "elapsed_job_seconds": round(complete["finished_at"] - complete["started_at"], 3),
            "cancelled_before_next_started": True, "range_playback": True,
            "artifact_base64": base64.b64encode(payload).decode(),
        }
        print("CORESOME_QUALIFICATION_JSON=" + json.dumps(result))
    finally:
        done.set()
        thread.join(timeout=6)
        if pending and abort.is_set():
            request("/api/creator/jobs/" + pending + "/cancel", {})


main()
