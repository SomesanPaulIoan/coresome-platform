#!/usr/bin/env python3
"""Read the public fleet and measured model matrix without reserving resources."""

from __future__ import annotations

import argparse
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", default="https://coresome.eu")
    args = parser.parse_args()

    def get(path: str, **query: object) -> dict:
        suffix = "?" + urllib.parse.urlencode(query) if query else ""
        request = urllib.request.Request(
            args.origin.rstrip("/") + path + suffix, headers={"Cache-Control": "no-cache"}
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.load(response)

    offer_response = get("/api/v1/public/offers")
    offers = offer_response["offers"]
    models = get("/api/v1/public/models")["models"]
    rates = get("/api/v1/public/pricing")
    legal = get("/api/v1/public/legal-documents")
    assert rates["included_resources_effective_at"]
    matrix = []
    for offer in offers:
        data = {
            "gpu": offer["model"],
            "location": offer["location"],
            "maximum_live_count": offer["max_gpu_count"],
            "currently_unclaimed_count": offer.get("currently_unclaimed_count"),
            "included_vcpus_per_gpu": offer["standard_package"]["vcpus_per_gpu"],
            "included_system_ram_gib_per_gpu": offer["standard_package"]["ram_gib_per_gpu"],
            "nominal_vram_gib_per_gpu": offer["standard_package"]["nominal_vram_gib_per_gpu"],
            "per_gpu_ssd_gib": offer["standard_package"]["included_storage_gib_per_gpu"],
            "counts": {},
        }
        for count in offer["supported_gpu_counts"]:
            catalog = get("/api/v1/public/templates", offer_id=offer["id"], gpu_count=count)
            available = {item["id"]: item["name"] for item in catalog["templates"] if item["compatible"] and item["available"]}
            measured_available = []
            for model in models:
                for config in model["configurations"]:
                    if config["offer_id"] == offer["id"] and config["gpu_count"] == count and config["available"]:
                        assert (config.get("template_id") or model["template_id"]) in available
                        measured_available.append({
                            "model": model["name"],
                            "catalog_revision": model["version"],
                            "precision": config.get("precision") or model.get("precision"),
                            "parallelism": config.get("parallelism"),
                            "parallel_size": config.get("parallel_size"),
                        })
            data["counts"][count] = {
                "environments": sorted(available.values()),
                "measured_models": measured_available,
            }
        if offer["supported_gpu_counts"]:
            count = max(offer["supported_gpu_counts"])
            catalog = get("/api/v1/public/templates", offer_id=offer["id"], gpu_count=count)
            for candidate in ("ubuntu-cuda", "pytorch-cuda"):
                if not any(item["id"] == candidate and item["available"] for item in catalog["templates"]):
                    continue
                quote = get("/api/v1/public/pricing/quote", offer_id=offer["id"], gpu_count=count, template_id=candidate)
                assert quote["engine_version"] == 6
                assert quote["configuration"]["vcpus"] == data["included_vcpus_per_gpu"] * count
                assert quote["configuration"]["memory_gib"] == data["included_system_ram_gib_per_gpu"] * count
                if rates.get("adaptive_cpu_effective_at"):
                    assert len(quote["quote_signature"]) == 64
                    assert quote["signature_expires_at"] > datetime.now(timezone.utc).timestamp()
                assert quote["configuration"]["included_storage_gib"] == data["per_gpu_ssd_gib"] * count
                assert quote["stopped_totals"]["per_hour_usd"] == 0
                data["verified_quote"] = {
                    "environment": candidate, **quote["configuration"],
                    "stopped_hourly_usd": quote["stopped_totals"]["per_hour_usd"],
                }
                break
        matrix.append(data)
    print(json.dumps({
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "effective_at": rates["included_resources_effective_at"],
        "adaptive_cpu_effective_at": rates.get("adaptive_cpu_effective_at"),
        "included_system_ram_effective_at": rates.get("included_system_ram_effective_at"),
        "fleet": offer_response["fleet"],
        "legal_package": legal["package"]["version"],
        "legal_documents": len(legal["documents"]),
        "public_models": len(models),
        "deployable_models": sum(model["deployable"] for model in models),
        "matrix": matrix,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
