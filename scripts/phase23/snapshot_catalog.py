#!/usr/bin/env python3
"""Record the public model-to-hardware matrix and measured options."""

import argparse
import json
import sys
import urllib.parse
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase20_1.deploy_creative_scopes import public_json


PACKAGE_FIELDS = (
    "gpu_model", "gpu_count", "vram_per_gpu_gb", "aggregate_vram_gb", "hourly_usd",
    "availability_status", "included_vcpus", "included_memory_gib", "included_storage_gib",
    "location", "parallelism", "precision", "verified_performance",
)
MATRIX_FIELDS = (
    "gpu_model", "gpu_count", "compatibility_status", "vram_per_gpu_gb",
    "aggregate_vram_gb", "location", "reason",
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new catalog snapshot path.")
    catalog = public_json("models")
    matrix = []
    statuses = Counter()
    for model in catalog["models"]:
        model_id = model["id"]
        details = public_json("models/" + urllib.parse.quote(model_id, safe="") + "/compatibility")
        if details["model_id"] != model_id or details["aggregate_vram_is_not_unified"] is not True:
            raise RuntimeError("The live compatibility route returned an invalid model or memory contract.")
        combinations = [{field: combination.get(field) for field in MATRIX_FIELDS}
                        for combination in details["combinations"]]
        statuses.update(row["compatibility_status"] for row in combinations)
        matrix.append({
            "id": model_id,
            "name": model["name"],
            "commercial_options": [{field: option.get(field) for field in PACKAGE_FIELDS}
                                   for option in model["configurations"]],
            "compatibility": combinations,
        })
    result = {
        "observed_utc": catalog["generated_at"],
        "published_models": len(matrix),
        "models_with_qualified_configurations": sum(bool(model["commercial_options"]) for model in matrix),
        "models_deployable_at_sample": catalog["deployable_count"],
        "qualified_configurations": sum(len(model["commercial_options"]) for model in matrix),
        "qualification_status_counts": dict(statuses),
        "models": matrix,
    }
    with args.output.open("x") as destination:
        json.dump(result, destination, indent=2, ensure_ascii=False)
        destination.write("\n")


if __name__ == "__main__":
    main()
