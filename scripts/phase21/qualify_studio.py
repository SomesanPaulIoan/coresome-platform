#!/usr/bin/env python3
"""Measure Creator Studio in one scheduler-owned Rig 2 qualification instance."""

import argparse
import base64
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.live_qualification import ControlBridge, qualify_case
from tools.phase3d_creative_qualification import CREATIVE_MONITOR, CREATIVE_PERSISTENCE_PROBE, creative_runtime_diagnostics

DIGEST = "sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488"
REVISION = "5df3a4a3ed0628002308022198249dbbbd045d09"


if __name__ == "__main__":
    import signal

    def interrupted(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, interrupted)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workload-timeout", type=int, default=630)
    parser.add_argument("--stop-start", action="store_true")
    parser.add_argument("--storyboard", action="store_true", help="Use the already qualified Rig 3 local Ollama profile.")
    parser.add_argument("--local-storyboard", action="store_true", help="Mount the approved CPU planner in the video workspace.")
    parser.add_argument(
        "--storyboard-model", choices=("qwen2.5-coder:7b", "mistral:7b"), default="qwen2.5-coder:7b",
    )
    parser.add_argument("--candidate", action="store_true", help="Run the candidate bridge on an isolated loopback port.")
    args = parser.parse_args()
    if args.storyboard and args.local_storyboard:
        parser.error("Choose either the Ollama provider or the in-workspace planner.")
    args.output.mkdir(parents=True, exist_ok=True)
    probe = args.probe.read_text().replace("# CREATIVE_MONITOR", CREATIVE_MONITOR)
    if args.storyboard_model != "qwen2.5-coder:7b":
        if not (args.storyboard and args.candidate):
            parser.error("A different planner requires the isolated storyboard candidate.")
        probe = probe.replace("qwen2.5-coder:7b", args.storyboard_model)
    if args.candidate:
        names = ("application_server", "creator_a14b", "creator_capabilities", "creator_media",
                 "creator_narration", "creator_queue", "creator_qwen_image", "creator_wan_i2v",
                 "creator_storyboard", "creator_storyboard_cpu")
        candidate = {name + ".py": (ROOT / "coresome" / (name + ".py")).read_text() for name in names}
        if args.storyboard_model != "qwen2.5-coder:7b":
            candidate["application_server.py"] = candidate["application_server.py"].replace(
                'STORYBOARD_MODELS = {"qwen2.5-coder:7b"}',
                "STORYBOARD_MODELS = {" + repr(args.storyboard_model) + "}",
            )
        probe = "CANDIDATE = " + repr(candidate) + "\n" + probe
    if args.storyboard:
        cache, rig = {
            "qwen2.5-coder:7b": ("ollama-qwen2.5-coder-7b", "rig3"),
            "mistral:7b": ("ollama-mistral-7b", "rig4"),
        }[args.storyboard_model]
        baseline = json.loads((ROOT / f"docs/evidence/phase3d-{cache}-{rig}-5080.json").read_text())["result"]
        configuration = {
            "rig": rig, "gpu_models": ["NVIDIA GeForce RTX 5080"],
            "template_id": "ollama", "template_version": "phase3b",
            "image_ref": baseline["image_ref"], "image_id": baseline["image_id"],
            "registry_digest": baseline["registry_digest"], "model_id": cache,
            "model_cache_ids": [cache], "require_same_numa": True, "cuda_version": "12.8.1",
            "model_cache_revisions": {
                cache: json.loads((ROOT / f"models/cache/{cache}.json").read_text())["revision"],
            },
        }
    else:
        configuration = {
            "rig": "rig2", "gpu_models": ["NVIDIA GeForce RTX 4090"],
            "template_id": "comfyui-video", "template_version": "phase5s", "cuda_version": "12.8",
            "image_ref": "100.106.202.56:9500/phase20/comfyui-remediated@" + DIGEST,
            "image_id": DIGEST, "registry_digest": DIGEST, "model_id": "comfyui-video-wan22-ti2v-5b",
            "model_cache_ids": ["wan2.2-ti2v-5b"], "model_cache_revisions": {"wan2.2-ti2v-5b": REVISION},
        }
        if args.local_storyboard:
            path = ROOT / "models/cache/qwen3-0.6b.json"
            configuration["model_cache_ids"].append("qwen3-0.6b")
            configuration["model_cache_revisions"]["qwen3-0.6b"] = json.loads(path.read_bytes())["revision"]
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        with tempfile.TemporaryDirectory(prefix="coresome-phase21-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                gpu_count=1, suite="phase21-storyboard" if args.storyboard else "phase21-creator",
                **configuration,
                custom_script=probe,
                workload_timeout_s=args.workload_timeout, workload_diagnostics=None if args.storyboard else creative_runtime_diagnostics,
                persistent_output_probe=CREATIVE_PERSISTENCE_PROBE if args.stop_start else None,
            )
        workload = result["workload"]
        if workload.pop("visible_gpu_ids") != result.pop("gpu_uuids"):
            raise RuntimeError("The canary did not see exactly its selected GPU.")
        result.pop("host_key_fingerprint", None)
        result.pop("gpu_topologies", None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        for name, encoded in workload.pop("demo_files", {}).items():
            if name in {"vertical.mp4", "connected.mp4", "continuity.jpg", "portrait.jpg", "vertical-15s.mp4", "vertical-30s.mp4", "vertical-60s.mp4"}:
                (args.output / name).write_bytes(base64.b64decode(encoded, validate=True))
        (args.output / "gpu.json").write_text(json.dumps(result, indent=2) + "\n")
        print("GPU qualification instance terminated and mining restored.")
    finally:
        bridge.close()


if __name__ == "__main__":
    main()
