"""Remote acceptance of structured story planning in the existing local Ollama runtime."""

import json
import os
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path

root = Path("/workspace")
package = root / ".phase21-storyboard"
package.mkdir(mode=0o700)
for name, source in CANDIDATE.items():
    (package / name).write_text(source)
bridge_probe = """
import application_server as app
import sys
import time
app.APP_PORT = 8901
call = app._upstream_json

def observed(path, **kwargs):
    started = time.monotonic()
    try:
        status, result = call(path, **kwargs)
    except Exception as error:
        print(type(error).__name__, round(time.monotonic() - started, 2), file=sys.stderr, flush=True)
        raise
    if path == '/api/chat':
        print('Local Ollama request', status, round(time.monotonic() - started, 2),
              file=sys.stderr, flush=True)
    return status, result

app._upstream_json = observed
app.main()
"""
server = subprocess.Popen(
    ["/usr/bin/python3", "-c", bridge_probe],
    cwd=package, stdout=subprocess.DEVNULL,
    env={**os.environ, "CORESOME_APPLICATION_KIND": "ollama", "CORESOME_UPSTREAM_PORT": "11434"},
)


def request(path, body=None, timeout=240):
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Content-Type": "application/json"}
    req = urllib.request.Request("http://127.0.0.1:8901" + path, data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(error.read().decode()[:250]) from error


def gpu_uuids():
    return subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"],
        text=True, timeout=5,
    ).split()


try:
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        try:
            meta = request("/api/meta", timeout=5)
            if meta["upstream_healthy"] and any(
                item["id"] == "qwen2.5-coder:7b" and item["state"] == "ready" for item in meta["models"]
            ):
                break
        except OSError:
            pass
        time.sleep(1)
    else:
        raise RuntimeError("The qualified local Ollama model did not become ready.")
    begin = time.monotonic()
    outline = request("/api/storyboard", {
        "model": "qwen2.5-coder:7b", "count": 3, "durations": [2.0417],
        "prompt": "Three consecutive shots. The same small orange sailboat crosses a calm teal alpine lake "
                  "beneath shadowy pine trees at dawn. The camera approaches, tracks alongside, then rises "
                  "above as the sailboat moves toward amber sunlight. Keep the subject and direction throughout.",
    })
    duration = time.monotonic() - begin
    assert len(outline["scenes"]) == 3
    assert [scene["number"] for scene in outline["scenes"]] == [1, 2, 3]
    assert all(scene["duration_seconds"] == 2.0417 for scene in outline["scenes"])
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
        "model": "qwen2.5-coder:7b", "text_processed_in_local_instance": True,
        "duration_seconds": round(duration, 3), "storyboard": outline, "visible_gpu_ids": gpu_uuids(),
    }))
finally:
    server.terminate()
    server.wait(timeout=15)
