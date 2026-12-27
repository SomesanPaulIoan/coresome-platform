#!/usr/bin/env python3
"""Activate the measured terminal LoRA and QLoRA profiles on the signed replacement."""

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


MODEL = "finetune-qwen3-0.6b-pytorch"
CACHE = "qwen3-0.6b"
EVIDENCE = Path("docs/evidence/phase23")
PROFILES = (
    ("rig1", "NVIDIA GeForce RTX 4080 SUPER", "4080-super-qlora", "training-ada-replacement.json", 7, "580.178.04", "580.178.05"),
    ("rig4", "NVIDIA GeForce RTX 5080", "5080-lora", "guided-training-blackwell-replacement.json", 8, "580.196.07", "580.196.08"),
)


def build_profiles(source):
    signed_dir = source / EVIDENCE / "training-candidate-supply-chain"
    publication = json.loads((signed_dir / "publication.json").read_bytes())
    assessment = json.loads((signed_dir / "image-assessment.json").read_bytes())
    digest = publication["registry_digest"]
    if not (publication["signature_verified"] and publication["spdx_attestation_verified"]
            and publication["image_publication_blockers"] == 0 and assessment["image_id"] == digest and not assessment["blocked"]):
        raise RuntimeError("The fine-tuning replacement has no accepted signature, SPDX and image scan record.")
    image = "100.106.202.56:9500/phase23/pytorch-cuda-finetune-remediated@" + digest
    revision = json.loads((source / f"models/cache/{CACHE}.json").read_bytes())["revision"]
    profiles = []
    for rig, gpu_name, suffix, filename, cpu, driver, exclusive in PROFILES:
        path = EVIDENCE / filename
        evidence = (source / path).read_bytes()
        result = json.loads(evidence)
        workload = result["workload"]
        mode = workload["mode"]
        local_id = publication["host_image_ids"][rig]
        measured = workload["metrics"] if mode == "lora" else workload["resumed_run"]
        expected_step = workload["final_step"] if mode == "lora" else measured["global_step"]
        if not (result["terminated"] and result["power_limits_unchanged"] and result["rig"] == rig
                and result["gpu_count"] == 1 and result["gpu_models"] == [gpu_name]
                and result["gpu_driver_versions"] == [driver] and result["unrelated_miners_verified"] == (3 if rig == "rig1" else 4)
                and result["model_id"] == CACHE and result["base_model_revision"] == revision
                and result["image_id"] == local_id and result["registry_digest"] == digest
                and result["requested_resources"]["vcpus"] == cpu and result["requested_resources"]["memory_mb"] == 16384
                and workload["resumed_from"] == "checkpoint-3" and measured["adapter_bytes"] > 0
                and (mode, expected_step) == (("qlora", 12) if rig == "rig1" else ("lora", 20))
                and (workload.get("guided_routes") or workload.get("adapter_reloaded"))):
            raise RuntimeError(f"Measured dataset and checkpoint acceptance does not match {suffix}.")
        scope = f"mc-training-qwen3-remediated-{rig}-{suffix}"
        proof = json.dumps({"evidence": str(path), "evidence_sha256": hashlib.sha256(evidence).hexdigest()}, sort_keys=True)
        limits = json.dumps({"modes": [mode], "checkpoint_resume": True, "customer_owned_artifacts": True,
                             "shared_readonly_base": True}, sort_keys=True)
        metrics = json.dumps({"training_tokens_per_second": measured["tokens_per_second"],
                              "peak_gpu_memory_mib": measured["peak_gpu_memory_mb"],
                              "adapter_bytes": measured["adapter_bytes"], "sequence_length": workload["max_length"]},
                             sort_keys=True)
        now = int(time.time())
        statements = [
            insert("model_configurations", (
                "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
                "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb", "recommended_vcpus",
                "recommended_memory_mb", "default_storage_gb", "limits_json", "benchmarks_json", "qualification_state",
                "qualification_json", "active", "sort_order", "created_at", "updated_at",
            ), (scope, MODEL, "pytorch-finetune", rig, gpu_name, 1, "single", 1,
                "QLoRA NF4 with FP16 compute" if mode == "qlora" else "LoRA FP16",
                "PyTorch · PEFT · remediated runtime", json.dumps([CACHE]), cpu, 16384, cpu, 16384, 20, limits,
                metrics, "qualified", proof, 0, 7, now, now), "id"),
            insert("model_runtime_qualifications", (
                "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
                "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb", "min_storage_bytes",
                "runtime_image", "registry_digest", "image_digest", "cache_revisions_json", "allow_shared_pcie",
                "allow_shared_iommu", "require_same_numa", "evidence_json", "validated_at", "updated_at", "active",
            ), (scope, "qualified-" + scope, "pytorch-finetune", rig, gpu_name, 1, driver, exclusive, "12.8", "phase5s",
                cpu, 16384, 20 * 1024**3, image, digest, local_id, json.dumps({CACHE: revision}),
                1, 1, 1, proof, now, now, 0), "configuration_id"),
        ]
        statements.append(f"""
            DO $guard$ BEGIN
                IF NOT EXISTS (SELECT 1 FROM model_configurations c JOIN model_runtime_qualifications r
                    ON r.configuration_id=c.id WHERE c.id={sql_value(scope)} AND c.model_id={sql_value(MODEL)}
                    AND c.active=0 AND r.active=0 AND c.qualification_json={sql_value(proof)}
                    AND r.evidence_json={sql_value(proof)} AND c.gpu_count=1 AND r.gpu_count=1
                    AND r.registry_digest={sql_value(digest)} AND r.image_digest={sql_value(local_id)})
                THEN RAISE EXCEPTION 'Existing training row differs from the accepted scope'; END IF;
            END $guard$;
        """)
        profiles.append((scope, mode, statements))
    return profiles, digest


def public_json(path):
    status, content, _ = fetch("https://coresome.eu/api/v1/public/" + path)
    if status != 200:
        raise RuntimeError("The public fine-tuning catalog or quote is unavailable.")
    return json.loads(content)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    profiles, digest = build_profiles(args.source)
    if not args.activate:
        print(json.dumps({"physical_acceptance_verified": [item[0] for item in profiles]}))
        return
    if os.geteuid() != 0:
        parser.error("Production activation requires the production operator context.")
    backup = verify_backup()
    before = protected_financial_snapshot(), protected_docker_ids()
    scopes = ",".join(sql_value(item[0]) for item in profiles)
    update = (f"UPDATE model_configurations SET active={{state}} WHERE id IN ({scopes});"
              f"UPDATE model_runtime_qualifications SET active={{state}} WHERE configuration_id IN ({scopes});")
    psql("BEGIN;" + "".join(sql for _, _, statements in profiles for sql in statements) + update.format(state=1) + "COMMIT;")
    try:
        model = next(row for row in public_json("models")["models"] if row["id"] == MODEL)
        verified = []
        for scope, mode, _ in profiles:
            item = next(row for row in model["configurations"] if row.get("configuration_id") == scope)
            params = urlencode({"offer_id": item["offer_id"], "template_id": "pytorch-finetune",
                                "gpu_count": 1, "model_configuration_id": scope})
            quote = public_json("pricing/quote?" + params)
            if not (item["available"] and quote["quote_signature"] and quote["model_configuration_id"] == scope
                    and quote["gpu_model"] == item["gpu_model"] and quote["configuration"]["memory_gib"] == 16
                    and quote["totals"]["per_hour_usd"] == item["hourly_usd"]
                    and quote["stopped_totals"]["per_hour_usd"] == 0):
                raise RuntimeError("Pricing did not return the exact signed training scope and resource package.")
            verified.append({"mode": mode, "gpu_model": item["gpu_model"], "gpu_count": 1,
                             "included_vcpus": quote["configuration"]["vcpus"],
                             "hourly_usd": item["hourly_usd"], "signed_quote": True})
        if before != (protected_financial_snapshot(), protected_docker_ids()):
            raise RuntimeError("Protected financial or service state changed during activation.")
    except BaseException:
        psql("BEGIN;" + update.format(state=0) + "COMMIT;")
        raise
    print(json.dumps({"registry_digest": digest, "model": MODEL, "interface": "terminal",
                      "scopes": verified, "backup": backup,
                      "financial_records_and_protected_services_preserved": True, "service_restarts": []}, indent=2))


if __name__ == "__main__":
    main()
