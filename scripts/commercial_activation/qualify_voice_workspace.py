#!/usr/bin/env python3
"""Prove the signed narration runtime and a mixed MP4 on the managed rental path."""

import argparse
import json
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.creator_capabilities import WAN_REVISION, WAN_SCOPE
from coresome.creator_narration import REVISION, VOICE_PRESETS
from coresome.creator_storyboard_cpu import REVISION as STORYBOARD_REVISION
from tools.live_qualification import ControlBridge, qualify_case

PROBE = r"""
import io
import json
import math
import struct
import subprocess
import time
import urllib.request
import uuid
import wave
from pathlib import Path

import av

def request(route, payload=None):
    if payload is not None:
        payload = json.dumps({"request_id": str(uuid.uuid4()), **payload}).encode()
    transfer = urllib.request.Request("http://127.0.0.1:8899/" + route, payload,
                                      {"Content-Type": "application/json"})
    with urllib.request.urlopen(transfer, timeout=100) as response:
        if response.headers.get_content_type() == "application/json":
            return json.load(response)
        return response.read()

def job(identifier):
    deadline = time.monotonic() + 210
    while time.monotonic() < deadline:
        record = request("api/creator/jobs/" + identifier)
        if record["state"] == "completed":
            return record
        if record["state"] in {"cancelled", "failed"}:
            raise RuntimeError("The managed narration project job failed.")
        time.sleep(2)
    raise RuntimeError("The managed narration project timed out.")

meta = request("api/meta")["creator_studio"]
assert meta["local_storyboard"] and meta["edited_exports"]
assert {voice["id"] for voice in meta["narration_voices"]} == set(VOICES)
storyboard = request("api/creator/storyboard/generate", {
    "canvas": {"aspect": "16:9"}, "lengths": [49, 49],
    "prompt": "Plan two shots of a quiet harbor at sunrise.",
})
assert storyboard.get("source") in (None, "qwen3-0.6b") and len(storyboard["scenes"]) == 2
audio_dir = Path("/workspace/ComfyUI/input")
previews = []
for voice in VOICES:
    result = request("api/creator/narration", {"voice": voice, "preview": True})
    with wave.open(str(audio_dir / result["file"]), "rb") as track:
        assert track.getframerate() == 22050 and track.getnchannels() == 1 and track.getnframes() > 0
    previews.append({"voice": voice, "duration_ms": result["duration_ms"]})

script = {"voice": "en_US-joe-medium",
          "segments": [{"text": "Good morning.", "start_ms": 150, "end_ms": 1950}]}
original = request("api/creator/narration", script)
speech = request("api/creator/narration", {**script, "rate": 1.15})
assert original["file"] != speech["file"] and original["duration_ms"] > 0 and speech["duration_ms"] > 0
cue, = speech["cues"]
scene_id = str(uuid.uuid4())
background = "creator-qualification-background.wav"
with wave.open(str(audio_dir / background), "wb") as track:
    track.setparams((1, 2, 22050, 0, "NONE", "not compressed"))
    track.writeframes(b"".join(struct.pack("<h", round(650 * math.sin(i * 0.057))) for i in range(44100)))
project = request("api/creator/projects/save", {
    "title": "Narration acceptance",
    "canvas": {"aspect": "16:9"},
    "scenes": [{"id": scene_id, "title": "Dawn", "visual_prompt": "Sunrise over a coastal headland.",
                "seed": 19113, "length": 49, "caption": cue["text"], "caption_start_ms": cue["start_ms"],
                "caption_end_ms": cue["end_ms"], "narration_text": cue["text"]}],
    "export_options": {"preset": "landscape", "burn": True, "audio": [
        {"file": speech["file"], "kind": "narration", "narration_scope": scene_id, "volume": 0.9,
         "length_ms": speech["duration_ms"], "fade_out_ms": 70},
        {"file": background, "kind": "background", "volume": 0.5, "trim_ms": 40,
         "length_ms": 1900, "fade_in_ms": 80, "fade_out_ms": 120},
    ]},
})
render, = request("api/creator/projects/generate", {
    "id": project["id"], "version": project["version"], "scene_id": scene_id})["jobs"]
job(render)
project = request("api/creator/projects/" + project["id"])
export = job(request("api/creator/projects/assemble", {"id": project["id"], "version": project["version"]})["id"])
assert export["output"]["burned_captions"] and export["output"]["exported_audio"]
assert all(cue["text"].encode() in request(export["output"][f"{kind}_url"]) for kind in ("srt", "vtt"))
media = request(export["output"]["url"])
with av.open(io.BytesIO(media)) as container:
    video, audio = container.streams.video[0], container.streams.audio[0]
    assert video.codec_context.name == "h264" and audio.codec_context.name == "aac"
    av_drift = abs(float(video.duration * video.time_base) - float(audio.duration * audio.time_base))
    assert av_drift < 0.08
    frame_count = sum(1 for _ in container.decode(video=0))
with av.open(io.BytesIO(media)) as container:
    samples = sum(frame.samples for frame in container.decode(audio=0))
assert frame_count == 49 and samples > 0
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "voice_previews": previews, "narration_regenerated": True, "audio_tracks": len(project["export_options"]["audio"]),
    "captions_burned": True, "subtitle_formats_verified": ["srt", "vtt"],
    "cue_ms": [cue["start_ms"], cue["end_ms"]],
    "narration_duration_ms": {"at_rate_1": original["duration_ms"], "at_rate_1_15": speech["duration_ms"]},
    "mp4_decoded_frames": frame_count, "mp4_decoded_audio_samples": samples, "av_drift_seconds": av_drift,
    "secondary_rental": False, "local_storyboard_regression_passed": True,
    "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True).split(),
}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publication", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    publication = json.loads(args.publication.read_text())
    digest = publication["registry_digest"]
    if args.output.exists() or not (re.fullmatch(r"sha256:[a-f0-9]{64}", digest)
            and publication["signature_verified"] and publication["sbom_verified"]
            and publication["publication_blockers"] == 0):
        parser.error("Use a signed, attested, scanned voice image and a new evidence path.")
    pins = {"wan2.2-ti2v-5b": WAN_REVISION, "qwen3-0.6b": STORYBOARD_REVISION}
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        with tempfile.TemporaryDirectory(prefix="coresome-voice-canary-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/activation/creator-narration@" + digest,
                image_id=digest, registry_digest=digest, template_id="comfyui-video", template_version="phase5s",
                cuda_version="12.8", suite="commercial-activation-voices", rig="rig2",
                gpu_models=["NVIDIA GeForce RTX 4090"], gpu_count=1, model_id=WAN_SCOPE,
                model_cache_ids=list(pins), model_cache_revisions=pins,
                custom_script=f"VOICES = {tuple(VOICE_PRESETS)!r}\n" + PROBE, workload_timeout_s=530,
            )
    finally:
        bridge.close()
    if set(result["workload"].pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
        raise RuntimeError("The narration canary GPU visibility differs from its allocation.")
    for field in ("deployment_id", "gpu_topologies", "host_key_fingerprint", "image_ref", "name", "rig"):
        result.pop(field, None)
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    result["voice_revision"] = REVISION
    with args.output.open("x") as output:
        json.dump(result, output, indent=2)
        output.write("\n")


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
