#!/usr/bin/env python3
"""Verify the Phase 22 video extension on the single RTX 4090 Wan profile."""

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
from coresome import creator_capabilities as caps
from tools.live_qualification import ControlBridge, qualify_case, request_ok
from tools.phase3d_creative_qualification import CREATIVE_PERSISTENCE_PROBE


CREATOR_PROJECT_PERSISTENCE = CREATIVE_PERSISTENCE_PROBE.replace(
    'print("CORESOME_QUALIFICATION_JSON="',
    '''import sqlite3
database = Path("/workspace/.coresome-creator-qualification/studio.sqlite3")
with sqlite3.connect(database.as_uri() + "?mode=ro", uri=True) as db:
    project = db.execute("SELECT id, version, data FROM projects").fetchall()
    if len(project) != 1 or len(json.loads(project[0][2])["scenes"]) != 3:
        raise RuntimeError("The saved project or its scenes are missing.")
outputs["creator-project-state"] = hashlib.sha256(json.dumps(project).encode()).hexdigest()
print("CORESOME_QUALIFICATION_JSON="''',
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--narration", type=Path, nargs=3)
    parser.add_argument("--stop-start", action="store_true")
    parser.add_argument("--first-person", action="store_true", help="Request a first-person aerial view with no aircraft in frame.")
    parser.add_argument("--deployed-smoke", action="store_true", help="Check the real deployed Creator Studio through its local routes.")
    parser.add_argument("--candidate-smoke", action="store_true", help="Recheck pinned helpers with a short physical workflow.")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new evidence directory.")
    if args.deployed_smoke and (args.first_person or args.narration or args.stop_start or args.candidate_smoke):
        parser.error("The deployed smoke test uses a short extension and loop.")
    names = ("application_server", "creator_a14b", "creator_capabilities", "creator_media", "creator_narration",
             "creator_queue", "creator_qwen_image", "creator_wan_i2v", "creator_storyboard", "creator_storyboard_cpu")
    modules = {name + ".py": (ROOT / "coresome" / (name + ".py")).read_text() for name in names}
    source_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, timeout=10).strip()
    narration = {}
    for index, file in enumerate(args.narration or [], 1):
        if file.suffix.lower() != ".wav" or file.stat().st_size > 256000:
            parser.error("Supply three WAV narration samples up to 256 kB each.")
        narration[f"narration-{index}.wav"] = base64.b64encode(file.read_bytes()).decode("ascii")
    probe = (
        f"MODULES = {modules!r}\nNARRATION = {narration!r}\nFIRST_PERSON = {args.first_person!r}\n"
        f"DEPLOYED_SMOKE = {args.deployed_smoke!r}\nCANDIDATE_SMOKE = {args.candidate_smoke!r}\n"
        + Path(__file__).with_name("probe_creator.py").read_text()
    )

    cache = {"wan2.2-ti2v-5b": caps.WAN_REVISION,
             "qwen3-0.6b": json.loads((ROOT / "models/cache/qwen3-0.6b.json").read_text())["revision"]}
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:
        before = request_ok(bridge, "GET", "/api/v1/overview")[1]
        rig = next(host for host in before["hosts"] if host["host_id"] == "rig2")
        ready = {item["cache_id"]: item["revision"] for item in rig["model_cache"]["entries"] if item["state"] == "ready"}
        if any(ready.get(name) != revision for name, revision in cache.items()):
            raise RuntimeError("The exact local Wan and CPU planner caches are required.")
        claimed = {card["uuid"]: card["instance_id"] for card in before["gpus"]
                   if card["host_id"] == "rig2" and card.get("instance_id")}

        def retain_measurement(record):
            record["previous_host_claims"] = len(claimed)
            write_record(record, args.output.with_name(args.output.name + "-cleanup-unverified"), modules, source_commit)

        with tempfile.TemporaryDirectory(prefix="coresome-creator-phase22-") as directory:
            key = Path(directory) / "key"
            subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
            result = qualify_case(
                bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref="100.106.202.56:9500/phase20/comfyui-remediated@" + caps.WAN_IMAGE,
                image_id=caps.WAN_IMAGE, registry_digest=caps.WAN_IMAGE, template_id="comfyui-video",
                template_version="phase5s", cuda_version="12.8", suite="creator-video-extension",
                rig="rig2", gpu_models=["NVIDIA GeForce RTX 4090"], gpu_count=1, model_id=caps.WAN_SCOPE,
                model_cache_ids=list(cache), model_cache_revisions=cache, custom_script=probe,
                workload_timeout_s=930, persistent_output_probe=CREATOR_PROJECT_PERSISTENCE if args.stop_start else None,
                retain_unverified_measurement=retain_measurement,
            )
        after = request_ok(bridge, "GET", "/api/v1/overview")[1]
        claims_after = {card["uuid"]: card["instance_id"] for card in after["gpus"]
                        if card["host_id"] == "rig2" and card.get("instance_id")}
        result["previous_host_claims"] = len(claimed)
        result["previous_claim_identity_preserved"] = all(claims_after.get(uuid) == owner for uuid, owner in claimed.items())
        write_record(result, args.output, modules, source_commit)
    finally:
        bridge.close()


def write_record(result, output, modules, source_commit):
    result = {key: value for key, value in result.items() if key not in (
        "deployment_id", "gpu_uuids", "gpu_topologies", "host_key_fingerprint", "image_ref", "name",
    )}
    result["gpu_driver_versions"] = sorted(set(result["gpu_driver_versions"].values()))
    result["source_commit"] = source_commit
    result["source_sha256"] = {name: hashlib.sha256(code.encode()).hexdigest() for name, code in modules.items()}
    result["workload"] = dict(result["workload"])
    files = result["workload"].pop("artifacts")
    output.mkdir(parents=True)
    for name in ("flight.mp4", "flight-captioned.mp4", "flight.srt", "seams.jpg"):
        if name in files:
            data = base64.b64decode(files[name]["content"], validate=True)
            if hashlib.sha256(data).hexdigest() != files[name]["sha256"]:
                raise RuntimeError("The transferred sample failed SHA-256 verification.")
            (output / name).write_bytes(data)
    result["artifacts"] = {name: row["sha256"] for name, row in files.items()}
    (output / "gpu.json").write_text(json.dumps(result, indent=2) + "\n")


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
