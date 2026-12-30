"""Read-only founder/cohort comparison. Emit only the listing fields, never session or user data."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase28_1.release import CONFIG, EDGE, IMAGE_RELEASE, cohort, owner, qa_policy, site
from scripts.phase28_3.release import BASE, verify

web = site.docs.CURRENT.resolve(strict=True)
gateway = (EDGE.GATEWAY / "current").resolve(strict=True)
verify(web, gateway, BASE["sha256"])
sys.path.insert(0, str(web))
from commercial.config import load_config
from scripts.phase25_3.studio_audit import ReadOnlyCatalog


def compare(*, include_models=False):
    settings = json.loads(CONFIG.read_bytes())
    policy = settings["image_studio"]
    approved = owner() + cohort(settings)
    negative = qa_policy()["allow_account_ids"]
    if (policy["release"] != IMAGE_RELEASE or policy.get("temporary") or policy.get("previous")
            or set(policy["allow_account_ids"]) != set(approved) or not policy["signed_projects"]):
        raise RuntimeError("Review Image Studio account policy")
    reader = ReadOnlyCatalog(load_config(CONFIG))
    overview = reader._overview()
    offers = reader._build_offers(overview)
    fields = ("id", "configuration_id", "offer_id", "template_id", "gpu_model", "gpu_count",
              "location", "vram_per_gpu_gb", "hourly_usd", "included_vcpus", "included_memory_gib",
              "included_storage_gib", "image_workspace", "available")
    baseline = image_models = projection = None
    for uid in approved + negative + [None]:
        # Same catalog builder and same scheduler snapshot for every account. Never issue a session.
        models = reader._public_models(overview, offers, studio_user=uid)["models"]
        rows = [{key: row[key] for key in fields} for model in models for row in model["configurations"]
                if row.get("image_workspace")]
        if uid not in approved:
            if rows:
                raise RuntimeError("Image Studio access unexpectedly widened")
            continue
        if not rows or len(rows) != len(policy["qualified"]) or (baseline is not None and rows != baseline):
            raise RuntimeError("Review founder and cohort package differences")
        baseline = rows
        if include_models:
            # Exercise the actual model hierarchy without exporting account or host metadata.
            keys = ("id", "template_id", "compatibility_status", "deployable", "compatible", "name", "family")
            projection = [
                {**{k: model[k] for k in keys if k in model},
                 "configurations": [{k: row[k] for k in fields if k in row} for row in model["configurations"]]}
                for model in models
            ]
            images = [m for m in projection if m["template_id"] == "comfyui-image"]
            if image_models is not None and images != image_models:
                raise RuntimeError("Review account-specific Image Studio model differences")
            image_models = images
    return {"models": projection} if include_models else baseline


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", action="store_true", help="Include the model hierarchy for browser replay")
    print(json.dumps(compare(include_models=parser.parse_args().models), indent=2))
