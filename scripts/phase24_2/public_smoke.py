"""Public HTTPS quote and media smoke. No login, write, or reservation."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import urlencode
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase22.deploy_apps_compatibility import get_json, verify_catalog
from scripts.phase24_2.catalog import render


def smoke():
    summary = verify_catalog()
    expected = json.loads((ROOT / "docs/evidence/phase24-2/preview.json").read_bytes())["assets"]
    for name,record in expected.items():
        url = "https://coresome.eu/docs/benchmarks/"+name
        with urlopen(url, timeout=30) as response:
            data = response.read(record["bytes"]+1)
            if (response.status != 200 or response.geturl()!=url or len(data)!=record["bytes"]
                    or hashlib.sha256(data).hexdigest()!=record["sha256"]):
                raise ValueError("Unexpected marketplace media.")
    summary["media_matched"] = sorted(expected)
    catalog = get_json("models")
    published = (ROOT / "docs/CURRENT_MODEL_CAPABILITIES.md").read_text()
    if Counter(render(catalog).splitlines()[4:]) != Counter(published.splitlines()[4:]):
        raise ValueError("Check catalog, prices or qualification changes.")
    summary["model_table_matches"] = True
    video = []
    for model in catalog["models"]:
        if model["template_id"]!="comfyui-video" or "wan22-" not in model["id"]:
            continue
        for choice in model["configurations"]:
            status = dict(model=model["name"], gpu=choice["gpu_model"], count=choice["gpu_count"],
                          hourly_usd=choice["hourly_usd"], available=choice["available"])
            video.append(status)
            if not choice["available"]:
                continue
            params = dict(offer_id=choice["offer_id"], gpu_count=choice["gpu_count"],
                          storage_gb=choice["included_storage_gib"], template_id=choice["template_id"],
                          model_configuration_id=choice["configuration_id"])
            quote = get_json("pricing/quote?"+urlencode(params))
            if not (quote.get("quote_signature") and quote["offer_id"]==params["offer_id"]
                    and quote["gpu_model"]==status["gpu"] and quote["configuration"]["gpu_count"]==status["count"]
                    and quote["totals"]["per_hour_usd"]==status["hourly_usd"]
                    and "selected_gpu_uuids" not in quote and all("gpu_uuid" not in g for g in quote["gpu_breakdown"])):
                raise ValueError("Unexpected signed quote.")
            status["signed_quote_matched"] = True
    if len(video)!=5:
        raise ValueError("Review Studio configuration count.")
    return {**summary,"studio":video}


if __name__=="__main__":
    print(json.dumps(smoke(),indent=2))
