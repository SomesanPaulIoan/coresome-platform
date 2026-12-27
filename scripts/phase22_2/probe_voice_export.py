#!/usr/bin/env python3
"""Verify pinned voice tracks, cue timings and the signed creative encoder on CPU."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.creator_capabilities import WAN_IMAGE

PROBE = r"""
import json
import os
import resource
import sys
import time
from pathlib import Path

os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
os.environ.update(OMP_NUM_THREADS="2", OPENBLAS_NUM_THREADS="2", MKL_NUM_THREADS="2")
dependency_dir = Path("/opt/coresome/voice-python") if Path("/opt/coresome/voice-python").is_dir() else Path("/probe/piper-site")
sys.path.append(str(dependency_dir))
sys.path.insert(0, "/probe/src")
import av
import creator_media
import creator_narration

bundled = Path("/opt/coresome/voices/manifest.json").is_file()
root = Path("/opt/coresome/voices") if bundled else Path("/probe/voices")
if not root.is_dir() or not os.statvfs(root).f_flag & os.ST_RDONLY:
    raise RuntimeError("The exact voice artifact directory must be mounted read-only.")
evidence = json.loads(Path("/probe/benchmark.json").read_text())
assert evidence["revision"] == creator_narration.REVISION
if bundled:
    assert {voice["id"] for voice in creator_narration.public_voices()} == {voice["voice"] for voice in evidence["voices"]}
audio_root = Path("/tmp/voice-export")
(audio_root / "input").mkdir(parents=True)
records = []
for voice in evidence["voices"]:
    identifier = voice["voice"]
    text = creator_narration.VOICE_PRESETS[identifier][2]
    segments = [{"text": text, "start_ms": 400, "end_ms": 8500}]
    started = time.monotonic()
    if bundled:
        narration = creator_narration.synthesize(audio_root / "input", {"voice": identifier, "segments": segments})
        wave = audio_root / "input" / narration["file"]
    else:
        wave = audio_root / "input" / f"{identifier}.wav"
        narration = creator_narration.write_track(root, identifier, voice, 1.0, segments, wave)
    synth_seconds = time.monotonic() - started
    tracks = [{"file": wave.name, "kind": "narration", "volume": 0.9, "offset_ms": 0,
               "trim_ms": 0, "length_ms": narration["duration_ms"], "fade_in_ms": 0, "fade_out_ms": 120}]
    video_path = audio_root / "preview.mp4"
    source = Path("/probe/clip.mp4")
    result = creator_media.encode_mp4(
        [(source, (832, 468), 49, 16)] * 3, video_path, (416, 234), 16,
        lambda: None, audio_root=audio_root,
        edit={"captions": narration["cues"], "burn": True, "style": "outline", "audio": tracks},
    )
    with av.open(str(video_path)) as media:
        video, audio = media.streams.video[0], media.streams.audio[0]
        video_seconds = float(video.duration * video.time_base)
        audio_seconds = float(audio.duration * audio.time_base)
        decoded_frames = sum(1 for _ in media.decode(video=0))
    with av.open(str(video_path)) as media:
        decoded_audio = sum(frame.samples for frame in media.decode(audio=0))
    assert 400 == narration["cues"][0]["start_ms"] < narration["cues"][0]["end_ms"] < 8500
    assert 147 == decoded_frames == result["frames"] and decoded_audio > 0
    assert abs(video_seconds - audio_seconds) < 0.050
    records.append({"voice": identifier, "synthesis_s": round(synth_seconds, 3),
                    "subtitle_start_ms": narration["cues"][0]["start_ms"],
                    "subtitle_end_ms": narration["cues"][0]["end_ms"],
                    "video_seconds": video_seconds, "audio_seconds": audio_seconds,
                    "decoded_video_frames": decoded_frames, "decoded_audio_samples": decoded_audio})
    video_path.unlink()
    wave.unlink()
print(json.dumps({"voices": records, "peak_process_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  "cpu_limit": 2, "memory_limit_bytes": 3 * 1024**3, "customer_activated": False}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voices", type=Path)
    parser.add_argument("--piper-site", type=Path, help="Local audited dependency site-packages")
    parser.add_argument("--candidate-image", help="Exact local image ID containing the pinned voice bundle")
    parser.add_argument("--clip", type=Path, required=True, help="Verified 832 × 468 Creator Studio clip")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    evidence = ROOT / "docs/evidence/commercial-activation/voice-weights.json"
    image = args.candidate_image or WAN_IMAGE
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        parser.error("Use an exact local image ID.")
    if bool(args.candidate_image) == bool(args.voices or args.piper_site) or bool(args.voices) != bool(args.piper_site):
        parser.error("Provide either an exact bundled image or both fixture directories.")
    mounts = {
        "/probe/src": ROOT / "coresome",
        "/probe/clip.mp4": args.clip.resolve(strict=True),
        "/probe/benchmark.json": evidence,
    }
    if args.voices:
        mounts["/probe/voices"] = args.voices.resolve(strict=True)
        mounts["/probe/piper-site"] = args.piper_site.resolve(strict=True)
    reference = json.loads((ROOT / "docs/evidence/phase22-2/storyboard-5x5080.json").read_text())[
        "workload"
    ]["artifact_hashes"]["opening.mp4"]
    with args.clip.open("rb") as source:
        if hashlib.file_digest(source, "sha256").hexdigest() != reference:
            raise RuntimeError("The export probe needs the confirmed Creator Studio opening clip.")
    if args.output.exists():
        parser.error("Choose a new narration evidence path.")
    with tempfile.TemporaryDirectory(prefix="coresome-phase22-2-voice-export-") as directory:
        probe = Path(directory) / "probe.py"
        probe.write_text(PROBE)
        mounts["/probe/probe.py"] = probe
        name = f"coresome-voice-probe-{uuid.uuid4().hex}"
        command = [
            "docker", "run", "--rm", "--name", name, "--pull=never", "--network=none", "--read-only",
            "--cpus=2", "--memory=3g", "--memory-swap=3g", "--pids-limit=64", "--cap-drop=ALL",
            "--user", f"{os.getuid()}:{os.getgid()}",
            "--security-opt=no-new-privileges", "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=96m",
        ]
        for destination, source in mounts.items():
            command.extend(["--mount", f"type=bind,source={source},destination={destination},readonly"])
        try:
            finished = subprocess.run(
                [*command, "--entrypoint", "/usr/bin/python3", image, "-I", "-B", "/probe/probe.py"],
                check=False, capture_output=True, timeout=300, text=True,
            )
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "stop", "--time", "2", name], capture_output=True, timeout=10)
            raise
        if finished.returncode:
            raise RuntimeError(f"CPU voice export failed ({finished.returncode}): {finished.stderr.splitlines()[-1:]}")
        result = json.loads(finished.stdout)
    result["image_id"] = image
    result["base_image_digest"] = WAN_IMAGE
    result["fixture"] = (
        "Bundled presets and pinned dependencies on the read-only candidate image"
        if args.candidate_image else "Read-only voice and dependency mounts on the signed CPU media runtime"
    )
    with args.output.open("x") as target:
        json.dump(result, target, indent=2)
        target.write("\n")


if __name__ == "__main__":
    main()
