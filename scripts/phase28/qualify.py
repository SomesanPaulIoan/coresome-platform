"""Attended Phase 28 canary. Use only a signed, scheduler-owned internal test instance."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.cpu_capacity.qualify import KEY, AUDIT, CONTROL, ControlBridge, host_snapshot, miner_name, remote_script, verify_instance_host_key
from coresome import creator_capabilities as caps, image_studio as studio
from coresome.included_resources import included_system_ram_gib
from tools.live_qualification import request_ok, wait_for

CASES = {"4080": ("rig1","RTX 4080"), "4080s": ("rig1","RTX 4080 SUPER"),
         "5080": ("rig3","RTX 5080"), "4090": ("rig2","RTX 4090"), "5080b": ("rig4","RTX 5080")}


def exercise(args, bridge, tmp):
    rig, gpu = CASES[args.profile]
    prefix = "image281-" if args.phase281 else "image28-"
    models = [studio.SDXL] if rig=="rig2" and not args.phase281 else [studio.FLUX,studio.SDXL]
    pins = dict(studio.PINS[m] for m in models)
    if args.quality=="resolve":
        from coresome import creator_subject as subject
        assert args.phase281
        pins[subject.CACHE]=subject.REVISION
    if args.quality=="models":
        from coresome import creator_image_models as extra
        assert args.phase281 and rig in ("rig2","rig3","rig4")
        pins.update(extra.PINS)
    digest = caps.WAN_IMAGE
    image_id = digest if rig in ("rig1","rig2") else caps.CLASSIC_CREATIVE_IMAGE
    def api(route, method="GET", **kw):
        return request_ok(bridge,method,"/api/v1/"+route, **kw)[1]
    def inventory():
        view = api("overview")
        h = next(v for v in view["hosts"] if v["host_id"]==rig)
        return h,[g for g in view["gpus"] if g["host_id"]==rig]
    h,boards = inventory()
    storage=h["storage"]
    assert h["status"]=="ONLINE" and h["operator_state"]=="NORMAL" and h["scheduling_enabled"]
    def inspection_holds(devices):
        # A board fenced for physical inspection stays untouched. A change to
        # its identity, isolation state, cap or claim is a reconciliation error.
        return {g["uuid"]:g["thermal"]["cap"] for g in devices
                if g["state"]=="AVAILABLE" and (g.get("thermal") or {}).get("blocked") is True
                and g["thermal"].get("isolate") is True and g["thermal"].get("status")=="inspection"}
    held=inspection_holds(boards)
    def reconciled(devices):
        return inspection_holds(devices)==held and all(
            (g["state"]=="MINING" or g["uuid"] in held)
            and not g.get("instance_id") and not g.get("orphaned_local_claim") for g in devices)
    assert reconciled(boards) and len(held)<=1
    assert storage["cpu_policy_version"]==2 and storage["included_workspace_gib_per_gpu"]>=5
    current = {e["cache_id"]:e["revision"] for e in h["model_cache"]["entries"] if e["state"]=="ready"}
    assert pins.items() <= current.items()
    eligible=[g for g in boards if g["model"]=="NVIDIA GeForce "+gpu and g["commercial_qualified"]
              and not (g.get("thermal") or {}).get("blocked") and g["uuid"] in storage["included_eligible_gpu_uuids"]]
    selected=min(eligible,key=lambda g:g["temperature_c"])
    uid=selected["uuid"]
    before=host_snapshot(rig,AUDIT)
    unaffected={k:v for k,v in before["miners"].items() if k!=miner_name(uid)}
    assert uid not in held and set(before["miners"])=={miner_name(g["uuid"]) for g in boards if g["uuid"] not in held}
    assert len(unaffected)==len(boards)-len(held)-1
    previous=[r for r in api("usage")["intervals"] if r["name"].startswith(prefix)]
    if args.phase281:
        # Count provisioning too. Reserve each attended canary's full timeout,
        # even if no billable interval has been opened yet. Never share a rig.
        live=[i for i in api("overview")["instances"] if i["status"] not in ("TERMINATED","FAILED")]
        trials=[i for i in live if i["name"].startswith(prefix)]
        assert all(i["host_id"]!=rig for i in live)
        assert len({i["host_id"] for i in trials})==len(trials)
        active={i["id"] for i in trials}
        assert all(r["stopped_at"] is not None or r["instance_id"] in active for r in previous)
        assert all(float(r["billable_seconds"])<900 for r in previous if r["stopped_at"] is None)
        closed=sum(float(r["billable_seconds"]) for r in previous if r["stopped_at"] is not None)
        # Include browser Ready intervals in a conservative $1 equivalent
        # ceiling for 28.1, below the reconciled $3.80315650 allowance.
        # All five placements have signed rates at or below $0.35/hour.
        assert (closed+900*(1+len(trials)))*.35/3600 <= 1.0
    else:
        assert not any(r["stopped_at"] is None for r in previous)
        assert sum(float(r["billable_seconds"]) for r in previous)+900 <= 7200
    key=tmp/"probe"
    subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(key)],check=True)
    label=prefix+uuid.uuid4().hex[:12]
    image="100.106.202.56:9500/phase20/comfyui-remediated@"+digest
    contract=dict(qualification_id="image-studio-"+label,template_id="comfyui-image",template_version="phase5s",
                  image=image,registry_digest=digest,image_digest=image_id,gpu_count=1,gpu_model=selected["model"],
                  gpu_models=[selected["model"]],driver_min="580.178.04",driver_max_exclusive="581.0.0",
                  cuda_version="12.8",allow_shared_pcie=True,allow_shared_iommu=True,require_same_numa=False,
                  signature_required=True,sbom_required=True,cache_revisions=pins)
    cpu=storage["included_vcpus_per_gpu"]
    if args.minimum_cpu:
        from coresome.included_resources import CPU_FLOOR
        assert args.phase281 and cpu>=CPU_FLOOR and storage["cpu_policy_version"]==2
        cpu=CPU_FLOOR
        contract["min_vcpus"]=cpu
    ram=included_system_ram_gib(rig,selected["model"],selected["vram_mb"],True)
    disk=storage["included_workspace_gib_per_gpu"]
    body={k:storage[k] for k in ("included_resources_effective_at","adaptive_cpu_effective_at","included_system_ram_effective_at")}
    body.update(owner="customer:"+label,name=label,preferred_host=rig,gpu_uuids=[uid],gpu_count=1,image=image,
                vcpus=cpu,memory_mb=ram*1024,storage_gb=disk,stop_mode="storage_only",same_model_only=True,
                template_qualification=contract,ssh_public_key=key.with_suffix(".pub").read_text().strip(),
                model_id="comfyui-image-"+models[0],model_cache_ids=list(pins))
    helpers={p.name:p.read_text() for p in (ROOT/"coresome").glob("creator_*.py")}
    for name in ("application_server.py","image_studio.py"):
        helpers[name]=(ROOT/"coresome"/name).read_text()
    probe=Path(__file__).with_name("quality_probe.py" if args.quality and args.quality!="repair" else "probe.py")
    corpus=json.loads(probe.with_name("corpus.json").read_text())
    archive=""
    if args.quality in ("enhance","matrix"):
        raw=args.source.read_bytes()
        assert hashlib.sha256(raw).hexdigest()=="82cae86c1b10302ceca31350fa758a71084245a23c81fad26d7f83bd72087fc4"
        archive=base64.b64encode(raw).decode()
    if args.quality=="repair":
        assert args.phase281
        raw=args.source.read_bytes()
        assert hashlib.sha256(raw).hexdigest()=="7a4e674ac44f543e4c7b130f6ea7f39afa9479ae77af166379d14a735d9ff894"
        archive=base64.b64encode(raw).decode()
    if args.quality=="resolve":
        folder=ROOT/"scripts/phase28_1"
        helpers["physical.py"]=(folder/"physical.py").read_text()
        archive={}
        for name,(file,sha) in json.loads((folder/"inputs.json").read_bytes()).items():
            data=(args.source/file).read_bytes()
            assert hashlib.sha256(data).hexdigest()==sha
            archive[name]=base64.b64encode(data).decode()
    if args.quality in ("corpus","framing"):
        assert models[0]==studio.FLUX
    script=(f"expected={uid!r}\nmodels={models!r}\nhelpers={helpers!r}\n"
            f"mode={args.quality!r}\nboard={gpu!r}\ncorpus={corpus!r}\narchive={archive!r}\n"+probe.read_text())
    compile(script,"probe","exec")
    report=dict(rig=rig,gpu=gpu,cores=cpu,ram_gib=ram,ssd_gib=disk,registry_digest=digest,local_image=image_id,
                caches=pins,probe_sha256=hashlib.sha256(probe.read_bytes()).hexdigest(),
                helper_sha256=hashlib.sha256(helpers["image_studio.py"].encode()).hexdigest())
    report.update(driver=selected["driver_version"],vram_mib=selected["vram_mb"],
                  cuda=contract["cuda_version"],cpu_policy_version=storage["cpu_policy_version"],
                  runtime_sha256={k:hashlib.sha256(v.encode()).hexdigest() for k,v in helpers.items()})
    report.update(isolated_siblings=len(held),device_alias=hashlib.sha256(uid.encode()).hexdigest()[:16])
    def save():
        (args.output/"report.json").write_text(json.dumps(report,indent=2)+"\n")
    save()
    created=api("instances","POST",body=body,idempotency=label)
    ident=created["id"]
    path="instances/"+ident
    def wait(status):
        def check():
            row=api(path)
            if row["status"]==status:
                return row
            if row["status"] in ("INTERRUPTED","TERMINATED","FAILED") and status=="READY":
                raise RuntimeError("Provisioning stopped: "+str(row.get("status_reason")))
        return wait_for(check,timeout=320,interval=3,label=status)
    try:
        print("Reserved",gpu,flush=True)
        ready=wait("READY")
        assert host_snapshot(rig,AUDIT)["miners"]==unaffected
        known=tmp/"hosts"
        verify_instance_host_key(key,ready,known)
        print("Ready, exact unaffected miners",len(unaffected),flush=True)
        result=remote_script(key,ready,script,known,timeout=650)
        images=result.pop("images")
        report.update(result)
        save()
        for row in result["runs"]:
            if row["state"]=="complete":
                raw=base64.b64decode(images[row["label"]],validate=True)
                assert hashlib.sha256(raw).hexdigest()==row["sha256"]
                (args.output/(row["label"]+".png")).write_bytes(raw)
                if row.get("overview_sha256"):
                    raw=base64.b64decode(images[row["label"]+"-overview"],validate=True)
                    assert hashlib.sha256(raw).hexdigest()==row["overview_sha256"]
                    (args.output/(row["label"]+"-overview.png")).write_bytes(raw)
        print("Completed",len(images),"images",flush=True)
    finally:
        if api(path)["status"]!="TERMINATED":
            api(path+"/terminate","POST",body={})
        closed=wait("TERMINATED")
        assert closed["storage_state"]=="RELEASED"
        def restored():
            host,devices=inventory()
            return reconciled(devices)
        wait_for(restored,timeout=180,interval=4,label="Mining recovery")
        after=host_snapshot(rig,AUDIT)
        assert unaffected.items()<=after["miners"].items() and set(before["miners"])==set(after["miners"])
        intervals=[i for i in api("usage")["intervals"] if i["instance_id"]==ident]
        assert all(i["stopped_at"] for i in intervals)
        report.update(ready_seconds=sum(float(i["billable_seconds"]) for i in intervals),intervals_closed=len(intervals),
                      unaffected_miners=len(unaffected),mining_restored=True,storage_released=True,
                      adaptive_changes=sum(after["power_limits"][k]!=v for k,v in before["power_limits"].items()))
        save()
        print("Recovered",gpu,report["ready_seconds"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile",choices=CASES)
    parser.add_argument("output",type=Path)
    parser.add_argument("--attended-internal-trial",action="store_true",required=True)
    parser.add_argument("--quality",choices=("native","enhance","corpus","framing","matrix","resolve","models","repair"))
    parser.add_argument("--phase281",action="store_true",help="Use the new dual-cache 4090 profile and audited 28.1 allowance")
    parser.add_argument("--source",type=Path)
    parser.add_argument("--minimum-cpu",action="store_true",help="Exercise the allocator’s guaranteed floor")
    args=parser.parse_args()
    if not __debug__:
        parser.error("Assertions are required")
    os.umask(0o077)
    args.output.mkdir(mode=0o700)
    def interrupt(*args):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    bridge=ControlBridge(KEY,CONTROL)
    try:
        with tempfile.TemporaryDirectory() as d:
            exercise(args,bridge,Path(d))
    finally:
        bridge.close()
