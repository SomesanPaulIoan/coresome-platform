"""Read-only, account-free projection for the Creator Studio review browser test."""
import json
from scripts.phase28_1.release import CONFIG, owner
from scripts.phase25_3.studio_audit import ReadOnlyCatalog
from commercial.config import load_config

catalog = ReadOnlyCatalog(load_config(CONFIG))
overview = catalog._overview()
models = catalog._public_models(overview, catalog._build_offers(overview), studio_user=owner()[0], studio_only=True)
selection = []
for model in models["models"]:
    if model["template_id"] != "comfyui-video":
        continue
    selection.append({key:model[key] for key in ("id","name","template_id","compatibility_status")})
    selection[-1]["configurations"] = [{k:row[k] for k in (
        "id","configuration_id","offer_id","template_id","gpu_model","gpu_count","location","vram_per_gpu_gb",
        "hourly_usd","included_vcpus","included_memory_gib","included_storage_gib","available","creative_workspace"
    )} for row in model["configurations"] if row.get("creative_workspace",{}).get("editor")]
print(json.dumps({"models":selection}))
