"""Publish the managed five-GPU image-to-video profile."""

import hashlib
import json
import re
import time

from coresome.creator_capabilities import CLASSIC_CREATIVE_IMAGE, WAN_IMAGE
from coresome.creator_storyboard_cpu import REVISION as PLANNER_REVISION
from coresome.creator_wan_i2v import CACHE, REVISION, SCOPE
from scripts.phase16.deploy_deployment_experience import psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase21_2.catalog_qwen_image import insert

CONFIGURATION = "mc-wan22-i2v-a14b-fp8-rig3-5080-5"
QUALIFICATION = "creative-wan22-i2v-a14b-fp8-rig3-5080-5"
GPU = "NVIDIA GeForce RTX 5080"
IMAGE = "100.106.202.56:9500/phase20/comfyui-remediated@" + WAN_IMAGE
EVIDENCE = "docs/evidence/phase21-2"


def stage(source):
    evidence = source / EVIDENCE
    result = json.loads((evidence / (CACHE + "-managed.json")).read_bytes())
    landscape = json.loads((evidence / (CACHE + ".json")).read_bytes())
    security = json.loads((evidence / "comfy-image-assessment.json").read_bytes())
    signature = json.loads((evidence / "comfy-signature-sbom.json").read_bytes())
    proof = result["workload"]
    output = proof["output"]
    if not (
        result["rig"] == "rig3" and result["gpu_count"] == 5 and result["checkpoint_revision"] == REVISION
        and result["image_id"] == CLASSIC_CREATIVE_IMAGE and result["registry_digest"] == WAN_IMAGE
        and result["model_id"] == SCOPE and result["terminated"] and result["power_limits_unchanged"]
        and set(result["model_cache_ids"]) == {CACHE, "qwen3-0.6b"} and result["unrelated_miners_verified"] == 1
        and proof["reference_uploaded"] and proof["continued_final_frame_sha256"]
        and proof["fully_decoded_frames"] == 98 and len(proof["clips"]) == 2
        and (output["width"], output["height"], output["fps"]) == (468, 832, 16)
        and proof["stop_start"]["workspace_storage_retained"] and proof["stop_start"]["application_ready"]
        and proof["output_sha256"] == hashlib.sha256((evidence / "wan-i2v-managed-vertical.mp4").read_bytes()).hexdigest()
        and landscape["rig"] == "rig3" and landscape["gpu_count"] == 5 and landscape["checkpoint_revision"] == REVISION
        and landscape["workload"]["landscape"]["native_size"] == [832, 480]
        and security["image_id"] == WAN_IMAGE and not security["blocked"]
        and security["disposition"] in {"clean", "assessed-not-affected"}
        and signature["registry_digest"] == WAN_IMAGE and signature["signature_verified"]
        and signature["spdx_attestation_verified"]
    ):
        raise RuntimeError("Managed image-to-video or landscape qualification is incomplete.")
    now = int(time.time())
    precision = "Scaled FP8 denoisers and UMT5 text encoder"
    limits = json.dumps({
        "creator_studio": True, "creative_profile": "premium_i2v", "workflows": ["image_to_video"],
        "native_resolutions": [[832, 480], [480, 832]], "verified_frames": 49, "native_fps": 16,
        "verified_duration_seconds": 49 / 16, "steps": 20, "reference_required": True,
    }, sort_keys=True)
    sample = proof["clips"][0]
    metrics = json.dumps({
        "generation_seconds": sample["generation_seconds"], "elapsed_job_seconds": sample["elapsed_job_seconds"],
        "load_seconds": sample["model_load_seconds"], "width": 480, "height": 832, "frames": 49, "steps": 20,
        "peak_cuda_reserved_bytes": sample["peak_cuda_reserved_bytes"], "distribution": "Two sharded denoisers",
    }, sort_keys=True)
    trace = json.dumps({"evidence": EVIDENCE + "/" + CACHE + "-managed.json",
                        "raw_landscape_evidence": EVIDENCE + "/" + CACHE + ".json",
                        "sha256": proof["output_sha256"], "checkpoint_revision": REVISION}, sort_keys=True)
    cache_pins = json.dumps({CACHE: REVISION, "qwen3-0.6b": PLANNER_REVISION})
    statements = [
        insert("model_catalog", (
            "id", "template_id", "name", "family", "version", "workload", "license", "artifact_bytes", "precision",
            "required_vram_gb", "recommended_vram_gb", "supported_gpu_models_json", "min_gpu_count", "max_gpu_count",
            "runtime_compatibility", "limits_json", "benchmarks_json", "cache_id", "qualification_state",
            "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (
            SCOPE, "comfyui-video", "Wan 2.2 I2V-A14B FP8", "Wan", "2.2", "image-to-video", "Apache-2.0",
            35579207879, precision, 80, 80, json.dumps([GPU]), 5, 5,
            "Creator Studio · ComfyUI · PyTorch 2.10 · CUDA 12.8", limits, metrics, CACHE, "qualified",
            trace, 0, 23, now, now,
        ), "id"),
        insert("model_configurations", (
            "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
            "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb",
            "recommended_vcpus", "recommended_memory_mb", "default_storage_gb", "limits_json", "benchmarks_json",
            "qualification_state", "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (
            CONFIGURATION, SCOPE, "comfyui-video", "rig3", GPU, 5, "comfyui", 5,
            precision, "ComfyUI · CUDA 12.8", json.dumps([CACHE, "qwen3-0.6b"]), 35, 81920, 35, 81920, 100,
            limits, metrics, "qualified", trace, 0, 1, now, now,
        ), "id"),
        insert("model_runtime_qualifications", (
            "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
            "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb",
            "min_storage_bytes", "runtime_image", "registry_digest", "image_digest", "cache_revisions_json",
            "allow_shared_pcie", "allow_shared_iommu", "require_same_numa", "evidence_json",
            "validated_at", "updated_at", "active",
        ), (
            CONFIGURATION, QUALIFICATION, "comfyui-video", "rig3", GPU, 5, "580.178.04", "581.0.0", "12.8",
            "phase5s", 35, 81920, 107374182400, IMAGE, WAN_IMAGE, CLASSIC_CREATIVE_IMAGE, cache_pins, 1, 1, 0,
            trace, now, now, 0,
        ), "configuration_id"),
    ]
    q = sql_value
    psql(f"""
        BEGIN;
        DO $check$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM templates
               WHERE id='comfyui-video' AND active=1 AND commercial_supply_chain_qualified=1)
            THEN RAISE EXCEPTION 'Signed ComfyUI video template missing'; END IF;
        END $check$;
        {' '.join(statements)}
        DO $verify$ BEGIN
            IF NOT EXISTS (
               SELECT 1 FROM model_catalog m JOIN model_configurations c ON c.model_id=m.id
                   JOIN model_runtime_qualifications r ON r.configuration_id=c.id AND r.template_id=c.template_id
               WHERE m.id={q(SCOPE)} AND c.id={q(CONFIGURATION)} AND r.id={q(QUALIFICATION)}
                 AND m.active=0 AND c.active=0 AND r.active=0
                 AND m.qualification_state='qualified' AND c.qualification_state='qualified'
                 AND m.qualification_json={q(trace)} AND c.benchmarks_json={q(metrics)}
                 AND c.host_id='rig3' AND r.host_id='rig3' AND c.gpu_model={q(GPU)} AND r.gpu_model={q(GPU)}
                 AND c.gpu_count=5 AND r.gpu_count=5 AND c.template_id='comfyui-video'
                 AND r.runtime_image={q(IMAGE)} AND r.registry_digest={q(WAN_IMAGE)}
                 AND r.image_digest={q(CLASSIC_CREATIVE_IMAGE)} AND r.cache_revisions_json={q(cache_pins)}
                 AND r.min_vcpus=35 AND r.min_memory_mb=81920 AND r.min_storage_bytes=107374182400
                 AND r.driver_min='580.178.04' AND r.driver_max_exclusive='581.0.0'
                 AND r.template_version='phase5s' AND r.cuda_version='12.8'
                 AND r.allow_shared_pcie=1 AND r.allow_shared_iommu=1 AND r.require_same_numa=0
            ) THEN RAISE EXCEPTION 'Existing Wan I2V scope differs from managed evidence'; END IF;
        END $verify$;
        COMMIT;
    """)


def activate(enabled):
    state = int(enabled)
    psql(f"""
        BEGIN;
        DO $change$ BEGIN
            UPDATE model_runtime_qualifications SET active={state} WHERE id={sql_value(QUALIFICATION)};
            IF NOT FOUND THEN RAISE EXCEPTION 'Managed runtime missing'; END IF;
            UPDATE model_configurations SET active={state} WHERE id={sql_value(CONFIGURATION)};
            IF NOT FOUND THEN RAISE EXCEPTION 'Managed configuration missing'; END IF;
            UPDATE model_catalog SET active={state} WHERE id={sql_value(SCOPE)};
            IF NOT FOUND THEN RAISE EXCEPTION 'Managed model missing'; END IF;
        END $change$;
        COMMIT;
    """)


def verify_quote():
    model = next(row for row in public_json("models")["models"] if row["id"] == SCOPE)
    configuration, = model["configurations"]
    quote = public_json("pricing/quote", offer_id=configuration["offer_id"], gpu_count=5,
                        template_id="comfyui-video", model_configuration_id=CONFIGURATION)
    resources = quote["configuration"]
    if not (
        configuration["configuration_id"] == CONFIGURATION and configuration["recommended"]
        and configuration["available"] and configuration["gpu_model"] == GPU
        and resources["gpu_count"] == 5 and resources["vcpus"] == 35 and resources["memory_mb"] == 81920
        and quote["totals"]["per_hour_usd"] == configuration["hourly_usd"] > 0
        and quote["stopped_totals"]["per_hour_usd"] == 0
        and re.fullmatch(r"[a-f0-9]{64}", quote["quote_signature"])
    ):
        raise RuntimeError("The live I2V quote differs from the measured scope.")
    return {"model": model["name"], "gpu_model": GPU, "resources": resources,
            "hourly_usd": quote["totals"]["per_hour_usd"], "stopped_hourly_usd": 0, "signed_quote": True}
