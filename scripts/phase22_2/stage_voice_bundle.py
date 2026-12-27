#!/usr/bin/env python3
"""Stage reproducible, inactive narration assets for a signed Creator Studio image candidate."""

import argparse
import hashlib
import json
import shutil
import zipfile
from email.parser import BytesParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEPENDENCIES = ROOT / "containers/creator-narration/dependencies.json"
NOTICES = {
    "en_US-joe-medium": "Joe · OHF Voice CC0 source recordings. Piper model distributed under MIT terms.",
    "ro_RO-mihai-medium": "Mihai · OHF Voice CC0 source recordings. Piper model distributed under MIT terms.",
    "de_DE-thorsten-medium": "Thorsten · Thorsten Voice CC0 source recordings. Piper model distributed under MIT terms.",
    "es_ES-davefx-medium": "Davefx · CC0 claims from the pinned voice card. Exact contributor provenance under review.",
    "fr_FR-mls-medium": "French MLS · Multilingual LibriSpeech, CC BY 4.0, https://openslr.org/94/.",
}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def stage(wheels, voices, output):
    measured = json.loads((ROOT / "docs/evidence/phase22/piper-multilingual.json").read_text())
    verified = json.loads((ROOT / "docs/evidence/phase22-2/voice-source-verification.json").read_text())
    if measured["revision"] != verified["revision"] or verified["artifact_repository_license"] != "mit":
        raise RuntimeError("The exact publisher revision and license must match the measured candidate.")

    assets = {}
    manifest = []
    for voice in measured["voices"]:
        name = voice["voice"]
        card = verified["cards"][name]
        if not card["matches_qualified_model_card"] or card["dataset_license"].replace("-", " ") != voice["dataset_license"]:
            raise RuntimeError(f"The measured source card is inconsistent for {name}.")
        for suffix, hash_field in ((".onnx", "model_sha256"), (".onnx.json", "config_sha256"), ("-MODEL_CARD", "model_card_sha256")):
            path = voices / (name + suffix)
            if path.is_symlink() or digest(path) != voice[hash_field]:
                raise RuntimeError(f"The exact voice asset is missing or has changed for {name}.")
            assets[path.name] = path
        manifest.append({
            "voice": name, "commercial_approved": False, "notice": NOTICES[name],
            "model_sha256": voice["model_sha256"], "config_sha256": voice["config_sha256"],
            "model_card_sha256": voice["model_card_sha256"], "source": card["source"],
            "dataset_license": voice["dataset_license"],
        })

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
    for name, path in assets.items():
        shutil.copyfile(path, output / "voices" / name)
    for pin in packages.values():
        shutil.copyfile(wheels / pin["filename"], output / "wheelhouse" / pin["filename"])
    (output / "voices" / "manifest.json").write_text(json.dumps({
        "revision": measured["revision"], "voices": manifest, "engine_license": measured["engine_license"],
        "wheel_pins": packages, "status": "staged-inactive",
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
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(json.dumps(stage(args.wheels, args.voices, args.output), indent=2))


if __name__ == "__main__":
    main()
