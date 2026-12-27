"""Bounded CPU narration using the licensed presets installed with a runtime."""

import hashlib
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import uuid
import wave
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path


# The same package is available to older signed renderers through their existing
# read-only runtime mount. Rentals with the signed narration image retain fallback.
if __package__:
    from .creator_capabilities import NARRATION_BUNDLE
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from creator_capabilities import NARRATION_BUNDLE
    sys.path.pop(0)

TOOLKIT = Path("/run/coresome") / NARRATION_BUNDLE
VOICE_HOME = TOOLKIT if TOOLKIT.is_dir() else Path("/opt/coresome")
VOICE_ROOT = VOICE_HOME / "voices"
VOICE_DEPENDENCIES = VOICE_HOME / "voice-python"
REVISION = "6992629d6fdfcf57cbf19cae34e747a532a390f6"
VOICE_PRESETS = {
    "en_US-joe-medium": ("English", "Joe", "The morning opens over the island."),
    "ro_RO-mihai-medium": ("Romanian", "Mihai", "Dimineața se deschide deasupra insulei."),
    "de_DE-thorsten-medium": ("German", "Thorsten", "Der Morgen erwacht über der Insel."),
    "es_ES-davefx-medium": ("Spanish", "Davefx", "La mañana despierta sobre la isla."),
    "fr_FR-gilles-medium": ("French", "Gilles", "Le jour se lève au-dessus de l’île."),
}
MAX_TRACK_BYTES = 16 * 1024**2
MAX_DURATION_MS = 120000


def voice_manifest(root=VOICE_ROOT):
    try:
        manifest_path = root / "manifest.json"
        if (VOICE_DEPENDENCIES.is_dir() and os.statvfs(VOICE_DEPENDENCIES).f_flag & os.ST_RDONLY
                and str(VOICE_DEPENDENCIES) not in sys.path):
            sys.path.append(str(VOICE_DEPENDENCIES))
        if not (os.statvfs(root).f_flag & os.ST_RDONLY and manifest_path.stat().st_size <= 16384
                and version("piper-tts") == "1.7.0" and version("onnxruntime") == "1.32.0"):
            return {}
        manifest = json.loads(manifest_path.read_bytes())
        if manifest.get("revision") != REVISION:
            return {}
        voices = {}
        for voice in manifest["voices"]:
            key = voice["voice"]
            if (key in VOICE_PRESETS and type(voice.get("commercial_approved")) is bool
                    and voice["commercial_approved"] and isinstance(voice.get("notice"), str)
                    and 1 <= len(voice["notice"]) <= 500
                    and all(re.fullmatch(r"[a-f0-9]{64}", voice[name]) for name in ("model_sha256", "config_sha256"))
                    and (root / f"{key}.onnx").is_file() and (root / f"{key}.onnx.json").is_file()):
                voices[key] = voice
        return voices
    except (OSError, ValueError, KeyError, TypeError, AttributeError, PackageNotFoundError):
        return {}


def public_voices():
    return [{"id": key, "language": VOICE_PRESETS[key][0], "name": VOICE_PRESETS[key][1], "notice": value["notice"]}
            for key, value in voice_manifest().items()]


def settings(body, available):
    voice = body.get("voice")
    if not isinstance(voice, str) or voice not in available:
        raise ValueError("Choose a supported narration voice.")
    rate = body.get("rate", 1.0)
    if type(rate) not in (int, float) or not math.isfinite(rate) or not 0.75 <= rate <= 1.25:
        raise ValueError("Choose a speaking rate between 0.75 and 1.25.")
    if body.get("preview") is True:
        return voice, rate, [{"text": VOICE_PRESETS[voice][2], "start_ms": 0}]
    segments = body.get("segments")
    if not isinstance(segments, list) or not 1 <= len(segments) <= 30:
        raise ValueError("Choose one to 30 narration segments.")
    cleaned = []
    previous_start = -1
    for entry in segments:
        if not isinstance(entry, dict):
            raise ValueError("Invalid narration segment.")
        text, start = entry.get("text"), entry.get("start_ms", 0)
        if (not isinstance(text, str) or not 1 <= len(text.strip()) <= 160
                or any(ord(char) < 32 or 0xD800 <= ord(char) <= 0xDFFF for char in text)
                or type(start) is not int or not previous_start < start < MAX_DURATION_MS):
            raise ValueError("Enter up to 160 characters per segment and use increasing timeline positions.")
        end = entry.get("end_ms", MAX_DURATION_MS)
        if type(end) is not int or not start < end <= MAX_DURATION_MS:
            raise ValueError("Choose a valid narration time range.")
        cleaned.append({"text": text.strip(), "start_ms": start, "end_ms": end})
        previous_start = start
    return voice, rate, cleaned


def write_track(root, name, pin, rate, segments, target):
    model = root / f"{name}.onnx"
    config = root / f"{name}.onnx.json"
    for path, key, maximum in ((model, "model_sha256", 80 * 1024**2), (config, "config_sha256", 65536)):
        if path.is_symlink() or not 0 < path.stat().st_size <= maximum:
            raise RuntimeError("The installed narration model is invalid.")
        with path.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != pin[key]:
                raise RuntimeError("The installed narration model has changed.")

    from piper import PiperVoice, SynthesisConfig

    voice = PiperVoice.load(model, config_path=config, use_cuda=False)
    synthesis = SynthesisConfig(length_scale=1 / rate)
    sample_rate = voice.config.sample_rate
    if sample_rate != 22050:
        raise RuntimeError("The narration model returned an unsupported sample rate.")
    cues = []
    with wave.open(str(target), "wb") as stream:
        stream.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        position = 0
        for segment in segments:
            start = round(segment["start_ms"] * sample_rate / 1000)
            if start < position:
                raise ValueError("Narration overlaps the next segment. Adjust the script or start times.")
            if start > position:
                stream.writeframesraw(b"\x00\x00" * (start - position))
            position = start
            for chunk in voice.synthesize(segment["text"], syn_config=synthesis):
                samples = chunk.audio_int16_bytes
                position += len(samples) // 2
                if 1000 * position > MAX_DURATION_MS * sample_rate:
                    raise ValueError("Narration is limited to 120 seconds.")
                stream.writeframesraw(samples)
            end = round(position * 1000 / sample_rate)
            if end <= segment["start_ms"]:
                raise ValueError("A narration segment produced no audio.")
            if end > segment.get("end_ms", MAX_DURATION_MS):
                raise ValueError("Narration is longer than its scene. Shorten the script or increase the speaking rate.")
            cues.append({"start_ms": segment["start_ms"], "end_ms": end, "text": segment["text"]})
    return {"bytes": target.stat().st_size, "duration_ms": round(position * 1000 / sample_rate), "cues": cues}


def synthesize(inputs, body):
    voice, rate, segments = settings(body, voice_manifest())
    with tempfile.TemporaryDirectory(prefix=".narration-", dir=inputs) as directory:
        target = Path(directory) / "voice.wav"
        process = subprocess.run(
            [sys.executable, "-I", "-B", __file__, str(target)],
            input=json.dumps({"voice": voice, "rate": rate, "segments": segments}),
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90, text=True,
        )
        response = json.loads(process.stdout or "{}")
        if process.returncode:
            raise ValueError(response.get("error", "Narration could not be generated. Try a shorter script."))
        if not 44 < target.stat().st_size <= MAX_TRACK_BYTES:
            raise ValueError("The generated narration is outside the export limit.")
        filename = f"narration-{uuid.uuid4()}.wav"
        os.link(target, inputs / filename)
        return {**response, "file": filename, "voice": voice}


if __name__ == "__main__":
    cpus = sorted(os.sched_getaffinity(0))[:2]
    os.sched_setaffinity(0, cpus)
    available = voice_manifest()
    try:
        voice, rate, segments = settings(json.load(sys.stdin), available)
        print(json.dumps(write_track(VOICE_ROOT, voice, available[voice], rate, segments, Path(sys.argv[1]))))
    except ValueError as error:
        print(json.dumps({"error": str(error)}))
        raise SystemExit(1)
