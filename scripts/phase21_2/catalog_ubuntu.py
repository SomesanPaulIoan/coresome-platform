"""Replace the legacy Ubuntu image after full-host CUDA acceptance."""

import json
import re

from scripts.phase16.deploy_deployment_experience import psql
from scripts.phase20_1.deploy_creative_scopes import public_json, sql_value

DIGEST = "sha256:4eec69c82c87a59616ad8868d12c6438eae76fb4d37512091654e0d4e537cdf2"
CLASSIC_ID = "sha256:8ee60ffda89874f8688b0100a99e49ebdbf81a44896dae46c383da89e28057c2"
OLD_DIGEST = "sha256:221446466acb3e403bc0b08b102a93840cb2880b57d91f81035141e340927c17"
OLD_CLASSIC = "sha256:d89109e1afa996291e4279b46cef9ce549c271ce8a1e24bb7b734b1b064e10ac"
NEW_IMAGE = "100.106.202.56:9500/coresome/cuda-ubuntu@" + DIGEST
OLD_IMAGE = "100.106.202.56:9500/phase5s/cuda-ubuntu@" + OLD_DIGEST
SCOPES = {
    "rig1": ({"NVIDIA GeForce RTX 4080", "NVIDIA GeForce RTX 4080 SUPER"}, 4, DIGEST),
    "rig2": ({"NVIDIA GeForce RTX 4090"}, 5, DIGEST),
    "rig3": ({"NVIDIA GeForce RTX 5080"}, 6, CLASSIC_ID),
    "rig4": ({"NVIDIA GeForce RTX 5080"}, 5, CLASSIC_ID),
}


def verify_evidence(source):
    evidence = source / "docs/evidence/phase21-2"
    assessment = json.loads((evidence / "ubuntu-image-assessment.json").read_bytes())
    if assessment["image_id"] != DIGEST or assessment["blocked"] or assessment["disposition"] == "blocked":
        raise RuntimeError("The replacement Ubuntu image failed its current publication scan.")
    for rig, (models, count, local_id) in SCOPES.items():
        result = json.loads((evidence / f"ubuntu-full-{rig}.json").read_bytes())
        if not (
            result["rig"] == rig and result["gpu_count"] == count and set(result["gpu_models"]) == models
            and result["registry_digest"] == DIGEST and result["image_id"] == local_id
            and result["terminated"] and result["power_limits_unchanged"]
        ):
            raise RuntimeError(f"The replacement Ubuntu image lacks maximum-count acceptance on {rig}.")


def activate(enabled):
    expected, target, image = (OLD_DIGEST, DIGEST, NEW_IMAGE) if enabled else (DIGEST, OLD_DIGEST, OLD_IMAGE)
    classic = CLASSIC_ID if enabled else OLD_CLASSIC
    q = sql_value
    template_image_id = q(target) if enabled else "NULL"
    psql(f"""
        BEGIN;
        DO $change$ DECLARE changed integer; BEGIN
            UPDATE templates SET image={q(image)}, registry_digest={q(target)}, image_digest={template_image_id},
                updated_at=EXTRACT(EPOCH FROM NOW())
            WHERE id='ubuntu-cuda' AND active=1 AND registry_digest={q(expected)}
              AND commercial_supply_chain_qualified=1;
            IF NOT FOUND THEN RAISE EXCEPTION 'Expected Ubuntu catalog baseline missing'; END IF;
            UPDATE template_qualifications SET registry_digest={q(target)},
                image_digest=CASE WHEN host_id IN ('rig3','rig4') THEN {q(classic)} ELSE {q(target)} END,
                updated_at=EXTRACT(EPOCH FROM NOW())
            WHERE template_id='ubuntu-cuda' AND active=1 AND registry_digest={q(expected)}
              AND signature_required=1 AND sbom_required=1 AND require_same_numa=0
              AND (
                (host_id='rig1' AND gpu_model='NVIDIA GeForce RTX 4080' AND min_gpu_count=1 AND max_gpu_count=1) OR
                (host_id='rig1' AND gpu_model='NVIDIA GeForce RTX 4080 SUPER' AND min_gpu_count=1 AND max_gpu_count=3) OR
                (host_id='rig1' AND gpu_model='__MIXED__' AND min_gpu_count=1 AND max_gpu_count=4) OR
                (host_id='rig2' AND gpu_model='NVIDIA GeForce RTX 4090' AND min_gpu_count=1 AND max_gpu_count=5) OR
                (host_id='rig3' AND gpu_model='NVIDIA GeForce RTX 5080' AND min_gpu_count=1 AND max_gpu_count=6) OR
                (host_id='rig4' AND gpu_model='NVIDIA GeForce RTX 5080' AND min_gpu_count=1 AND max_gpu_count=5)
              );
            GET DIAGNOSTICS changed = ROW_COUNT;
            IF changed <> 6 THEN RAISE EXCEPTION 'Expected six exact Ubuntu qualification rules'; END IF;
        END $change$;
        COMMIT;
    """)


def verify_quote():
    offers = {item["id"]: item for item in public_json("offers")["offers"]}
    host_offers = dict(row.split("|") for row in psql(
        "SELECT host_id,public_id FROM offers WHERE active=1 ORDER BY host_id;"
    ).splitlines())
    results = []
    for rig, (_, count, _) in SCOPES.items():
        offer = offers[host_offers[rig]]
        quote = public_json("pricing/quote", offer_id=offer["id"], template_id="ubuntu-cuda", gpu_count=count)
        if quote["configuration"]["gpu_count"] != count or not re.fullmatch(r"[a-f0-9]{64}", quote["quote_signature"]):
            raise RuntimeError("The replacement Ubuntu maximum-count quote was not accepted.")
        results.append({"gpu_model": offer["model"], "location": offer["location"], "gpu_count": count, "signed_quote": True})
    return {"registry_digest": DIGEST, "tested_live_maximum_quotes": results}
