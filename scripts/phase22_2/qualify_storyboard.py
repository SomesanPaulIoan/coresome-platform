#!/usr/bin/env python3
"""Check the local CPU planner on disposable, exact Creator Studio allocations."""

import argparse
import base64
import hashlib
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps, creator_storyboard_cpu, creator_wan_i2v
from tools.live_qualification import ControlBridge, qualify_case, request_ok


PROBE = r"""
import base64
import hashlib
import json
import subprocess
import time
import urllib.request
import uuid
from pathlib import Path


def request(path, body=None, timeout=20):
    headers = {"Content-Type": "application/json"}
    data = json.dumps({"request_id": str(uuid.uuid4()), **body}).encode() if body is not None else None
    try:
        with urllib.request.urlopen(urllib.request.Request(
            "http://127.0.0.1:8899/" + path, data=data, headers=headers,
        ), timeout=timeout) as response:
            return json.load(response) if response.headers.get_content_type() == "application/json" else response.read()
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"{path.split('/')[-1]} returned HTTP {error.code}.") from error


def wait_job(job_id, deadline):
    while time.monotonic() < deadline:
        job = request(PREFIX + "jobs/" + job_id)
        if job["state"] == "completed":
            return job
        if job["state"] in {"failed", "cancelled"}:
            raise RuntimeError("The opening scene did not complete.")
        time.sleep(2)
    raise TimeoutError("The opening scene exceeded its qualification deadline.")


PREFIX = "api/creator/"
meta = request("api/meta")
profile = meta["creator_studio"]
assert profile["local_storyboard"] is True and profile["image_conditioning"] is IMAGE_CONDITIONING
assert profile["fps"] == 16 and any(
    entry["size"] == [832, 480] and 49 in entry["frames"] for entry in profile["native_sizes"]
)
prompt = (
    "A Morning in Paradise. Plan a cinematic drone journey over an original tropical island at sunrise. "
    "Low forward flight over turquoise water with natural gentle ripples toward a crescent white-sand beach, "
    "swimming past coral shallows and climbing just above the palms. Warm peach haze and quiet ocean motion."
)
canvas = {"aspect": "16:9"}
body = {"prompt": prompt, "canvas": canvas, "lengths": [49, 49, 49], "request_id": str(uuid.uuid4())}
start = time.monotonic()
plan = request(PREFIX + "storyboard/generate", body, 220)
seconds = round(time.monotonic() - start, 3)
assert plan == request(PREFIX + "storyboard/generate", body)
assert len(plan["scenes"]) == 3 and not request(PREFIX + "queue")["jobs"]
scenes = [dict(scene, id=str(uuid.uuid4()), length=49) for scene in plan["scenes"]]
scenes[0]["visual_prompt"] += " The camera holds a level horizon."
project = request(PREFIX + "projects/save", {
    "title": "A Morning in Paradise", "instruction": prompt, "canvas": canvas, "scenes": scenes,
})
stored = request(PREFIX + "projects/" + project["id"])
assert stored["scenes"][0]["id"] == scenes[0]["id"]
assert stored["scenes"][0]["visual_prompt"].endswith("level horizon.")
gpu_ids = subprocess.check_output(
    ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True, timeout=15,
).split()
result = {"local_cpu_storyboard": True, "scene_count": 3, "elapsed_s": seconds,
          "source": plan.get("source", "qwen3-0.6b"), "project_edit_persisted": True,
          "idempotent_result": True, "secondary_instance_required": False, "visible_gpu_ids": gpu_ids}
if OPENING:
    queued = request(PREFIX + "projects/generate", {
        "id": stored["id"], "version": stored["version"], "scene_id": stored["scenes"][0]["id"],
        "request_id": str(uuid.uuid4()),
    })
    opening = wait_job(queued["jobs"][0], time.monotonic() + 430)
    artifacts = {"opening.mp4": request(opening["output"]["url"]),
                 "opening-last-frame.png": request(opening["output"]["last_frame_url"])}
    result["opening"] = {"width": opening["output"]["width"], "height": opening["output"]["height"],
                         "frames": opening["output"]["frames"], "fps": opening["output"]["fps"],
                         "generation_seconds": round(opening["finished_at"] - opening["started_at"], 3)}
    runtime = json.loads((Path("/workspace/.coresome-creator/staging") / opening["id"] / "runtime.json").read_text())
    for name in ("model_load_seconds", "denoising_seconds", "native_width", "native_height"):
        if name in runtime:
            result["opening"][name] = runtime[name]
    result["artifact_hashes"] = {name: hashlib.sha256(data).hexdigest() for name, data in artifacts.items()}
    result["artifacts"] = {name: base64.b64encode(data).decode() for name, data in artifacts.items()}
print("CORESOME_QUALIFICATION_JSON=" + json.dumps(result))
"""


def run_qualification(count, opening, i2v):
    ada = count == 4
    rig = "rig2" if ada else "rig3"
    gpu = "NVIDIA GeForce RTX 4090" if ada else "NVIDIA GeForce RTX 5080"
    model = creator_wan_i2v.SCOPE if i2v else caps.A14B_SCOPE
    image = caps.WAN_IMAGE if ada else caps.CLASSIC_CREATIVE_IMAGE
    pins = {"qwen3-0.6b": creator_storyboard_cpu.REVISION}
    if not i2v:
        pins[caps.A14B_CACHE] = caps.WAN_REVISION
    if ada:
        pins["wan2.2-ti2v-5b"] = caps.WAN_REVISION
    else:
        pins[creator_wan_i2v.CACHE] = creator_wan_i2v.REVISION
    script = f"OPENING = {opening!r}\nIMAGE_CONDITIONING = {i2v!r}\n" + PROBE
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        snapshot = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(item for item in snapshot["hosts"] if item["host_id"] == rig)
        cards = [item for item in snapshot["gpus"] if item["host_id"] == rig]
        ready_pins = {item["cache_id"]: item["revision"] for item in host["model_cache"]["entries"] if item["state"] == "ready"}
        if (host["status"] != "ONLINE" or not host["scheduling_enabled"]
                or any(card.get("instance_id") or card.get("orphaned_local_claim") for card in cards)
                or any(ready_pins.get(model) != revision for model, revision in pins.items())):
            raise RuntimeError("The qualified Creator Studio host is busy or the exact model cache is unavailable.")
        with tempfile.TemporaryDirectory(prefix="coresome-storyboard-qualification-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key, key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + caps.WAN_IMAGE,
                image_id=image, registry_digest=caps.WAN_IMAGE, template_id="comfyui-video",
                template_version="phase5s", cuda_version="12.8", suite="phase22-2-storyboard",
                rig=rig, gpu_models=[gpu], gpu_count=count, model_id=model,
                model_cache_ids=list(pins), model_cache_revisions=pins,
                custom_script=script, workload_timeout_s=710 if opening else 250,
            )
        intervals = request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]
        own = [row for row in intervals if row["instance_id"] == result["deployment_id"]]
        result["internal_qualification_compute_seconds"] = sum(row["billable_seconds"] for row in own)
        result["internal_qualification_intervals_closed"] = bool(own) and all(row["stopped_at"] is not None for row in own)
    finally:
        bridge.close()
    if set(result["workload"].pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
        raise RuntimeError("The production Creator Studio allocation saw an incorrect GPU set.")
    for field in ("deployment_id", "gpu_topologies", "host_key_fingerprint", "image_ref", "name", "rig"):
        result.pop(field, None)
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    result["cache_revisions"] = pins
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpu-count", type=int, choices=(4, 5, 6), required=True)
    parser.add_argument("--image-to-video", action="store_true")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--opening-output", type=Path)
    args = parser.parse_args()
    if args.output.exists() or (args.opening_output and args.opening_output.exists()):
        parser.error("Choose new evidence paths.")
    if args.image_to_video and args.gpu_count != 5:
        parser.error("The image-to-video profile requires five RTX 5080s.")
    if args.opening_output and (args.image_to_video or args.gpu_count != 5):
        parser.error("The demonstration opening uses the five-RTX 5080 text-to-video profile.")
    result = run_qualification(args.gpu_count, bool(args.opening_output), args.image_to_video)
    if args.opening_output:
        args.opening_output.mkdir()
        for name, payload in result["workload"].pop("artifacts").items():
            data = base64.b64decode(payload, validate=True)
            if name not in {"opening.mp4", "opening-last-frame.png"} or hashlib.sha256(data).hexdigest() != result["workload"]["artifact_hashes"][name]:
                raise RuntimeError("The opening scene artifact did not pass integrity verification.")
            (args.opening_output / name).write_bytes(data)
    args.output.write_text(json.dumps(result, indent=2) + "\n")


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
