#!/usr/bin/env python3
"""Publish the two measured Qwen TP2 configurations on a clean signed vLLM image."""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot, psql
from scripts.phase20_1.deploy_creative_scopes import sql_value
from scripts.phase21_2.catalog_qwen_image import insert
from scripts.phase22.deploy_docs import verify_backup
from scripts.phase8.deploy_documentation_release import fetch


DIGEST = "sha256:344e2e2e7f68c13c34ca6639b94a60eb5c17053afa2365ef0e202916ee9d1929"
IMAGE = "100.106.202.56:9500/phase2b2/vllm-cuda@" + DIGEST
EVIDENCE = Path("docs/evidence/phase23/cross-architecture")
PROFILES = (
    ("qwen3-14b-awq-2x5080-tp2", "rig4", "NVIDIA GeForce RTX 5080", 16, 2048, 3,
     "580.196.07", "580.196.08", "sha256:5f47e78b6daea564906b18c2dbc4a362cd0d438d15f72b2cf6f78f7c0370a8b7"),
    ("qwen3-32b-awq-2x4080super-tp2", "rig1", "NVIDIA GeForce RTX 4080 SUPER", 14, 4096, 2,
     "580.178.04", "580.178.05", DIGEST),
)


def rows(source, profile):
    label, rig, gpu_name, cpu, context, unallocated, driver, exclusive, local_id = profile
    cache_id = label.split("-2x", 1)[0]
    model_id = "vllm-" + cache_id
    scope = "mc-" + label
    evidence_path = EVIDENCE / (label + ".json")
    evidence = (source / evidence_path).read_bytes()
    record = json.loads(evidence)
    result = record["result"]
    observed = result["workload"]
    revision = json.loads((source / f"models/cache/{cache_id}.json").read_bytes())["revision"]
    if not (record["passed"] and result["terminated"] and record["rig"] == result["rig"] == rig
            and record["model_id"] == model_id and result["model_cache_ids"] == [cache_id]
            and record["gpu_count"] == result["gpu_count"] == 2 and result["gpu_models"] == [gpu_name]
            and result["gpu_driver_versions"] == [driver] and result["unrelated_miners_verified"] == unallocated
            and result["power_limits_unchanged"] and result["registry_digest"] == DIGEST and result["image_id"] == local_id
            and result["requested_resources"]["vcpus"] == cpu and result["requested_resources"]["memory_mb"] == 32768
            and observed["model_revision"] == revision and observed["model_license"] == "Apache-2.0"
            and observed["model_placement"] == "distributed_model" and observed["parallelism"] == "tensor_parallel"
            and observed["parallel_size"] == 2 and observed["precision"] == "float16"
            and observed["configured_context_limit"] == context and observed["cpu_offload_gb"] == 0
            and observed["unauthenticated_api_status"] == 401 and observed["concurrent_successful"] == 8
            and observed["shared_checkpoint_readonly"] and observed["workspace_weight_files"] == 0):
        raise RuntimeError(f"Physical and authenticated inference evidence does not match {label}.")
    proof = json.dumps({"evidence": str(evidence_path), "evidence_sha256": hashlib.sha256(evidence).hexdigest()}, sort_keys=True)
    metrics = {key: observed[key] for key in ("tokens_per_second", "tested_context_tokens", "concurrent_tokens_per_second",
                                             "concurrent_requests", "time_to_first_token_s", "server_ready_seconds")}
    metrics["peak_gpu_memory_mib"] = max(observed["peak_vram_mb_by_gpu"])
    metrics["benchmark_protocol"] = record["benchmark_protocol"]
    limits = json.dumps({"api_authentication": "required", "tensor_parallel_size": 2, "shared_cache": True,
                         "cpu_threads_per_worker": 2, "enforce_eager": True}, sort_keys=True)
    now = int(time.time())
    operations = [
        insert("model_configurations", (
            "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
            "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb", "recommended_vcpus",
            "recommended_memory_mb", "default_storage_gb", "context_length", "max_model_len", "limits_json", "benchmarks_json",
            "qualification_state", "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (scope, model_id, "vllm-cuda", rig, gpu_name, 2, "tensor_parallel", 2, "AWQ 4-bit weights, FP16 compute",
            "vLLM 0.33.0 · CUDA 13.0", json.dumps([cache_id]), cpu, 32768, cpu, 32768, 40, context, context,
            limits, json.dumps(metrics, sort_keys=True), "qualified", proof, 0, 40, now, now), "id"),
        insert("model_runtime_qualifications", (
            "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
            "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb", "min_storage_bytes",
            "runtime_image", "registry_digest", "image_digest", "cache_revisions_json", "allow_shared_pcie",
            "allow_shared_iommu", "require_same_numa", "evidence_json", "validated_at", "updated_at", "active",
        ), (scope, "qualified-" + label, "vllm-cuda", rig, gpu_name, 2, driver, exclusive, "13.0", "phase2b2",
            cpu, 32768, 40 * 1024**3, IMAGE, DIGEST, local_id, json.dumps({cache_id: revision}),
            1, 1, 1, proof, now, now, 0), "configuration_id"),
    ]
    return scope, model_id, operations, proof


def public_json(path):
    status, content, _ = fetch("https://coresome.eu/api/v1/public/" + path)
    if status != 200:
        raise RuntimeError("The published catalog or quote is unavailable.")
    return json.loads(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--assessment", type=Path)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    profiles = [rows(args.source, profile) for profile in PROFILES]
    if not args.activate:
        print(json.dumps({"physical_acceptance_verified": [item[0] for item in profiles]}))
        return
    if os.geteuid() != 0 or args.assessment is None:
        parser.error("Production activation requires the reviewed image assessment and the production operator context.")
    assessment = json.loads(args.assessment.read_bytes())
    if not (assessment["image_id"] == DIGEST and not assessment["blocked"]
            and assessment["disposition"] in ("clean", "assessed-not-affected")):
        raise RuntimeError("The exact vLLM image has unresolved publication findings.")
    backup = verify_backup()
    before = protected_financial_snapshot(), protected_docker_ids()
    statements = []
    scopes = ",".join(sql_value(item[0]) for item in profiles)
    for scope, model_id, operations, proof in profiles:
        statements.extend(operations)
        statements.append(f"""
            DO $guard$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM model_configurations c JOIN model_runtime_qualifications r
                    ON r.configuration_id=c.id WHERE c.id={sql_value(scope)} AND c.model_id={sql_value(model_id)}
                    AND c.active=0 AND r.active=0 AND c.qualification_json={sql_value(proof)}
                    AND r.evidence_json={sql_value(proof)} AND c.gpu_count=2 AND r.require_same_numa=1
                    AND r.registry_digest={sql_value(DIGEST)} AND r.runtime_image={sql_value(IMAGE)})
                THEN RAISE EXCEPTION 'Existing TP2 row differs from the accepted scope'; END IF;
            END $guard$;
        """)
    update = (f"UPDATE model_configurations SET active={{state}} WHERE id IN ({scopes});"
              f"UPDATE model_runtime_qualifications SET active={{state}} WHERE configuration_id IN ({scopes});")
    psql("BEGIN;" + "".join(statements) + update.format(state=1) + "COMMIT;")
    try:
        models = {model["id"]: model for model in public_json("models")["models"]}
        published = []
        for scope, model_id, _, _ in profiles:
            option = next(item for item in models[model_id]["configurations"] if item.get("configuration_id") == scope)
            params = urlencode({"offer_id": option["offer_id"], "template_id": "vllm-cuda", "gpu_count": 2,
                                "model_configuration_id": scope})
            quote = public_json("pricing/quote?" + params)
            if not (option["available"] and quote["quote_signature"] and quote["gpu_model"] == option["gpu_model"]
                    and quote["model_configuration_id"] == scope and quote["configuration"]["gpu_count"] == 2
                    and quote["totals"]["per_hour_usd"] == option["hourly_usd"]):
                raise RuntimeError("The exact published inference offer failed signed quote validation.")
            published.append({"model": model_id, "gpu_type": option["gpu_model"], "gpu_count": 2,
                              "hourly_usd": option["hourly_usd"], "context_length": option["context_length"], "signed_quote": True})
        if before != (protected_financial_snapshot(), protected_docker_ids()):
            raise RuntimeError("The commercial rollout did not preserve the protected baseline.")
    except BaseException:
        psql("BEGIN;" + update.format(state=0) + "COMMIT;")
        raise
    print(json.dumps({"added_configurations": published, "backup": backup,
                      "financial_records_and_protected_services_preserved": True, "service_restarts": []}, indent=2))


if __name__ == "__main__":
    main()
