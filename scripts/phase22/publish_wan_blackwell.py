#!/usr/bin/env python3
"""Publish the measured Blackwell Wan offers through the signed catalog."""

import argparse
import json
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps, creator_wan_i2v
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot, psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase21_2.catalog import CONFIGURATION as ADA, IMAGE
from scripts.phase21_2.catalog_qwen_image import insert
from scripts.phase22 import release_wan_blackwell as release
from scripts.phase22.deploy_docs import verify_backup
from scripts.phase22.release_wan_native import digest


GPU = "NVIDIA GeForce RTX 5080"
PROTOCOL = "wan-a14b-lighthouse-832x480-49f-20steps"
PRECISION = "Scaled FP8 denoisers and UMT5 text encoder"
EVIDENCE = release.EVIDENCE.relative_to(ROOT)
CACHES = {caps.A14B_CACHE: caps.WAN_REVISION, creator_wan_i2v.CACHE: creator_wan_i2v.REVISION}


def metrics(workload):
    runtime = workload["runtime"]
    return {
        "benchmark_protocol": PROTOCOL, "width": 832, "height": 480, "frames": 49, "fps": 16, "steps": 20,
        "generation_seconds": workload["elapsed_seconds"], "elapsed_job_seconds": workload["elapsed_seconds"],
        "denoising_seconds": runtime["denoising_seconds"], "load_seconds": runtime["model_load_seconds"],
        "peak_reserved_bytes_by_device": runtime["peak_reserved_bytes_by_device"],
    }


def offer(count):
    return f"mc-wan22-a14b-fp8-rig3-5080-{count}"


def stage(count, now):
    path = EVIDENCE / f"wan-managed-{count}x5080/benchmark.json"
    record = json.loads((ROOT / path).read_bytes())
    live = json.loads((ROOT / EVIDENCE / f"production-wan-{count}x5080-profile.json").read_bytes())
    if not (live["terminated"] and live["rig"] == release.HOST and live["gpu_count"] == count
            and live["registry_digest"] == caps.WAN_IMAGE and live["image_id"] == caps.CLASSIC_CREATIVE_IMAGE
            and live["power_limits_unchanged"] and live["unrelated_miners_verified"] == 6 - count
            and live["workload"]["matches_qualified_matrix"]):
        raise RuntimeError("The installed agent did not pass the exact Blackwell scope check.")
    if record["gpu_driver_versions"] != ["580.178.04"] or record["cache_revisions"] != CACHES:
        raise RuntimeError("The Blackwell runtime driver or model cache changed.")
    if (record["requested_resources"]["vcpus"], record["requested_resources"]["memory_mb"]) != (7 * count, 16384 * count):
        raise RuntimeError("The benchmark did not use the exact included resource package.")
    limits = {"creator_studio": True, "creative_profile": "premium", "workflows": ["text_to_video"],
              "verified_width": 832, "verified_height": 480, "verified_frames": 49,
              "verified_duration_seconds": 49 / 16, "native_fps": 16, "steps": 20}
    proof = json.dumps({"evidence": str(path), "sha256": digest(ROOT / path), "checkpoint_revision": caps.WAN_REVISION},
                       sort_keys=True)
    scope = offer(count)
    return [
        insert("model_configurations", (
            "id", "model_id", "template_id", "host_id", "gpu_model", "gpu_count", "parallelism", "parallel_size",
            "precision", "runtime_version", "cache_ids_json", "minimum_vcpus", "minimum_memory_mb", "recommended_vcpus",
            "recommended_memory_mb", "default_storage_gb", "limits_json", "benchmarks_json", "qualification_state",
            "qualification_json", "active", "sort_order", "created_at", "updated_at",
        ), (scope, caps.A14B_SCOPE, "comfyui-video", release.HOST, GPU, count, "comfyui", count,
            PRECISION, "ComfyUI · CUDA 12.8 · GPU layer placement", json.dumps(list(CACHES)), 7 * count, 16384 * count,
            7 * count, 16384 * count, 20 * count, json.dumps(limits), json.dumps(metrics(record["workload"])),
            "qualified", proof, 0, count, now, now), "id"),
        insert("model_runtime_qualifications", (
            "configuration_id", "id", "template_id", "host_id", "gpu_model", "gpu_count", "driver_min",
            "driver_max_exclusive", "cuda_version", "template_version", "min_vcpus", "min_memory_mb", "min_storage_bytes",
            "runtime_image", "registry_digest", "image_digest", "cache_revisions_json", "allow_shared_pcie",
            "allow_shared_iommu", "require_same_numa", "evidence_json", "validated_at", "updated_at", "active",
        ), (scope, "qualified-" + scope, "comfyui-video", release.HOST, GPU, count, "580.178.04", "581.0.0",
            "12.8", "phase5s", 7 * count, 16384 * count, 20 * count * 1024**3, IMAGE, caps.WAN_IMAGE,
            caps.CLASSIC_CREATIVE_IMAGE, json.dumps(CACHES), 1, 1, 0, proof, now, now, 0), "configuration_id"),
        f"""
        DO $verify$ BEGIN
            IF NOT EXISTS (SELECT 1 FROM model_configurations c JOIN model_runtime_qualifications q
                ON q.configuration_id=c.id WHERE c.id={sql_value(scope)} AND c.model_id={sql_value(caps.A14B_SCOPE)}
                AND c.active=0 AND q.active=0 AND c.qualification_json={sql_value(proof)}
                AND q.evidence_json={sql_value(proof)} AND c.gpu_count={count} AND q.gpu_count={count}
                AND q.registry_digest={sql_value(caps.WAN_IMAGE)} AND q.image_digest={sql_value(caps.CLASSIC_CREATIVE_IMAGE)})
            THEN RAISE EXCEPTION 'A conflicting Wan catalog row exists'; END IF;
        END $verify$;
        """,
    ]


def verify_public():
    model = next(row for row in public_json("models")["models"] if row["id"] == caps.A14B_SCOPE)
    scopes = {item["configuration_id"]: item for item in model["configurations"]}
    verified = []
    for count, scope in ((4, ADA), (5, offer(5)), (6, offer(6))):
        item = scopes[scope]
        quote = public_json("pricing/quote", offer_id=item["offer_id"], gpu_count=count,
                            template_id="comfyui-video", model_configuration_id=scope)
        if not (item["available"] and quote["model_configuration_id"] == scope
                and re.fullmatch(r"[a-f0-9]{64}", quote["quote_signature"])
                and quote["configuration"]["memory_mb"] == (81920 if count == 4 else 16384 * count)
                and quote["configuration"]["vcpus"] == (32 if count == 4 else 7 * count)
                and quote["totals"]["per_hour_usd"] == item["hourly_usd"]
                and quote["stopped_totals"]["per_hour_usd"] == 0):
            raise RuntimeError("The catalog or signed quote did not return the exact measured offer.")
        verified.append({"gpu_model": item["gpu_model"], "gpu_count": count, "hourly_usd": item["hourly_usd"],
                         "signed_quote": True, "best_value": item["best_value"],
                         "fastest": item["higher_performance"]})
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-release", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    agent = json.loads(args.agent_release.read_bytes())
    if not (agent["activated"] and agent["release"] == release.VERSION and agent["uninterrupted_miners"] == 6):
        raise RuntimeError("The managed agent release must pass before publishing either offer.")
    release.verify_evidence()
    ada = json.loads((ROOT / EVIDENCE / "native-4090/832x480-49/benchmark.json").read_bytes())
    if not (ada["terminated"] and ada["gpu_count"] == 4 and ada["registry_digest"] == caps.WAN_IMAGE
            and ada["workload"]["seed"] == 27101 and ada["workload"]["full_decode_frames"] == 49):
        raise RuntimeError("The matched RTX 4090 comparison did not pass.")
    now = int(time.time())
    statements = [line for count in (5, 6) for line in stage(count, now)]
    if not args.activate:
        print(json.dumps({"verified": True, "activated": False, "staged_statements": len(statements)}))
        return
    before = protected_financial_snapshot(), protected_docker_ids()
    backup = verify_backup()
    scopes = ",".join(sql_value(offer(count)) for count in (5, 6))
    toggle = (f"UPDATE model_configurations SET active={{state}} WHERE id IN ({scopes});"
              f"UPDATE model_runtime_qualifications SET active={{state}} WHERE configuration_id IN ({scopes});")
    previous_metrics = psql(f"SELECT benchmarks_json FROM model_configurations WHERE id={sql_value(ADA)};").strip()
    match = json.dumps({**json.loads(previous_metrics), **metrics(ada["workload"])}, sort_keys=True)
    update_ada = f"UPDATE model_configurations SET benchmarks_json={{metrics}} WHERE id={sql_value(ADA)};"
    psql("BEGIN;" + "\n".join(statements) + toggle.format(state=1) + update_ada.format(metrics=sql_value(match)) + "COMMIT;")
    try:
        verified = verify_public()
        if before != (protected_financial_snapshot(), protected_docker_ids()):
            raise RuntimeError("Protected financial records or services changed during publication.")
    except BaseException:
        psql("BEGIN;" + toggle.format(state=0) + update_ada.format(metrics=sql_value(previous_metrics)) + "COMMIT;")
        raise
    print(json.dumps({"model": caps.A14B_SCOPE, "offers": verified, "backup": backup, "activated": True,
                      "financial_records_and_protected_services_preserved": True}, indent=2))


if __name__ == "__main__":
    main()
