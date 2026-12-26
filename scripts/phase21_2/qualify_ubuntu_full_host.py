#!/usr/bin/env python3
"""Requalify the signed Ubuntu replacement at the host's supported maximum."""

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase21_2.catalog_ubuntu import DIGEST, NEW_IMAGE, SCOPES
from tools.live_qualification import ControlBridge, qualify_case, request_ok, workload_script


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rig", choices=SCOPES, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    models, count, local_id = SCOPES[args.rig]
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        if any(row["host_id"] == args.rig and row["status"] not in {"FAILED", "TERMINATED"}
               for row in overview["instances"]):
            raise RuntimeError("The host already has a workload.")
        expected = sorted(gpu["model"] for gpu in overview["gpus"]
                          if gpu["host_id"] == args.rig and gpu["commercial_qualified"])
        if len(expected) != count or set(expected) != models:
            raise RuntimeError("The actual inventory differs from the commercial Ubuntu scope.")
        with tempfile.TemporaryDirectory(prefix="coresome-phase21-2-ubuntu-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref=NEW_IMAGE,
                image_id=local_id, registry_digest=DIGEST, template_id="ubuntu-cuda",
                template_version="phase5s", cuda_version="12.8.1",
                suite="phase21-2-ubuntu-remediation", rig=args.rig, gpu_models=sorted(models), gpu_count=count,
                custom_script=workload_script("ubuntu-cuda", count, expected_models=expected),
                workload_timeout_s=180,
            )
        for field in ("gpu_uuids", "gpu_topologies", "host_key_fingerprint", "deployment_id"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / f"ubuntu-full-{args.rig}.json").write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
