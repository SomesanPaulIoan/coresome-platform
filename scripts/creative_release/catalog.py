"""One private placement behind the signed Image Studio flow. No pricing, offers or templates change."""

import hashlib
import json
from pathlib import Path

from coresome.creator_capabilities import (
    IMAGE_DEVICES,
    IMAGE_PINS,
    IMAGE_PRIMARY,
    IMAGE_PRO_CACHE,
    IMAGE_PRO_CONFIGURATION,
    WAN_IMAGE,
)
from scripts.phase22.publish_flux_ada import CACHE, IMAGE, sql_value

GPU = "NVIDIA GeForce RTX 4090"
SOURCE = "mc-image281-rig2-4090-1g"
PRO = IMAGE_PRO_CONFIGURATION
ROOT = Path(__file__).resolve().parents[2]


def evidence():
    path = "docs/evidence/coresome-assets/rig2.json"
    files = [
        path,
        "docs/evidence/phase21-2/comfy-image-assessment.json",
        "docs/evidence/phase21-2/comfy-signature-sbom.json",
        "models/candidates/" + IMAGE_PRO_CACHE[0] + ".json",
    ]
    data = {s: (ROOT / s).read_bytes() for s in files}
    tests, assessment, signature, manifest = map(json.loads, data.values())
    run = tests["fp8mixed"]
    assert (
        assessment["image_id"] == signature["registry_digest"] == WAN_IMAGE
        and not assessment["blocked"]
    )
    assert signature["signature_verified"] and signature["spdx_attestation_verified"]
    assert (manifest["cache_id"], manifest["revision"]) == IMAGE_PRO_CACHE
    assert (
        run["rig"] == "rig2"
        and run["count"] == 1
        and run["models"] == [GPU]
        and run["ram_mib"] == 20480
    )
    assert (
        run["storage_released"]
        and run["mining_restored"]
        and run["unaffected_miners"] == 4
    )
    assert (
        run["closed_intervals"] == 1
        and run["engine_alive"]
        and not run["interrupted"]
        and not run["memory_end"]["oom_kill"]
    )
    assert (
        run["completed"] == len(run["outcomes"]) == 9
        and max(len(r["views"]) for r in run["outcomes"]) == 3
    )
    assert all(
        r["state"] == "complete" and r["model"] == IMAGE_PRO_CACHE[0]
        for r in run["outcomes"]
    )
    assert 0 < run["peak_mib"] < 24576 and run["setup"]["boards"][0]["peak_c"] < 80
    return json.dumps(
        {
            "studio_only": True,
            "driver": "580.178.04",
            "files": {s: hashlib.sha256(v).hexdigest() for s, v in data.items()},
            "editor": dict([IMAGE_PRO_CACHE]),
        },
        sort_keys=True,
    )


def transaction(enable, *, dry=False):
    proof = sql_value(evidence())
    key = sql_value(PRO)
    # Copy only the existing signed 4090 placement's structural contract. The
    # Image grant supplies and revalidates the complete pinned manifest on deploy.
    return f"""
BEGIN;
SET LOCAL lock_timeout='3s';
LOCK TABLE model_configurations,model_runtime_qualifications IN SHARE ROW EXCLUSIVE MODE;
DO $gate$
DECLARE
  c model_configurations%ROWTYPE;
  r model_runtime_qualifications%ROWTYPE;
  stamp bigint := extract(epoch from now())::bigint;
BEGIN
  SELECT * INTO STRICT c FROM model_configurations WHERE id='{SOURCE}' AND active=1
   AND qualification_state='qualified' AND model_id={sql_value(IMAGE_PRIMARY)} AND template_id='comfyui-image'
   AND host_id='rig2' AND gpu_model='{GPU}' AND gpu_count=1 AND parallelism='single' AND parallel_size=1
   AND minimum_vcpus=2 AND recommended_vcpus=8 AND minimum_memory_mb=20480 AND recommended_memory_mb=20480
   AND default_storage_gb=20 AND cache_ids_json::jsonb='["{CACHE}"]'::jsonb;
  SELECT * INTO STRICT r FROM model_runtime_qualifications WHERE configuration_id=c.id AND active=1
   AND host_id=c.host_id AND gpu_model=c.gpu_model AND gpu_count=c.gpu_count AND template_id=c.template_id
   AND min_memory_mb=c.minimum_memory_mb AND min_vcpus=c.minimum_vcpus AND min_storage_bytes=21474836480
   AND driver_min='580.178.04' AND driver_max_exclusive='581.0.0' AND cuda_version='12.8' AND template_version='phase5s'
   AND registry_digest={sql_value(WAN_IMAGE)} AND image_digest={sql_value(IMAGE_DEVICES["rig2", GPU])}
   AND runtime_image={sql_value(IMAGE)} AND cache_revisions_json::jsonb='{{"{CACHE}":"{IMAGE_PINS[CACHE]}"}}'::jsonb;
  c.id:={key};
  c.precision:='FLUX.2 Klein FP8 + Qwen Image Edit 2511 FP8 Mixed';
  c.sort_order:=c.sort_order+1;
  c.qualification_json:={proof}; c.active:=0; c.created_at:=stamp; c.updated_at:=stamp;
  r.configuration_id:=c.id; r.id:='creative-'||c.id; r.evidence_json:=c.qualification_json;
  r.active:=0; r.validated_at:=stamp; r.updated_at:=stamp;
  IF {str(enable).lower()} THEN
    INSERT INTO model_configurations SELECT c.* ON CONFLICT (id) DO NOTHING;
    INSERT INTO model_runtime_qualifications SELECT r.* ON CONFLICT (configuration_id) DO NOTHING;
  END IF;
  IF NOT EXISTS (SELECT 1 FROM model_configurations m JOIN model_runtime_qualifications q ON m.id=q.configuration_id
      WHERE m.id={key} AND m.active={int(not enable)} AND q.active=m.active
       AND to_jsonb(m)-'created_at'-'updated_at'-'active'=to_jsonb(c)-'created_at'-'updated_at'-'active'
       AND to_jsonb(q)-'validated_at'-'updated_at'-'active'=to_jsonb(r)-'validated_at'-'updated_at'-'active')
  THEN RAISE EXCEPTION 'Unexpected Image placement or qualification'; END IF;
  UPDATE model_runtime_qualifications SET active={int(enable)},updated_at=stamp WHERE configuration_id={key};
  UPDATE model_configurations SET active={int(enable)},updated_at=stamp WHERE id={key};
END $gate$;
{"ROLLBACK" if dry else "COMMIT"};"""
