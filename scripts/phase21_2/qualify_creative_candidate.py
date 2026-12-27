#!/usr/bin/env python3
"""Use the authoritative scheduler for a scoped four-GPU candidate run."""

import argparse
import base64
import json
import re
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.creator_capabilities import WAN_IMAGE
from scripts.phase21_2.reserve_candidate import CONTROLLER, TARGETS
from tools.live_qualification import ControlBridge, qualify_case, request_ok, wait_for
from tools.phase3d_creative_qualification import CREATIVE_PERSISTENCE_PROBE

CLASSIC_IMAGE_ID = "sha256:ae219d61034c5c35b328a6a801dc923356b4412c7920ee31ff675aa17d09998d"
PROBES = {
    "wan2.2-i2v-a14b-fp8": ("probe_wan_i2v.py", "comfyui-video", 660, {"vertical-sequence.mp4", "landscape.mp4"}),
    "qwen-image-2512-fp8": ("probe_qwen_image.py", "comfyui-image", 480, {"qwen-image-2512-product.png"}),
}

THERMAL_PROBE = """
import os
import signal
import subprocess
import threading

driver_peaks = {}

def track_temperature():
    while True:
        raw = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=uuid,memory.used,utilization.gpu,temperature.gpu",
             "--format=csv,noheader,nounits"], text=True, timeout=5,
        )
        for line in raw.splitlines():
            uuid, *values = line.split(",")
            measured = tuple(map(int, values))
            driver_peaks[uuid] = tuple(map(max, zip(driver_peaks.get(uuid, measured), measured)))
            if measured[2] >= 82:
                os.kill(os.getpid(), signal.SIGTERM)
                return
        threading.Event().wait(1)

threading.Thread(target=track_temperature, daemon=True).start()
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache_id", choices=PROBES)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wait", type=int, default=1200)
    parser.add_argument("--shard-denoisers", action="store_true", help="Use five RTX 5080s for split Wan denoisers.")
    parser.add_argument("--separate-vae", action="store_true", help="Reserve a sixth RTX 5080 for the VAE during controlled qualification.")
    parser.add_argument("--frames", type=int, choices=(33, 49), help="Match the frame count of a previous physical comparison.")
    parser.add_argument("--managed", action="store_true", help="Require the guided application and Stop/Start.")
    args = parser.parse_args()
    cache_id, rig = args.cache_id, TARGETS[args.cache_id]
    script, template, timeout, allowed_outputs = PROBES[cache_id]
    if args.shard_denoisers and template != "comfyui-video":
        parser.error("Denoiser sharding applies to the Wan candidate.")
    if args.separate_vae and (not args.shard_denoisers or args.managed):
        parser.error("The sixth GPU requires the experimental split-denoiser probe.")
    if args.frames is not None and (args.managed or template != "comfyui-video"):
        parser.error("Frame overrides apply to the experimental video probe only.")
    if args.managed and template == "comfyui-image":
        script, allowed_outputs = "probe_managed_qwen_image.py", {"qwen-image-2512-managed.png"}
        managed_model = "comfyui-image-qwen-image-2512-fp8"
    elif args.managed:
        if not args.shard_denoisers:
            parser.error("The managed Wan path requires the five-device split.")
        script, allowed_outputs = "probe_managed_wan_i2v.py", {"wan-i2v-managed-vertical.mp4"}
        managed_model = "comfyui-video-wan22-i2v-a14b-fp8"
    else:
        managed_model = None
    gpu_count = 6 if args.separate_vae else 5 if args.shard_denoisers else 4
    if args.shard_denoisers:
        timeout = 960
    manifest = json.loads((ROOT / "models/candidates" / (cache_id + ".json")).read_bytes())
    cache_pins = {cache_id: manifest["revision"]}
    if managed_model == "comfyui-video-wan22-i2v-a14b-fp8":
        storyboard = json.loads((ROOT / "models/cache/qwen3-0.6b.json").read_bytes())
        cache_pins["qwen3-0.6b"] = storyboard["revision"]
    source = re.sub(
        r'^([ \t]*)print\("CORESOME_QUALIFICATION_JSON=" \+ json.dumps\(metrics\)\)$',
        lambda match: match[1] + 'metrics["driver_peak_mib_utilization_c_by_visible_order"] = '
        + '[driver_peaks[gpu] for gpu in metrics["visible_gpu_ids"]]\n' + match[0],
        Path(__file__).with_name(script).read_text(),
        flags=re.MULTILINE,
    )
    frames = args.frames or (49 if args.shard_denoisers else 33)
    source = THERMAL_PROBE + f"EXPECTED_DEVICES={gpu_count}\nQUALIFICATION_FRAMES={frames}\n" + source
    compile(source, script, "exec")
    args.output.mkdir(parents=True, exist_ok=True)
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", CONTROLLER)
    try:
        def ready():
            overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
            host = next(item for item in overview["hosts"] if item["host_id"] == rig)
            if host["status"] != "ONLINE" or not host["scheduling_enabled"]:
                return False
            if any(row["host_id"] == rig and row["status"] not in ("FAILED", "TERMINATED")
                   for row in overview["instances"]):
                raise RuntimeError(f"{rig} has another allocation.")
            return any(row["cache_id"] == cache_id and row["state"] == "ready"
                       and row["revision"] == manifest["revision"] for row in host["model_cache"]["entries"])

        wait_for(ready, timeout=args.wait, interval=15, label=cache_id + " verified cache")
        started = int(time.time())
        with tempfile.TemporaryDirectory(prefix="coresome-phase21-2-candidate-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + WAN_IMAGE,
                image_id=CLASSIC_IMAGE_ID, registry_digest=WAN_IMAGE, template_id=template,
                template_version="phase5s", cuda_version="12.8", suite="phase21-2-" + cache_id,
                rig=rig, gpu_models=["NVIDIA GeForce RTX 5080"], gpu_count=gpu_count,
                model_cache_ids=list(cache_pins), model_cache_revisions=cache_pins,
                model_id=managed_model,
                custom_script=source, workload_timeout_s=timeout,
                persistent_output_probe=CREATIVE_PERSISTENCE_PROBE if args.managed else None,
            )
        workload = result["workload"]
        if set(workload.pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
            raise RuntimeError("The candidate saw GPUs outside its allocation.")
        files = workload.pop("files")
        if set(files) != allowed_outputs:
            raise RuntimeError("The candidate returned unexpected artifacts.")
        for name, encoded in files.items():
            (args.output / name).write_bytes(base64.b64decode(encoded, validate=True))
        for field in ("deployment_id", "host_key_fingerprint", "gpu_topologies", "image_ref", "name"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        result["started_at_unix"] = started
        result["finished_at_unix"] = int(time.time())
        result["checkpoint_revision"] = manifest["revision"]
        filename = cache_id + ("-managed" if args.managed else "") + ".json"
        (args.output / filename).write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
