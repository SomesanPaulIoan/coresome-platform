#!/usr/bin/env python3
"""Check the read-only public Apps endpoints and exact creative quotes."""

import json
import re
import urllib.parse
import urllib.request
from datetime import datetime, timezone


ORIGIN = "https://coresome.eu"
CREATIVE = ("comfyui-image-flux2-klein-4b", "comfyui-video-wan22-ti2v-5b")


def read(path):
    request = urllib.request.Request(ORIGIN + path, headers={"Cache-Control": "no-cache"})
    with urllib.request.urlopen(request, timeout=15) as result:
        return result.read()


def main():
    apps = json.loads(read("/api/v1/public/apps"))
    models = json.loads(read("/api/v1/public/models"))
    creative = []
    for model in models["models"]:
        if model["id"] not in CREATIVE:
            continue
        options = [item for item in model["configurations"] if item.get("available") is True]
        assert options and sum(bool(item.get("recommended")) for item in options) == 1
        config = next(item for item in options if item["recommended"])
        params = urllib.parse.urlencode({
            "offer_id": config["offer_id"], "template_id": config["template_id"],
            "gpu_count": config["gpu_count"], "storage_gb": config["included_storage_gib"],
            "model_configuration_id": config["configuration_id"],
        })
        quote = json.loads(read("/api/v1/public/pricing/quote?" + params))
        assert quote["model_configuration_id"] == config["configuration_id"]
        assert quote["totals"]["per_hour_usd"] == config["hourly_usd"]
        assert quote["configuration"]["gpu_count"] == config["gpu_count"]
        assert re.fullmatch(r"[a-f0-9]{64}", quote["quote_signature"])
        creative.append({
            "model": model["name"], "gpu": config["gpu_model"], "gpu_count": config["gpu_count"],
            "hourly_usd": quote["totals"]["per_hour_usd"],
            "stopped_hourly_usd": quote["stopped_totals"]["per_hour_usd"],
            "configuration": quote["configuration"], "signed_quote_returned": True,
        })
    assert len(creative) == 2
    assert {row["id"] for row in apps["apps"]}.issuperset({"comfyui-video", "comfyui-image"})
    app_body = read("/apps")
    asset = re.search(rb'<script type="module"[^>]+src="(/assets/[^"]+\.js)"', app_body)
    assert asset
    bundle = read(asset[1].decode("ascii"))
    for label in (b"Temporarily out of capacity.", b"Not currently supported.", b"Deploy application"):
        assert label in bundle
    print(json.dumps({
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "creative_quotes": creative, "apps_entry_asset": asset[1].decode("ascii"),
        "supported_app_entries": apps["count"], "model_entries": models["count"],
    }, indent=2))


if __name__ == "__main__":
    main()
