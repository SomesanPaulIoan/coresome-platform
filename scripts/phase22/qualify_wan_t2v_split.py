#!/usr/bin/env python3
"""Run the bounded T2V-A14B Blackwell probe against exact scheduler claims."""

import argparse
import base64
import hashlib
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.creator_capabilities import CLASSIC_CREATIVE_IMAGE, WAN_IMAGE
from tools.live_qualification import ControlBridge, qualify_case, request_ok, wait_for


CACHE_IDS = ("wan2.2-t2v-a14b-fp8", "wan2.2-i2v-a14b-fp8")
PROMPT = ("An original miniature amber-glass lighthouse on a teal basalt island, viewed from a small boat "
          "at dusk. Gentle swells move through pale silver mist as the camera glides slowly toward the island. "
          "Leave space above and below the lighthouse. Warm light reflects in the nearby water.")

PERSISTENCE_PROBE = """
import hashlib
import json
import sqlite3
from pathlib import Path

root = Path("/workspace")
project_db = root / ".coresome-creator/studio.sqlite3"
outputs = {}
for file in (root / "ComfyUI/output/creator-studio").glob("*.mp4"):
    with file.open("rb") as source:
        outputs[file.name] = hashlib.file_digest(source, "sha256").hexdigest()
with sqlite3.connect(project_db.as_uri() + "?mode=ro", uri=True) as db:
    projects = db.execute("SELECT id, version, data FROM projects").fetchall()
if len(outputs) != 1 or len(projects) != 1:
    raise RuntimeError("The exact generated output and its project must persist.")
outputs["creator-project-state"] = hashlib.sha256(json.dumps(projects).encode()).hexdigest()
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({"outputs": outputs}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--gpu-count", type=int, choices=(5, 6), required=True)
    parser.add_argument("--managed", action="store_true", help="Exercise the Creator Studio candidate routes.")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--wait", type=int, default=120, help="Wait for post-cleanup capacity reports, up to 300 seconds.")
    args = parser.parse_args()
    if not 1 <= args.wait <= 300:
        parser.error("The capacity wait must be between 1 and 300 seconds.")
    if args.output.exists():
        parser.error("Choose an empty evidence path.")
    names = ("creator_capabilities", "creator_wan_i2v", "creator_media")
    if args.managed:
        names += ("application_server", "creator_a14b", "creator_narration", "creator_queue", "creator_qwen_image",
                  "creator_storyboard", "creator_storyboard_cpu")
    modules = {name: (ROOT / "coresome" / f"{name}.py").read_text() for name in names}
    worker = Path(__file__).with_name("probe_wan_t2v_managed.py" if args.managed
                                      else "probe_wan_t2v_split.py").read_text()
    probe = (f"EXPECTED_DEVICES={args.gpu_count}\nGPU_COUNT={args.gpu_count}\nMODULES={modules!r}\nPROMPT={PROMPT!r}\n"
             f"NEGATIVE={'text, watermark, abrupt cuts, visual distortion'!r}\nSEED=27101\n" + worker)
    compile(probe, "wan-t2v-split", "exec")
    pins = {item: json.loads((ROOT / "models/candidates" / (item + ".json")).read_bytes())["revision"]
            for item in CACHE_IDS}
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        def capacity_ready():
            overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
            host = next(item for item in overview["hosts"] if item["host_id"] == "rig3")
            hardware = [card for card in overview["gpus"] if card["host_id"] == "rig3"]
            ready = {item["cache_id"]: item["revision"] for item in host["model_cache"]["entries"] if item["state"] == "ready"}
            if any(ready.get(cache) != revision for cache, revision in pins.items()):
                raise RuntimeError("Both pinned cache mounts must be ready before allocating GPUs.")
            storage = host["storage"]
            eligible = set(storage.get("included_eligible_gpu_uuids") or ())
            return (host["status"] == "ONLINE" and host["scheduling_enabled"]
                    and not any(card.get("instance_id") for card in hardware)
                    and sum(card["uuid"] in eligible and card["state"] == "MINING" for card in hardware) >= args.gpu_count
                    and int(storage.get("included_vcpus_per_gpu") or 0) > 0
                    and int(storage.get("included_workspace_gib_per_gpu") or 0) > 0)

        wait_for(capacity_ready, timeout=args.wait, interval=10, label="a complete same-host Blackwell resource offer")
        with tempfile.TemporaryDirectory(prefix="coresome-wan-t2v-layer-split-") as temporary:
            key = Path(temporary) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key, key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + WAN_IMAGE,
                image_id=CLASSIC_CREATIVE_IMAGE, registry_digest=WAN_IMAGE, template_id="comfyui-video",
                template_version="phase5s", cuda_version="12.8", suite="wan-t2v-layer-split",
                rig="rig3", gpu_models=["NVIDIA GeForce RTX 5080"], gpu_count=args.gpu_count,
                model_cache_ids=list(CACHE_IDS), model_cache_revisions=pins, custom_script=probe,
                workload_timeout_s=1050 if args.managed else 900,
                model_id="comfyui-video-wan22-t2v-a14b-fp8" if args.managed else None,
                persistent_output_probe=PERSISTENCE_PROBE if args.managed else None,
            )
    finally:
        bridge.close()
    workload = result["workload"]
    if set(workload.pop("visible_gpu_ids")) != set(result.pop("gpu_uuids")):
        raise RuntimeError("The split worker saw GPUs outside its allocation.")
    payload = base64.b64decode(workload.pop("artifact"), validate=True)
    if hashlib.sha256(payload).hexdigest() != workload["sha256"]:
        raise RuntimeError("Video artifact digest mismatch.")
    for key in ("gpu_topologies", "deployment_id", "host_key_fingerprint", "image_ref", "name"):
        result.pop(key, None)
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    result["preflight_target_claims"] = 0
    result["cache_revisions"] = pins
    result["worker_sha256"] = hashlib.sha256(worker.encode()).hexdigest()
    result["source_sha256"] = {name: hashlib.sha256(source.encode()).hexdigest() for name, source in modules.items()}
    result["managed_candidate_routes"] = args.managed
    result["benchmark_protocol"] = "wan-a14b-lighthouse-832x480-49f-20steps"
    result["hourly_gpu_offer_usd"] = round(args.gpu_count * 0.27, 2)
    result["estimated_processing_charge_usd"] = round(result["hourly_gpu_offer_usd"] * workload["elapsed_seconds"] / 3600, 4)
    args.output.mkdir(parents=True)
    (args.output / "sample.mp4").write_bytes(payload)
    (args.output / "benchmark.json").write_text(json.dumps(result, indent=2) + "\n")


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
