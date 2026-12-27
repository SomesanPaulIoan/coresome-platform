#!/usr/bin/env python3
"""Publish an exact measured single-GPU terminal adapter configuration."""

import argparse
import hashlib
import json
import os
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot, psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase21_2.catalog_qwen_image import insert
from scripts.phase22.deploy_docs import verify_backup


@dataclass(frozen=True)
class TrainingOffer:
    scope: str
    title: str
    model_version: str
    collection: str
    evidence: str
    host: str
    gpu: str
    driver: str
    next_driver: str
    vcpus: int
    other_miners: int
    mode: str
    precision: str
    require_same_numa: int


OFFERS = {
    "qwen3-4b-instruct-2507": TrainingOffer(
        "mc-training-qwen3-4b-rig4-5080-lora", "Qwen3 4B Instruct 2507 Fine-Tuning", "2507",
        "candidates", "qwen3-4b-blackwell-lora.json", "rig4", "NVIDIA GeForce RTX 5080",
        "580.196.07", "580.196.08", 8, 4, "lora", "LoRA FP16", 1,
    ),
    "qwen2.5-7b-instruct": TrainingOffer(
        "mc-training-qwen25-7b-rig1-4080s-qlora", "Qwen2.5 7B Instruct Fine-Tuning", "2.5",
        "cache", "qwen2.5-7b-ada-qlora.json", "rig1", "NVIDIA GeForce RTX 4080 SUPER",
        "580.178.04", "580.178.05", 7, 3, "qlora", "QLoRA NF4 with FP16 compute", 0,
    ),
}


def verify(cache, model, offer):
    evidence_path = Path("docs/evidence/phase23-1") / offer.evidence
    manifest = json.loads((ROOT / "models" / offer.collection / (cache + ".json")).read_bytes())
    publication = json.loads((ROOT / "docs/evidence/phase23/training-candidate-supply-chain/publication.json").read_bytes())
    evidence = (ROOT / evidence_path).read_bytes()
    result = json.loads(evidence)
    stats = result["workload"]
    digest, local = publication["registry_digest"], publication["host_image_ids"][offer.host]
    if not (manifest["license"]["spdx"] == "Apache-2.0" and manifest["license"]["redistribution_allowed"]
            and publication["signature_verified"] and publication["spdx_attestation_verified"]
            and publication["image_publication_blockers"] == 0 and result["registry_digest"] == digest
            and result["image_id"] == local and result["gpu_count"] == 1 and result["gpu_models"] == [offer.gpu]
            and result["rig"] == offer.host and result["model_id"] == cache and result["terminated"]
            and result["gpu_driver_versions"] == [offer.driver] and result["power_limits_unchanged"]
            and result["unrelated_miners_verified"] == offer.other_miners
            and result["base_model_revision"] == manifest["revision"] and result["preflight_target_claims"] == 0
            and result["requested_resources"]["vcpus"] == offer.vcpus and result["requested_resources"]["memory_mb"] == 16384
            and stats["mode"] == offer.mode and stats["resumed_from"] and stats["adapter_reloaded"]
            and stats["resumed_run"]["tokens_per_second"] > 0 and stats["resumed_run"]["adapter_bytes"] > 0):
        raise RuntimeError("The exact signed configuration or physical LoRA proof is incomplete.")
    measured = stats["resumed_run"]
    benchmarks = {"training_tokens_per_second": measured["tokens_per_second"], "sequence_length": stats["max_length"],
                  "peak_gpu_memory_mib": measured["peak_gpu_memory_mb"], "adapter_bytes": measured["adapter_bytes"]}
    proof = json.dumps({"evidence": str(evidence_path), "sha256": hashlib.sha256(evidence).hexdigest()}, sort_keys=True)
    limits = {"modes": [offer.mode], "checkpoint_resume": True, "shared_readonly_base": True}
    runtime = "PyTorch · PEFT · " + offer.precision
    revision = manifest["revision"]
    image = "100.106.202.56:9500/phase23/pytorch-cuda-finetune-remediated@" + digest
    now = int(time.time())
    return [
        insert("model_catalog", (
            "id", "template_id", "name", "family", "version", "workload", "license", "artifact_bytes", "precision",
            "required_vram_gb", "recommended_vram_gb", "supported_gpu_models_json", "min_gpu_count", "max_gpu_count",
            "runtime_compatibility", "limits_json", "benchmarks_json", "cache_id", "qualification_state",
            "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (model, "pytorch-finetune", offer.title, "Qwen", offer.model_version, "fine-tuning",
            "Apache-2.0", manifest["total_bytes"], offer.precision, 16, 16, json.dumps([offer.gpu]), 1, 1, runtime,
            json.dumps(limits), json.dumps(benchmarks), cache, "qualified", proof, 0, 64, now, now), "id"),
        insert("model_configurations", (
            "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
            "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb", "recommended_vcpus",
            "recommended_memory_mb", "default_storage_gb", "limits_json", "benchmarks_json", "qualification_state",
            "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (offer.scope, model, "pytorch-finetune", offer.host, offer.gpu, 1, "single", 1, offer.precision, runtime,
            json.dumps([cache]), offer.vcpus, 16384, offer.vcpus, 16384, 20, json.dumps(limits), json.dumps(benchmarks),
            "qualified", proof, 0, 1, now, now), "id"),
        insert("model_runtime_qualifications", (
            "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
            "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb", "min_storage_bytes",
            "runtime_image", "registry_digest", "image_digest", "cache_revisions_json", "allow_shared_pcie",
            "allow_shared_iommu", "require_same_numa", "evidence_json", "validated_at", "updated_at", "active",
        ), (offer.scope, "qualified-" + offer.scope, "pytorch-finetune", offer.host, offer.gpu, 1,
            offer.driver, offer.next_driver, "12.8", "phase5s", offer.vcpus, 16384, 20 * 1024**3, image, digest,
            local, json.dumps({cache: revision}), 1, 1, offer.require_same_numa, proof, now, now, 0), "configuration_id"),
        f"""
        DO $verify$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM model_catalog m JOIN model_configurations c ON c.model_id=m.id
                JOIN model_runtime_qualifications r ON r.configuration_id=c.id WHERE c.id={sql_value(offer.scope)}
                AND m.id={sql_value(model)} AND m.active=0 AND c.active=0 AND r.active=0
                AND m.qualification_json={sql_value(proof)} AND c.qualification_json={sql_value(proof)}
                AND r.evidence_json={sql_value(proof)} AND r.registry_digest={sql_value(digest)}
                AND r.image_digest={sql_value(local)} AND r.gpu_count=1)
            THEN RAISE EXCEPTION 'A conflicting training model configuration exists'; END IF;
        END $verify$;
        """,
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", choices=OFFERS, default="qwen3-4b-instruct-2507")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    selected = OFFERS[args.base]
    model = "finetune-" + args.base + "-pytorch"
    statements = verify(args.base, model, selected)
    if not args.activate:
        print(json.dumps({"physical_acceptance_verified": model}))
        return
    if os.geteuid() != 0:
        parser.error("Publish from the production operator context.")
    backup = verify_backup()
    before = protected_financial_snapshot(), protected_docker_ids()
    toggle = (f"UPDATE model_catalog SET active={{state}} WHERE id={sql_value(model)};"
              f"UPDATE model_configurations SET active={{state}} WHERE id={sql_value(selected.scope)};"
              f"UPDATE model_runtime_qualifications SET active={{state}} WHERE configuration_id={sql_value(selected.scope)};")
    psql("BEGIN;" + "\n".join(statements) + toggle.format(state=1) + "COMMIT;")
    try:
        record = next(row for row in public_json("models")["models"] if row["id"] == model)
        offer, = record["configurations"]
        quote = public_json("pricing/quote", offer_id=offer["offer_id"], gpu_count=1,
                            template_id="pytorch-finetune", model_configuration_id=selected.scope)
        if not (offer["available"] and offer["configuration_id"] == selected.scope and quote["quote_signature"]
                and quote["model_configuration_id"] == selected.scope and quote["gpu_model"] == selected.gpu
                and quote["totals"]["per_hour_usd"] == offer["hourly_usd"]):
            raise RuntimeError("The exact terminal training offer did not return a signed quote.")
        if before != (protected_financial_snapshot(), protected_docker_ids()):
            raise RuntimeError("Protected financial records or services changed during publication.")
    except BaseException:
        psql("BEGIN;" + toggle.format(state=0) + "COMMIT;")
        raise
    print(json.dumps({"model": model, "gpu_model": selected.gpu, "gpu_count": 1, "hourly_usd": offer["hourly_usd"],
                      "activated": True, "signed_quote": True, "interface": "terminal", "backup": backup,
                      "financial_records_and_protected_services_preserved": True}, indent=2))


if __name__ == "__main__":
    main()
