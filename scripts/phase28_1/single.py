"""Reconcile just the newly staged Rig 2 one-board placement with its physical probe."""
import fcntl
import json
import os
from pathlib import Path
import sys
import time
from scripts.phase28_1.release import ROOT, CONFIG, IMAGE_RELEASE, site, qa_policy
from scripts.phase28_1.catalog import build_rows, sql_value, psql, WAN_IMAGE, MODEL
from scripts.phase25_3.studio_audit import ReadOnlyCatalog
from commercial.config import load_config


def change(value):
    scope, _, proof = build_rows(ROOT, "rig2")
    if type(value) is not int or value not in (0,1) or scope!="mc-image281-rig2-4090-1g":
        raise RuntimeError("Unexpected catalog scope")
    return f"""
    BEGIN; SET LOCAL lock_timeout='3s';
    DO $guard$ BEGIN
    UPDATE model_runtime_qualifications AS r SET require_same_numa={value},updated_at={int(time.time())}
    FROM model_configurations c
    WHERE c.id={sql_value(scope)} AND c.id=r.configuration_id AND c.active=1 AND r.active=1
      AND c.host_id='rig2' AND r.host_id='rig2' AND c.model_id={sql_value(MODEL)}
      AND c.gpu_count=1 AND r.gpu_count=1 AND c.gpu_model=r.gpu_model AND c.gpu_model='NVIDIA GeForce RTX 4090'
      AND c.qualification_json={sql_value(proof)} AND r.evidence_json=c.qualification_json
      AND r.registry_digest={sql_value(WAN_IMAGE)} AND r.image_digest=r.registry_digest
      AND r.require_same_numa={1-value} AND r.template_id='comfyui-image';
    IF NOT FOUND THEN RAISE EXCEPTION 'Staged QA row did not match'; END IF;
    END $guard$; COMMIT;
    """


def verify(catalog,identity):
    overview=catalog._overview()
    if any(g.get("instance_id") or g.get("orphaned_local_claim") or g["state"]!="MINING"
           for g in overview["gpus"] if g["host_id"]=="rig2"):
        raise RuntimeError("Wait for Rig 2 to be idle")
    data=catalog._public_models(overview,catalog._build_offers(overview),studio_user=identity)
    return [r for m in data["models"] if m["id"]==MODEL for r in m["configurations"]
            if r["configuration_id"]=="mc-image281-rig2-4090-1g"]


def apply():
    backup=site.verify_backup()
    config=load_config(CONFIG)
    gate=config["image_studio"]
    ids=qa_policy()["allow_account_ids"]
    if gate["release"]!=IMAGE_RELEASE or gate["temporary"]!=ids or gate["expires"]<=time.time():
        raise RuntimeError("Outside QA window")
    catalog=ReadOnlyCatalog(config)
    if verify(catalog,ids[0]):
        raise RuntimeError("Placement already visible")
    psql(change(0))
    try:
        row,=verify(catalog,ids[0])
        if not (row["available"] and len(row["image_workspace"]["models"])==4 and not verify(catalog,None)):
            raise RuntimeError("Check signed editor eligibility")
    except BaseException:
        psql(change(1))
        raise
    print(json.dumps(dict(host="rig2",gpu=row["gpu_model"],count=1,before=1,after=0,
                          backup=backup,eligible=True,public=False,restarts=0),indent=2))


if __name__=="__main__":
    if os.geteuid() or ROOT.parent!=Path("/root") or sys.argv[1:]!=["--reconcile-staged-single"]:
        raise SystemExit("Use the approved deployment host")
    os.environ["CORESOME_DATABASE_URL_FILE"]="/etc/coresome-commercial/postgres.dsn"
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        apply()
