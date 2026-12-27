#!/usr/bin/env python3
"""Add the already-qualified CPU storyboard cache to both managed Blackwell Wan offers."""

import argparse
import fcntl
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from commercial.infra import InfraClient
from coresome.creator_capabilities import A14B_SCOPE, CLASSIC_CREATIVE_IMAGE, WAN_IMAGE
from coresome.creator_storyboard_cpu import REVISION
from scripts.phase16.deploy_deployment_experience import (
    protected_docker_ids, protected_financial_snapshot, psql, stable_workload_placement,
)
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase22.deploy_docs import verify_backup

CACHE = "qwen3-0.6b"
SCOPES = (
    "mc-phase3d-comfyui-video-wan22-ti2v-5b-rig2-4090-single",
    "mc-wan22-a14b-fp8-rig2-4090-4",
    "mc-wan22-a14b-fp8-rig3-5080-5",
    "mc-wan22-a14b-fp8-rig3-5080-6",
    "mc-wan22-i2v-a14b-fp8-rig3-5080-5",
)
TARGETS = SCOPES[2:4]


def catalog_state():
    ids = ", ".join(map(sql_value, SCOPES))
    rows = json.loads(psql(f"""
        SELECT json_agg(row_to_json(scope)) FROM (
            SELECT c.id, c.host_id = 'rig3' AS blackwell, c.model_id, c.gpu_count,
                   c.cache_ids_json::jsonb AS caches, q.cache_revisions_json::jsonb AS pins,
                   q.registry_digest, q.image_digest, c.active, q.active AS qualification_active
            FROM model_configurations c JOIN model_runtime_qualifications q ON q.configuration_id=c.id
            WHERE c.id IN ({ids}) ORDER BY c.id
        ) scope;
    """))
    if not rows or {row["id"] for row in rows} != set(SCOPES):
        raise RuntimeError("The five expected Creator Studio offers are required.")
    for row in rows:
        expected_image = CLASSIC_CREATIVE_IMAGE if row["blackwell"] else WAN_IMAGE
        if not (row["active"] and row["qualification_active"] and row["registry_digest"] == WAN_IMAGE
                and row["image_digest"] == expected_image and set(row["caches"]) == set(row["pins"])
                and len(row["caches"]) == len(row["pins"]) and row["pins"].get(CACHE) in (None, REVISION)):
            raise RuntimeError("A Creator Studio offer differs from the signed qualification.")
        if row["id"] in TARGETS and not (row["blackwell"] and row["model_id"] == A14B_SCOPE
                                          and row["gpu_count"] == int(row["id"][-1])):
            raise RuntimeError("The target is not an exact Blackwell A14B commercial offer.")
        if row["id"] not in TARGETS and row["pins"].get(CACHE) != REVISION:
            raise RuntimeError("An existing local planner offer is missing its expected pin.")
    return {row["id"]: row for row in rows}


def verify_cache():
    config = json.loads(Path("/etc/coresome-commercial/config.json").read_text())
    hosts = {host["host_id"]: host for host in InfraClient(config["infra"]).overview()["hosts"]}
    for host_id in ("rig2", "rig3"):
        host = hosts[host_id]
        if host["status"] != "ONLINE" or not any(
            row["cache_id"] == CACHE and row["revision"] == REVISION and row["state"] == "ready"
            for row in host["model_cache"]["entries"]
        ):
            raise RuntimeError("The exact local CPU storyboard cache must be ready on both Creator Studio hosts.")


def change_cache(before, *, enable):
    cache = sql_value(CACHE)
    revision = sql_value(REVISION)
    ids = ", ".join(map(sql_value, before))
    id_list = f"({ids})"
    pins = (f"(cache_revisions_json::jsonb || jsonb_build_object({cache}, {revision}))"
            if enable else f"(cache_revisions_json::jsonb - {cache})")
    caches = (f"(cache_ids_json::jsonb || jsonb_build_array({cache}))"
              if enable else f"(cache_ids_json::jsonb - {cache})")
    presence = "NOT " if enable else ""
    psql(f"""
        BEGIN;
        DO $repair$ DECLARE changed integer; BEGIN
            UPDATE model_runtime_qualifications SET cache_revisions_json=({pins})::text,
                updated_at=EXTRACT(EPOCH FROM NOW())
            WHERE configuration_id IN {id_list} AND active=1
              AND registry_digest={sql_value(WAN_IMAGE)} AND image_digest={sql_value(CLASSIC_CREATIVE_IMAGE)}
              AND {presence}jsonb_exists(cache_revisions_json::jsonb, {cache});
            GET DIAGNOSTICS changed = ROW_COUNT;
            IF changed <> {len(before)} THEN RAISE EXCEPTION 'Unexpected Wan runtime scope'; END IF;

            UPDATE model_configurations SET cache_ids_json=({caches})::text, updated_at=EXTRACT(EPOCH FROM NOW())
            WHERE id IN {id_list} AND active=1 AND model_id={sql_value(A14B_SCOPE)}
              AND {presence}jsonb_exists(cache_ids_json::jsonb, {cache});
            GET DIAGNOSTICS changed = ROW_COUNT;
            IF changed <> {len(before)} THEN RAISE EXCEPTION 'Unexpected Wan catalog scope'; END IF;
        END $repair$;
        COMMIT;
    """)


def verify_public():
    models = public_json("models")["models"]
    choices = {
        item["configuration_id"]: item
        for model in models for item in model["configurations"]
        if item.get("configuration_id") in SCOPES
    }
    if choices.keys() != set(SCOPES):
        raise RuntimeError("The live catalog did not return all five exact Creator Studio offers.")
    checks = []
    for scope in SCOPES:
        item = choices[scope]
        if CACHE not in item["cache_ids"]:
            raise RuntimeError("The exact local planner pin did not reach the public catalog.")
        signed = None
        if item["available"]:
            quote = public_json(
                "pricing/quote", offer_id=item["offer_id"], gpu_count=item["gpu_count"],
                storage_gb=item["included_storage_gib"], template_id="comfyui-video", model_configuration_id=scope,
            )
            signed = bool(re.fullmatch(r"[a-f0-9]{64}", quote.get("quote_signature", ""))
                          and quote["model_configuration_id"] == scope
                          and quote["totals"]["per_hour_usd"] == item["hourly_usd"])
            if not signed:
                raise RuntimeError("The signed quote changed for an available Creator Studio offer.")
        checks.append({"gpu_model": item["gpu_model"], "gpu_count": item["gpu_count"],
                       "hourly_usd": item["hourly_usd"], "capacity": item["availability_status"],
                       "local_storyboard_cache": True, "signed_quote": signed})
    return checks


def baseline():
    return protected_docker_ids(), protected_financial_snapshot(), stable_workload_placement()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Use the controlled production operator context.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        verify_cache()
        state = catalog_state()
        targets = [scope for scope in TARGETS if CACHE not in state[scope]["pins"]]
        if not args.activate:
            print(json.dumps({"catalog_scopes": len(state), "scopes_missing_planner": len(targets),
                              "required_cache_ready": True, "activated": False}, indent=2))
            return
        backup = verify_backup()
        initial = baseline()
        if len(initial[0]) < 4:
            raise RuntimeError("Protected services must be healthy before catalog publication.")
        if targets:
            change_cache(targets, enable=True)
        try:
            checks = verify_public()
            if baseline() != initial:
                raise RuntimeError("A protected workload, financial record or service changed during publication.")
        except BaseException:
            if targets:
                change_cache(targets, enable=False)
            raise
        print(json.dumps({"catalog_update": True, "changed_scopes": len(targets), "offers": checks,
                          "cache_revision": REVISION, "backup": backup, "service_restarts": [],
                          "workloads_finance_and_protected_services_preserved": True}, indent=2))


if __name__ == "__main__":
    main()
