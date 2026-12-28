#!/usr/bin/env python3
"""Verify bounded customer-dataset LoRA, checkpoint resume and adapter reload."""

import argparse
import json
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.live_qualification import ControlBridge, qualify_case, request_ok


MODEL = "qwen3-0.6b"
LARGER_MODEL = "qwen3-4b-instruct-2507"
QLORA_MODEL = "qwen2.5-7b-instruct"
DIGEST = "sha256:a355091411dacb45f1ada84689be0fdd9efb97f852199c1e194d5b696ac70040"
SCOPES = {
    "blackwell-lora": ("rig4", "NVIDIA GeForce RTX 5080", "lora",
                       "sha256:0c81c93f654fab9d4928edc9879624d3b5be7efa6173095ad3a76e41a70fe776"),
    "ada-qlora": ("rig1", "NVIDIA GeForce RTX 4080 SUPER", "qlora", DIGEST),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scope", choices=SCOPES, required=True)
    parser.add_argument("--base", choices=(MODEL, LARGER_MODEL, QLORA_MODEL), default=MODEL)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--guided", action="store_true", help="Exercise the candidate Training Studio API.")
    parser.add_argument("--deployed-guided", action="store_true",
                        help="Exercise the Training Studio process installed by the production agent.")
    parser.add_argument("--ddp", action="store_true", help="Exercise two same-NUMA RTX 5080s with the signed candidate and DDP LoRA.")
    parser.add_argument("--publication", type=Path, help="Verify the signed replacement recorded by the private publisher.")
    parser.add_argument("--phase243", action="store_true", help="Use the dedicated Phase 24.3 ledger prefix and sublimit.")
    args = parser.parse_args()
    if args.phase243 and (not args.publication or args.ddp):
        parser.error("Phase 24.3 requires the signed, single-device training profile.")
    if args.deployed_guided and not args.publication:
        parser.error("The deployed guided canary requires the signed replacement.")
    args.guided = args.guided or args.deployed_guided
    if args.output.exists():
        parser.error("Choose a new evidence path.")
    rig, gpu, mode, local_id = SCOPES[args.scope]
    registry_digest = DIGEST
    repository = "phase5s/pytorch-cuda-finetune"
    if args.publication:
        published = json.loads(args.publication.read_text())
        registry_digest = published["registry_digest"]
        local_id = published["host_image_ids"][rig]
        if (not all(re.fullmatch(r"sha256:[a-f0-9]{64}", digest) for digest in (registry_digest, local_id))
                or not published["signature_verified"] or not published["spdx_attestation_verified"]
                or published["image_publication_blockers"] != 0):
            raise RuntimeError("The replacement image must have a verified immutable signature and SPDX attestation.")
        repository = "phase23/pytorch-cuda-finetune-remediated"
    if args.guided and mode == "qlora" and args.publication is None:
        parser.error("Guided QLoRA qualification requires the signed Ada replacement image.")
    if args.ddp and (args.guided or args.scope != "blackwell-lora" or args.publication is None):
        parser.error("DDP qualification requires the signed Blackwell LoRA image.")
    larger_scopes = {LARGER_MODEL: "blackwell-lora", QLORA_MODEL: "ada-qlora"}
    if args.base in larger_scopes and (args.guided or args.ddp or not args.publication
                                       or args.scope != larger_scopes[args.base]):
        parser.error("Use the exact isolated single-GPU scope and signed image for this model.")
    collection = "candidates" if args.base == LARGER_MODEL else "cache"
    revision = json.loads((ROOT / "models" / collection / f"{args.base}.json").read_text())["revision"]
    parts = {name: (ROOT / "examples" / name).read_text() for name in ("training_dataset.py", "finetune_lora.py")}
    probe_name = "probe_training.py"
    if args.ddp:
        probe_name = "probe_ddp_training.py"
    if args.guided:
        modules = ("application_server", "training_studio", "creator_a14b", "creator_capabilities", "creator_media", "creator_narration", "creator_portability",
                   "creator_queue", "creator_qwen_image", "creator_wan_i2v", "creator_storyboard", "creator_storyboard_cpu")
        parts.update({name + ".py": (ROOT / "coresome" / (name + ".py")).read_text() for name in modules})
        probe_name = "probe_training_studio.py"
    probe = (f"SOURCES = {parts!r}\nMODE = {mode!r}\nDEPLOYED = {args.deployed_guided!r}\nBASE_CACHE = {args.base!r}\n"
             + Path(__file__).with_name(probe_name).read_text())
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        if args.phase243:
            from scripts.phase24_3.budget import check_host
            check_host(bridge, rig, 480)
        overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == rig)
        if any(card.get("instance_id") for card in overview["gpus"] if card["host_id"] == rig):
            raise RuntimeError("The target training host already has active claims.")
        if not any(item["cache_id"] == args.base and item["revision"] == revision and item["state"] == "ready"
                   for item in host["model_cache"]["entries"]):
            raise RuntimeError("The exact training base is not ready in the target host cache.")
        storage = host["storage"]
        if args.publication and min(storage["physical_available_bytes"] - storage["mandatory_reserve_bytes"],
                                    storage["remaining_uncommitted_bytes"]) < 2 * published["size_bytes"]:
            raise RuntimeError("The training host cannot import this image while preserving reserved and free storage.")
        with tempfile.TemporaryDirectory(prefix="coresome-training-canary-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref=f"100.106.202.56:9500/{repository}@{registry_digest}",
                image_id=local_id, registry_digest=registry_digest, template_id="pytorch-finetune",
                template_version="phase5s", cuda_version="12.8",
                suite=("phase243-guided" if args.guided else "phase243-terminal") if args.phase243 else
                "training-studio-qualification" if args.guided else
                "dataset-ddp-lora" if args.ddp else "dataset-lora-qualification",
                rig=rig, gpu_models=[gpu], gpu_count=2 if args.ddp else 1, require_same_numa=rig == "rig4",
                model_id=args.base, model_cache_ids=[args.base], model_cache_revisions={args.base: revision},
                custom_script=probe, workload_timeout_s=390 if args.base == MODEL else 480,
            )
        if args.ddp and set(result["workload"].pop("visible_gpu_ids")) != set(result["gpu_uuids"]):
            raise RuntimeError("The distributed job did not see exactly the reserved GPUs.")
        for field in ("deployment_id", "gpu_uuids", "gpu_topologies", "host_key_fingerprint", "image_ref", "name"):
            result.pop(field, None)
        result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
        result["base_model_revision"] = revision
        result["preflight_target_claims"] = 0
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
