"""Grow only Rig 2's cache allowance in reviewed increments. Keep every existing entry and SSD reservation."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase28.qualify import AUDIT, KEY, CONTROL, ControlBridge, host_snapshot, request_ok, wait_for
from scripts.phase22 import release_wan_blackwell as rollout
from scripts.phase21_2.reserve_candidate import INSTALL, ssh_base
from scripts.phase3c.verify_model_cache_manifests import compare_manifest, fetch_upstream

GIB = 1024**3
CACHE = "flux2-klein-4b-fp8"
MANIFEST = ROOT / "models/cache" / (CACHE + ".json")
CONFIG = """
import json,os,stat,sys,tempfile
from pathlib import Path
cfg=Path('/etc/coresome-agent/config.json')
assert not cfg.is_symlink() and cfg.stat().st_uid==0 and stat.S_IMODE(cfg.stat().st_mode)==0o600
old=cfg.read_bytes()
obj=json.loads(old)
assert obj['host_id']=='rig2' and obj.get('model_cache_dir','/var/lib/coresome-model-cache')=='/var/lib/coresome-model-cache'
before,after=map(int,sys.argv[2:])
assert (before,after) in ((232,240),(240,260))
snap=cfg.with_name('config.before-image-studio-281'+('' if before==232 else '-generation'))
if sys.argv[1]=='apply':
    assert obj['model_cache_budget_gib']==before
    if not snap.exists():
        os.link(cfg,snap)
    assert not snap.is_symlink() and snap.read_bytes()==old
    obj['model_cache_budget_gib']=after
    new=(json.dumps(obj,indent=2)+'\\n').encode()
else:
    assert not snap.is_symlink() and obj==dict(json.loads(snap.read_bytes()),model_cache_budget_gib=after)
    new=snap.read_bytes()
with tempfile.NamedTemporaryFile(dir=cfg.parent) as tmp:
    tmp.write(new)
    tmp.flush()
    os.fchown(tmp.fileno(),cfg.stat().st_uid,cfg.stat().st_gid)
    os.fsync(tmp.fileno())
    target=cfg.with_name('config.image-studio-281.pending')
    assert cfg.read_bytes()==old
    os.link(tmp.name,target)
    os.replace(target,cfg)
    fd=os.open(cfg.parent,os.O_DIRECTORY)
    os.fsync(fd)
    os.close(fd)
assert cfg.read_bytes()==new
"""


def reviewed():
    data = json.loads(MANIFEST.read_bytes())
    upstream = {(f.get("repository", data["model_id"]), f.get("revision", data["revision"])) for f in data["files"]}
    assert data["cache_id"] == CACHE and data["total_bytes"] == 12451817860
    assert data["license"]["redistribution_allowed"] and data["license"]["spdx"] == "Apache-2.0"
    if compare_manifest(data, {k:fetch_upstream(*k) for k in sorted(upstream)}):
        raise RuntimeError("Checkpoint metadata differs from the reviewed manifest")
    return data


def run(sync, generation=False):
    data = reviewed()
    before, after = (240,260) if generation else (232,240)
    required=data["total_bytes"]
    if generation:
        from scripts.phase25_1.reserve_cache import upstream
        from coresome import creator_image_models as extra
        required=0
        for model, revision in extra.PINS.items():
            entry=json.loads((ROOT/"models/candidates"/(model+".json")).read_bytes())
            assert entry["revision"]==revision and entry["license"]["spdx"]=="Apache-2.0"
            assert entry["license"]["redistribution_allowed"] is True
            upstream(entry)
            required+=entry["total_bytes"]
        assert required==20396276500
    controller = ssh_base(KEY, "root", CONTROL)
    backup = rollout.verify_agent_backup(controller)
    bridge = ControlBridge(KEY, CONTROL)
    try:
        def idle(state):
            h, busy = rollout.status(bridge, "rig2")
            s = h["storage"]
            assert not busy and not s["cache_outstanding_bytes"] and h["operator_state"] == state
            assert h["agent_version"] == "0.4.67-cpu-rig2" and h["status"] == "ONLINE"
            assert min(s["remaining_uncommitted_bytes"],s["physical_available_bytes"]-s["mandatory_reserve_bytes"]) > 600*GIB
            return h["model_cache"]

        cache = idle("NORMAL")
        assert cache["budget_bytes"] in (before*GIB,after*GIB)
        assert cache["free_bytes"] + after*GIB - cache["budget_bytes"] > required
        miners = host_snapshot("rig2", AUDIT)
        assert len(miners["miners"]) == 5
        result = dict(backup=backup, before=cache["budget_bytes"], required=required, sync=False)
        if not sync:
            return result
        if cache["budget_bytes"] == before*GIB:
            def fence(state):
                request_ok(bridge, "POST", "/api/v1/hosts/rig2/operator-state",
                           body={"state":state,"reason":"Image Studio cache capacity verification"})
            def restart(size):
                subprocess.run(["sudo","-n","systemctl","restart","coresome-agent.service"],check=True,timeout=40)
                wait_for(lambda: idle("MAINTENANCE")["budget_bytes"] == size*GIB,
                         timeout=90, interval=3, label="verified cache budget heartbeat")
            fence("MAINTENANCE")
            safe = True
            try:
                assert idle("MAINTENANCE")["budget_bytes"] == before*GIB
                subprocess.run(["sudo","-n","python3","-c",CONFIG,"apply",str(before),str(after)],check=True)
                try:
                    restart(after)
                    assert miners["miners"] == host_snapshot("rig2", AUDIT)["miners"]
                except BaseException:
                    safe = False
                    subprocess.run(["sudo","-n","python3","-c",CONFIG,"restore",str(before),str(after)],check=True)
                    restart(before)
                    safe = True
                    raise
            finally:
                if safe:
                    fence("NORMAL")
        cache = idle("NORMAL")
        assert cache["free_bytes"] > required
        assert miners["miners"] == host_snapshot("rig2", AUDIT)["miners"]
        result.update(after=cache["budget_bytes"],uninterrupted=len(miners["miners"]))
        if generation:
            return dict(result, ready_for_generation_import=True)
        if any(e["cache_id"]==CACHE and e["state"]=="ready" and e["revision"]==data["revision"] for e in cache["entries"]):
            return dict(result, ready=True)
        for role in ("controller","agent"):
            cmd = ["python3","-c",INSTALL,role,CACHE,data["revision"]]
            call = subprocess.run(controller+[shlex.join(cmd)] if role=="controller" else ["sudo","-n",*cmd],
                                  input=MANIFEST.read_bytes(),capture_output=True,timeout=40)
            if call.returncode:
                raise RuntimeError("Verify the existing manifest on "+role)
            if role=="controller":
                token = call.stdout.decode().strip()
        scoped = ControlBridge(KEY, CONTROL, token_file=token)
        try:
            idle("NORMAL")
            request_ok(scoped,"POST","/api/v1/model-cache/hosts/rig2/sync",body={"cache_ids":[CACHE]})
        finally:
            scoped.close()
        return dict(result,sync=True,submitted_at=time.time())
    finally:
        bridge.close()


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sync",action="store_true")
    parser.add_argument("--generation", action="store_true")
    args=parser.parse_args()
    if not __debug__:
        parser.error("Verification is required")
    print(json.dumps(run(args.sync,args.generation),indent=2))
