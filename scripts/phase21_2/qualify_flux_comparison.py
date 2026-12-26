#!/usr/bin/env python3
"""Reproduce the product brief on the existing fast FLUX.2 profile."""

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
from coresome.creator_capabilities import CLASSIC_CREATIVE_IMAGE, WAN_IMAGE
from tools.live_qualification import ControlBridge, qualify_case
from tools.phase3d_creative_qualification import flux2_script


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    large_image = json.loads((args.output / "qwen-image-2512-fp8.json").read_bytes())
    prompt = large_image["workload"]["prompt"]
    prefix = flux2_script().split("prompt = ", 1)[0]
    script = prefix + "prompt = " + repr(prompt) + """
job, seconds = run_job({"model_id": "flux2-klein-4b", "workflow": "text_to_image", "prompt": prompt,
                       "width": 1024, "height": 1024, "steps": 4, "seed": 621731})
png, output = png_payload(job, (1024, 1024))
measurement = measurements()
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    **measurement, "prompt": prompt, "steps": 4, "elapsed_job_seconds": seconds,
    "output": output, "artifact": base64.b64encode(png).decode(),
}))
"""
    cache_id = "flux2-klein-4b-fp8"
    revision = json.loads((ROOT / "models/cache" / (cache_id + ".json")).read_bytes())["revision"]
    controller = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        with tempfile.TemporaryDirectory(prefix="coresome-phase21-2-flux-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                controller, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + WAN_IMAGE,
                image_id=CLASSIC_CREATIVE_IMAGE, registry_digest=WAN_IMAGE, template_id="comfyui-image",
                template_version="phase5s", cuda_version="12.8", suite="phase21-2-flux-comparison",
                rig="rig4", gpu_models=["NVIDIA GeForce RTX 5080"], gpu_count=1,
                model_id="comfyui-image-flux2-klein-4b", model_cache_ids=[cache_id],
                model_cache_revisions={cache_id: revision}, require_same_numa=True,
                custom_script=script, workload_timeout_s=180,
            )
        workload = result["workload"]
        if workload.pop("visible_gpu_ids") != result.pop("gpu_uuids"):
            raise RuntimeError("The fast image model saw unexpected GPUs.")
        for field in ("host_key_fingerprint", "gpu_topologies"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        result["cache_revision"] = revision
        image = base64.b64decode(workload.pop("artifact"), validate=True)
        (args.output / "flux-klein-blue-hour.png").write_bytes(image)
        (args.output / "flux-klein-blue-hour.json").write_text(json.dumps(result, indent=2) + "\n")
    finally:
        controller.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
