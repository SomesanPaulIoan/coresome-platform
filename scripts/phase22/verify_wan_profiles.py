#!/usr/bin/env python3
"""Verify deployed Wan settings inside a disposable, exact-scope workspace."""

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps, creator_wan_i2v
from scripts.phase22.qualify_wan_native import GPU, preflight
from tools.live_qualification import ControlBridge, qualify_case, request_ok, wait_for


PROBE = """
import json
import urllib.request

with urllib.request.urlopen("http://127.0.0.1:8899/api/meta", timeout=10) as response:
    profile = json.load(response)["creator_studio"]
actual = [(tuple(row["size"]), sorted(row["frames"])) for row in profile["native_sizes"]]
if sorted(actual) != sorted(EXPECTED) or profile["fps"] != 16 or profile["image_conditioning"] is not False:
    raise RuntimeError("The live duration matrix differs from the qualified scope.")
print("CORESOME_QUALIFICATION_JSON=" + json.dumps({
    "native_sizes": profile["native_sizes"], "presets": profile["presets"],
    "native_fps": profile["fps"], "matches_qualified_matrix": True,
}))
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--blackwell", type=int, choices=(5, 6), help="Verify an exact managed RTX 5080 allocation.")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new verification record path.")
    model = caps.A14B_BLACKWELL[args.blackwell] if args.blackwell else caps.A14B
    expected = [(tuple(entry["size"]), sorted(entry["frames"]))
                for entry in caps.capability(model)["native_sizes"]]
    source = f"EXPECTED = {expected!r}\n" + PROBE
    caches = {caps.A14B_CACHE: caps.WAN_REVISION}
    if args.blackwell:
        caches[creator_wan_i2v.CACHE] = creator_wan_i2v.REVISION
    else:
        caches["wan2.2-ti2v-5b"] = caps.WAN_REVISION
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        if args.blackwell:
            def blackwell_ready():
                snapshot = request_ok(bridge, "GET", "/api/v1/overview")[1]
                host = next(item for item in snapshot["hosts"] if item["host_id"] == "rig3")
                if host["agent_version"] != "0.4.30-wan-blackwell":
                    raise RuntimeError("The exact managed Blackwell agent is unavailable.")
                storage = host["storage"]
                eligible = set(storage.get("included_eligible_gpu_uuids") or ())
                cards = [card for card in snapshot["gpus"] if card["host_id"] == "rig3"]
                return (host["scheduling_enabled"] and not any(card.get("instance_id") for card in cards)
                        and sum(card["uuid"] in eligible and card["state"] == "MINING" for card in cards) >= args.blackwell
                        and int(storage.get("included_workspace_gib_per_gpu") or 0) > 0)
            wait_for(blackwell_ready, timeout=120, interval=5, label="the managed Blackwell offer")
        else:
            preflight(bridge, caches, 120)
        with tempfile.TemporaryDirectory(prefix="coresome-wan-profile-verification-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + caps.WAN_IMAGE,
                image_id=caps.CLASSIC_CREATIVE_IMAGE if args.blackwell else caps.WAN_IMAGE,
                registry_digest=caps.WAN_IMAGE, template_id="comfyui-video",
                template_version="phase5s", cuda_version="12.8", suite="wan-a14b-native-profile",
                rig="rig3" if args.blackwell else "rig2",
                gpu_models=["NVIDIA GeForce RTX 5080" if args.blackwell else GPU],
                gpu_count=args.blackwell or 4, model_id=caps.A14B_SCOPE,
                model_cache_ids=list(caches), model_cache_revisions=caches, custom_script=source,
                workload_timeout_s=30,
            )
        for field in ("deployment_id", "gpu_uuids", "gpu_topologies", "host_key_fingerprint", "image_ref", "name"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
