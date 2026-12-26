#!/usr/bin/env python3
"""Check the already signed Ubuntu replacement on the remaining GPU families."""

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.live_qualification import ControlBridge, qualify_case, request_ok, wait_for, workload_script

DIGEST = "sha256:4eec69c82c87a59616ad8868d12c6438eae76fb4d37512091654e0d4e537cdf2"
CLASSIC_ID = "sha256:8ee60ffda89874f8688b0100a99e49ebdbf81a44896dae46c383da89e28057c2"


def interrupted(*_):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        cases = [
            ("rig1", "NVIDIA GeForce RTX 4080", DIGEST),
            ("rig1", "NVIDIA GeForce RTX 4080 SUPER", DIGEST),
            ("rig3", "NVIDIA GeForce RTX 5080", CLASSIC_ID),
        ]
        for rig, model, image_id in cases:
            filename = f"ubuntu-{rig}-{model.removeprefix('NVIDIA GeForce RTX ').lower().replace(' ', '-')}.json"
            evidence = args.output / filename
            if evidence.exists():
                recorded = json.loads(evidence.read_text())
                if (recorded["registry_digest"], recorded["image_id"], recorded["terminated"]) != (DIGEST, image_id, True):
                    raise RuntimeError(f"Unexpected result already at {evidence}")
                continue

            def capacity_restored():
                overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
                host = next(item for item in overview["hosts"] if item["host_id"] == rig)
                storage = host.get("storage") or {}
                return host["status"] == "ONLINE" and all(
                    storage.get(field, 0) > 0
                    for field in ("included_vcpus_per_gpu", "included_workspace_gib_per_gpu")
                )

            wait_for(capacity_restored, timeout=90, interval=5, label=f"{rig} included resources")
            with tempfile.TemporaryDirectory(prefix="coresome-ubuntu-canary-") as directory:
                key = Path(directory) / "key"
                subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
                result = qualify_case(
                    bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                    key.with_suffix(".pub").read_text().strip(),
                    image_ref="100.106.202.56:9500/coresome/cuda-ubuntu@" + DIGEST,
                    image_id=image_id, registry_digest=DIGEST, template_id="ubuntu-cuda",
                    template_version="phase5s", cuda_version="12.8.1",
                    suite="phase21-ubuntu-remediation", rig=rig, gpu_models=[model], gpu_count=1,
                    custom_script=workload_script("ubuntu-cuda", 1, expected_models=[model]),
                    workload_timeout_s=180,
                )
            for field in ("gpu_uuids", "gpu_topologies", "host_key_fingerprint", "deployment_id"):
                result.pop(field, None)
            result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
            evidence.write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
