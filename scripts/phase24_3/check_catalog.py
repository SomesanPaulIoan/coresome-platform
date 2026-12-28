"""Read-only public catalog and quote checks. Never store signatures or offer handles."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from urllib.parse import urlencode

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase22.deploy_apps_compatibility import API, docs, get_json


def review(catalog):
    rows = []
    for model in catalog["models"]:
        choices = model["configurations"]
        if sum(bool(c["available"]) for c in choices) != model["available_configuration_count"]:
            raise ValueError("Inconsistent availability count for " + model["id"])
        for c in choices:
            fields = ("gpu_model", "gpu_count", "included_vcpus", "included_memory_gib", "included_storage_gib",
                      "hourly_usd", "available", "available_count", "location", "vram_per_gpu_gb",
                      "aggregate_vram_gb", "verified_performance", "availability_reason")
            row = {k: c[k] for k in fields}
            template = c.get("template_id") or model["template_id"]
            row.update(model=model["id"], version=model["version"], template=template, signed_quote=False)
            rows.append(row)
            if not c["available"]:
                continue
            params = dict(offer_id=c["offer_id"], gpu_count=c["gpu_count"],
                          storage_gb=c["included_storage_gib"], template_id=template)
            if c.get("configuration_id"):
                params["model_configuration_id"] = c["configuration_id"]
            else:
                params["gpu_model"] = c["gpu_model"]
            time.sleep(1.7)
            status, body, _ = docs.fetch(API + "pricing/quote?" + urlencode(params))
            if status != 200:
                row["mismatch"] = [f"HTTP {status}"]
                if status in {401, 403, 429} or status >= 500:
                    raise RuntimeError(f"Quote checks stopped at HTTP {status}.")
                continue
            quote = json.loads(body)
            config = quote["configuration"]
            comparisons = {
                "scope": quote["offer_id"] == c["offer_id"] and quote["gpu_model"] == c["gpu_model"]
                         and quote["template_id"] == template
                         and (quote.get("model_configuration_id") or "") == (c.get("configuration_id") or ""),
                "price": quote["totals"]["per_hour_usd"] == c["hourly_usd"],
                "package": (config["gpu_count"], config["vcpus"], config["memory_gib"], config["storage_gib"]) ==
                           (c["gpu_count"], c["included_vcpus"], c["included_memory_gib"], c["included_storage_gib"]),
                "signed": bool(quote["quote_signature"]) and quote["signature_expires_at"] > time.time(),
                "redacted": "selected_gpu_uuids" not in quote and all("gpu_uuid" not in g for g in quote["gpu_breakdown"]),
            }
            row["signed_quote"] = all(comparisons.values())
            if not row["signed_quote"]:
                row["mismatch"] = [k for k, ok in comparisons.items() if not ok]
                row["quoted_package"] = {key: config[key] for key in ("gpu_count", "vcpus", "memory_gib", "storage_gib")}
    return {"captured": datetime.now(timezone.utc).isoformat(), "catalog_at": catalog["generated_at"],
            "models": len(catalog["models"]), "no_profiles": [m["id"] for m in catalog["models"] if not m["configurations"]],
            "choices": len(rows), "available": sum(c["available"] for c in rows),
            "signed_quotes_matched": sum(c["signed_quote"] for c in rows), "configurations": rows}


if __name__ == "__main__":
    catalog = get_json("models")
    if len(sys.argv) == 2:
        with Path(sys.argv[1]).open("x") as raw:
            json.dump(catalog, raw)
    result = review(catalog)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if result["available"] != result["signed_quotes_matched"]:
        raise SystemExit("Review configuration mismatches.")
