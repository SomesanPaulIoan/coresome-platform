"""Remote payload for the actual Creator Studio HTTP and media acceptance."""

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

import av
from PIL import Image, ImageDraw

# CREATIVE_MONITOR

root = Path("/workspace")
package = root / ".phase21-candidate"
package.mkdir(mode=0o700)
for name, source in CANDIDATE.items():
    (package / name).write_text(source)
def start_server():
    return subprocess.Popen(
        ["/usr/bin/python3", "-c", "import application_server as app; app.APP_PORT=8901; app.main()"],
        cwd=package, stdout=subprocess.DEVNULL,
        env={**os.environ, "CORESOME_APPLICATION_KIND": "comfyui", "CORESOME_COMFY_PROFILE": "video",
             "CORESOME_SELECTED_MODEL_ID": "comfyui-video-wan22-ti2v-5b"},
    )


server = start_server()
BASE = "http://127.0.0.1:8901"
PREFIX = "/api/creator/"


def request(path, body=None, raw=None, expected=None):
    data = json.dumps(body).encode() if body is not None else raw
    headers = {"Content-Type": "application/json" if raw is None else "image/png"}
    try:
        req = urllib.request.Request(BASE + path, data=data, headers=headers)
        with urllib.request.urlopen(req, timeout=30) as response:
            payload = response.read()
            if "json" in response.headers["Content-Type"]:
                return json.loads(payload)
            return payload
    except urllib.error.HTTPError as error:
        if error.code == expected:
            return error.code
        raise RuntimeError(f"Creator request failed with {error.code}: {error.read().decode()[:200]}") from error


def post(route, body):
    return request(PREFIX + route, {"request_id": str(uuid.uuid4()), **body})


def job(job_id):
    return request(PREFIX + "jobs/" + job_id)


def wait_job(job_id, expected="completed"):
    deadline = time.monotonic() + 210
    states = []
    while time.monotonic() < deadline:
        record = job(job_id)
        state = record["state"]
        if not states or states[-1] != state:
            states.append(state)
        if state in ("completed", "failed", "cancelled"):
            if state != expected:
                raise RuntimeError(f"Unexpected {state} ({states}): {record.get('error')}")
            return record, states
        time.sleep(0.35)
    raise RuntimeError(f"Job timed out ({states})")


try:
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise RuntimeError("The candidate program exited during startup.")
        try:
            meta = request("/api/meta")
            if meta.get("creator_studio") and meta["upstream_healthy"] and any(
                row["id"] == "wan22-ti2v-5b" and row["state"] == "ready" for row in meta["models"]
            ):
                break
        except (RuntimeError, OSError):
            pass
        time.sleep(1)
    else:
        raise RuntimeError("Candidate did not become ready.")

    image = Image.new("RGB", (480, 832))
    draw = ImageDraw.Draw(image)
    for y in range(832):
        u = y / 832
        draw.line((0, y, 480, y), fill=(int(13+115*u), int(34+50*u), int(59+21*u)))
    draw.ellipse((111, 178, 369, 436), fill="#f2bc8e")
    draw.polygon([(0,624),(94,432),(194,610),(234,534),(291,623),(365,508),(480,657),(480,832),(0,832)], fill="#234457")
    draw.polygon([(0,724),(90,655),(173,689),(235,718),(350,696),(480,714),(480,832),(0,832)], fill="#142e3e")
    draw.polygon([(251,664),(258,664),(222,832),(168,832)],fill="#53717b")
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    reference = request(PREFIX + "references/upload", raw=stream.getvalue())
    assert request("/" + reference["url"]).startswith(b"\x89PNG")
    assert request(PREFIX + "references/upload", raw=b"not an image", expected=400) == 400
    assert request(PREFIX + f"media/{uuid.uuid4()}/reference", expected=404) == 404

    prompts = [
        "A slow forward glide over a stylized alpine river toward layered dark teal mountains at amber sunrise, paper-cut relief textures, wisps of mist, silent natural movement.",
        "Continue the same slow forward glide over the river. The golden sun stays centered as fine mist slides sideways past the closest deep teal mountains.",
        "The camera continues forward and gently rises. The river bends toward the center in the same blue-green mountain valley and the orange dawn warms the far ridge.",
    ]
    scenes = []
    for index, prompt in enumerate(prompts):
        scenes.append({
            "id": str(uuid.uuid4()), "title": ("Approach", "Drift", "Rise")[index], "visual_prompt": prompt,
            "reference_strategy": "upload" if index == 0 else "previous_frame",
            "reference": reference["id"] if index == 0 else None, "length": (49, 49, 81)[index],
        })
    project = post("projects/save", {
        "title": "Amber river", "canvas": {"aspect": "9:16", "length": 49}, "scenes": scenes,
    })
    generation = {"id": project["id"], "version": project["version"], "request_id": str(uuid.uuid4())}
    batch = request(PREFIX + "projects/generate", generation)
    assert request(PREFIX + "projects/generate", generation) == batch
    job_ids = batch["jobs"]
    initial = request(PREFIX + "queue")
    assert [row["id"] for row in sorted(initial["jobs"], key=lambda row: row["created_at"])
            if row["state"] in ("queued", "preparing", "generating")] == job_ids
    cancel = post("jobs", {"aspect": "custom", "width": 672, "height": 896, "length": 49,
                           "prompt": "Glowing amber lantern, high above the dark teal mountain river", "seed": 721})
    assert post("jobs/" + cancel["id"] + "/cancel", {})["state"] == "cancelled"
    retry = post("jobs/" + cancel["id"] + "/retry", {})
    assert retry["id"] != cancel["id"]

    clips = []
    for index, clip_id in enumerate(job_ids):
        clip, states = wait_job(clip_id)
        assert clip["output"]["frames"] == scenes[index]["length"]
        assert (clip["output"]["width"], clip["output"]["height"]) == (468, 832)
        if index:
            previous = job_ids[index - 1]
            assert clip["settings"]["continue_from"] == previous
            staging = root / ".coresome-creator" / "staging"
            assert (staging / previous / "last-frame.png").read_bytes() == (staging / clip_id / "reference.png").read_bytes()
        clips.append({"output": clip["output"], "seconds": clip["finished_at"] - clip["started_at"], "states_seen": states})
    portrait, portrait_states = wait_job(retry["id"])
    assert (portrait["output"]["width"], portrait["output"]["height"]) == (672, 896)
    project = request(PREFIX + "projects/" + project["id"])
    assert all(not scene["stale"] for scene in project["scenes"])
    assembly = post("projects/assemble", {"id": project["id"], "version": project["version"]})
    final, assembly_states = wait_job(assembly["id"])
    assert final["output"]["frames"] == sum(scene["length"] for scene in scenes)
    assert final["settings"]["clips"] == job_ids

    paths = {name: record["output"]["url"] for name, record in
             (("vertical.mp4", clips[0]), ("connected.mp4", final))}
    demo = {name: base64.b64encode(request("/" + path)).decode() for name, path in paths.items()}
    for name, clip in (("continuity.jpg", job(job_ids[0])), ("portrait.jpg", portrait)):
        image = Image.open(io.BytesIO(request("/" + clip["output"]["last_frame_url"])))
        demo[name] = preview(image)
    output_dir = root / "ComfyUI" / "output" / "creator-studio"
    saved = [root / ".coresome-creator" / "studio.sqlite3", *output_dir.glob("*.mp4")]
    storage = sum(path.stat().st_size for path in (root / ".coresome-creator").rglob("*") if path.is_file())
    storage += sum(path.stat().st_size for path in output_dir.glob("*.mp4"))

    # Restart the candidate bridge and reconnect with the same project ID.
    server.terminate()
    server.wait(timeout=10)
    server = start_server()
    time.sleep(2)
    assert request(PREFIX + "projects/" + project["id"])["assembly"]["output"] == final["output"]
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
        "clips": clips, "portrait": {"output": portrait["output"], "states_seen": portrait_states,
                                    "seconds": portrait["finished_at"] - portrait["started_at"]},
        "assembly": {"output": final["output"], "states_seen": assembly_states,
                     "seconds": final["finished_at"] - final["started_at"]},
        "queue_order_and_idempotency": True, "cancel_and_retry": True, "reconnected": True,
        "decoded_reference_and_rejected_invalid": True, "consecutive_native_frames_verified": 2,
        "workspace_bytes_used": storage, "output_hashes": {path.name: hashlib.sha256(path.read_bytes()).hexdigest() for path in saved},
        "demo_files": demo, **measurements(),
    }))
finally:
    server.terminate()
    server.wait(timeout=15)
