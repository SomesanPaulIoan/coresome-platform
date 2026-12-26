#!/usr/bin/env python3
"""Verify the signed Ollama replacement in its managed application."""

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

DIGEST = "sha256:b3d0ac254545dc4ea8e4d6d9cc0a3b770533d53c0c5243a392a1ac993147761c"
CLASSIC_ID = "sha256:bc5f5be4cba9071b3c98a9dc993c3dd0cd7a4e35398146b51d4c11565c38be1b"
IMAGE = "100.106.202.56:9500/phase21-2/ollama-remediated@" + DIGEST
SCOPES = {
    "rig1-4080": ("rig1", "NVIDIA GeForce RTX 4080", DIGEST, False),
    "rig1-4080-super": ("rig1", "NVIDIA GeForce RTX 4080 SUPER", DIGEST, False),
    "rig2": ("rig2", "NVIDIA GeForce RTX 4090", DIGEST, False),
    "rig3": ("rig3", "NVIDIA GeForce RTX 5080", CLASSIC_ID, True),
    "rig4": ("rig4", "NVIDIA GeForce RTX 5080", CLASSIC_ID, True),
}
CACHE = "ollama-qwen2.5-0.5b"
PROBE = """
import json
import time
import urllib.request

def get(address, path):
    with urllib.request.urlopen(address + path, timeout=10) as response:
        return json.load(response)

app = "http://127.0.0.1:8899"
upstream = "http://127.0.0.1:11434"
meta = get(app, "/api/meta")
assert any(model["id"] == "qwen2.5:0.5b" and model["state"] == "ready" for model in meta["models"])
version = get(upstream, "/api/version")["version"]
body = json.dumps({"model": "qwen2.5:0.5b", "prompt": "Name three colors in one short sentence.",
                   "max_tokens": 16, "num_ctx": 1024}).encode()
request = urllib.request.Request(app + "/api/generate", data=body,
                                 headers={"Content-Type": "application/json"})
started = time.monotonic()
try:
    with urllib.request.urlopen(request, timeout=90) as response:
        result = json.load(response)
except TimeoutError as error:
    loaded_models = get(upstream, "/api/ps").get("models", [])
    raise RuntimeError(f"Ollama {version} timed out after 90 seconds; {len(loaded_models)} runners loaded") from error
assert result["done"] and result["response"].strip() and result["eval_count"] > 0
metrics = {key: result[key] for key in ("model", "eval_count", "tokens_per_second", "load_duration_s")}
metrics.update(version=version, elapsed_seconds=round(time.monotonic() - started, 3))
print("CORESOME_QUALIFICATION_JSON=" + json.dumps(metrics))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rig, gpu, image_id, same_numa = SCOPES[args.scope]
    revision = json.loads((ROOT / "models/cache" / (CACHE + ".json")).read_bytes())["revision"]
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        if any(item["host_id"] == rig and item["status"] not in {"FAILED", "TERMINATED"}
               for item in overview["instances"]):
            raise RuntimeError(f"{rig} already has a workload.")
        host = next(item for item in overview["hosts"] if item["host_id"] == rig)
        if not any(row["cache_id"] == CACHE and row["state"] == "ready" and row["revision"] == revision
                   for row in host["model_cache"]["entries"]):
            raise RuntimeError(f"The exact Ollama model cache is unavailable on {rig}.")
        with tempfile.TemporaryDirectory(prefix="coresome-phase21-2-ollama-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(), image_ref=IMAGE, image_id=image_id,
                registry_digest=DIGEST, template_id="ollama", template_version="phase5s", cuda_version="12.8.1",
                suite="phase21-2-ollama-remediation", rig=rig, gpu_models=[gpu], gpu_count=1,
                require_same_numa=same_numa, custom_script=PROBE, workload_timeout_s=130,
                model_id=CACHE, model_cache_ids=[CACHE], model_cache_revisions={CACHE: revision},
            )
        for field in ("gpu_uuids", "gpu_topologies", "host_key_fingerprint", "deployment_id"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / f"ollama-remediation-{args.scope}.json").write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
