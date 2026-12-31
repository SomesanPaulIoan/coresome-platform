"""Request only a pre-authorized, identical Wan cache manifest on idle Rig 4."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.phase25_1.reserve_cache import upstream, validate_manifest, ssh_base, request_ok
from scripts.phase29.qualify import ROOT, ControlBridge, KEY, CONTROL, caps
from scripts.phase22.deploy_docs import verify_backup

# This command only reads the installed manifest, backup receipt and credential *path*.
VERIFY = """
from pathlib import Path
import hashlib, json
cfg=json.loads(Path('/etc/coresome/config.json').read_bytes())
path=Path(cfg['model_cache_manifest_dir'])/'wan2.2-ti2v-5b.json'
assert not path.is_symlink()
token=Path(cfg['model_cache_token_file'])
assert token.parent==Path('/etc/coresome')
print(json.dumps([hashlib.sha256(path.read_bytes()).hexdigest(),str(token),
                  json.loads(Path('/var/lib/coresome/backup-status.json').read_bytes())]))
"""


def sync():
    key, revision = caps.WAN_CACHE
    raw = (ROOT/"models/cache"/(key+".json")).read_bytes()
    m = json.loads(raw)
    assert m["revision"]==revision and m["license"]["redistribution_allowed"] and m["license"]["spdx"]=="Apache-2.0"
    upstream(m)
    digest, token, backup = json.loads(subprocess.check_output(ssh_base(KEY,"root",CONTROL)+["python3 -"],
                                                               input=VERIFY.encode(),timeout=20))
    assert digest == hashlib.sha256(raw).hexdigest()
    proof = verify_backup(backup)
    bridge = ControlBridge(KEY,CONTROL)
    try:
        view = request_ok(bridge,"GET","/api/v1/overview")[1]
        host = next(h for h in view["hosts"] if h["host_id"]=="rig4")
        cache, storage = host["model_cache"], host["storage"]
        validate_manifest(m,budget_bytes=cache["budget_bytes"])
        assert host["status"]=="ONLINE" and host["scheduling_enabled"] and host["operator_state"]=="NORMAL"
        assert not any(i["host_id"]=="rig4" and i["status"] not in ("TERMINATED","FAILED") for i in view["instances"])
        item, = [e for e in cache["entries"] if e["cache_id"]==key]
        assert item["revision"]==revision and item["state"]=="missing" and not storage["cache_outstanding_bytes"]
        assert min(cache["free_bytes"],storage["remaining_uncommitted_bytes"],
                   storage["physical_available_bytes"]-storage["mandatory_reserve_bytes"]) > m["total_bytes"]
        assert all(g["state"]=="MINING" and not g.get("instance_id") for g in view["gpus"] if g["host_id"]=="rig4")
    finally:
        bridge.close()
    scoped = ControlBridge(KEY,CONTROL,token_file=token)
    try:
        request_ok(scoped,"POST","/api/v1/model-cache/hosts/rig4/sync",body={"cache_ids":[key]})
    finally:
        scoped.close()
    return dict(submitted=True,backup_at=proof["verified_at"],manifest=digest,total_bytes=m["total_bytes"])


if __name__=="__main__":
    if not __debug__ or sys.argv[1:]!=["--sync-existing"]:
        raise SystemExit("Use assertions and --sync-existing.")
    print(json.dumps(sync()))
