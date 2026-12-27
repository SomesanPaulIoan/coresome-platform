#!/usr/bin/env python3
"""Verify pinned Piper presets locally without publishing or importing their weights to the fleet cache."""

import argparse
import hashlib
import io
import json
import os
import shutil
import tempfile
import time
import urllib.request
import wave
from importlib.metadata import version
from pathlib import Path


REVISION = "cf910fb59f1d79ab3b625a63993a108751c6c25d"
ORIGIN = "https://huggingface.co/rhasspy/piper-voices/resolve/" + REVISION
VOICES = {
    "en/en_US/joe": ("en_US-joe-medium", "abf4b998e34045cbd00eaf050de2de620f81ded6eb8b85a24b022a1c2b3f08d2",
                     "CC0", "The morning opens over the island."),
    "ro/ro_RO/mihai": ("ro_RO-mihai-medium", "ac9e1be65c059279c53500f11e8c276657c7e48a2d33b733add35dbe75748e29",
                       "CC0", "Dimineața se deschide deasupra insulei."),
    "de/de_DE/thorsten": ("de_DE-thorsten-medium", "fd270eb3d1ebf91d763f8a0f949b1b1bebdfefaea18c3aaf8577dd34536e064f",
                          "CC0", "Der Morgen erwacht über der Insel."),
    "es/es_ES/davefx": ("es_ES-davefx-medium", "d2c9224e122321aac3c33343957fff4d0f465226cb74c66b0f520ca3f8c0dd07",
                        "CC0", "La mañana despierta sobre la isla."),
    "fr/fr_FR/mls": ("fr_FR-mls-medium", "0ed223f78466917f2bae05ee90096ce69ab1fdeb251f55590d0e7422d234e162",
                     "CC BY 4.0", "Le jour se lève au-dessus de l’île."),
}


def fetch(destination, path, limit, digest=None):
    with urllib.request.urlopen(f"{ORIGIN}/{path}", timeout=45) as response:
        contents = response.read(limit + 1)
    if not contents or len(contents) > limit or digest and hashlib.sha256(contents).hexdigest() != digest:
        raise ValueError(f"Unverified or oversized asset: {path}")
    destination.write_bytes(contents)
    return hashlib.sha256(contents).hexdigest()


def load_asset(destination, path, limit, digest=None, local=None):
    if local is None or not (local / destination.name).is_file():
        return fetch(destination, path, limit, digest)
    with (local / destination.name).open("rb") as stream:
        contents = stream.read(limit + 1)
    checksum = hashlib.sha256(contents).hexdigest()
    if not contents or len(contents) > limit or digest and checksum != digest:
        raise ValueError(f"Unverified or oversized local asset: {destination.name}")
    destination.write_bytes(contents)
    return checksum


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--voice", action="append", choices=[voice[0] for voice in VOICES.values()])
    parser.add_argument("--local", type=Path, help="Reuse downloaded assets from the pinned revision.")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new report path.")
    cpus = sorted(os.sched_getaffinity(0))[:2]
    os.sched_setaffinity(0, cpus)
    from piper import PiperVoice

    if version("piper-tts") != "1.7.0":
        parser.error("Use the pinned Piper 1.7.0 test environment.")
    reports = []
    with tempfile.TemporaryDirectory(prefix="coresome-piper-evaluation-") as directory:
        root = Path(directory)
        usage = shutil.disk_usage(root)
        if usage.free - 128 * 1024**2 < usage.total // 5:
            parser.error("The local disk cannot fit the pinned candidate while preserving 20 percent free space.")
        for folder, (name, digest, license_name, script) in VOICES.items():
            if args.voice and name not in args.voice:
                continue
            path = f"{folder}/medium"
            model_path = root / f"{name}.onnx"
            config_path = model_path.with_suffix(".onnx.json")
            model_hash = load_asset(model_path, f"{path}/{name}.onnx", 80 * 1024**2, digest, args.local)
            config_hash = load_asset(config_path, f"{path}/{name}.onnx.json", 65536, local=args.local)
            card = root / f"{name}-MODEL_CARD"
            card_hash = load_asset(card, f"{path}/MODEL_CARD", 65536, local=args.local)
            recorded_licenses = [line.removeprefix("* License: ").strip().replace("-", " ")
                                 for line in card.read_text().splitlines() if line.startswith("* License: ")]
            if recorded_licenses != [license_name]:
                raise ValueError(f"The pinned model card does not declare the expected dataset license {license_name}.")
            started = time.monotonic()
            voice = PiperVoice.load(model_path, config_path=config_path, use_cuda=False)
            load_ms = round((time.monotonic() - started) * 1000)
            audio = io.BytesIO()
            started = time.monotonic()
            with wave.open(audio, "wb") as stream:
                voice.synthesize_wav(script, stream)
            synth_ms = round((time.monotonic() - started) * 1000)
            with wave.open(io.BytesIO(audio.getvalue()), "rb") as stream:
                seconds = stream.getnframes() / stream.getframerate()
                reports.append({"voice": name, "text": script, "dataset_license": license_name, "model_sha256": model_hash,
                                "config_sha256": config_hash, "model_card_sha256": card_hash, "sample_rate_hz": stream.getframerate(),
                                "model_bytes": model_path.stat().st_size, "load_ms": load_ms, "synthesis_ms": synth_ms,
                                "audio_seconds": round(seconds, 3), "commercial_activation": False})
            del voice
            model_path.unlink()
    args.output.write_text(json.dumps({"revision": REVISION, "cpu_affinity_count": len(cpus),
                                       "piper_version": version("piper-tts"), "onnxruntime_version": version("onnxruntime"),
                                       "engine_license": "GPL-3.0-or-later", "voices": reports},
                                      ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
