#!/usr/bin/env python3
"""Publish measured Studio capabilities on exactly the accepted commercial offers."""

import argparse
import fcntl
import json
import re
import sys
import time
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps, creator_narration
from coresome.creator_storyboard_cpu import REVISION as STORYBOARD_REVISION
from scripts.commercial_activation.publish_voice_offer import public_identity, public_scopes
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot, psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase22.deploy_docs import verify_backup
from scripts.phase22_2.publish_storyboard_cache import SCOPES
from scripts.phase22_3.qualify_studio import SCOPES as BENCHMARKS

RATES = (0.35, 1.40, 1.35, 1.62, 1.35)


def measured_offers(directory):
    offers = {}
    for key, configuration, price in zip(BENCHMARKS, SCOPES, RATES, strict=True):
        expected = BENCHMARKS[key]
        proof = json.loads((directory / (key + ".json")).read_text())
        work = proof["workload"]
        native = caps.capability(expected.renderer, studio=True)
        if not (proof["terminated"] and proof["exact_gpu_isolation"] and proof["power_limits_unchanged"]
                and proof["rig"] == expected.host and proof["model_id"] == expected.model_id
                and proof["gpu_count"] == expected.count and proof["gpu_model"] == "NVIDIA GeForce " + expected.gpu
                and (proof["image_id"], proof["registry_digest"]) in expected.runtime_images
                and proof["voice_revision"] == creator_narration.REVISION
                and {value["voice"] for value in work["voice_samples"]} == set(creator_narration.VOICE_PRESETS)
                and work["local_storyboard"] == "qwen3-0.6b" and work["narration_regenerated"]
                and work["audio_tracks"] == 2 and work["captions_burned"] and work["frame_previews"] == 2
                and work["subtitle_formats_verified"] == ["srt", "vtt"] and work["av_drift_seconds"] < 0.08
                and work["scaled_interpolated_export"] == "1280x720 at 60 fps" and work["loop_repeats_decoded"] == 3
                and work["stop_start"]["workspace_storage_retained"] and work["stop_start"]["outputs_verified"] >= 7
                and work["video_extension_verified"] == native["image_conditioning"]):
            raise RuntimeError(f"The measured Studio scope is incomplete: {key}")
        published = {
            "creator_studio": True,
            "creator_studio_features": {
                **caps.UNIVERSAL_VIDEO_FEATURES, "local_storyboard": True, "video_extension": native["image_conditioning"],
                "narration_languages": [values[0] for values in creator_narration.VOICE_PRESETS.values()],
            },
            "native_fps": native["fps"],
            "native_profiles": native["native_sizes"],
            "reference_required": native.get("image_required", False),
        }
        offers[configuration] = (expected, published, price, key, proof["image_id"], proof["registry_digest"])
    return offers


def apply_limits(rows):
    updates = []
    for key, old, updated in rows:
        updates.append(f"""
            UPDATE model_configurations SET limits_json={sql_value(updated)}
                WHERE id={sql_value(key)} AND active=1 AND limits_json={sql_value(old)};
            IF NOT FOUND THEN RAISE EXCEPTION 'A measured Creator Studio offer changed'; END IF;
        """)
    psql("BEGIN; DO $update$ BEGIN " + "".join(updates) + " END $update$; COMMIT;")


def signed_quote(option, key, price):
    answer = public_json("pricing/quote", template_id="comfyui-video", offer_id=option["offer_id"],
                         gpu_count=option["gpu_count"], model_configuration_id=key,
                         storage_gb=option["included_storage_gib"])
    if (answer["model_configuration_id"] != key or answer["totals"]["per_hour_usd"] != price
            or not re.fullmatch(r"[a-f0-9]{64}", answer.get("quote_signature", ""))
            or answer["configuration"]["included_storage_gib"] != option["included_storage_gib"]):
        raise RuntimeError("The live quote differs from the exact published Creator Studio offer.")


def activate(offers):
    backup = verify_backup()
    protected = (protected_docker_ids(), protected_financial_snapshot())
    observed = public_scopes()
    before = public_identity(observed)
    if set(before) != set(offers):
        raise RuntimeError("The production Creator Studio offer set changed.")
    ids = ", ".join(map(sql_value, offers))
    configured = json.loads(psql(f"""
        SELECT json_agg(row_to_json(scope)) FROM (
            SELECT c.id, c.model_id, c.host_id, c.gpu_count, c.limits_json,
                   q.registry_digest, q.image_digest, q.cache_revisions_json,
                   q.template_version, q.cuda_version, q.driver_min, q.driver_max_exclusive
            FROM model_configurations c JOIN model_runtime_qualifications q ON q.configuration_id=c.id AND q.active=1
            WHERE c.active=1 AND c.id IN ({ids})
        ) scope;
    """))
    if len(configured) != len(offers) or {value["id"] for value in configured} != set(offers):
        raise RuntimeError("A published Studio offer has no unique active qualification.")
    rows = []
    for row in configured:
        key = row["id"]
        scope, published, price, _, image, registry = offers[key]
        if (row["model_id"], row["host_id"], row["gpu_count"], row["image_digest"], row["registry_digest"]) != (
                scope.model_id, scope.host, scope.count, image, registry) or before[key][2] != price:
            raise RuntimeError("The current offer differs from the exact measured profile.")
        pins = json.loads(row["cache_revisions_json"])
        if (row["template_version"], row["cuda_version"], row["driver_min"], row["driver_max_exclusive"]) != (
                "phase5s", "12.8", "580.178.04", "581.0.0"):
            raise RuntimeError("The live runtime contract differs from the measured Studio offer.")
        for cache, revision in (*scope.caches, ("qwen3-0.6b", STORYBOARD_REVISION)):
            if pins.get(cache) != revision:
                raise RuntimeError("The current renderer cache differs from the exact measured profile.")
        rows.append((key, row["limits_json"], json.dumps({**json.loads(row["limits_json"]), **published})))
    apply_limits(rows)
    try:
        for attempt in range(12):
            live = public_scopes()
            if public_identity(live) != before:
                raise RuntimeError("GPU count, price, model cache or offer scope changed during publication.")
            if all(live[key]["available"] and live[key]["limits"].get("creator_studio_features")
                   == offers[key][1]["creator_studio_features"] for key in offers):
                try:
                    for key, item in live.items():
                        signed_quote(item, key, offers[key][2])
                except (RuntimeError, urllib.error.URLError, TimeoutError):
                    if attempt == 11:
                        raise
                else:
                    break
            time.sleep(4)
        else:
            raise RuntimeError("The five public scope capabilities or signed quotes were not available after publication.")
        if protected != (protected_docker_ids(), protected_financial_snapshot()):
            raise RuntimeError("The protected production baseline changed during publication.")
    except BaseException:
        apply_limits([(key, new, old) for key, old, new in rows])
        raise
    return {"activated": True, "backup": backup, "protected_state_preserved": True,
            "offers": [{"scope": key, "gpu": scope.gpu, "gpu_count": scope.count, "hourly_usd": price,
                        "signed_quote_verified": True} for scope, _, price, key, _, _ in offers.values()]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    offers = measured_offers(args.evidence)
    if not args.activate:
        print(json.dumps({"verified_physical_scopes": len(offers), "activated": False}))
        return
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(activate(offers), indent=2))


if __name__ == "__main__":
    main()
