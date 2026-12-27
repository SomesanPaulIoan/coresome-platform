#!/usr/bin/env python3
"""Release the model hardware selector and its commercial API together."""

import argparse
import fcntl
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase16 import deploy_deployment_experience as commercial
from scripts.phase22.deploy_docs import verify_backup
from scripts.phase8 import deploy_documentation_release as docs


OVERLAY = ("commercial/model_recommendations.py", "commercial/server.py", "commercial/service.py")
API = "https://coresome.eu/api/v1/public/"


def get_json(path):
    status, content, _ = docs.fetch(API + path)
    if status != 200:
        raise RuntimeError(f"Commercial acceptance failed for {path.split('?')[0]} with status {status}.")
    return json.loads(content)


def verify_catalog():
    catalog = get_json("models")
    compatibility = get_json("models/vllm-qwen3-14b-awq/compatibility")
    models = {model["id"]: model for model in catalog["models"]}
    expected = ("vllm-qwen3-14b-awq", "comfyui-image-sd15", "finetune-qwen3-0.6b-pytorch")
    scenarios = {}
    for model_id in expected:
        configs = models[model_id]["configurations"]
        visible = [item for item in configs if item["available"]]
        if not configs or not all("verified_performance" in item and "best_value" in item for item in configs):
            raise RuntimeError(f"Catalog qualification evidence is incomplete for {model_id}.")
        if not visible:
            continue
        choice = visible[0]
        params = {
            "offer_id": choice["offer_id"], "gpu_count": choice["gpu_count"],
            "storage_gb": choice["included_storage_gib"],
            "template_id": choice.get("template_id") or models[model_id]["template_id"],
        }
        if choice.get("configuration_id"):
            params["model_configuration_id"] = choice["configuration_id"]
        else:
            params["gpu_model"] = choice["gpu_model"]
        quote = get_json("pricing/quote?" + urlencode(params))
        if not (quote.get("quote_signature") and quote["offer_id"] == choice["offer_id"]
                and quote["gpu_model"] == choice["gpu_model"]
                and quote["configuration"]["gpu_count"] == choice["gpu_count"]
                and quote["totals"]["per_hour_usd"] == choice["hourly_usd"]
                and "selected_gpu_uuids" not in quote
                and all("gpu_uuid" not in item for item in quote["gpu_breakdown"])):
            raise RuntimeError(f"The quote changed the selected configuration for {model_id}.")
        scenarios[model_id] = {"signed": True, "gpu_model": choice["gpu_model"], "gpu_count": choice["gpu_count"],
                               "qualified_configurations": len(configs), "available_configurations": len(visible)}
    if len(scenarios) != len(expected) or not compatibility["aggregate_vram_is_not_unified"]:
        raise RuntimeError("Wait for the creative, training and inference quote smoke scenarios to be available.")
    return {"published_models": len(models), "signed_quotes": scenarios,
            "inference_compatibility_combinations": len(compatibility["combinations"])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch(r"apps-compatibility-[a-f0-9]{7,16}", args.release_id):
        parser.error("Use a managed source revision and run on the production VPS as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backup = verify_backup()
        docs.validate_config(json.loads(docs.CONFIG_PATH.read_text()))
        before = (commercial.protected_docker_ids(), commercial.protected_financial_snapshot(),
                  commercial.stable_workload_placement())
        if len(before[0]) < 4:
            raise RuntimeError("Protected containers must be healthy before restarting the commercial API.")
        for name in OVERLAY:
            compile((args.source / name).read_bytes(), name, "exec")
        release = commercial.install_release(args.source, args.release_id, activate=False,
                                             retain_assets=True, backend_overlay=OVERLAY)
        if before != (commercial.protected_docker_ids(), commercial.protected_financial_snapshot(),
                      commercial.stable_workload_placement()):
            raise RuntimeError("Production placement or financial state changed while preparing the release.")
        commercial.switch_release(release["release"])
        try:
            commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=30)
            if not commercial.wait_health():
                raise RuntimeError("Commercial API failed its health check.")
            public = docs.verify_public(args.source)
            catalog = verify_catalog()
            if before != (commercial.protected_docker_ids(), commercial.protected_financial_snapshot(),
                          commercial.stable_workload_placement()):
                raise RuntimeError("The release did not preserve protected services, finances and claims.")
        except BaseException:
            commercial.switch_release(release["previous"])
            commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=30)
            if not commercial.wait_health():
                raise RuntimeError("The restored commercial service requires operator verification.")
            raise
        print(json.dumps({"release": args.release_id, "rollback_release": Path(release["previous"]).name,
                          "backup": backup, "sites_finances_and_claims_preserved": True,
                          "restarted": [commercial.SERVICE], "public": public, "catalog": catalog}, indent=2))


if __name__ == "__main__":
    main()
