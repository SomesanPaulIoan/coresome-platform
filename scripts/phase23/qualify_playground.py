#!/usr/bin/env python3
"""Probe managed streaming and compare fixed direct Ollama routes on timeout."""

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase21_2.qualify_ollama_remediation import CACHE, DIGEST, IMAGE, SCOPES
from tools.live_qualification import ControlBridge, qualify_case, request_ok


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--replacement", action="store_true")
    parser.add_argument("--direct-cold-first", action="store_true",
                        help="Measure the first native request, then test the managed stream with a resident runner.")
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    rig, gpu, local_id, same_numa = SCOPES[args.scope]
    revision = json.loads((ROOT / "models/cache" / (CACHE + ".json")).read_text())["revision"]
    image, digest = IMAGE, DIGEST
    if not args.replacement:
        evidence = {"rig1-4080": "r1-4080", "rig1-4080-super": "r1-4080s",
                    "rig2": "r2-4090", "rig3": "r3-5080", "rig4": "r4-5080"}[args.scope]
        previous = json.loads((ROOT / f"docs/evidence/phase5_final/requalification/ollama-{evidence}.json").read_text())["result"]
        image, local_id, digest = (previous[field] for field in ("image_ref", "image_id", "registry_digest"))
    names = ("application_server", "creator_a14b", "creator_capabilities", "creator_media", "creator_narration",
             "creator_queue", "creator_qwen_image", "creator_wan_i2v", "creator_storyboard", "creator_storyboard_cpu")
    modules = {name + ".py": (ROOT / "coresome" / (name + ".py")).read_text() for name in names}
    probe = f"MODULES = {modules!r}\nNATIVE_FIRST = {args.direct_cold_first!r}\n" + Path(__file__).with_name(
        "probe_playground.py"
    ).read_text()
    if args.output.exists():
        parser.error("Choose a new evidence path.")
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == rig)
        if any(card.get("instance_id") for card in overview["gpus"] if card["host_id"] == rig):
            raise RuntimeError("The chosen Ollama host already has active claims.")
        if not any(item["cache_id"] == CACHE and item["state"] == "ready" and item["revision"] == revision
                   for item in host["model_cache"]["entries"]):
            raise RuntimeError("The exact Ollama checkpoint is unavailable on the target host.")
        with tempfile.TemporaryDirectory(prefix="coresome-playground-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref=image, image_id=local_id, registry_digest=digest,
                template_id="ollama", template_version="phase5s", cuda_version="12.8.1",
                suite="ollama-playground-replacement" if args.replacement else "ollama-playground",
                rig=rig, gpu_models=[gpu], gpu_count=1, require_same_numa=same_numa,
                model_id=CACHE, model_cache_ids=[CACHE], model_cache_revisions={CACHE: revision},
                custom_script=probe, workload_timeout_s=320,
            )
        for field in ("deployment_id", "gpu_uuids", "gpu_topologies", "host_key_fingerprint", "image_ref", "name"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        result["base_model_revision"] = revision
        result["preflight_target_claims"] = 0
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
