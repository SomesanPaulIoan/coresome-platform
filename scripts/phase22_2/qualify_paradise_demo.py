#!/usr/bin/env python3
"""Render A Morning in Paradise on the qualified five-GPU managed I2V offer."""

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
import io
import json
import subprocess
import time
import urllib.request
import uuid
import wave
from pathlib import Path

import av
import numpy as np
from PIL import Image

PREFIX = "api/creator/"
CUTS = (
    "Glide low above the clear lagoon, approaching the tip of a long ivory sandbar.",
    "Move parallel to the sandbar with wave foam on one side and shallow turquoise water on the other.",
    "Continue toward the same shoreline where a row of palms catches the morning light.",
    "Follow the gentle curve of the sandy bay, with warm sunrise reflections at the edge of frame.",
    "Pass above the transparent shoreline and submerged coral, maintaining a steady horizon.",
    "Climb gradually as the palms come closer, keeping the clear lagoon on the left.",
    "Glide just above the palms and reveal the same white-sand crescent beyond them.",
    "Continue forward over the shoreline toward the far end of the tropical bay, with a haze behind the island.",
    "Climb a little higher and settle on a wide view of the island, beach and sunrise over the ocean.",
)
DIRECTION = (
    "A continuous, realistic aerial tracking shot at sunrise over one uninhabited tropical island. "
    "Warm peach dawn, translucent turquoise water, white sand, tropical palms and gentle natural ocean movement. "
    "Maintain forward camera motion, a level horizon, consistent light, and the same island. "
    "No aircraft visible, logos, text, fast cuts or camera roll."
)


def request(path, body=None, timeout=30):
    headers = {"Content-Type": "application/json"}
    if isinstance(body, bytes):
        data = body
        headers["Content-Type"] = "image/png"
    elif body is not None:
        data = json.dumps({**body, "request_id": str(uuid.uuid4())}).encode()
    else:
        data = None
    with urllib.request.urlopen(urllib.request.Request(
        "http://127.0.0.1:8899/" + path, data=data, headers=headers,
    ), timeout=timeout) as response:
        return json.load(response) if response.headers.get_content_type() == "application/json" else response.read()


def wait_job(job_id, max_seconds):
    deadline = time.monotonic() + max_seconds
    while time.monotonic() < deadline:
        job = request(PREFIX + "jobs/" + job_id)
        if job["state"] == "completed":
            return job
        if job["state"] in {"failed", "cancelled"}:
            raise RuntimeError(f"The managed Creator Studio {job['kind']} job did not complete.")
        time.sleep(2)
    raise TimeoutError("The managed export exceeded its per-job time limit.")


def pixel_digest(png):
    with Image.open(io.BytesIO(png)) as image:
        assert image.size == (832, 480)
        return hashlib.sha256(image.convert("RGB").tobytes()).hexdigest()


def original_surf(path):
    # Summed low-pass random signals approximate wind and surf without music.
    rate = 44100
    seconds = 29
    rng = np.random.default_rng(20261227)
    timeline = np.arange(rate * seconds) / rate
    peaks = [(2.8, 0.9), (8.3, 1.3), (14.2, 1.6), (19.9, 1.4), (25.5, 1.1)]
    swell = sum(np.exp(-0.5 * ((timeline - center) / width) ** 2) for center, width in peaks)
    waves = np.zeros(timeline.size, dtype=np.float64)
    for count, strength in ((4000, 0.13), (16800, 0.07), (180000, 0.02)):
        waves += strength * np.interp(timeline, np.linspace(0, seconds, count), rng.uniform(-1, 1, count))
    bed = np.clip(waves * (0.32 + swell * 0.55), -1, 1)
    with wave.open(str(path), "wb") as target:
        target.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        target.writeframes((bed * 32767).astype("<i2").tobytes())


started = time.monotonic()
meta = request("api/meta")
profile = meta["creator_studio"]
assert meta["selected_model_id"] == "wan22-i2v-a14b-fp8" and profile["image_required"]
reference = base64.b64decode(REFERENCE, validate=True)
reference_digest = pixel_digest(reference)
asset = request(PREFIX + "references/upload", reference)
audio_name = "paradise-original-surf.wav"
original_surf(Path("/workspace/ComfyUI/input") / audio_name)
project = request(PREFIX + "projects/save", {
    "title": "A Morning in Paradise", "visual_guide": DIRECTION, "target_duration": 28,
    "canvas": {"aspect": "16:9"},
    "export_options": {"preset": "landscape", "resolution": 1080, "fps": 0, "quality": "high",
                       "audio": [{"file": audio_name, "kind": "background", "volume": 0.8,
                                  "length_ms": 27562, "fade_in_ms": 1000, "fade_out_ms": 1800}]},
    "scenes": [
        {"id": str(uuid.uuid4()), "title": f"Flight {index + 1}", "visual_prompt": prompt,
         "negative_prompt": "text, logo, watermark, visible drone, camera roll, strong gust, cuts",
         "length": 49, "seed": 91023 + index, "reference_strategy": "previous_frame" if index else "upload",
         **({} if index else {"reference": asset["id"]})}
        for index, prompt in enumerate(CUTS)
    ],
})
clips = []
previous_frame = reference_digest
previous_job = None
for scene in project["scenes"]:
    current = request(PREFIX + "projects/" + project["id"])
    queued = request(PREFIX + "projects/generate", {
        "id": current["id"], "version": current["version"], "scene_id": scene["id"],
    })
    clip = wait_job(queued["jobs"][0], 420)
    assert clip["settings"].get("continue_from") == previous_job
    prepared = request(PREFIX + "media/" + clip["id"] + "/prepared")
    assert pixel_digest(prepared) == previous_frame
    previous_frame = pixel_digest(request(clip["output"]["last_frame_url"]))
    previous_job = clip["id"]
    runtime = json.loads((Path("/workspace/.coresome-creator/staging") / clip["id"] / "runtime.json").read_text())
    clips.append({"native_width": 832, "native_height": 480, "native_frames": 49, "native_fps": 16,
                  "gpu_seconds": runtime["generation_seconds"], "elapsed_job_seconds": clip["finished_at"] - clip["started_at"],
                  "exact_reference_handoff": True})
current = request(PREFIX + "projects/" + project["id"])
if current["export_options"]["resolution"] != 1080 or not current["export_options"]["audio"]:
    raise RuntimeError("The project did not retain the 1080p audio export settings.")
job = wait_job(request(PREFIX + "projects/assemble", {"id": current["id"], "version": current["version"]})["id"], 150)
data = request(job["output"]["url"], timeout=45)
with av.open(io.BytesIO(data)) as container:
    video, audio = container.streams.video[0], container.streams.audio[0]
    duration = float(video.duration * video.time_base)
    audio_duration = float(audio.duration * audio.time_base)
    count = sum(1 for frame in container.decode(video=0) if (frame.width, frame.height) == (1920, 1080))
    assert video.average_rate == 16 and 25 <= duration <= 40 and abs(audio_duration - duration) < 0.10
    assert count == job["output"]["frames"]
with av.open(io.BytesIO(data)) as container:
    audio_samples = sum(frame.samples for frame in container.decode(audio=0))
    assert audio_samples > 0
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "elapsed_processing_seconds": round(time.monotonic() - started, 3), "clips": clips,
    "mp4_width": 1920, "mp4_height": 1080, "mp4_frame_count": count, "mp4_fps": 16,
    "video_duration_s": duration, "audio_duration_s": audio_duration, "decoded_audio_samples": audio_samples,
    "audio_source": "Original procedural, non-musical surf generated using the instance CPU",
    "post_processing_environment": "Same production Creator Studio instance",
    "export_sha256": hashlib.sha256(data).hexdigest(),
    "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True, timeout=15,
    ).split(),
    "artifact": base64.b64encode(data).decode(),
}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--opening-evidence", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="Common basename for the MP4 and JSON files")
    args = parser.parse_args()
    targets = {ext: args.output.with_suffix(ext) for ext in (".mp4", ".json")}
    if any(path.exists() for path in targets.values()):
        parser.error("Choose a new demonstration output basename.")
    opening = json.loads(args.opening_evidence.read_text())
    reference = args.reference.read_bytes()
    if (len(reference) > 4 * 1024**2 or not opening["terminated"] or opening["gpu_count"] != 5
            or opening["model_id"] != caps.A14B_SCOPE or opening["registry_digest"] != caps.WAN_IMAGE
            or hashlib.sha256(reference).hexdigest() != opening["workload"]["artifact_hashes"]["opening-last-frame.png"]):
        raise RuntimeError("The opening frame must come from the verified five-GPU T2V-A14B canary.")
    pins = {creator_wan_i2v.CACHE: creator_wan_i2v.REVISION, "qwen3-0.6b": creator_storyboard_cpu.REVISION}
    script = f"REFERENCE = {base64.b64encode(reference).decode()!r}\n" + PROBE
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        snapshot = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(item for item in snapshot["hosts"] if item["host_id"] == "rig3")
        cards = [item for item in snapshot["gpus"] if item["host_id"] == "rig3"]
        if not host["scheduling_enabled"] or any(card.get("instance_id") or card.get("orphaned_local_claim") for card in cards):
            raise RuntimeError("The qualified five-GPU demonstration scope is occupied.")
        with tempfile.TemporaryDirectory(prefix="coresome-paradise-qualification-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key, key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + caps.WAN_IMAGE,
                image_id=caps.CLASSIC_CREATIVE_IMAGE, registry_digest=caps.WAN_IMAGE, template_id="comfyui-video",
                template_version="phase5s", cuda_version="12.8", suite="phase22-2-paradise", rig="rig3",
                gpu_models=["NVIDIA GeForce RTX 5080"], gpu_count=5, model_id=creator_wan_i2v.SCOPE,
                model_cache_ids=list(pins), model_cache_revisions=pins, custom_script=script, workload_timeout_s=4020,
            )
        intervals = request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]
        own = [row for row in intervals if row["instance_id"] == result["deployment_id"]]
        if not own or any(row["stopped_at"] is None for row in own):
            raise RuntimeError("The demonstration's internal qualification intervals did not close.")
    finally:
        bridge.close()
    work = result["workload"]
    if set(work.pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
        raise RuntimeError("The demonstration did not preserve the exact GPU scope.")
    data = base64.b64decode(work.pop("artifact"), validate=True)
    if hashlib.sha256(data).hexdigest() != work["export_sha256"]:
        raise RuntimeError("The local MP4 did not pass the production export digest check.")
    for key in ("deployment_id", "gpu_topologies", "host_key_fingerprint", "image_ref", "name", "rig"):
        result.pop(key, None)
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    ready = sum(row["billable_seconds"] for row in own) + opening["internal_qualification_compute_seconds"]
    opening_job = {
        **opening["workload"]["opening"],
        "native_width": 832, "native_height": 480,
    }
    generation = sum(clip["elapsed_job_seconds"] for clip in work["clips"]) + opening_job["generation_seconds"]
    tariff = 1.35
    result.update({
        "title": "A Morning in Paradise", "final_model": "Wan 2.2 I2V-A14B FP8",
        "opening_model": "Wan 2.2 T2V-A14B FP8", "opening_reference_render": opening_job,
        "applicable_hourly_tariff_usd": tariff, "total_ready_seconds": round(ready, 3),
        "total_measured_processing_seconds": round(work["elapsed_processing_seconds"] + opening_job["generation_seconds"], 3),
        "total_generation_job_seconds": round(generation, 3),
        "estimated_generation_only_usd": round(tariff * generation / 3600, 4),
        "tariff_equivalent_ready_time_usd": round(tariff * ready / 3600, 4),
        "customer_billed_consumption_usd": None, "billing_context": "Internal production qualification intervals",
        "cache_revisions": pins, "opening_cache_revisions": opening["cache_revisions"],
        "transferred_asset": "Native final frame from the separately terminated T2V canary",
    })
    with targets[".mp4"].open("xb") as target:
        target.write(data)
    with targets[".json"].open("x") as target:
        target.write(json.dumps(result, indent=2) + "\n")


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
