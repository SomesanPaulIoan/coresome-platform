"""Remote verification of the deployed bridge, scoped cancellation and MP4 export."""

import hashlib
import json
import os
import subprocess
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

# CREATIVE_MONITOR

base = "http://127.0.0.1:8899"


def request(path, body=None, timeout=10):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    req = urllib.request.Request(base + path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = response.read()
            return json.loads(payload) if "json" in response.headers["Content-Type"] else payload
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Creator HTTP {error.code}: {error.read().decode()[:250]}") from error


deadline = time.monotonic() + 120
while time.monotonic() < deadline:
    try:
        meta = request("/api/meta", timeout=5)
        if meta["upstream_healthy"] and meta.get("creator_studio"):
            break
    except OSError:
        pass
    time.sleep(1)
else:
    raise RuntimeError("The host agent did not enable the exact qualified Creator Studio runtime.")

config = json.loads(Path("/run/coresome/application.json").read_text())
assert config["creator_studio"] is True
assert any(row["size"] == [672, 896] for row in meta["creator_studio"]["native_sizes"])


def submit(prompt, *, aspect, length):
    return request("/api/creator/jobs", {
        "request_id": str(uuid.uuid4()), "prompt": prompt, "aspect": aspect, "length": length, "seed": 4152,
    })


def wait(job_id, predicate, seconds):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        job = request("/api/creator/jobs/" + job_id)
        if predicate(job):
            return job
        if job["state"] == "failed":
            raise RuntimeError(job.get("error", "Creator job failed."))
        time.sleep(0.35)
    raise RuntimeError("Creator job did not reach its expected state.")


running = submit("Long tracking shot over an amber alpine lake", aspect="9:16", length=81)
next_job = submit("An amber beacon lights up above a dark alpine lake", aspect="9:16", length=49)
active = wait(running["id"], lambda row: row["state"] == "generating" and bool(row.get("progress")), 100)
assert request("/api/creator/jobs/" + next_job["id"])["state"] == "queued"
request("/api/creator/jobs/" + running["id"] + "/cancel", {})
cancelled = wait(running["id"], lambda row: row["state"] == "cancelled", 90)
finished = wait(next_job["id"], lambda row: row["state"] == "completed", 150)
assert cancelled["finished_at"] <= finished["started_at"]
output = finished["output"]
assert (output["width"], output["height"], output["frames"], output["fps"]) == (468, 832, 49, 24)
payload = request("/" + output["url"])
assert len(payload) == output["bytes"] and payload[4:8] == b"ftyp"
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "agent_scoped_activation": True, "actual_progress": active["progress"],
    "running_job_cancelled_before_next_started": True, "output": output,
    "output_sha256": hashlib.sha256(payload).hexdigest(),
    "job_seconds": round(finished["finished_at"] - finished["started_at"], 3),
    **measurements(),
}))
