#!/usr/bin/env python3
"""Qualify the pinned Creator Studio A14B route through the production scheduler."""

import argparse
import base64
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps
from tools.live_qualification import ControlBridge, qualify_case
from tools.phase3d_creative_qualification import CREATIVE_PERSISTENCE_PROBE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    cache_revisions = {cache_id: caps.WAN_REVISION for cache_id in ("wan2.2-ti2v-5b", caps.A14B_CACHE)}
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        with tempfile.TemporaryDirectory(prefix="coresome-phase21-2-keys-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + caps.WAN_IMAGE,
                image_id=caps.WAN_IMAGE, registry_digest=caps.WAN_IMAGE, template_id="comfyui-video",
                template_version="phase5s", cuda_version="12.8", suite="phase21-2-managed-wan",
                rig="rig2", gpu_models=["NVIDIA GeForce RTX 4090"], gpu_count=4, model_id=caps.A14B_SCOPE,
                model_cache_ids=list(cache_revisions), model_cache_revisions=cache_revisions,
                custom_script=Path(__file__).with_name("probe_managed_wan.py").read_text(), workload_timeout_s=480,
                persistent_output_probe=CREATIVE_PERSISTENCE_PROBE,
            )
        workload = result["workload"]
        if set(workload.pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
            raise RuntimeError("The guided instance did not see exactly the reserved GPUs.")
        payload = base64.b64decode(workload.pop("artifact_base64"), validate=True)
        for field in ("host_key_fingerprint", "gpu_topologies"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        (args.output / "wan-a14b-managed.mp4").write_bytes(payload)
        (args.output / "wan-a14b-managed.json").write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
