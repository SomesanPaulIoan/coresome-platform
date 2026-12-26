"""Publish the managed Qwen-Image profile after exact-scope acceptance."""

import hashlib
import json
import re
import time

from coresome.creator_capabilities import CLASSIC_CREATIVE_IMAGE, WAN_IMAGE
from coresome.creator_qwen_image import MODEL, REVISION, SCOPE
from scripts.phase16.deploy_deployment_experience import psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value

CONFIGURATION = "mc-qwen-image-2512-fp8-rig4-5080-4"
QUALIFICATION = "creative-qwen-image-2512-fp8-rig4-5080-4"
GPU = "NVIDIA GeForce RTX 5080"
IMAGE = "100.106.202.56:9500/phase20/comfyui-remediated@" + WAN_IMAGE
EVIDENCE = "docs/evidence/phase21-2"


def insert(table, columns, values, conflict):
    return (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES "
        f"({', '.join(map(sql_value, values))}) ON CONFLICT ({conflict}) DO NOTHING;"
    )


def stage(source):
    evidence = source / EVIDENCE
    result = json.loads((evidence / "qwen-image-2512-fp8-managed.json").read_bytes())
    security = json.loads((evidence / "comfy-image-assessment.json").read_bytes())
    signature = json.loads((evidence / "comfy-signature-sbom.json").read_bytes())
    proof = result["workload"]
    job = proof["job"]
    if not (
        result["rig"] == "rig4" and result["gpu_count"] == 4 and result["checkpoint_revision"] == REVISION
        and result["registry_digest"] == WAN_IMAGE and result["image_id"] == CLASSIC_CREATIVE_IMAGE
        and result["model_id"] == SCOPE and result["terminated"] and result["unrelated_miners_verified"] == 1
        and result["power_limits_unchanged"] and proof["guided_png_verified"] and proof["unsupported_workflow_rejected"]
        and (job["width"], job["height"], job["steps"]) == (1024, 1024, 28)
        and proof["stop_start"]["workspace_storage_retained"] and proof["stop_start"]["application_ready"]
        and job["sha256"] == hashlib.sha256((evidence / "qwen-image-2512-managed.png").read_bytes()).hexdigest()
        and security["image_id"] == WAN_IMAGE and not security["blocked"]
        and security["disposition"] in {"clean", "assessed-not-affected"}
        and signature["registry_digest"] == WAN_IMAGE and signature["signature_verified"]
        and signature["spdx_attestation_verified"]
    ):
        raise RuntimeError("Managed Qwen-Image or signed-image acceptance is incomplete.")
    now = int(time.time())
    precision = "FP8 transformer and scaled FP8 text encoder"
    limits = json.dumps({
        "creator_studio": True, "creative_profile": "high_quality_image", "workflows": ["text_to_image"],
        "verified_width": 1024, "verified_height": 1024, "steps": 28,
    }, sort_keys=True)
    metrics = json.dumps({
        "generation_seconds": job["text_and_denoising_seconds"], "elapsed_job_seconds": proof["elapsed_job_seconds"],
        "load_seconds": job["model_load_seconds"], "width": 1024, "height": 1024, "steps": 28,
        "peak_cuda_reserved_bytes": job["peak_cuda_reserved_bytes"], "distribution": "Transformer layer sharding",
    }, sort_keys=True)
    trace = json.dumps({"evidence": EVIDENCE + "/qwen-image-2512-fp8-managed.json", "sha256": job["sha256"],
                        "checkpoint_revision": REVISION}, sort_keys=True)
    cache_pins = json.dumps({MODEL: REVISION})
    statements = [
        insert("model_catalog", (
            "id", "template_id", "name", "family", "version", "workload", "license", "artifact_bytes", "precision",
            "required_vram_gb", "recommended_vram_gb", "supported_gpu_models_json", "min_gpu_count", "max_gpu_count",
            "runtime_compatibility", "limits_json", "benchmarks_json", "cache_id", "qualification_state",
            "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (
            SCOPE, "comfyui-image", "Qwen-Image-2512 FP8", "Qwen", "2512", "text-to-image", "Apache-2.0",
            30069156070, precision, 64, 64, json.dumps([GPU]), 4, 4,
            "Creator Studio · ComfyUI · PyTorch 2.10 · CUDA 12.8", limits, metrics, MODEL, "qualified",
            trace, 0, 25, now, now,
        ), "id"),
        insert("model_configurations", (
            "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
            "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb",
            "recommended_vcpus", "recommended_memory_mb", "default_storage_gb", "limits_json", "benchmarks_json",
            "qualification_state", "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (
            CONFIGURATION, SCOPE, "comfyui-image", "rig4", GPU, 4, "comfyui", 4,
            precision, "ComfyUI · CUDA 12.8", json.dumps([MODEL]), 32, 65536, 32, 65536, 80, limits, metrics,
            "qualified", trace, 0, 1, now, now,
        ), "id"),
        insert("model_runtime_qualifications", (
            "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
            "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb",
            "min_storage_bytes", "runtime_image", "registry_digest", "image_digest", "cache_revisions_json",
            "allow_shared_pcie", "allow_shared_iommu", "require_same_numa", "evidence_json",
            "validated_at", "updated_at", "active",
        ), (
            CONFIGURATION, QUALIFICATION, "comfyui-image", "rig4", GPU, 4, "580.178.04", "581.0.0", "12.8",
            "phase5s", 32, 65536, 85899345920, IMAGE, WAN_IMAGE, CLASSIC_CREATIVE_IMAGE, cache_pins, 1, 1, 0,
            trace, now, now, 0,
        ), "configuration_id"),
    ]
    q = sql_value
    sql = f"""
        BEGIN;
        DO $check$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM templates
                WHERE id='comfyui-image' AND active=1 AND commercial_supply_chain_qualified=1)
            THEN RAISE EXCEPTION 'Signed ComfyUI image template missing'; END IF;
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
                 AND c.host_id='rig4' AND r.host_id='rig4' AND c.gpu_model={q(GPU)} AND r.gpu_model={q(GPU)}
                 AND c.gpu_count=4 AND r.gpu_count=4 AND c.template_id='comfyui-image'
                 AND r.runtime_image={q(IMAGE)} AND r.registry_digest={q(WAN_IMAGE)}
                 AND r.image_digest={q(CLASSIC_CREATIVE_IMAGE)} AND r.cache_revisions_json={q(cache_pins)}
                 AND r.min_vcpus=32 AND r.min_memory_mb=65536 AND r.min_storage_bytes=85899345920
                 AND r.driver_min='580.178.04' AND r.driver_max_exclusive='581.0.0'
                 AND r.template_version='phase5s' AND r.cuda_version='12.8'
                 AND r.allow_shared_pcie=1 AND r.allow_shared_iommu=1 AND r.require_same_numa=0
            ) THEN RAISE EXCEPTION 'Existing Qwen-Image scope differs from managed evidence'; END IF;
        END $verify$;
        COMMIT;
    """
    psql(sql)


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
    quote = public_json("pricing/quote", offer_id=configuration["offer_id"], gpu_count=4,
                        template_id="comfyui-image", model_configuration_id=CONFIGURATION)
    resources = quote["configuration"]
    if not (
        configuration["configuration_id"] == CONFIGURATION and configuration["recommended"]
        and configuration["available"] and configuration["gpu_model"] == GPU
        and resources["gpu_count"] == 4 and resources["vcpus"] == 32 and resources["memory_mb"] == 65536
        and quote["totals"]["per_hour_usd"] == configuration["hourly_usd"] > 0
        and quote["stopped_totals"]["per_hour_usd"] == 0
        and re.fullmatch(r"[a-f0-9]{64}", quote["quote_signature"])
    ):
        raise RuntimeError("The live Qwen-Image quote differs from the measured scope.")
    return {"model": model["name"], "gpu_model": GPU, "resources": resources,
            "hourly_usd": quote["totals"]["per_hour_usd"], "stopped_hourly_usd": 0, "signed_quote": True}
