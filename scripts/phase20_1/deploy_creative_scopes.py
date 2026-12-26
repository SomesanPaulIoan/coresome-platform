#!/usr/bin/env python3
"""Stage and activate the measured FLUX.2 and Wan 2.2 Founding Beta scopes."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase16 import deploy_deployment_experience as release
from scripts.phase19.deploy_catalog_experience import protected_state, verify_public

MIGRATION = "postgres:029_model_runtime_qualification"
DIGEST = "sha256:d4bd50c5e0caaee46e736fbee1cdc55d5a6f246654bb958f8ed20bdccaff8488"
SCOPES = (
    {
        "model": "comfyui-image-flux2-klein-4b",
        "configuration": "mc-phase3d-comfyui-image-flux2-klein-4b-rig3-5080-single",
        "template": "comfyui-image",
        "host": "rig3",
        "gpu": "NVIDIA GeForce RTX 5080",
        "vcpus": 7,
        "memory_mb": 16384,
        "cache_id": "flux2-klein-4b-fp8",
        "revision": "5b4408e59397a4a37ccb46afe426d8ed86379441",
        "image_id": "sha256:ae219d61034c5c35b328a6a801dc923356b4412c7920ee31ff675aa17d09998d",
        "evidence": "rig3-flux.json",
        "result": "fast",
        "precision": "FP8 diffusion weights, BF16 text encoder, FP32 VAE",
        "workflow": "Text-to-image and image editing on one tested RTX 5080",
    },
    {
        "model": "comfyui-video-wan22-ti2v-5b",
        "configuration": "mc-phase3d-comfyui-video-wan22-ti2v-5b-rig2-4090-single",
        "template": "comfyui-video",
        "host": "rig2",
        "gpu": "NVIDIA GeForce RTX 4090",
        "vcpus": 8,
        "memory_mb": 20480,
        "cache_id": "wan2.2-ti2v-5b",
        "revision": "5df3a4a3ed0628002308022198249dbbbd045d09",
        "image_id": DIGEST,
        "evidence": "rig2-wan.json",
        "result": "text_to_video",
        "precision": "FP16 diffusion weights and VAE, mixed FP8 text encoder",
        "workflow": "Text-to-video and image-to-video on one tested RTX 4090",
    },
)


def sql_value(value: str | int) -> str:
    return str(value) if isinstance(value, int) else "'" + value.replace("'", "''") + "'"


def stage_scopes(source: Path, image: str) -> str:
    migration = source / "commercial/migrations/postgres/029_model_runtime_qualification.sql"
    evidence_dir = source / "docs/evidence/phase20-1"
    security = json.loads((evidence_dir / "creative-image-security.json").read_text())
    if not (
        security["registry_digest"] == DIGEST
        and security["signature_verified"]
        and security["spdx_attestation_verified"]
        and security["blocked_high_critical"] == security["secret_findings"] == 0
    ):
        raise RuntimeError("The exact signed image and scan must pass before activation")
    installed = release.psql(
        f"SELECT count(*) FROM schema_migrations WHERE version = {sql_value(MIGRATION)};"
    ) == "1"
    commands = ["BEGIN", "SET LOCAL lock_timeout = '3s'", f"SET LOCAL ROLE {release.OWNER_ROLE}"]
    if not installed:
        commands += [
            migration.read_text(encoding="utf-8").strip().rstrip(";"),
            f"INSERT INTO schema_migrations(version, applied_at) VALUES ({sql_value(MIGRATION)}, EXTRACT(EPOCH FROM NOW()))",
        ]
    for scope in SCOPES:
        evidence = json.loads((evidence_dir / scope["evidence"]).read_text())
        result = evidence["workload"]
        output = result.get(scope["result"]) or result["presets"][scope["result"]]
        if not (
            evidence["host"] == scope["host"]
            and evidence["gpu_models"] == [scope["gpu"]]
            and evidence["driver_versions"] == ["580.178.04"]
            and evidence["signed_registry_digest"] == DIGEST
            and evidence["host_resolved_image_id"] == scope["image_id"]
            and evidence["terminated"]
            and result["cache_id"] == scope["cache_id"]
            and evidence["artifacts"][0]["revision"] == scope["revision"]
            and evidence["artifacts"][0]["license"] == "Apache-2.0"
            and result["cgroup_vcpus"] == scope["vcpus"]
            and result["cgroup_memory_limit_bytes"] == scope["memory_mb"] * 1024**2
            and result["exact_gpu_and_compute_limits"]
            and result["shared_checkpoint_readonly"]
            and result["cgroup_oom_kills"] == 0
            and output["bytes"] > 0
            and (scope["template"] != "comfyui-video" or output["frames"] == 49)
        ):
            raise RuntimeError(f"Incomplete qualification evidence for {scope['model']}")
        revisions = json.dumps({scope["cache_id"]: scope["revision"]}, sort_keys=True)
        qualification = "creative-signed-" + scope["host"]
        values = (
            scope["configuration"], qualification, scope["template"], scope["host"], scope["gpu"],
            1, "580.178.04", "581.0.0", "12.8", "phase5s", scope["vcpus"], scope["memory_mb"],
            20 * 1024**3, image, DIGEST, scope["image_id"], revisions, 1, 1,
            int(scope["host"] == "rig3"), json.dumps({
                "evidence": f"docs/evidence/phase20-1/{scope['evidence']}",
                "output_sha256": output["sha256"],
            }), evidence["finished_at_unix"], evidence["finished_at_unix"],
        )
        expected = " AND ".join(
            f"{column}={sql_value(value)}" for column, value in {
                "c.id": scope["configuration"], "c.model_id": scope["model"],
                "c.template_id": scope["template"], "c.host_id": scope["host"],
                "c.gpu_model": scope["gpu"],
            }.items()
        )
        approved = f"""
            SELECT 1 FROM model_configurations c JOIN templates t ON t.id=c.template_id
            WHERE {expected} AND c.gpu_count=1 AND c.active=1
              AND c.qualification_state='qualified' AND t.active=1
              AND t.commercial_supply_chain_qualified=1
              AND c.cache_ids_json::jsonb=to_jsonb(ARRAY[{sql_value(scope["cache_id"])}]::text[])
        """
        commands.append(f"""DO $stage$ BEGIN
            IF NOT EXISTS ({approved}) THEN RAISE EXCEPTION 'Measured model configuration missing'; END IF;
            INSERT INTO model_runtime_qualifications (
                configuration_id, id, template_id, host_id, gpu_model, gpu_count, driver_min,
                driver_max_exclusive, cuda_version, template_version, min_vcpus, min_memory_mb,
                min_storage_bytes, runtime_image, registry_digest, image_digest, cache_revisions_json,
                allow_shared_pcie, allow_shared_iommu, require_same_numa, evidence_json,
                validated_at, updated_at
            ) VALUES ({', '.join(map(sql_value, values))}) ON CONFLICT (configuration_id) DO NOTHING;
            IF NOT EXISTS (
                SELECT 1 FROM model_runtime_qualifications
                WHERE configuration_id={sql_value(scope["configuration"])}
                  AND id={sql_value(qualification)} AND active=0
                  AND runtime_image={sql_value(image)} AND registry_digest={sql_value(DIGEST)}
                  AND image_digest={sql_value(scope["image_id"])}
                  AND template_id={sql_value(scope["template"])} AND host_id={sql_value(scope["host"])}
                  AND gpu_model={sql_value(scope["gpu"])} AND gpu_count=1
                  AND cache_revisions_json={sql_value(revisions)}
                  AND driver_min='580.178.04' AND driver_max_exclusive='581.0.0'
                  AND cuda_version='12.8' AND template_version='phase5s'
                  AND min_vcpus={scope["vcpus"]} AND min_memory_mb={scope["memory_mb"]}
                  AND min_storage_bytes={20 * 1024**3} AND allow_shared_pcie=1 AND allow_shared_iommu=1
                  AND require_same_numa={int(scope["host"] == "rig3")}
                  AND validated_at={evidence["finished_at_unix"]} AND updated_at=validated_at
            ) THEN RAISE EXCEPTION 'Existing model runtime scope differs from the measured release'; END IF;
        END $stage$""")
        runtime = "ComfyUI · PyTorch 2.10 · CUDA 12.8"
        benchmarks = {
            "generation_seconds": round(output["seconds"], 2),
            "warm_generation_seconds": round(result["warm_first_preset"]["seconds"], 2),
            "peak_gpu_memory_mib": result["peak_gpu_memory_mb"],
            "peak_container_memory_bytes": result["peak_container_memory_bytes"],
            "width": output["width"], "height": output["height"], "steps": output["steps"],
        }
        if "frames" in output:
            benchmarks["frames"] = output["frames"]
        commands += [
            "UPDATE model_configurations SET "
            f"precision={sql_value(scope['precision'])}, runtime_version={sql_value(runtime)}, "
            f"recommended_vcpus={scope['vcpus']}, recommended_memory_mb={scope['memory_mb']}, "
            f"benchmarks_json={sql_value(json.dumps(benchmarks))} WHERE id={sql_value(scope['configuration'])}",
            "UPDATE model_catalog SET "
            f"precision={sql_value(scope['precision'])}, "
            f"runtime_compatibility={sql_value(runtime + '. ' + scope['workflow'] + '.')} "
            f"WHERE id={sql_value(scope['model'])}",
        ]
    release.psql(";\n".join([*commands, "COMMIT", ""]))
    return "already-applied" if installed else "applied"


def set_activation(active: bool) -> None:
    configurations = ", ".join(sql_value(scope["configuration"]) for scope in SCOPES)
    result = release.psql(
        f"UPDATE model_runtime_qualifications SET active={int(active)} "
        f"WHERE configuration_id IN ({configurations}) AND active<>{int(active)};"
    )
    if active and result != "UPDATE 2":
        raise RuntimeError("Both staged scopes must activate together")


def public_json(path: str, **params: str | int) -> dict:
    query = "?" + urllib.parse.urlencode(params) if params else ""
    request = urllib.request.Request(
        "https://coresome.eu/api/v1/public/" + path + query,
        headers={"Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response)


def verify_quotes() -> dict:
    models = {model["id"]: model for model in public_json("models")["models"]}
    checked = {}
    for scope in SCOPES:
        config = next(
            item for item in models[scope["model"]]["configurations"]
            if item["configuration_id"] == scope["configuration"]
        )
        query = {
            "offer_id": config["offer_id"], "template_id": scope["template"],
            "gpu_count": 1, "model_configuration_id": scope["configuration"],
        }
        limits = public_json("configuration", **query)
        quote = public_json("pricing/quote", **query)
        resources = quote["configuration"]
        if not (
            config["available"] and limits["model_configuration_id"] == scope["configuration"]
            and resources["gpu_count"] == 1 and resources["vcpus"] == scope["vcpus"]
            and resources["memory_mb"] == scope["memory_mb"] and resources["storage_gib"] >= 20
            and re.fullmatch(r"[a-f0-9]{64}", quote["quote_signature"])
            and quote["totals"]["per_hour_usd"] == config["hourly_usd"] > 0
            and quote["stopped_totals"]["per_hour_usd"] == 0
        ):
            raise RuntimeError(f"Incorrect public quote for {scope['model']}")
        checked[scope["model"]] = {
            "gpu": scope["gpu"], "vcpus": resources["vcpus"], "memory_mib": resources["memory_mb"],
            "included_ssd_gib_at_quote": resources["storage_gib"], "hourly_usd": config["hourly_usd"],
            "signed_quote": True, "stopped_hourly_usd": 0,
        }
    return checked


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-sha256", required=True)
    parser.add_argument("--image", required=True)
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch(r"phase20-1-creative-[a-f0-9]{7,12}", args.release_id):
        parser.error("run as root with the approved release ID")
    if not re.fullmatch(r"[a-z0-9.:-]+/[a-z0-9/_.-]+@" + DIGEST, args.image):
        parser.error("the qualified registry digest is required")

    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backup = json.loads(release.BACKUP_STATUS.read_text())
        if not (
            backup["sha256"] == args.backup_sha256
            and backup["integrity"] == backup["restore_drill"] == "ok"
            and backup["second_replica_verified"] is True and backup["active_claims"] == 0
            and timedelta(0) <= datetime.now(timezone.utc) - datetime.fromisoformat(backup["completed_at"]) < timedelta(minutes=45)
        ):
            raise RuntimeError("Fresh encrypted backup and verified restore required")
        if not release.migration_applied():
            raise RuntimeError("Baseline schema is incomplete")
        release.verify_schema()
        before = protected_state()
        fleet = before["fleet"]
        if (
            fleet["gpu_claims"] or fleet["active_instances"] or fleet["hosts_online"] != 4
            or fleet["mining"] != fleet["gpus"] or len(before["docker"]) < 4
        ):
            raise RuntimeError("Production must be healthy and idle")
        if any(
            result.get("http_status") != 200
            for key, result in release.public_checks().items() if key.startswith("https://")
        ):
            raise RuntimeError("Baseline public route checks failed")
        state = release.install_release(args.source, args.release_id, activate=False, retain_assets=True)
        if protected_state() != before:
            raise RuntimeError("Protected state changed while staging")
        migration = stage_scopes(args.source, args.image)
        try:
            release.switch_release(state["release"])
            release.run(["systemctl", "restart", release.SERVICE], timeout=60)
            if not release.wait_health() or protected_state() != before:
                raise RuntimeError("Staged release health or preservation check failed")
            set_activation(True)
            quotes = verify_quotes()
            public = verify_public(args.source)
            if protected_state() != before:
                raise RuntimeError("Protected state changed during activation")
        except BaseException:
            try:
                set_activation(False)
            finally:
                release.switch_release(state["previous"])
                release.run(["systemctl", "restart", release.SERVICE], timeout=60)
                if not release.wait_health():
                    raise RuntimeError("Rollback health check failed")
            raise

        print(json.dumps({
            "release": args.release_id,
            "rollback_release": Path(state["previous"]).name,
            "schema": migration,
            "completed_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "encrypted_backup_sha256": args.backup_sha256,
            "fleet": {key: fleet[key] for key in ("hosts_online", "gpus", "mining", "gpu_claims", "active_instances")},
            "protected_container_identities_preserved": True,
            "financial_and_legal_state_preserved": True,
            "public_checks": public,
            "model_quotes": quotes,
        }, indent=2))


if __name__ == "__main__":
    main()
