"""Compare installed and candidate projections in one read-only production snapshot."""
from collections import Counter
import importlib.util
import json
from pathlib import Path
import sys

from commercial.config import load_config
from commercial.service import CommercialService
from scripts.phase25_3.studio_audit import ReadOnlyCatalog
from scripts.phase28_1.release import CONFIG, digest

BASE = Path("/opt/coresome-commercial/releases/image283-web-21bccbeccc02/commercial/service.py")
if digest(BASE) != "ad6136eb0c6e76406f24aff19f363cd475aa42234fef7311f41c6e1b305a9026":
    raise RuntimeError("Review previous production source")
spec = importlib.util.spec_from_file_location("commercial.previous_service", BASE)
previous = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = previous
spec.loader.exec_module(previous)
reader = ReadOnlyCatalog(load_config(CONFIG))
db = reader._connection()
try:
    db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY")
    rows = db.execute("SELECT * FROM deployments WHERE template_id IN ('comfyui-image','comfyui-video')").fetchall()
    counts = Counter()
    for row in rows:
        old = previous.CommercialService._deployment_public(reader, db, row)
        new = CommercialService._deployment_public(reader, db, row)
        for key in ("id", "name", "template_id", "selected_model", "gpu", "resources", "status", "storage",
                    "ready_at", "terminated_at", "pricing", "estimated_cost_usd", "current_hourly_estimate_usd"):
            if old[key] != new[key]:
                raise RuntimeError("Projection changed " + key)
        for key in ("available", "supported_tools", "tools"):
            if old["workspace"][key] != new["workspace"][key]:
                raise RuntimeError("Projection changed workspace access")
        product = new["application_product"]
        action = new["workspace"]["application"]
        if action and (action["action_label"] != product["action_label"] or action["name"] != product["name"]):
            raise RuntimeError("Inconsistent workspace action")
        counts[product["id"]] += 1
    print(json.dumps(dict(records=len(rows), products=counts, unchanged_prices_costs_grants_and_resources=True), indent=2))
finally:
    db.close()
