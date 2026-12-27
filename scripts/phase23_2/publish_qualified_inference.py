#!/usr/bin/env python3
"""Bind measured RTX 4090 inference to the signed runtime in the existing catalog."""

import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.inference_profiles import PROFILES, REGISTRY_DIGEST
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot, psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase21_2.catalog_qwen_image import insert
from scripts.phase22.deploy_docs import verify_backup

EVIDENCE = ROOT / "docs/evidence/phase23-2"
IMAGE = "100.106.202.56:9500/phase23/vllm-cuda-remediated@" + REGISTRY_DIGEST
SINGLE_ID = "mc-phase23-2-deepseek-r1-distill-qwen-7b-rtx4090-single"
MODELS = {"single": "vllm-deepseek-r1-distill-qwen-7b", "large": "vllm-qwen2.5-72b-instruct-awq"}
GPU = "NVIDIA GeForce RTX 4090"


def measured(label):
    model = MODELS[label]
    profile = PROFILES[model]
    path = EVIDENCE / f"physical-inference-{label}.json"
    raw = path.read_bytes()
    record = json.loads(raw)
    workload = record["workload"]
    expected_pins = {profile.model: profile.revision}
    if not (
        record["terminated"] and record["power_limits_unchanged"] and record["model_id"] == model
        and record["gpu_count"] == profile.gpu_count and record["gpu_models"] == [GPU]
        and record["gpu_driver_versions"] == ["580.178.04"] and record["unrelated_miners_verified"] == 5 - profile.gpu_count
        and record["image_id"] == profile.image and record["registry_digest"] == REGISTRY_DIGEST
        and record["cache_revisions"] == expected_pins and workload["qualified_context_tokens"] == profile.context
        and workload["configured_model_ready"] and workload["non_streaming_completed"] and workload["stream_finished"]
        and workload["client_stream_closed"] and workload["concurrent_successful_after_disconnect"] >= 2
        and workload["tested_context_tokens"] >= profile.context // 2 and workload["oversized_context_rejected"]
        and workload["direct_unauthenticated_status"] == 401 and workload["stop_start"]["application_ready"]
        and workload["stop_start"]["workspace_storage_retained"]
    ):
        raise RuntimeError(f"The measured {label} configuration did not pass the exact inference runtime contract.")
    publication = json.loads((EVIDENCE.parent / "phase23-1/vllm-publication.json").read_text())
    assessment = json.loads((EVIDENCE / "vllm-image-reassessment.json").read_text())
    if not (
        publication["signature_verified"] and publication["spdx_attestation_verified"]
        and publication["registry_digest"] == REGISTRY_DIGEST and publication["image_publication_blockers"] == 0
        and assessment["image_id"] == REGISTRY_DIGEST and not assessment["blocked"]
    ):
        raise RuntimeError("The exact image, signature, SPDX attestation and vulnerability assessment must match.")
    proof = json.dumps({"evidence": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(raw).hexdigest(),
                        "checkpoint_revision": profile.revision}, sort_keys=True)
    performance = json.dumps({
        "benchmark_protocol": "vllm-0.36.0-managed-bridge",
        "tokens_per_second": workload["decode_tokens_per_s"],
        "concurrent_requests": workload["concurrent_successful_after_disconnect"],
        "tested_context_tokens": workload["tested_context_tokens"],
        "time_to_first_token_s": workload["first_generated_content_ms"] / 1000,
    }, sort_keys=True)
    limits = json.dumps({"api_authentication": "loopback-key", "tensor_parallel_size": profile.gpu_count,
                         "shared_cache": True, "enforce_eager": True})
    return profile, record["requested_resources"], expected_pins, proof, limits, performance


def existing_scope():
    payload = psql(
        "SELECT row_to_json(c)::text FROM model_configurations c "
        f"WHERE c.model_id={sql_value(MODELS['large'])} AND c.active=1 AND c.parallelism='tensor_parallel' "
        "AND c.gpu_count=4 AND c.host_id='rig2' AND c.template_id='vllm-multigpu-cuda';"
    )
    row = json.loads(payload)
    if row["gpu_model"] != GPU or row["max_model_len"] != 4096:
        raise RuntimeError("The current 72B TP4 offer differs from the accepted scope.")
    other = psql(
        f"SELECT count(*) FROM model_runtime_qualifications WHERE configuration_id={sql_value(row['id'])} "
        f"AND (active=1 OR id<>{sql_value('qualified-' + row['id'])});"
    )
    if other != "0":
        raise RuntimeError("The existing 72B TP4 offer has an active or unrelated runtime qualification.")
    return row


def qualification(configuration, profile, resources, pins, proof, now):
    return insert("model_runtime_qualifications", (
        "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count",
        "driver_min", "driver_max_exclusive", "cuda_version", "template_version",
        "min_vcpus", "min_memory_mb", "min_storage_bytes", "runtime_image", "registry_digest",
        "image_digest", "cache_revisions_json", "allow_shared_pcie", "allow_shared_iommu",
        "require_same_numa", "active", "evidence_json", "validated_at", "updated_at",
    ), (
        configuration, "qualified-" + configuration, profile.template_id, "rig2", GPU, profile.gpu_count,
        "580.178.04", "580.178.05", "13.2", profile.template_version,
        resources["vcpus"], resources["memory_mb"], profile.gpu_count * 20 * 1024**3, IMAGE, REGISTRY_DIGEST,
        profile.image, json.dumps(pins), 1, 1, int(profile.require_same_numa), 1, proof, now, now,
    ), "configuration_id")


def publish_statements(expected, proof_data):
    now = int(time.time())
    statements = []
    guards = []
    for label, (profile, resources, pins, proof, limits, performance) in proof_data.items():
        scope = expected[label]
        if label == "single":
            statements.append(insert("model_configurations", (
                "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
                "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb", "recommended_vcpus",
                "recommended_memory_mb", "default_storage_gb", "context_length", "max_model_len", "limits_json", "benchmarks_json",
                "qualification_state", "qualification_json", "active", "sort_order", "created_at", "updated_at",
            ), (
                scope, MODELS[label], profile.template_id, "rig2", GPU, 1, "single", 1,
                "BF16 weights · FP16 compute", "vLLM 0.36.0 · CUDA 13.2",
                json.dumps(list(pins)), resources["vcpus"], resources["memory_mb"],
                resources["vcpus"], resources["memory_mb"], 20, profile.context, profile.context, limits, performance,
                "qualified", proof, 1, 40, now, now,
            ), "id"))
            guards.append(f"""
                UPDATE model_configurations SET active=1 WHERE id={sql_value(scope)}
                  AND qualification_json={sql_value(proof)} AND model_id={sql_value(MODELS[label])};
                GET DIAGNOSTICS changed = ROW_COUNT;
                IF changed <> 1 THEN RAISE EXCEPTION 'Candidate single-GPU scope conflicts with existing data'; END IF;
            """)
        else:
            guards.append(f"""
                UPDATE model_configurations SET runtime_version='vLLM 0.36.0 · CUDA 13.2',
                    limits_json={sql_value(limits)}, benchmarks_json={sql_value(performance)},
                    qualification_json={sql_value(proof)}, updated_at={now}
                WHERE id={sql_value(scope)} AND active=1 AND model_id={sql_value(MODELS[label])};
                GET DIAGNOSTICS changed = ROW_COUNT;
                IF changed <> 1 THEN RAISE EXCEPTION 'Candidate TP4 scope conflicts with existing data'; END IF;
            """)
        statements.append(qualification(scope, profile, resources, pins, proof, now))
        guards.append(f"""
            UPDATE model_runtime_qualifications SET active=1 WHERE configuration_id={sql_value(scope)}
                AND evidence_json={sql_value(proof)} AND registry_digest={sql_value(REGISTRY_DIGEST)};
            GET DIAGNOSTICS changed = ROW_COUNT;
            IF changed <> 1 THEN RAISE EXCEPTION 'Candidate runtime qualification conflicts with existing data'; END IF;
        """)
    statements.append("DO $verify$ DECLARE changed integer; BEGIN\n" + "\n".join(guards) + "\nEND $verify$;")
    return "\n".join(statements)


def verify_public(expected):
    for attempt in range(5):
        public = {row["id"]: row for row in public_json("models")["models"]}
        observed = {label: next((row for row in public[MODELS[label]]["configurations"]
                                if row.get("configuration_id") == config_id
                                and row.get("runtime_version") == "vLLM 0.36.0 · CUDA 13.2"), None)
                    for label, config_id in expected.items()}
        if all(observed.values()):
            break
        if attempt < 4:
            time.sleep(2)
    if not all(observed.values()):
        raise RuntimeError("The signed-runtime configurations did not reach the public catalog.")
    checks = []
    for label, option in observed.items():
        profile = PROFILES[MODELS[label]]
        if (option["hourly_usd"] != round(profile.gpu_count * 0.35, 2)
                or option["gpu_count"] != profile.gpu_count or profile.model not in option["cache_ids"]):
            raise RuntimeError("Public selection differs from the accepted pricing or model configuration.")
        signed = None
        if option["available"]:
            quote = public_json("pricing/quote", offer_id=option["offer_id"], gpu_count=option["gpu_count"],
                                template_id=profile.template_id, model_configuration_id=expected[label],
                                storage_gb=option["included_storage_gib"])
            signed = bool(re.fullmatch(r"[a-f0-9]{64}", quote.get("quote_signature", ""))
                          and quote["model_configuration_id"] == expected[label]
                          and quote["totals"]["per_hour_usd"] == option["hourly_usd"])
            if not signed:
                raise RuntimeError("The current signed quote changed for an available inference profile.")
        checks.append({"model": MODELS[label], "gpu_count": profile.gpu_count,
                       "hourly_usd": option["hourly_usd"], "signed_quote": signed})
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--activate", action="store_true")
    parser.add_argument("--scope", choices=MODELS, action="append", help="Publish each measured scope explicitly.")
    args = parser.parse_args()
    proof_data = {label: measured(label) for label in dict.fromkeys(args.scope or MODELS)}
    if not args.activate:
        print(json.dumps({"physical_and_supply_chain_evidence_verified": list(proof_data), "activated": False}, indent=2))
        return
    if os.geteuid() != 0:
        parser.error("Use the managed production operator context.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backup = verify_backup()
        previous = existing_scope() if "large" in proof_data else None
        expected = {"single": SINGLE_ID} if "single" in proof_data else {}
        if previous is not None:
            expected["large"] = previous["id"]
        snapshot = protected_docker_ids(), protected_financial_snapshot()
        sql = publish_statements(expected, proof_data)
        psql("BEGIN;\n" + sql + "\nCOMMIT;")
        try:
            checks = verify_public(expected)
            if snapshot != (protected_docker_ids(), protected_financial_snapshot()):
                raise RuntimeError("Protected services or financial records changed during catalog publication.")
        except BaseException:
            ids = ", ".join(map(sql_value, expected.values()))
            rollback = [f"UPDATE model_runtime_qualifications SET active=0 WHERE configuration_id IN ({ids});"]
            if "single" in expected:
                rollback.append(f"UPDATE model_configurations SET active=0 WHERE id={sql_value(SINGLE_ID)};")
            if previous is not None:
                restore = ", ".join(
                    f"{key}={sql_value(previous[key])}"
                    for key in ("runtime_version", "limits_json", "benchmarks_json", "qualification_json")
                )
                rollback.append(f"UPDATE model_configurations SET {restore} WHERE id={sql_value(previous['id'])};")
            psql("BEGIN;\n" + "\n".join(rollback) + "\nCOMMIT;")
            raise
        print(json.dumps({"activated": True, "offers": checks, "registry_digest": REGISTRY_DIGEST,
                          "backup": backup, "service_restarts": [], "protected_state_preserved": True}, indent=2))


if __name__ == "__main__":
    main()
