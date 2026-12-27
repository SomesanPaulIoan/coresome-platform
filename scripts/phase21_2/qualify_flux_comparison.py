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
from tools.live_qualification import ControlBridge, qualify_case, request_ok
from tools.phase3d_creative_qualification import flux2_script


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--rig", choices=("rig1", "rig3", "rig4"), default="rig4")
    parser.add_argument("--rtx4080", action="store_true", help="Use the non-SUPER RTX 4080 on Rig 1.")
    parser.add_argument("--full", action="store_true", help="Exercise all advertised presets and reference-image editing.")
    args = parser.parse_args()
    if args.rtx4080 and args.rig != "rig1":
        parser.error("The RTX 4080 is installed on Rig 1.")
    gpu = "RTX 5080" if args.rig != "rig1" else "RTX 4080" if args.rtx4080 else "RTX 4080 SUPER"
    large_image = json.loads((ROOT / "docs/evidence/phase21-2/qwen-image-2512-fp8.json").read_bytes())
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
    if args.full:
        script = flux2_script(capture_preview=True, repeat_first=True).replace(
            '"shared_source": "shared-cache",',
            '''"shared_source": "shared-cache",
    "visible_gpu_ids": subprocess.check_output(
        ["nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader"], text=True, timeout=10,
    ).splitlines(),''',
        )
    cache_id = "flux2-klein-4b-fp8"
    revision = json.loads((ROOT / "models/cache" / (cache_id + ".json")).read_bytes())["revision"]
    controller = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        overview = request_ok(controller, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == args.rig)
        if host["status"] != "ONLINE" or not host["scheduling_enabled"] or any(
            item.get("instance_id") for item in overview["gpus"] if item["host_id"] == args.rig
        ):
            raise RuntimeError("Wait until the selected qualification host is idle and eligible for scheduling.")
        if not any(item["cache_id"] == cache_id and item["state"] == "ready"
                   and item["revision"] == revision for item in host["model_cache"]["entries"]):
            raise RuntimeError("The pinned FLUX cache is unavailable on the target host.")
        with tempfile.TemporaryDirectory(prefix="coresome-phase21-2-flux-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                controller, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + WAN_IMAGE,
                image_id=WAN_IMAGE if args.rig == "rig1" else CLASSIC_CREATIVE_IMAGE,
                registry_digest=WAN_IMAGE, template_id="comfyui-image",
                template_version="phase5s", cuda_version="12.8", suite="flux-cross-architecture",
                rig=args.rig, gpu_models=[f"NVIDIA GeForce {gpu}"], gpu_count=1,
                model_id="comfyui-image-flux2-klein-4b", model_cache_ids=[cache_id],
                model_cache_revisions={cache_id: revision}, require_same_numa=True,
                custom_script=script, workload_timeout_s=380 if args.full else 180,
            )
        workload = result["workload"]
        reserved_ids = result.pop("gpu_uuids")
        if workload.pop("visible_gpu_ids") != reserved_ids:
            raise RuntimeError("The fast image model saw unexpected GPUs.")
        for field in ("deployment_id", "host_key_fingerprint", "gpu_topologies", "image_ref", "name"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        result["cache_revision"] = revision
        if args.full:
            preview = base64.b64decode(workload.pop("preview_jpeg_base64"), validate=True)
            workload.pop("gpu_compute_processes", None)
            (args.output / "flux-klein-presets.jpg").write_bytes(preview)
            record = "flux-klein-presets.json"
        else:
            image = base64.b64decode(workload.pop("artifact"), validate=True)
            (args.output / "flux-klein-blue-hour.png").write_bytes(image)
            record = "flux-klein-blue-hour.json"
        (args.output / record).write_text(json.dumps(result, indent=2) + "\n")
    finally:
        controller.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
