#!/usr/bin/env python3
"""Measure a scheduler-owned four-GPU Wan candidate without publishing it."""

import argparse
import base64
import json
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.live_qualification import ControlBridge, qualify_case, request_ok
from scripts.phase21_1.reserve_wan_candidate import CACHE_ID, CONTROLLER, MANIFEST

IMAGE = "sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488"
SHARED_CACHE = "wan2.2-ti2v-5b"


def interrupted(*_):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wait-cache", type=int, default=0, help="Seconds to wait for the in-flight cache lease.")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text())
    cache_ids = {
        CACHE_ID: manifest["revision"],
        SHARED_CACHE: json.loads((ROOT / "models/cache" / (SHARED_CACHE + ".json")).read_text())["revision"],
    }
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", CONTROLLER)
    try:
        until = time.monotonic() + args.wait_cache
        while True:
            overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
            host = next(item for item in overview["hosts"] if item["host_id"] == "rig2")
            cache = {item["cache_id"]: item for item in host["model_cache"]["entries"]}
            entries = [
                cache.get(cache_id, {}).get("state") == "ready"
                and cache[cache_id]["revision"] == revision
                for cache_id, revision in cache_ids.items()
            ]
            active = [row for row in overview["instances"] if row["host_id"] == "rig2"
                      and row["status"] not in ("FAILED", "TERMINATED")]
            if all(entries) and not active:
                break
            if time.monotonic() >= until:
                raise RuntimeError("The exact cache revisions are unavailable or Rig 2 has active workloads.")
            time.sleep(20)

        with tempfile.TemporaryDirectory(prefix="coresome-wan-a14b-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + IMAGE,
                image_id=IMAGE, registry_digest=IMAGE, template_id="comfyui-video", template_version="phase5s",
                cuda_version="12.8", suite="phase21-wan-a14b", rig="rig2",
                gpu_models=["NVIDIA GeForce RTX 4090"], gpu_count=4,
                model_cache_ids=list(cache_ids), model_cache_revisions=cache_ids,
                custom_script=(ROOT / "scripts/phase21_1/probe_wan_a14b.py").read_text(),
                workload_timeout_s=480,
            )
        workload = result["workload"]
        if set(workload.pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
            raise RuntimeError("The candidate did not see exactly the reserved GPUs.")
        payload = base64.b64decode(workload.pop("artifact_base64"), validate=True)
        for key in ("host_key_fingerprint", "gpu_topologies"):
            result.pop(key, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        (args.output / "wan-a14b.mp4").write_bytes(payload)
        (args.output / "wan-a14b.json").write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
