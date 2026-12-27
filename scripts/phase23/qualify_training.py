#!/usr/bin/env python3
"""Verify bounded customer-dataset LoRA, checkpoint resume and adapter reload."""

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.live_qualification import ControlBridge, qualify_case, request_ok


MODEL = "qwen3-0.6b"
DIGEST = "sha256:a355091411dacb45f1ada84689be0fdd9efb97f852199c1e194d5b696ac70040"
SCOPES = {
    "blackwell-lora": ("rig4", "NVIDIA GeForce RTX 5080", "lora",
                       "sha256:0c81c93f654fab9d4928edc9879624d3b5be7efa6173095ad3a76e41a70fe776"),
    "ada-qlora": ("rig1", "NVIDIA GeForce RTX 4080 SUPER", "qlora", DIGEST),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--guided", action="store_true", help="Exercise the candidate Training Studio API.")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new evidence path.")
    rig, gpu, mode, local_id = SCOPES[args.scope]
    if args.guided and mode != "lora":
        parser.error("The guided candidate targets the Blackwell LoRA scope.")
    revision = json.loads((ROOT / "models/cache/qwen3-0.6b.json").read_text())["revision"]
    parts = {name: (ROOT / "examples" / name).read_text() for name in ("training_dataset.py", "finetune_lora.py")}
    probe_name = "probe_training.py"
    if args.guided:
        modules = ("application_server", "training_studio", "creator_a14b", "creator_capabilities", "creator_media",
                   "creator_queue", "creator_qwen_image", "creator_wan_i2v", "creator_storyboard", "creator_storyboard_cpu")
        parts.update({name + ".py": (ROOT / "coresome" / (name + ".py")).read_text() for name in modules})
        probe_name = "probe_training_studio.py"
    probe = f"SOURCES = {parts!r}\nMODE = {mode!r}\n" + Path(__file__).with_name(probe_name).read_text()
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == rig)
        if any(card.get("instance_id") for card in overview["gpus"] if card["host_id"] == rig):
            raise RuntimeError("The target training host already has active claims.")
        if not any(item["cache_id"] == MODEL and item["revision"] == revision and item["state"] == "ready"
                   for item in host["model_cache"]["entries"]):
            raise RuntimeError("The exact training base is not ready in the target host cache.")
        with tempfile.TemporaryDirectory(prefix="coresome-training-canary-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase5s/pytorch-cuda-finetune@" + DIGEST,
                image_id=local_id, registry_digest=DIGEST, template_id="pytorch-finetune",
                template_version="phase5s", cuda_version="12.8",
                suite="training-studio-qualification" if args.guided else "dataset-lora-qualification",
                rig=rig, gpu_models=[gpu], gpu_count=1, require_same_numa=rig == "rig4",
                model_id=MODEL, model_cache_ids=[MODEL], model_cache_revisions={MODEL: revision},
                custom_script=probe, workload_timeout_s=390,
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
