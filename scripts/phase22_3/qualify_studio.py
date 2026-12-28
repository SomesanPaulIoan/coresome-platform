#!/usr/bin/env python3
"""Exercise the production Studio runtime with isolated fleet qualification rentals."""

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps, creator_narration
from coresome.creator_storyboard_cpu import REVISION as STORYBOARD_REVISION
from tools.live_qualification import ControlBridge, qualify_case, request_ok, wait_for

SCOPES = dict(zip(("ti2v-4090", "t2v-4090-4", "t2v-5080-5", "t2v-5080-6", "i2v-5080-5"), (s for s in caps.VIDEO_SCOPES if s not in caps.ESSENTIAL_16), strict=True))
VOICE_SCRIPTS = {
    "en_US-joe-medium": "Good morning.",
    "ro_RO-mihai-medium": "Bună ziua.",
    "de_DE-thorsten-medium": "Guten Morgen.",
    "es_ES-davefx-medium": "Buenos días.",
    "fr_FR-gilles-medium": "Bonjour.",
}
CLIENT = r"""
import hashlib
import io
import json
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

import av
from PIL import Image, ImageDraw

RECEIPT = Path("/workspace/.creator-phase22-3-qualification.json")

def request(route, payload=None):
    if isinstance(payload, dict):
        payload = json.dumps({"request_id": str(uuid.uuid4()), **payload}).encode()
    transfer = urllib.request.Request("http://127.0.0.1:8899/" + route, payload,
                                      {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(transfer, timeout=100) as response:
            if response.headers.get_content_type() == "application/json":
                return json.load(response)
            return response.read()
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"{route} returned {error.code}: {error.read(350).decode(errors='replace')}") from None

def job(identifier):
    deadline = time.monotonic() + 780
    while time.monotonic() < deadline:
        record = request("api/creator/jobs/" + identifier)
        if record["state"] == "completed":
            return record
        if record["state"] in {"cancelled", "failed"}:
            raise RuntimeError(record.get("error", "A Studio job did not complete."))
        time.sleep(2)
    raise RuntimeError("The Studio job timed out.")

def meta():
    deadline = time.monotonic() + 85
    while time.monotonic() < deadline:
        try:
            result = request("api/meta")
            if result["upstream_healthy"]:
                return result["creator_studio"]
        except OSError:
            pass
        time.sleep(2)
    raise RuntimeError("Creator Studio did not become ready.")

def emit(value):
    print("CORESOME_QUALIFICATION_JSON=" + json.dumps(value))

def checksum(data):
    return hashlib.sha256(data).hexdigest()
"""

PROBE = r"""
import random
import struct
import subprocess
import wave

started = time.monotonic()
controls = meta()
assert controls["fps"] == FPS and controls["default_frames"] == 49
assert controls["local_storyboard"] and controls["edited_exports"] and controls["advanced_exports"]
assert controls["video_extension"] == EXTEND and controls.get("image_required", False) == REFERENCE
assert {voice["id"] for voice in controls["narration_voices"]} == set(VOICES)
storyboard = request("api/creator/storyboard/generate", {
    "canvas": {"aspect": "16:9"}, "lengths": [49, 49],
    "prompt": "Plan two shots of a quiet harbor at sunrise.",
})
assert storyboard.get("source") in (None, "qwen3-0.6b") and len(storyboard["scenes"]) == 2

inputs = Path("/workspace/ComfyUI/input")
voices = []
narrations = {}
for voice, text in VOICES.items():
    preview = request("api/creator/narration", {"voice": voice, "preview": True})
    narration = request("api/creator/narration", {"voice": voice, "rate": 1.15,
                        "segments": [{"text": text, "start_ms": 150, "end_ms": 2000}]})
    for result in (preview, narration):
        with wave.open(str(inputs / result["file"]), "rb") as track:
            assert track.getframerate() == 22050 and track.getnchannels() == 1 and track.getnframes() > 0
    voices.append({"voice": voice, "preview_ms": preview["duration_ms"], "narration_ms": narration["duration_ms"]})
    narrations[voice] = narration

speech = narrations["en_US-joe-medium"]
cue, = speech["cues"]
original = request("api/creator/narration", {"voice": "en_US-joe-medium",
                   "segments": [{"text": cue["text"], "start_ms": 150, "end_ms": 2000}]})
assert original["duration_ms"] > 0
assert original["file"] != speech["file"]
noise = random.Random(1837)
background = "creator-phase22-3-room-tone.wav"
with wave.open(str(inputs / background), "wb") as track:
    track.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
    track.writeframes(b"".join(struct.pack("<h", noise.randint(-420, 420)) for _ in range(44100)))
reference = None
if REFERENCE:
    image = Image.new("RGB", (832, 480), "#9dc9d6")
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 250, 832, 480), fill="#128293")
    draw.polygon(((0, 250), (240, 115), (480, 250)), fill="#437276")
    stream = io.BytesIO()
    image.save(stream, format="PNG")
    reference = request("api/creator/references/upload", stream.getvalue())["id"]

scenes = []
for index, shot in enumerate(storyboard["scenes"][:2 if EXTEND else 1]):
    scene = {"id": str(uuid.uuid4()), "title": f"Edited shot {index + 1}",
             "visual_prompt": shot["visual_prompt"], "seed": 19113 + index, "length": 49}
    if index == 0:
        scene.update(caption=cue["text"], caption_start_ms=cue["start_ms"], caption_end_ms=cue["end_ms"],
                     narration_text=cue["text"])
        if reference:
            scene.update(reference_strategy="upload", reference=reference)
    else:
        scene["reference_strategy"] = "previous_frame"
    scenes.append(scene)
settings = {"preset": "landscape", "burn": True, "audio": [
    {"file": speech["file"], "kind": "narration", "narration_scope": scenes[0]["id"], "volume": 0.9,
     "length_ms": speech["duration_ms"], "fade_out_ms": 70},
    {"file": background, "kind": "background", "volume": 0.5, "trim_ms": 40,
     "length_ms": 1900, "fade_in_ms": 80, "fade_out_ms": 120},
]}
project = request("api/creator/projects/save", {"title": "Studio parity acceptance", "canvas": {"aspect": "16:9"},
                 "scenes": scenes, "export_options": settings})
assert project["scenes"][0]["title"] == "Edited shot 1"
project_url = "api/creator/projects/" + project["id"]
render_ids = request("api/creator/projects/generate", {"id": project["id"], "version": project["version"]})["jobs"]
assert len(render_ids) == len(scenes)
clips = [job(identifier) for identifier in render_ids]
assert all(spec["settings"]["fps"] == FPS and spec["settings"]["length"] == 49 for spec in clips)
if EXTEND:
    assert clips[1]["settings"]["continue_from"] == clips[0]["id"]
preview_urls = [clips[0]["output"][f"{frame}_frame_url"] for frame in ("start", "last")]
for url in preview_urls:
    with Image.open(io.BytesIO(request(url))) as frame:
        assert frame.format == "PNG" and frame.width > 0

def export_project(project):
    return job(request("api/creator/projects/assemble", {"id": project["id"], "version": project["version"]})["id"])

project = request(project_url)
export = export_project(project)
output = export["output"]
assert output["burned_captions"] and output["exported_audio"]
subtitles = [output[f"{kind}_url"] for kind in ("srt", "vtt")]
assert all(cue["text"].encode() in request(url) for url in subtitles)
media = request(output["url"])
with av.open(io.BytesIO(media)) as container:
    video, audio = container.streams.video[0], container.streams.audio[0]
    assert video.codec_context.name == "h264" and audio.codec_context.name == "aac"
    drift = abs(float(video.duration * video.time_base) - float(audio.duration * audio.time_base))
    frames = sum(1 for _ in container.decode(video=0))
with av.open(io.BytesIO(media)) as container:
    samples = sum(frame.samples for frame in container.decode(audio=0))
assert frames == 49 * len(scenes) and samples > 0 and drift < 0.08

project = request(project_url)
advanced = request("api/creator/projects/save", {"id": project["id"], "version": project["version"],
                   "title": project["title"], "canvas": {"aspect": "16:9"}, "scenes": project["scenes"],
                   "export_options": {**settings, "resolution": 720, "fps": 60}})
enhanced = export_project(advanced)
with av.open(io.BytesIO(request(enhanced["output"]["url"]))) as container:
    video = container.streams.video[0]
    assert (video.width, video.height, video.average_rate) == (1280, 720, 60)
    assert sum(1 for _ in container.decode(video=0)) > frames
assert enhanced["output"]["scaled"] and enhanced["output"]["interpolated"]
loop = job(request("api/creator/exports/loop", {"source_id": export["id"], "repeats": 3})["id"])
with av.open(io.BytesIO(request(loop["output"]["url"]))) as container:
    assert len(container.streams.video) == len(container.streams.audio) == 1
    assert sum(1 for _ in container.decode(video=0)) == 3 * frames
urls = [*preview_urls, *subtitles, output["url"], enhanced["output"]["url"], loop["output"]["url"]]
project = request(project_url)
request("api/creator/queue/pause", {})
pending = request("api/creator/jobs", {"prompt": "A test shot retained while the queue is paused.",
                  "aspect": "16:9", "length": 49, "reference": reference})["id"]
assert request("api/creator/jobs/" + pending)["state"] == "queued"
RECEIPT.write_text(json.dumps({"project": project_url, "job_ids": render_ids,
                               "pending": pending,
                               "media": {url: checksum(request(url)) for url in urls},
                               "inputs": {name: checksum((inputs / name).read_bytes())
                                          for name in (speech["file"], background)}}))
emit({"voice_samples": voices, "narration_regenerated": True, "audio_tracks": len(project["export_options"]["audio"]),
      "local_storyboard": "qwen3-0.6b", "editable_scene_count": len(project["scenes"]),
      "captions_burned": True, "subtitle_formats_verified": ["srt", "vtt"], "cue_ms": [cue["start_ms"], cue["end_ms"]],
      "mp4_decoded_frames": frames, "mp4_decoded_audio_samples": samples, "av_drift_seconds": drift,
      "native_fps": FPS, "native_size": [clips[0]["settings"]["width"], clips[0]["settings"]["height"]],
      "video_extension_verified": EXTEND, "initial_reference_verified": REFERENCE, "frame_previews": len(preview_urls),
      "scaled_interpolated_export": "1280x720 at 60 fps", "loop_repeats_decoded": 3,
      "processing_seconds": round(time.monotonic() - started, 2),
      "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True).split()})
"""

PERSISTED = r"""
controls = meta()
assert controls["local_storyboard"] and len(controls["narration_voices"]) == 5
receipt = json.loads(RECEIPT.read_bytes())
project = request(receipt["project"])
assert project["scenes"][0]["title"] == "Edited shot 1"
def stable(record):
    return dict((key, record[key]) for key in ("id", "title", "scenes", "canvas", "export_options"))
outputs = {url: checksum(request(url)) for url in receipt["media"]}
assert outputs == receipt["media"]
inputs = {name: checksum((Path("/workspace/ComfyUI/input") / name).read_bytes()) for name in receipt["inputs"]}
assert inputs == receipt["inputs"]
assert all(request("api/creator/jobs/" + identifier)["state"] == "completed" for identifier in receipt["job_ids"])
pending = receipt["pending"]
assert request("api/creator/queue")["paused"] and request("api/creator/jobs/" + pending)["state"] == "queued"
emit({"project": stable(project), "outputs": outputs, "inputs": inputs, "queue": [*receipt["job_ids"], pending]})
"""


def live_offer_ready(bridge, scope):
    overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
    host = next(item for item in overview["hosts"] if item["host_id"] == scope.host)
    resources = host.get("storage") or {}
    eligible = set(resources.get("included_eligible_gpu_uuids") or ())
    ready = [
        item for item in overview["gpus"]
        if item["host_id"] == scope.host and item["model"] == "NVIDIA GeForce " + scope.gpu
        and item["uuid"] in eligible and item["state"] == "MINING" and item["commercial_qualified"]
        and not item.get("instance_id") and not item.get("orphaned_local_claim")
    ]
    return (len(ready) >= scope.count and resources.get("included_vcpus_per_gpu", 0) > 0
            and resources.get("included_workspace_gib_per_gpu", 0) > 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", required=True, choices=SCOPES)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new evidence path.")
    scope = SCOPES[args.scope]
    native = caps.capability(scope.renderer, studio=True)
    voice_image = scope.model_id == caps.WAN_SCOPE
    digest = caps.VOICE_IMAGE if voice_image else scope.registry_digest
    image_id = caps.VOICE_IMAGE if voice_image else scope.image_id
    repository = "activation/creator-narration" if voice_image else "phase20/comfyui-remediated"
    pins = dict((*scope.caches, ("qwen3-0.6b", STORYBOARD_REVISION)))
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        wait_for(lambda: live_offer_ready(bridge, scope), timeout=240, interval=6,
                 label="the exact live included-resource offer")
        with tempfile.TemporaryDirectory(prefix="coresome-creator-parity-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key, key.with_suffix(".pub").read_text().strip(),
                image_ref=f"100.106.202.56:9500/{repository}@{digest}",
                image_id=image_id, registry_digest=digest, template_id="comfyui-video", template_version="phase5s",
                cuda_version="12.8", suite="phase22-3-" + args.scope, rig=scope.host,
                gpu_models=["NVIDIA GeForce " + scope.gpu], gpu_count=scope.count, model_id=scope.model_id,
                model_cache_ids=list(pins), model_cache_revisions=pins,
                custom_script=f"VOICES = {VOICE_SCRIPTS!r}\nFPS = {native['fps']}\n"
                              f"EXTEND = {native['image_conditioning']}\nREFERENCE = {native.get('image_required', False)}\n"
                              + CLIENT + PROBE, workload_timeout_s=2300,
                persistent_output_probe=CLIENT + PERSISTED, persistence_timeout_s=160,
            )
    finally:
        bridge.close()
    if set(result["workload"].pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
        raise RuntimeError("The Studio worker could see GPUs outside its exact allocation.")
    for field in ("deployment_id", "gpu_topologies", "host_key_fingerprint", "image_ref", "name"):
        result.pop(field, None)
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    result["workload"]["stop_start"]["paused_job_retained"] = True
    result.update(scope=args.scope, voice_revision=creator_narration.REVISION, exact_gpu_isolation=True)
    with args.output.open("x") as output:
        json.dump(result, output, indent=2)
        output.write("\n")


if __name__ == "__main__":
    def interrupted(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)
    main()
