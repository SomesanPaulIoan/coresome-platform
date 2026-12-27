#!/usr/bin/env python3
"""Enable the Training Studio browser entry for exact measured profiles."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase16.deploy_deployment_experience import protected_docker_ids, protected_financial_snapshot, psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value
from scripts.phase22.deploy_docs import verify_backup
from scripts.phase23.publish_training_profiles import MODEL
from scripts.phase23.release_guided_training import EVIDENCE, PROFILES, PUBLICATION


def qualified_scopes():
    publication = json.loads(PUBLICATION.read_bytes())
    scopes = []
    for rig, (_, _, version, label, mode, miners, gpu) in PROFILES.items():
        host = "ada" if rig == "rig1" else "blackwell"
        release = json.loads((EVIDENCE / f"guided-training-agent-fixed-{host}.json").read_bytes())
        record = json.loads((EVIDENCE / f"deployed-guided-training-{label}.json").read_bytes())
        job = record["workload"]
        if not (release["release"] == version and release["activated"] and release["rig"] == rig
                and release["uninterrupted_miners"] == miners and record["rig"] == rig and record["terminated"]
                and record["gpu_count"] == 1 and record["gpu_models"] == [gpu]
                and record["registry_digest"] == publication["registry_digest"]
                and record["image_id"] == publication["host_image_ids"][rig]
                and record["power_limits_unchanged"] and record["unrelated_miners_verified"] == miners - 1
                and job["guided_routes"] and job["deployed_application"] and job["mode"] == mode
                and job["dataset"]["invalid"] == 0 and job["resumed_from"] and job["metrics"]["adapter_bytes"] > 0):
            raise RuntimeError(f"The deployed {mode} application has not passed physical acceptance.")
        suffix = "4080-super-qlora" if mode == "qlora" else "5080-lora"
        scopes.append((f"mc-training-qwen3-remediated-{rig}-{suffix}", gpu, mode))
    return scopes, publication["registry_digest"]


def verify_live(scopes):
    models = public_json("models")["models"]
    training = next(model for model in models if model["id"] == MODEL)
    verified = []
    for scope, gpu, mode in scopes:
        offer = next(row for row in training["configurations"] if row["configuration_id"] == scope)
        quote = public_json("pricing/quote", offer_id=offer["offer_id"], gpu_count=1,
                            template_id="pytorch-finetune", model_configuration_id=scope)
        if not (offer["gpu_model"] == gpu and offer["limits"]["guided_training"] is True
                and quote["quote_signature"] and quote["model_configuration_id"] == scope
                and quote["totals"]["per_hour_usd"] == offer["hourly_usd"]
                and quote["stopped_totals"]["per_hour_usd"] == 0):
            raise RuntimeError("The live configuration or signed quote does not match the measured scope.")
        verified.append({"gpu_model": gpu, "gpu_count": 1, "training_method": mode,
                         "hourly_usd": offer["hourly_usd"], "signed_quote": True})
    return verified


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    scopes, manifest = qualified_scopes()
    if not args.activate:
        print(json.dumps({"qualified": [scope for scope, _, _ in scopes]}))
        return
    if os.geteuid() != 0:
        parser.error("Publish from the production operator context.")
    backup = verify_backup()
    before = protected_financial_snapshot(), protected_docker_ids()
    previous = {}
    updates = []
    for scope, gpu, _ in scopes:
        guard = f"""c.id={sql_value(scope)} AND c.model_id={sql_value(MODEL)} AND c.active=1
            AND c.gpu_model={sql_value(gpu)} AND c.gpu_count=1 AND r.active=1 AND c.id=r.configuration_id
            AND r.registry_digest={sql_value(manifest)}"""
        prior_limits = psql("SELECT c.limits_json FROM model_configurations c, model_runtime_qualifications r WHERE " + guard + ";")
        previous[scope] = prior_limits
        limits = json.dumps({**json.loads(prior_limits), "guided_training": True}, sort_keys=True)
        updates.append(f"""UPDATE model_configurations c SET limits_json={sql_value(limits)}
            FROM model_runtime_qualifications r WHERE {guard} AND c.limits_json={sql_value(prior_limits)};""")
    psql("BEGIN;" + "\n".join(updates) + "COMMIT;")
    try:
        verified = verify_live(scopes)
        if before != (protected_financial_snapshot(), protected_docker_ids()):
            raise RuntimeError("Protected financial records or services changed during publication.")
    except BaseException:
        psql("BEGIN;" + "".join(f"UPDATE model_configurations SET limits_json={sql_value(limits)} "
                                f"WHERE id={sql_value(scope)};" for scope, limits in previous.items()) + "COMMIT;")
        raise
    print(json.dumps({"activated": True, "interface": "Training Studio", "offers": verified, "backup": backup,
                      "financial_records_and_protected_services_preserved": True}, indent=2))


if __name__ == "__main__":
    main()
