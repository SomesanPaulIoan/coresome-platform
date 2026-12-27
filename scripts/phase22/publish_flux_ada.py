#!/usr/bin/env python3
"""Publish the two measured single-GPU Ada FLUX profiles."""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome.creator_capabilities import WAN_IMAGE
from scripts.phase16.deploy_deployment_experience import protected_financial_snapshot, protected_docker_ids, psql
from scripts.phase20_1.deploy_creative_scopes import sql_value
from scripts.phase21_2.catalog_qwen_image import insert
from scripts.phase22.deploy_docs import verify_backup
from scripts.phase8.deploy_documentation_release import fetch


MODEL = "comfyui-image-flux2-klein-4b"
CACHE = "flux2-klein-4b-fp8"
IMAGE = "100.106.202.56:9500/phase20/comfyui-remediated@" + WAN_IMAGE
EVIDENCE = Path("docs/evidence/phase22/cross-architecture")
PROFILES = {"4080": "NVIDIA GeForce RTX 4080", "4080-super": "NVIDIA GeForce RTX 4080 SUPER"}


def build_rows(source, family, gpu):
    image = source / "docs/evidence/phase21-2/comfy-image-assessment.json"
    signing = source / "docs/evidence/phase21-2/comfy-signature-sbom.json"
    assessment, signature = (json.loads(item.read_bytes()) for item in (image, signing))
    if not (assessment["image_id"] == WAN_IMAGE and not assessment["blocked"]
            and signature["registry_digest"] == WAN_IMAGE and signature["signature_verified"]
            and signature["spdx_attestation_verified"]):
        raise RuntimeError("The ComfyUI signature, SBOM or final-image assessment failed.")
    revision = json.loads((source / f"models/cache/{CACHE}.json").read_bytes())["revision"]
    evidence_path = EVIDENCE / f"flux-{family}/flux-klein-presets.json"
    evidence = (source / evidence_path).read_bytes()
    result = json.loads(evidence)
    workload = result["workload"]
    fast = workload["presets"]["fast"]
    resources = result["requested_resources"]
    if not (result["rig"] == "rig1" and result["gpu_count"] == 1 and result["gpu_models"] == [gpu]
            and result["image_id"] == result["registry_digest"] == WAN_IMAGE
            and result["gpu_driver_versions"] == ["580.178.04"]
            and result["model_id"] == MODEL and result["cache_revision"] == revision
            and result["terminated"] and result["power_limits_unchanged"] and result["unrelated_miners_verified"] == 3
            and workload["shared_checkpoint_readonly"] and workload["workspace_model_bytes"] == 0
            and workload["cgroup_oom_kills"] == 0 and workload["peak_gpu_temperature_c"] < 82
            and (fast["width"], fast["height"], fast["steps"]) == (1024, 1024, 4)
            and workload["presets"]["balanced"]["width"] == 1344 and workload["presets"]["high"]["height"] == 1344
            and workload["image_edit"]["sha256"] != fast["sha256"]
            and resources["vcpus"] == 7 and resources["memory_mb"] == 16384 and resources["storage_gb"] >= 20):
        raise RuntimeError(f"The commercial FLUX profile for {gpu} lacks exact physical evidence.")
    scope = f"mc-flux2-klein-rig1-{family}-1g"
    proof = json.dumps({"evidence": str(evidence_path), "evidence_sha256": hashlib.sha256(evidence).hexdigest()}, sort_keys=True)
    metrics = json.dumps({"benchmark_protocol": "flux-klein-observatory-presets-v1", "generation_seconds": fast["seconds"],
                          "warm_generation_seconds": workload["warm_first_preset"]["seconds"],
                          "width": 1024, "height": 1024, "steps": 4, "peak_gpu_memory_mib": workload["peak_gpu_memory_mb"]}, sort_keys=True)
    limits = json.dumps({"workflows": ["text_to_image", "image_edit"], "single_gpu": True, "shared_cache": True,
                         "presets": ["fast", "balanced", "high"]}, sort_keys=True)
    now = int(time.time())
    return scope, [
        insert("model_configurations", (
            "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
            "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb", "recommended_vcpus",
            "recommended_memory_mb", "default_storage_gb", "limits_json", "benchmarks_json", "qualification_state",
            "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (scope, MODEL, "comfyui-image", "rig1", gpu, 1, "single", 1,
            "FP8 diffusion weights, BF16 text encoder, FP32 VAE", "ComfyUI · PyTorch 2.10 · CUDA 12.8", json.dumps([CACHE]),
            7, 16384, 7, 16384, 20, limits, metrics, "qualified", proof, 0, 20, now, now), "id"),
        insert("model_runtime_qualifications", (
            "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
            "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb", "min_storage_bytes",
            "runtime_image", "registry_digest", "image_digest", "cache_revisions_json", "allow_shared_pcie",
            "allow_shared_iommu", "require_same_numa", "evidence_json", "validated_at", "updated_at", "active",
        ), (scope, "creative-" + scope, "comfyui-image", "rig1", gpu, 1, "580.178.04", "581.0.0", "12.8", "phase5s",
            7, 16384, 20 * 1024**3, IMAGE, WAN_IMAGE, WAN_IMAGE, json.dumps({CACHE: revision}),
            1, 1, 1, proof, now, now, 0), "configuration_id"),
    ], proof


def validate_routes(scopes):
    status, payload, _ = fetch("https://coresome.eu/api/v1/public/models")
    if status != 200:
        raise RuntimeError("The live model catalog is unavailable.")
    model = next(row for row in json.loads(payload)["models"] if row["id"] == MODEL)
    checks = []
    for scope in scopes:
        config = next((item for item in model["configurations"] if item.get("configuration_id") == scope), None)
        if not config or not config["available"]:
            raise RuntimeError("A qualified Ada profile is missing from the available catalog.")
        params = urlencode({"offer_id": config["offer_id"], "gpu_count": 1,
                            "template_id": "comfyui-image", "model_configuration_id": scope})
        status, content, _ = fetch("https://coresome.eu/api/v1/public/pricing/quote?" + params)
        quote = json.loads(content)
        if not (status == 200 and quote.get("quote_signature") and quote["model_configuration_id"] == scope
                and quote["configuration"]["vcpus"] == 7 and quote["configuration"]["memory_gib"] == 16
                and quote["totals"]["per_hour_usd"] == config["hourly_usd"]
                and quote["stopped_totals"]["per_hour_usd"] == 0):
            raise RuntimeError("The signed quote does not match the Ada scope and resources.")
        checks.append({"gpu_model": config["gpu_model"], "gpu_count": 1, "hourly_usd": config["hourly_usd"],
                       "included_vcpus": 7, "included_ram_gib": 16, "signed_quote": True})
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if args.activate and os.geteuid() != 0:
        parser.error("The release must run under the approved production operator context.")
    rows = [build_rows(args.source, key, gpu) for key, gpu in PROFILES.items()]
    if not args.activate:
        print(json.dumps({"evidence_verified": True, "exact_profiles": len(rows)}))
        return
    backup = verify_backup()
    before = protected_financial_snapshot(), protected_docker_ids()
    statements = []
    scopes = [scope for scope, _, _ in rows]
    scope_filter = ",".join(map(sql_value, scopes))
    for scope, inserts, proof in rows:
        statements.extend(inserts)
        scope, proof = sql_value(scope), sql_value(proof)
        statements.append(f"""
            DO $guard$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM model_configurations c JOIN model_runtime_qualifications r
                    ON r.configuration_id=c.id WHERE c.id={scope} AND c.model_id={sql_value(MODEL)}
                    AND c.active=0 AND r.active=0 AND c.qualification_json={proof} AND r.evidence_json={proof}
                    AND c.gpu_count=1 AND c.host_id='rig1' AND r.host_id='rig1' AND c.gpu_model=r.gpu_model
                    AND r.min_vcpus=7 AND r.min_memory_mb=16384 AND r.runtime_image={sql_value(IMAGE)}
                    AND r.image_digest={sql_value(WAN_IMAGE)} AND r.registry_digest={sql_value(WAN_IMAGE)})
                THEN RAISE EXCEPTION 'Existing production profile differs from accepted evidence'; END IF;
            END $guard$;
        """)
    update = (f"UPDATE model_configurations SET active={{state}} WHERE id IN ({scope_filter});"
              f"UPDATE model_runtime_qualifications SET active={{state}} WHERE configuration_id IN ({scope_filter});")
    psql("BEGIN;" + "".join(statements) + update.format(state=1) + "COMMIT;")
    try:
        checks = validate_routes(scopes)
        after = protected_financial_snapshot(), protected_docker_ids()
        changed = sorted(key for key, value in before[0].items() if after[0][key] != value)
        if changed or before[1] != after[1]:
            raise RuntimeError(f"Production state changed during catalog rollout. "
                               f"Financial counters: {', '.join(changed) or 'unchanged'}. "
                               f"Protected container identities changed: {before[1] != after[1]}.")
    except BaseException:
        psql("BEGIN;" + update.format(state=0) + "COMMIT;")
        raise
    print(json.dumps({"model": MODEL, "scopes": checks, "backup": backup,
                      "financial_records_and_protected_services_preserved": True, "service_restarts": []}, indent=2))


if __name__ == "__main__":
    main()
