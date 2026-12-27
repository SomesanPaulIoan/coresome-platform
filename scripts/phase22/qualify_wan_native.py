#!/usr/bin/env python3
"""Measure one native Wan T2V-A14B case using an exact production reservation."""

import argparse
import base64
import hashlib
import json
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps
from tools.live_qualification import ControlBridge, qualify_case, request_ok


CASES = {
    f"{width}x{height}:{frames}": (width, height, frames, output)
    for (width, height), output, lengths in (
        ((832, 480), (832, 468), (49, 81, 121, 161, 193)),
        ((480, 832), (468, 832), (49, 81, 121, 161, 193)),
        ((384, 672), (378, 672), (161, 193)),
        ((288, 512), (288, 512), (241, 321)),
        ((1280, 720), (1280, 720), (49, 81)),
        ((720, 1280), (720, 1280), (49, 81)),
    )
    for frames in lengths
}
GPU = "NVIDIA GeForce RTX 4090"
WORKER_DEADLINES = {49: 850, 81: 1050, 121: 1050, 161: 1750, 193: 1750, 241: 1600, 321: 1750}
MEDIA_BASE = "1bab4f7"
MEDIA_CLOCK_OLD = 'options={"movflags": "+faststart"}'
MEDIA_CLOCK_FIXED = 'options={"movflags": "+faststart", "movie_timescale": "48000"}'


def exact_clock_exporter():
    source = subprocess.check_output(
        ["git", "show", f"{MEDIA_BASE}:coresome/creator_media.py"], cwd=ROOT, text=True, timeout=10,
    )
    if source.count(MEDIA_CLOCK_OLD) != 1:
        raise RuntimeError("The installed MP4 exporter no longer matches the qualification base.")
    return source.replace(MEDIA_CLOCK_OLD, MEDIA_CLOCK_FIXED)


def preflight(bridge, caches, wait_seconds):
    deadline = time.monotonic() + wait_seconds
    while True:
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == "rig2")
        claims = [gpu for gpu in overview["gpus"] if gpu["host_id"] == "rig2" and gpu.get("instance_id")]
        free = [gpu for gpu in overview["gpus"] if gpu["host_id"] == "rig2" and gpu["model"] == GPU
                and gpu["commercial_qualified"] and gpu["state"] == "MINING" and not gpu.get("instance_id")]
        cache = {item["cache_id"]: item for item in host["model_cache"]["entries"]}
        if any(cache.get(name, {}).get("state") != "ready" or cache[name]["revision"] != revision
               for name, revision in caches.items()):
            raise RuntimeError("The exact existing Wan cache revisions are unavailable.")
        storage = host["storage"]
        eligible = set(storage.get("included_eligible_gpu_uuids") or ())
        if (host["status"] == "ONLINE" and host["scheduling_enabled"] and not claims
                and len([gpu for gpu in free if gpu["uuid"] in eligible]) >= 4
                and int(storage.get("included_vcpus_per_gpu") or 0) > 0
                and int(storage.get("included_workspace_gib_per_gpu") or 0) > 0):
            return {"active_instances": overview["summary"]["instances_active"], "rig2_claims": len(claims),
                    "rig2_available_rtx4090": len(free)}
        if time.monotonic() >= deadline:
            raise RuntimeError(f"Four unclaimed RTX 4090s on an idle Rig 2 are required; current count is {len(free)}.")
        time.sleep(min(20, max(0, deadline - time.monotonic())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", required=True, choices=CASES)
    parser.add_argument("--wait", type=int, default=0, help="Seconds to wait for an idle Rig 2, up to 3600.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 0 <= args.wait <= 3600:
        parser.error("--wait must be between 0 and 3600.")
    width, height, frames, output = CASES[args.case]
    if frames > 193:
        deadline = WORKER_DEADLINES[frames]
    elif width * height < 832 * 480:
        deadline = 1350
    else:
        deadline = max(WORKER_DEADLINES[frames], 1050 if width * height > 832 * 480 else 0)
    label = args.case.replace(":", "-")
    destination = args.output / label
    if destination.exists():
        parser.error("Choose an output directory without an existing record for this case.")
    modules = ("creator_a14b", "creator_capabilities", "creator_media", "creator_qwen_image", "creator_wan_i2v")
    files = {f"{name}.py": (ROOT / "coresome" / f"{name}.py").read_text() for name in modules}
    files["creator_media.py"] = exact_clock_exporter()
    probe = "\n".join((
        f"MODULES = {files!r}", f"CASE = {(width, height, frames)!r}", f"OUTPUT_SIZE = {output!r}",
        f"WORKER_DEADLINE = {deadline}",
        Path(__file__).with_name("probe_wan_native.py").read_text(),
    ))
    caches = {cache_id: caps.WAN_REVISION for cache_id in ("wan2.2-ti2v-5b", caps.A14B_CACHE)}
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    started = time.monotonic()
    try:
        capacity = preflight(bridge, caches, args.wait)

        def retain_measurement(record):
            held = args.output / "attempts" / f"{label}-{time.time_ns()}-cleanup-unverified"
            write_record(record, held, capacity, caches, files)

        with tempfile.TemporaryDirectory(prefix="coresome-wan-native-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            for attempt in range(2):
                try:
                    result = qualify_case(
                        bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                        key.with_suffix(".pub").read_text().strip(),
                        image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + caps.WAN_IMAGE,
                        image_id=caps.WAN_IMAGE, registry_digest=caps.WAN_IMAGE, template_id="comfyui-video",
                        template_version="phase5s", cuda_version="12.8", suite="wan-a14b-native-duration",
                        rig="rig2", gpu_models=[GPU], gpu_count=4, model_id=caps.A14B_SCOPE,
                        model_cache_ids=list(caches), model_cache_revisions=caches,
                        custom_script=probe, workload_timeout_s=deadline + 90,
                        retain_unverified_measurement=retain_measurement,
                    )
                    break
                except RuntimeError as error:
                    if attempt or "POST /api/v1/instances returned 409" not in str(error) or (
                        "Included SSD capacity changed" not in str(error)
                    ):
                        raise
                    time.sleep(8)
                    capacity = preflight(bridge, caches, args.wait)
        write_record(result, destination, capacity, caches, files)
    except (RuntimeError, TimeoutError) as error:
        detail = str(error).lower()
        reasons = {
            "out of memory": "GPU memory exhausted",
            "duration does not match": "MP4 duration verification failed",
            "gpu temperature reached": "GPU temperature safety limit reached",
            "native worker elapsed-time limit": "Native worker elapsed-time limit reached",
            "included ssd capacity changed": "Included SSD changed before reservation",
            "complete included-resource offer": "The scheduler had not refreshed the included-resource offer",
            "mining restoration": "Test workload cleanup did not pass the miner reconciliation check",
            "timeout": "Qualification timeout",
            "timed out": "Qualification timeout",
            "idle rig 2": "Required idle GPU capacity unavailable",
        }
        category = next((value for phrase, value in reasons.items() if phrase in detail), "Qualification did not complete")
        attempts = args.output / "attempts"
        attempts.mkdir(parents=True, exist_ok=True)
        with (attempts / f"{label}-{time.time_ns()}.json").open("x") as record:
            json.dump({"case": args.case, "requested_gpu_count": 4, "requested_gpu_model": GPU,
                       "accepted": False, "reason": category,
                       "attempt_wall_seconds": round(time.monotonic() - started, 3)}, record, indent=2)
            record.write("\n")
        raise
    finally:
        bridge.close()


def write_record(result, destination, capacity, caches, files):
    workload = dict(result["workload"])
    if set(workload.pop("visible_gpu_ids")) != set(result["gpu_uuids"]):
        raise RuntimeError("The worker did not see exactly the reserved GPUs.")
    artifact = base64.b64decode(workload.pop("artifact"), validate=True)
    if hashlib.sha256(artifact).hexdigest() != workload["sha256"]:
        raise RuntimeError("The transferred sample failed SHA-256 verification.")
    result = {key: value for key, value in result.items() if key not in (
        "deployment_id", "gpu_uuids", "gpu_topologies", "host_key_fingerprint", "image_ref", "name",
    )}
    result["workload"] = workload
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    result["capacity_before"] = capacity
    result["cache_revisions"] = caches
    result["source_sha256"] = {name: hashlib.sha256(contents.encode()).hexdigest() for name, contents in files.items()}
    destination.mkdir(parents=True)
    (destination / "sample.mp4").write_bytes(artifact)
    (destination / "benchmark.json").write_text(json.dumps(result, indent=2) + "\n")


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
