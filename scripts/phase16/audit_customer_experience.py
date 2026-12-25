#!/usr/bin/env python3
"""Read-only production audit for the GPU/model compatibility matrix."""

from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


BASE = "https://coresome.eu"


def get(path: str) -> tuple[dict[str, Any], float]:
    started = time.perf_counter()
    request = urllib.request.Request(
        BASE + path,
        headers={"Accept": "application/json", "Cache-Control": "no-cache"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        payload = json.loads(response.read().decode("utf-8"))
        if response.status != 200:
            raise RuntimeError(f"{path} returned HTTP {response.status}")
    return payload, round((time.perf_counter() - started) * 1000, 1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    offers, offers_ms = get("/api/v1/public/offers")
    models, models_ms = get("/api/v1/public/models")
    configuration_by_offer: dict[str, list[dict[str, Any]]] = {}
    for model in models.get("models", []):
        for configuration in model.get("configurations", []):
            configuration_by_offer.setdefault(str(configuration["offer_id"]), []).append(
                {
                    **configuration,
                    "model_id": model["id"],
                    "template_id": configuration.get("template_id")
                    or model["template_id"],
                }
            )

    matrix: list[dict[str, Any]] = []
    template_checks: list[dict[str, Any]] = []
    contradictions: list[str] = []
    for offer in offers.get("offers", []):
        offer_id = str(offer["id"])
        concrete_models = offer.get("gpu_models") or [offer["model"]]
        maximum = min(6, max(int(offer.get("hardware_qualified_count") or 0), 1))
        for count in range(1, maximum + 1):
            templates, _latency = get(
                f"/api/v1/public/templates?offer_id={urllib.parse.quote(offer_id)}&gpu_count={count}"
            )
            templates_by_id = {
                template["id"]: template for template in templates.get("templates", [])
            }
            configured = [
                item
                for item in configuration_by_offer.get(offer_id, [])
                if int(item["gpu_count"]) == count
            ]
            for configuration in configured:
                template = templates_by_id.get(str(configuration["template_id"]))
                if template is None:
                    contradictions.append(
                        f"configuration {configuration['id']} has no template catalog row"
                    )
                    continue
                if not template.get("compatible"):
                    contradictions.append(
                        f"configuration {configuration['id']} is exact-qualified but template is incompatible"
                    )
                if configuration.get("available") and not template.get("available"):
                    contradictions.append(
                        f"configuration {configuration['id']} is available but template is unavailable"
                    )
            for gpu_model in concrete_models:
                rows = [
                    item for item in configured if str(item["gpu_model"]) == str(gpu_model)
                ]
                available = any(item.get("available") is True for item in rows)
                if rows:
                    status = "available" if available else "temporarily_unavailable"
                else:
                    status = "not_qualified"
                matrix.append(
                    {
                        "offer_id": offer_id,
                        "gpu_model": gpu_model,
                        "gpu_count": count,
                        "status": status,
                        "compatible_models": sorted(
                            {str(item["model_id"]) for item in rows}
                        ),
                    }
                )
            compatible_templates = [
                item for item in templates.get("templates", []) if item.get("compatible")
            ]
            template_checks.append(
                {
                    "offer_id": offer_id,
                    "gpu_count": count,
                    "compatible_template_count": len(compatible_templates),
                    "available_template_count": sum(
                        item.get("available") is True for item in compatible_templates
                    ),
                }
            )

    selected_model_ids = [
        "vllm-qwen3-14b-awq",
        "vllm-qwen3-32b-awq",
        "vllm-qwen2.5-72b-instruct-awq",
        "vllm-mistral-small-3.2-24b",
    ]
    model_matrices: dict[str, Any] = {}
    for model_id in selected_model_ids:
        if not any(model.get("id") == model_id for model in models.get("models", [])):
            continue
        payload, latency = get(
            f"/api/v1/public/models/{urllib.parse.quote(model_id)}/compatibility"
        )
        model_matrices[model_id] = {
            "latency_ms": latency,
            "required_vram_gb_per_device": payload["required_vram_gb_per_device"],
            "aggregate_vram_is_not_unified": payload["aggregate_vram_is_not_unified"],
            "combinations": payload["combinations"],
        }
        for combination in payload["combinations"]:
            if combination["compatibility_status"] != "available" and not combination["reason"]:
                contradictions.append(
                    f"{model_id} {combination['gpu_count']} GPU has no explanatory reason"
                )

    persistent_pending = [
        model["id"]
        for model in models.get("models", [])
        if model.get("qualification_state") == "pending" and model.get("configurations")
    ]
    if persistent_pending:
        contradictions.append(
            "qualified configurations remain permanently pending: "
            + ", ".join(persistent_pending)
        )

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "offers": len(offers.get("offers", [])),
        "qualified_configurations": sum(
            len(model.get("configurations", [])) for model in models.get("models", [])
        ),
        "catalog_latency_ms": {"offers": offers_ms, "models": models_ms},
        "matrix": matrix,
        "template_checks": template_checks,
        "model_matrices": model_matrices,
        "contradictions": contradictions,
        "passed": not contradictions,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps({key: report[key] for key in ("generated_at", "offers", "qualified_configurations", "catalog_latency_ms", "contradictions", "passed")}, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
