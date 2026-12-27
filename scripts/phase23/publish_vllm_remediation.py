#!/usr/bin/env python3
"""Publish exact replacement TP2 scopes after their signed physical retests."""

import argparse
import hashlib
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot, psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase21_2.catalog_qwen_image import insert
from scripts.phase22.deploy_docs import verify_backup
from scripts.phase23.qualify_vllm_remediation import SCOPES


EVIDENCE = Path("docs/evidence/phase23-1")
DRIVERS = {"rig1": ("580.178.04", "580.178.05"), "rig4": ("580.196.07", "580.196.08")}
CPU_AND_UNRELATED = {"rig1": (14, 2), "rig4": (16, 3)}


def stage(source, label, publication):
    rig, gpu, cache, context = SCOPES[label]
    cpu, unrelated = CPU_AND_UNRELATED[rig]
    driver, exclusive = DRIVERS[rig]
    digest = publication["registry_digest"]
    image = publication["host_image_ids"][rig]
    reference = "100.106.202.56:9500/phase23/vllm-cuda-remediated@" + digest
    revision = json.loads((source / f"models/cache/{cache}.json").read_bytes())["revision"]
    model = f"vllm-{cache}"
    path = EVIDENCE / f"vllm-remediated-{label}.json"
    proof = (source / path).read_bytes()
    result = json.loads(proof)
    stats = result["workload"]
    if not (result["rig"] == rig and result["gpu_count"] == 2 and result["gpu_models"] == [gpu] and result["terminated"]
            and result["cache_revision"] == revision and result["model_id"] == model
            and result["image_id"] == image and result["registry_digest"] == digest
            and result["gpu_driver_versions"] == [driver] and result["preflight_target_claims"] == 0
            and result["requested_resources"]["vcpus"] == cpu and result["requested_resources"]["memory_mb"] == 32768
            and result["unrelated_miners_verified"] == unrelated and result["power_limits_unchanged"]
            and stats["engine"] == "0.36.0" and stats["same_host_tp"] == 2 and stats["parameter_cpu_offload_gib"] == 0
            and stats["maximum_context_tokens"] == context and stats["tested_prompt_tokens"] >= context // 2
            and stats["stream_finished"] and stats["unauthenticated_api_status"] == 401
            and stats["excessive_token_limit_rejected"] and stats["concurrent_successful"] == 8
            and len(stats["driver_peak_mib"]) == 2 and stats["stop_start"]["workspace_storage_retained"]):
        raise RuntimeError(f"The measured replacement profile did not pass the exact {label} acceptance.")
    scope = f"mc-{cache}-{label}-tp2-remediated"
    recorded_proof = json.dumps({"evidence": str(path), "sha256": hashlib.sha256(proof).hexdigest()}, sort_keys=True)
    limits = {"api_authentication": "loopback-key", "tensor_parallel_size": 2, "shared_cache": True, "enforce_eager": True}
    metrics = {
        "tokens_per_second": stats["tokens_per_second"], "concurrent_tokens_per_second": stats["concurrent_tokens_per_second"],
        "concurrent_requests": 8, "tested_context_tokens": stats["tested_prompt_tokens"],
        "time_to_first_token_s": stats["ttft_ms"] / 1000, "server_ready_seconds": stats["server_load_seconds"],
        "peak_gpu_memory_mib": max(stats["driver_peak_mib"]), "benchmark_protocol": "vllm-0.36.0-stream-8-requests",
    }
    now = int(time.time())
    return scope, model, [
        insert("model_configurations", (
            "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
            "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb", "recommended_vcpus",
            "recommended_memory_mb", "default_storage_gb", "context_length", "max_model_len", "limits_json", "benchmarks_json",
            "qualification_state", "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (scope, model, "vllm-cuda", rig, gpu, 2, "tensor_parallel", 2, "AWQ 4-bit weights, FP16 compute",
            "vLLM 0.36.0 · CUDA 13.2", json.dumps([cache]), cpu, 32768, cpu, 32768, 40, context, context,
            json.dumps(limits), json.dumps(metrics), "qualified", recorded_proof, 0, 40, now, now), "id"),
        insert("model_runtime_qualifications", (
            "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
            "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb", "min_storage_bytes",
            "runtime_image", "registry_digest", "image_digest", "cache_revisions_json", "allow_shared_pcie",
            "allow_shared_iommu", "require_same_numa", "evidence_json", "validated_at", "updated_at", "active",
        ), (scope, "qualified-" + scope, "vllm-cuda", rig, gpu, 2, driver, exclusive, "13.2", "phase23-1-candidate",
            cpu, 32768, 40 * 1024**3, reference, digest, image, json.dumps({cache: revision}), 1, 1, 1,
            recorded_proof, now, now, 0), "configuration_id"),
        f"""
        DO $verify$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM model_configurations c JOIN model_runtime_qualifications q
                ON q.configuration_id=c.id WHERE c.id={sql_value(scope)} AND c.model_id={sql_value(model)}
                AND c.active=0 AND q.active=0 AND c.qualification_json={sql_value(recorded_proof)}
                AND q.evidence_json={sql_value(recorded_proof)} AND c.gpu_count=2 AND q.require_same_numa=1
                AND q.registry_digest={sql_value(digest)} AND q.image_digest={sql_value(image)})
            THEN RAISE EXCEPTION 'A conflicting vLLM deployment scope exists'; END IF;
        END $verify$;
        """,
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=ROOT)
    parser.add_argument("--scope", action="append", choices=SCOPES,
                        help="Publish only the named verified hardware scope. Repeat to select both.")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    publication = json.loads((args.source / EVIDENCE / "vllm-publication.json").read_bytes())
    if not (publication["signature_verified"] and publication["spdx_attestation_verified"]
            and publication["image_publication_blockers"] == 0):
        raise RuntimeError("The exact signed replacement must pass both image and inventory scanning.")
    profiles = [stage(args.source, label, publication) for label in dict.fromkeys(args.scope or SCOPES)]
    if not args.activate:
        print(json.dumps({"physical_acceptance_verified": [item[0] for item in profiles]}))
        return
    if os.geteuid() != 0:
        parser.error("Publish from the production operator context.")
    backup = verify_backup()
    before = protected_financial_snapshot(), protected_docker_ids()
    scopes = ",".join(sql_value(item[0]) for item in profiles)
    toggle = (f"UPDATE model_configurations SET active={{state}} WHERE id IN ({scopes});"
              f"UPDATE model_runtime_qualifications SET active={{state}} WHERE configuration_id IN ({scopes});")
    psql("BEGIN;" + "\n".join(line for _, _, lines in profiles for line in lines) + toggle.format(state=1) + "COMMIT;")
    try:
        models = {model["id"]: model for model in public_json("models")["models"]}
        verified = []
        for scope, model, _ in profiles:
            offer = next(row for row in models[model]["configurations"] if row["configuration_id"] == scope)
            quote = public_json("pricing/quote", offer_id=offer["offer_id"], gpu_count=2,
                                template_id="vllm-cuda", model_configuration_id=scope)
            if not (offer["available"] and quote["quote_signature"] and quote["model_configuration_id"] == scope
                    and quote["totals"]["per_hour_usd"] == offer["hourly_usd"] and quote["gpu_model"] == offer["gpu_model"]):
                raise RuntimeError("The selected vLLM offer did not return its exact signed quote.")
            verified.append({"model": model, "gpu_model": offer["gpu_model"], "gpu_count": 2,
                             "hourly_usd": offer["hourly_usd"], "signed_quote": True})
        if before != (protected_financial_snapshot(), protected_docker_ids()):
            raise RuntimeError("Protected financial records or services changed during publication.")
    except BaseException:
        psql("BEGIN;" + toggle.format(state=0) + "COMMIT;")
        raise
    print(json.dumps({"activated": True, "registry_digest": publication["registry_digest"], "offers": verified,
                      "backup": backup, "financial_records_and_protected_services_preserved": True}, indent=2))


if __name__ == "__main__":
    main()
