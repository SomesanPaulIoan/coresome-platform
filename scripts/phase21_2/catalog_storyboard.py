"""Attach the verified local planner cache to new Studio deployments."""

import json

from coresome.creator_capabilities import A14B_SCOPE, WAN_IMAGE, WAN_SCOPE
from coresome.creator_storyboard_cpu import REVISION
from scripts.phase16.deploy_deployment_experience import psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value

CACHE = "qwen3-0.6b"
SCOPES = (
    "mc-phase3d-comfyui-video-wan22-ti2v-5b-rig2-4090-single",
    "mc-wan22-a14b-fp8-rig2-4090-4",
)


def verify_evidence(source):
    evidence = source / "docs/evidence/phase21-2/local-storyboard-managed.json"
    result = json.loads(evidence.read_bytes())
    proof = result["workload"]
    if not (
        result["rig"] == "rig2" and result["model_id"] == WAN_SCOPE and result["gpu_count"] == 1
        and result["image_id"] == WAN_IMAGE and result["terminated"] and CACHE in result["model_cache_ids"]
        and proof["local_cpu_storyboard"] and proof["scene_count"] == 3 and proof["scene_reordered_and_edited"]
        and proof["visual_guide_persisted"] and proof["scene_rendered"]["frames"] == 49
    ):
        raise RuntimeError("Managed storyboard evidence is incomplete.")


def set_enabled(enabled):
    ids = ", ".join(map(sql_value, SCOPES))
    cache = sql_value(CACHE)
    if enabled:
        cache_revisions = f"(cache_revisions_json::jsonb || jsonb_build_object({cache}, {sql_value(REVISION)}))::text"
        cache_ids = f"(cache_ids_json::jsonb || jsonb_build_array({cache}))::text"
        condition = f"NOT jsonb_exists(cache_revisions_json::jsonb, {cache})"
    else:
        cache_revisions = f"(cache_revisions_json::jsonb - {cache})::text"
        cache_ids = f"(cache_ids_json::jsonb - {cache})::text"
        condition = f"jsonb_exists(cache_revisions_json::jsonb, {cache})"
    psql(f"""
        BEGIN;
        DO $change$ DECLARE changed integer; BEGIN
            UPDATE model_runtime_qualifications
            SET cache_revisions_json={cache_revisions}, updated_at=EXTRACT(EPOCH FROM NOW())
            WHERE configuration_id IN ({ids}) AND active=1 AND registry_digest={sql_value(WAN_IMAGE)}
              AND {condition};
            GET DIAGNOSTICS changed = ROW_COUNT;
            IF changed <> 2 THEN RAISE EXCEPTION 'Both signed Studio scopes are required'; END IF;
            UPDATE model_configurations SET cache_ids_json={cache_ids},
                updated_at=EXTRACT(EPOCH FROM NOW())
            WHERE id IN ({ids}) AND active=1;
            GET DIAGNOSTICS changed = ROW_COUNT;
            IF changed <> 2 THEN RAISE EXCEPTION 'Both Studio models must be active'; END IF;
        END $change$;
        COMMIT;
    """)


def verify_catalog():
    models = {row["id"]: row for row in public_json("models")["models"]}
    verified = {}
    for model in (WAN_SCOPE, A14B_SCOPE):
        configuration = next(row for row in models[model]["configurations"]
                             if row["configuration_id"] in SCOPES and row["available"])
        if CACHE not in configuration["cache_ids"]:
            raise RuntimeError("The live configuration is missing its local storyboard model.")
        quote = public_json("pricing/quote", offer_id=configuration["offer_id"], gpu_count=configuration["gpu_count"],
                            template_id="comfyui-video", model_configuration_id=configuration["configuration_id"])
        if not quote.get("quote_signature") or quote["totals"]["per_hour_usd"] != configuration["hourly_usd"]:
            raise RuntimeError("The live profile quotation changed unexpectedly.")
        verified[model] = {"gpu_count": configuration["gpu_count"], "hourly_usd": configuration["hourly_usd"],
                           "local_storyboard_cache": True, "signed_quote": True}
    return verified
