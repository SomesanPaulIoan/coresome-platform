#!/usr/bin/env python3
"""Activate the five narrated presets on the exact accepted single-GPU Creator offer."""

import argparse
import fcntl
import hashlib
import json
import math
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.creator_capabilities import WAN_IMAGE, WAN_SCOPE
from coresome.creator_narration import REVISION, VOICE_PRESETS
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot, psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase22.deploy_docs import verify_backup
from scripts.phase22_2.publish_storyboard_cache import SCOPES

OFFER = SCOPES[0]


def check_hardware(publication, canary):
    report = json.loads(canary.read_text())
    work = report["workload"]
    digest = publication["registry_digest"]
    if not (report["terminated"] and report["model_id"] == WAN_SCOPE and report["gpu_count"] == 1
            and report["gpu_model"] == "NVIDIA GeForce RTX 4090" and report["voice_revision"] == REVISION
            and report["image_id"] == report["registry_digest"] == digest
            and report["unrelated_miners_verified"] == 4 and report["power_limits_unchanged"]
            and {voice["voice"] for voice in work["voice_previews"]} == set(VOICE_PRESETS)
            and work["narration_regenerated"] and work["audio_tracks"] == 2 and work["captions_burned"]
            and work["subtitle_formats_verified"] == ["srt", "vtt"] and work["local_storyboard_regression_passed"]
            and work["mp4_decoded_frames"] == 49 and work["mp4_decoded_audio_samples"] and work["av_drift_seconds"] < 0.08
            and publication["signature_verified"] and publication["sbom_verified"]
            and publication["publication_blockers"] == 0):
        raise RuntimeError("The exact signed voice runtime has not passed hosted acceptance.")
    return digest


def public_scopes():
    return {option["configuration_id"]: option for model in public_json("models")["models"]
            for option in model["configurations"] if option.get("configuration_id") in SCOPES}


def public_identity(scopes):
    return {key: (row["gpu_model"], row["gpu_count"], row["hourly_usd"],
                  set(row["cache_ids"])) for key, row in scopes.items()}


def quote(option):
    answer = public_json("pricing/quote", template_id="comfyui-video", offer_id=option["offer_id"],
                         gpu_count=option["gpu_count"], model_configuration_id=OFFER,
                         storage_gb=option["included_storage_gib"])
    if (answer["model_configuration_id"] != OFFER or answer["totals"]["per_hour_usd"] != 0.35
            or not re.fullmatch(r"[a-f0-9]{64}", answer.get("quote_signature", ""))):
        raise RuntimeError("The production voice-ready rental did not return an exact signed quote.")
    if answer["configuration"]["included_storage_gib"] != option["included_storage_gib"]:
        raise RuntimeError("The signed quote disagrees with the current catalog storage allowance.")
    return answer["configuration"]["included_storage_gib"]


def activate(publication, canary):
    digest = check_hardware(publication, canary)
    backup = verify_backup()
    protected = protected_docker_ids(), protected_financial_snapshot()
    expected = public_scopes()
    if set(expected) != set(SCOPES) or expected[OFFER]["hourly_usd"] != 0.35:
        raise RuntimeError("The initial Creator Studio catalog differs from the accepted scopes.")
    condition = f"configuration_id={sql_value(OFFER)} AND active=1 AND host_id='rig2' AND gpu_count=1"
    old = json.loads(psql("SELECT row_to_json(q)::text FROM model_runtime_qualifications q WHERE " + condition))
    if (old["registry_digest"] != WAN_IMAGE or old["image_digest"] != WAN_IMAGE
            or "qwen3-0.6b" not in json.loads(old["cache_revisions_json"])):
        raise RuntimeError("The previous Creator Studio signed runtime or CPU planner pin has changed.")
    evidence = {**json.loads(old["evidence_json"] or "{}"), "commercial_voices": {
        "path": str(canary.resolve().relative_to(ROOT)), "sha256": hashlib.sha256(canary.read_bytes()).hexdigest(),
        "revision": REVISION, "registry_digest": digest,
    }}
    image = "100.106.202.56:9500/activation/creator-narration@" + digest
    old_guard = condition + f" AND registry_digest={sql_value(WAN_IMAGE)} AND evidence_json={sql_value(old['evidence_json'])}"
    new_guard = condition + f" AND registry_digest={sql_value(digest)} AND evidence_json={sql_value(json.dumps(evidence))}"

    def change(guard, values):
        settings = ", ".join(
            f"{key}={repr(value) if isinstance(value, float) and math.isfinite(value) else sql_value(value)}"
            for key, value in values.items()
        )
        psql(f"""
            BEGIN;
            DO $update$ BEGIN
                UPDATE model_runtime_qualifications SET {settings} WHERE {guard};
                IF NOT FOUND THEN RAISE EXCEPTION 'The exact Creator Studio configuration changed'; END IF;
            END $update$;
            COMMIT;
        """)

    version = int(time.time())
    change(old_guard, {"registry_digest": digest, "image_digest": digest, "runtime_image": image,
                       "evidence_json": json.dumps(evidence), "validated_at": version, "updated_at": version})
    try:
        for attempt in range(12):
            observed = public_scopes()
            if public_identity(expected) == public_identity(observed) and observed[OFFER]["available"]:
                storage_gib = quote(observed[OFFER])
                break
            if attempt < 11:
                time.sleep(4)
        else:
            if public_identity(expected) != public_identity(observed):
                raise RuntimeError("The production catalog changed an exact Creator Studio scope.")
            raise RuntimeError(f"The voice-ready setup has no signed quote: {observed[OFFER]['availability_reason']}")
        if protected != (protected_docker_ids(), protected_financial_snapshot()):
            raise RuntimeError("Protected services or financial records changed during publication.")
    except BaseException:
        change(new_guard, {key: old[key] for key in ("registry_digest", "image_digest", "runtime_image",
                                                     "evidence_json", "validated_at", "updated_at")})
        raise
    return {"activated": True, "registry_digest": digest, "voice_count": len(VOICE_PRESETS),
            "signed_quote_verified": True, "included_storage_gib": storage_gib, "hourly_usd": 0.35, "gpu_count": 1,
            "model_id": WAN_SCOPE, "all_storyboard_scopes_preserved": True,
            "protected_state_preserved": True, "service_restarts": [], "backup": backup}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publication", required=True, type=Path)
    parser.add_argument("--canary", required=True, type=Path)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    publication = json.loads(args.publication.read_text())
    if not args.activate:
        print(json.dumps({"registry_digest": check_hardware(publication, args.canary), "activated": False}, indent=2))
        return
    if os.geteuid() != 0:
        parser.error("Use the existing production operator context.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(activate(publication, args.canary), indent=2))


if __name__ == "__main__":
    main()
