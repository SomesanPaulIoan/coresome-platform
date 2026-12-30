"""Read-only founder/cohort comparison. Emit only the listing fields, never session or user data."""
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


def compare():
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
    baseline = None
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
    return baseline


if __name__ == "__main__":
    print(json.dumps(compare(), indent=2))
