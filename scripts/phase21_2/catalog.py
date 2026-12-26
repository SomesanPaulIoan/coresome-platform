"""Publish the measured A14B configuration through the existing signed catalog."""

import hashlib
import json
import re
import time
from pathlib import Path

from coresome.creator_capabilities import A14B, A14B_CACHE, A14B_SCOPE, WAN_IMAGE, WAN_REVISION
from scripts.phase16.deploy_deployment_experience import psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value

CONFIGURATION = "mc-wan22-a14b-fp8-rig2-4090-4"
QUALIFICATION = "creative-a14b-fp8-rig2-4090-4"
GPU = "NVIDIA GeForce RTX 4090"
IMAGE = "100.106.202.56:9500/phase20/comfyui-remediated@" + WAN_IMAGE
EVIDENCE = Path("docs/evidence/phase21-2")


def stage(source):
    evidence = source / EVIDENCE
    result = json.loads((evidence / "wan-a14b-managed.json").read_bytes())
    security = json.loads((evidence / "comfy-image-assessment.json").read_bytes())
    signature = json.loads((evidence / "comfy-signature-sbom.json").read_bytes())
    runtime = result["workload"]
    output = runtime["output"]
    observed_settings = (output["width"], output["height"], output["frames"], output["fps"])
    workloads = runtime.get("stop_start") or {}
    if not (
        result["rig"] == "rig2" and result["gpu_count"] == 4 and result["registry_digest"] == WAN_IMAGE
        and result["image_id"] == WAN_IMAGE and result["model_id"] == A14B_SCOPE
        and result["terminated"] and result["power_limits_unchanged"] and result["unrelated_miners_verified"] == 1
        and runtime["capability"]["image_conditioning"] is False
        and observed_settings == (832, 480, 49, 16) and runtime["full_decode_frames"] == 49
        and runtime["cancelled_before_next_started"] and runtime["range_playback"]
        and workloads.get("workspace_storage_retained") is True
        and runtime["output_sha256"] == hashlib.sha256((evidence / "wan-a14b-managed.mp4").read_bytes()).hexdigest()
        and security["image_id"] == WAN_IMAGE and security["disposition"] in {"clean", "assessed-not-affected"}
        and not security["blocked"]
        and signature["registry_digest"] == WAN_IMAGE and signature["signature_verified"]
        and signature["spdx_attestation_verified"]
    ):
        raise RuntimeError("Managed generation, lifecycle or image publication evidence is incomplete.")

    cache_revisions = {"wan2.2-ti2v-5b": WAN_REVISION, A14B_CACHE: WAN_REVISION}
    limits = json.dumps({
        "creator_studio": True, "creative_profile": "premium", "workflows": ["text_to_video"],
        "verified_width": 832, "verified_height": 480, "verified_frames": 49,
        "verified_duration_seconds": 49 / 16, "native_fps": 16, "steps": 20,
    }, sort_keys=True)
    sample = runtime["runtime"]
    metrics = json.dumps({
        "generation_seconds": sample["denoising_seconds"], "elapsed_job_seconds": runtime["elapsed_job_seconds"],
        "load_seconds": sample["model_load_seconds"], "width": 832, "height": 480, "frames": 49,
        "fps": 16, "steps": 20, "peak_reserved_bytes_by_device": sample["peak_reserved_bytes_by_device"],
        "peak_container_memory_bytes": runtime["peak_container_memory_bytes"],
        "distribution": "Component placement",
    }, sort_keys=True)
    evidence_ref = json.dumps({
        "evidence": str(EVIDENCE / "wan-a14b-managed.json"), "checkpoint_revision": WAN_REVISION,
        "profile": A14B, "output_sha256": runtime["output_sha256"], "license": "Apache-2.0",
    }, sort_keys=True)
    observed_at = int(time.time())
    precision = "Scaled FP8 denoisers and UMT5 text encoder"
    q = sql_value
    sql = f"""
        BEGIN;
        DO $check$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM templates
                WHERE id='comfyui-video' AND active=1 AND commercial_supply_chain_qualified=1)
            THEN RAISE EXCEPTION 'Signed ComfyUI template missing'; END IF;
        END $check$;
        INSERT INTO model_catalog (
            id, template_id, name, family, version, workload, license, artifact_bytes, precision,
            required_vram_gb, recommended_vram_gb, supported_gpu_models_json, min_gpu_count, max_gpu_count,
            runtime_compatibility, limits_json, benchmarks_json, cache_id, qualification_state,
            qualification_json, active, sort_order, created_at, updated_at
        ) VALUES (
            {q(A14B_SCOPE)}, 'comfyui-video', 'Wan 2.2 T2V-A14B FP8', 'Wan', '2.2', 'text-to-video',
            'Apache-2.0', 28841662582, {q(precision)}, 96, 96, {q(json.dumps([GPU]))}, 4, 4,
            'Creator Studio · ComfyUI · PyTorch 2.10 · CUDA 12.8',
            {q(limits)}, {q(metrics)}, {q(A14B_CACHE)}, 'qualified', {q(evidence_ref)}, 0, 22,
            {observed_at}, {observed_at}
        ) ON CONFLICT (id) DO NOTHING;
        INSERT INTO model_configurations (
            id, model_id, template_id, host_id, gpu_model, gpu_count, parallelism, parallel_size,
            precision, runtime_version, cache_ids_json, minimum_vcpus, minimum_memory_mb,
            recommended_vcpus, recommended_memory_mb, default_storage_gb, limits_json, benchmarks_json,
            qualification_state, qualification_json, active, sort_order, created_at, updated_at
        ) VALUES (
            {q(CONFIGURATION)}, {q(A14B_SCOPE)}, 'comfyui-video', 'rig2', {q(GPU)}, 4,
            'comfyui', 4, {q(precision)}, 'ComfyUI · CUDA 12.8', {q(json.dumps(list(cache_revisions)))},
            32, 81920, 32, 81920, 80, {q(limits)}, {q(metrics)}, 'qualified', {q(evidence_ref)}, 0, 1,
            {observed_at}, {observed_at}
        ) ON CONFLICT (id) DO NOTHING;
        INSERT INTO model_runtime_qualifications (
            configuration_id, id, template_id, host_id, gpu_model, gpu_count, driver_min, driver_max_exclusive,
            cuda_version, template_version, min_vcpus, min_memory_mb, min_storage_bytes,
            runtime_image, registry_digest, image_digest, cache_revisions_json,
            allow_shared_pcie, allow_shared_iommu, require_same_numa, evidence_json,
            validated_at, updated_at, active
        ) VALUES (
            {q(CONFIGURATION)}, {q(QUALIFICATION)}, 'comfyui-video', 'rig2', {q(GPU)}, 4, '580.178.04', '581.0.0',
            '12.8', 'phase5s', 32, 81920, 85899345920, {q(IMAGE)}, {q(WAN_IMAGE)}, {q(WAN_IMAGE)},
            {q(json.dumps(cache_revisions, sort_keys=True))}, 1, 1, 0, {q(evidence_ref)},
            {observed_at}, {observed_at}, 0
        ) ON CONFLICT (configuration_id) DO NOTHING;
        DO $verify$ BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM model_catalog m
                JOIN model_configurations c ON c.model_id=m.id
                JOIN model_runtime_qualifications q ON q.configuration_id=c.id AND q.template_id=c.template_id
                WHERE m.id={q(A14B_SCOPE)} AND c.id={q(CONFIGURATION)} AND q.id={q(QUALIFICATION)}
                  AND m.active=0 AND c.active=0 AND q.active=0 AND m.qualification_state='qualified'
                  AND c.qualification_state='qualified' AND m.qualification_json={q(evidence_ref)}
                  AND c.benchmarks_json={q(metrics)} AND c.gpu_count=4 AND c.gpu_model={q(GPU)} AND c.host_id='rig2'
                  AND q.gpu_count=4 AND q.gpu_model={q(GPU)} AND q.host_id='rig2'
                  AND q.min_vcpus=32 AND q.min_memory_mb=81920 AND q.min_storage_bytes=85899345920
                  AND q.driver_min='580.178.04' AND q.driver_max_exclusive='581.0.0'
                  AND q.template_version='phase5s' AND q.cuda_version='12.8'
                  AND q.allow_shared_pcie=1 AND q.allow_shared_iommu=1 AND q.require_same_numa=0
                  AND q.runtime_image={q(IMAGE)} AND q.registry_digest={q(WAN_IMAGE)} AND q.image_digest={q(WAN_IMAGE)}
                  AND q.cache_revisions_json={q(json.dumps(cache_revisions, sort_keys=True))}
            ) THEN RAISE EXCEPTION 'Existing managed model scope differs from measured evidence'; END IF;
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
            UPDATE model_catalog SET active={state} WHERE id={sql_value(A14B_SCOPE)};
            IF NOT FOUND THEN RAISE EXCEPTION 'Managed model missing'; END IF;
        END $change$;
        COMMIT;
    """)


def verify_quote():
    model = next(row for row in public_json("models")["models"] if row["id"] == A14B_SCOPE)
    configuration, = model["configurations"]
    quote = public_json("pricing/quote", offer_id=configuration["offer_id"], gpu_count=4,
                        template_id="comfyui-video", model_configuration_id=CONFIGURATION)
    resources = quote["configuration"]
    if not (
        configuration["configuration_id"] == CONFIGURATION and configuration["recommended"]
        and configuration["available"] and configuration["gpu_model"] == GPU
        and resources["gpu_count"] == 4 and resources["vcpus"] == 32 and resources["memory_mb"] == 81920
        and quote["totals"]["per_hour_usd"] == configuration["hourly_usd"] > 0
        and quote["stopped_totals"]["per_hour_usd"] == 0
        and re.fullmatch(r"[a-f0-9]{64}", quote["quote_signature"])
    ):
        raise RuntimeError("The live configuration or its signed quote differs from the measured scope.")
    return {
        "model": model["name"], "gpu_model": GPU, "resources": resources,
        "hourly_usd": quote["totals"]["per_hour_usd"], "stopped_hourly_usd": 0, "signed_quote": True,
    }
