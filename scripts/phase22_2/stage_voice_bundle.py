#!/usr/bin/env python3
"""Stage the pinned, commercially usable voice assets for the signed runtime."""

import argparse
import hashlib
import json
import shutil
import zipfile
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPENDENCIES = ROOT / "containers/creator-narration/dependencies.json"
WEIGHTS = ROOT / "docs/evidence/commercial-activation/voice-weights.json"
SOURCES = {
    "piper1-gpl-1.7.0.tar.gz": "1fae26c92cd584671122157f3fd5d5500188906f370ad53e0f88e726ebe2e11d",
    "espeak-ng-724808c.tar.gz": "26b71dc68bb364f7c2130bec4cacd223a9ece469662c40f1c5234e404590208d",
}
NOTICES = {
    "en_US-joe-medium": "Joe · OHF Voice recordings, CC0. Piper weights, MIT.",
    "ro_RO-mihai-medium": "Mihai · OHF Voice recordings, CC0. Piper weights, MIT.",
    "de_DE-thorsten-medium": "Thorsten · Thorsten Voice recordings, CC0. Piper weights, MIT.",
    "es_ES-davefx-medium": "Davefx · OHF Voice recordings, CC0. Piper weights, MIT.",
    "fr_FR-gilles-medium": "Gilles · CSS10 French recordings by Gilles G. Le Blanc, CC0. Piper weights, MIT.",
}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def stage(wheels, voices, sources, output):
    verified = json.loads(WEIGHTS.read_text())
    if verified["artifact_repository_license"] != "MIT":
        raise RuntimeError("The pinned publisher license must permit model distribution.")

    for name, pin in SOURCES.items():
        path = sources / name
        if path.is_symlink() or digest(path) != pin:
            raise RuntimeError(f"The corresponding source archive differs from the release pin: {name}.")

    assets = {}
    manifest = []
    for voice in verified["voices"]:
        name = voice["voice"]
        if voice["dataset_license"] != "CC0" or voice["training_base_license"] != "CC0-1.0":
            raise RuntimeError(f"The training lineage is not approved for {name}.")
        for suffix, hash_field in ((".onnx", "model_sha256"), (".onnx.json", "config_sha256"), ("-MODEL_CARD", "model_card_sha256")):
            path = voices / (name + suffix)
            if path.is_symlink() or digest(path) != voice[hash_field]:
                raise RuntimeError(f"The exact voice asset is missing or has changed for {name}.")
            assets[path.name] = path
        manifest.append({
            "voice": name, "commercial_approved": True, "notice": NOTICES[name],
            "model_sha256": voice["model_sha256"], "config_sha256": voice["config_sha256"],
            "model_card_sha256": voice["model_card_sha256"], "source": voice["source"],
            "dataset_license": voice["dataset_license"],
        })
    if {entry["voice"] for entry in manifest} != set(NOTICES):
        raise RuntimeError("The release requires all five pinned voices.")
    base = voices / "nl_BE-rdh-medium-MODEL_CARD"
    if base.is_symlink() or digest(base) != verified["base_model_card_sha256"]:
        raise RuntimeError("The base voice card has changed.")

    trusted = json.loads(DEPENDENCIES.read_text())
    packages = {}
    for path in sorted(wheels.glob("*.whl")):
        if path.is_symlink():
            raise RuntimeError("Use direct wheel files.")
        with zipfile.ZipFile(path) as wheel:
            metadata_name, = (name for name in wheel.namelist() if name.endswith(".dist-info/METADATA"))
            metadata = BytesParser().parsebytes(wheel.read(metadata_name))
        name = metadata["Name"].lower().replace("_", "-")
        version = metadata["Version"]
        pin = {"version": version, "filename": path.name, "sha256": digest(path)}
        if name in packages or name not in trusted or any(trusted[name][key] != value for key, value in pin.items()):
            raise RuntimeError(f"Unqualified Python dependency: {name}.")
        packages[name] = trusted[name]
    if packages.keys() != trusted.keys():
        raise RuntimeError("Provide the complete approved dependency wheel set.")

    output.mkdir()
    (output / "voices").mkdir()
    (output / "wheelhouse").mkdir()
    (output / "corresponding-source").mkdir()
    for name in SOURCES:
        shutil.copyfile(sources / name, output / "corresponding-source" / name)
    shutil.copyfile(base, output / "voices" / base.name)
    shutil.copyfile(ROOT / "containers/creator-narration/NOTICES.md", output / "corresponding-source/NOTICES.md")
    for name, path in assets.items():
        shutil.copyfile(path, output / "voices" / name)
    for pin in packages.values():
        shutil.copyfile(wheels / pin["filename"], output / "wheelhouse" / pin["filename"])
    (output / "voices" / "manifest.json").write_text(json.dumps({
        "revision": verified["revision"], "voices": manifest, "engine_license": verified["engine_license"],
        "wheel_pins": packages,
    }, indent=2) + "\n")
    (output / "wheelhouse" / "requirements.txt").write_text("".join(
        f"{name}=={pin['version']} --hash=sha256:{pin['sha256']}\n" for name, pin in sorted(packages.items())
    ))
    shutil.copyfile(ROOT / "containers/creator-narration/Dockerfile", output / "Dockerfile")
    return {"staged_voices": len(manifest), "pinned_dependencies": len(packages),
            "manifest_sha256": digest(output / "voices" / "manifest.json"), "customer_activated": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wheels", type=Path, required=True)
    parser.add_argument("--voices", type=Path, required=True)
    parser.add_argument("--sources", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.wheels, args.voices, args.sources, args.output), indent=2))


if __name__ == "__main__":
    main()
