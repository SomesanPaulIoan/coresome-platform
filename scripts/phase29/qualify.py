"""Attended Phase 29 trials. No catalog, cache, account or access-policy changes."""
import argparse
import base64
import fcntl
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

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0,str(ROOT))
from coresome import creator_capabilities as caps
from coresome.included_resources import included_system_ram_gib, cpu_range
from scripts.phase25_3.eligibility import reason
from scripts.phase28.qualify import (AUDIT, KEY, CONTROL, ControlBridge, host_snapshot, miner_name,
                                     remote_script, verify_instance_host_key, wait_for)

TARGETS = {"rig1": (1, 2, 4), "rig2": (1, 2, 4, 5), "rig3": (1, 2, 4, 5), "rig4": (1, 2, 4, 5)}
PREFIX = "video29-"
PROMPTS = [
    ("villa","A slow dolly toward the glass terrace of a contemporary luxury villa. Pool reflections play gently on stone. Golden evening, stable architecture."),
    ("ambre","A glint travels across the gold cap of the single amber perfume bottle. Gentle push in, editorial lighting, still product."),
    ("alpine","Slow aerial glide over alpine peaks as sunrise catches the ridge, thin clouds drifting over the valley."),
    ("portrait","The same adult subject turns slightly to the window and smiles. Gentle breeze through dark hair, natural skin, steady lens."),
    ("caribbean","Camera floats above the clear lagoon, small waves roll onto the white beach under warm evening sun.")
]


def jobs(count, mode):
    if mode == "film":
        from scripts.phase29.film import programme
        return programme(count)
    if mode == "edit":
        tasks=[
            ("retake","frame.png","Camera turns gently toward the swimming pool, keeping the villa intact. Realistic sunlight and ripples."),
            ("dusk","frame.png","The same terrace changes from day into night in a rapid time lapse. Warm lights turn on indoors, blue dusk sky."),
            ("portrait","portrait.webp","The same adult subject looks over one shoulder, turns toward the camera and smiles in warm side light."),
            ("coast",None,"A tracking shot low over clear turquoise waves breaking on a white sandy beach in the warm midday sun.")]
        return [[dict(prompt=prompt,source=source,output=title+".mp4",target=[832,480,49],steps=12,seed=29300+i)
                 for i,(title,source,prompt) in enumerate(tasks)][i:i+count] for i in range(0,len(tasks),count)]
    if mode == "director":
        assert count == 1
        return [[dict(prompt=direction,source=source if part=="a" else f"{n:02}-a.mp4.png",
                      output=f"{n:02}-{part}.mp4",target=[832,480,121],steps=12,seed=29200+n*2+int(part=="b"))]
                for n,(source,direction) in enumerate((
                    ("drone.png","Wide aerial approach at golden hour, slow smooth forward drift, clear sky."),
                    ("entrance.png","A level tracking shot at the entrance. Approach the front door very slowly."),
                    ("night.png","Hold the dusk facade. Warm light glows through the windows. Water ripples gently.")),1)
                for part in "ab"]
    if mode == "duration":
        assert count == 1
        return [[dict(prompt=PROMPTS[0][1],source="villa.webp",output=f"villa-{sec}.mp4",
                      target=[512,288,sec*24+1],steps=8,seed=29000)] for sec in (5,10,15,20)]
    if mode == "post":
        assert count == 1
        return []
    length = 121 if mode == "long" else 49
    shots = [dict(prompt=prompt, source=source+".webp" if mode!="text" else None,
                  output=source+".mp4", target=[832,480,length], steps=12 if mode=="long" else 8,
                  seed=29000+i) for i,(source,prompt) in enumerate(PROMPTS if mode=="comparison" else PROMPTS[:count])]
    return [shots[i:i+count] for i in range(0,len(shots),count)]


def script_for(selected, payload, batches, limit):
    inputs = {k:base64.b64encode(v).decode() for k,v in payload.items()}
    text = (f"expected={selected!r}\npayload={inputs!r}\nbatches={batches!r}\nlimit={limit}\n"
            + (HERE/"probe.py").read_text())
    compile(text,"canary","exec")
    compile(payload["wan.py"],"wan.py","exec")
    return text


def reserve_cost(rows, rig, count, limit):
    # Independent rig ceilings permit concurrency without sharing an unlocked balance.
    # All four together stay below the prior $3.49676915 balance, even at $0.35/GPU-h.
    prior = [r for r in rows if r["name"].startswith(PREFIX+rig+"-")]
    assert all(r["stopped_at"] is not None for r in prior)
    used = sum(int(r["gpu_count"])*float(r["billable_seconds"]) for r in prior)
    maximum = {"rig1":5200, "rig2":11500, "rig3":11500, "rig4":4000}[rig]
    assert used+count*(limit+180) <= maximum, "Internal test ceiling"
    return used


def original_inputs(args):
    rig, count, mode = args.rig, args.count, args.mode
    files = {f.name:f.read_bytes() for f in [HERE/"wan.py", *(ROOT/"coresome"/("creator_"+k+".py")
             for k in ("media","coefficients","inference"))]}
    files["source.mp4"] = (ROOT/"docs/evidence/phase21-2/wan-a14b-managed.mp4").read_bytes()
    for source,_ in PROMPTS:
        files[source+".webp"] = (ROOT/"web/public/studio282"/(source+"-680.webp")).read_bytes()
    if mode=="edit":
        files["original.mp4"] = args.original.read_bytes()
        assert hashlib.sha256(files["original.mp4"]).hexdigest()=="7cd2776e6eb07136221931c97f3774c60cdcc5a3b9aa315a123cb376c9f6e16c"
    if mode=="director":
        assert rig=="rig1" and count==1
        files["creator_storyboard_cpu.py"] = (ROOT/"coresome/creator_storyboard_cpu.py").read_bytes()
        for name,digest in [
            ("drone.png","e8083af7d2d0e180967b1f9c88791b2469b0e7a45d1f6357ad6792ecbe0a6581"),
            ("entrance.png","7cfb2df2a4174432a5eb3c280133235bc46e18a824682caaa1c63966efa6f810"),
            ("night.png","2a6d7393bb7477c6769bc310cb6c887d391c10f4a37c83a5a318c3e64a2a204d")]:
            files[name]=(args.night.parent/name).read_bytes()
            assert hashlib.sha256(files[name]).hexdigest()==digest
    if mode=="film":
        assert (rig,count) in (("rig2",4),("rig3",5),("rig4",5))
        files["lucerne.webp"] = (ROOT/"web/public/studio282/lucerne-680.webp").read_bytes()
        files["night.png"] = args.night.read_bytes()
        assert hashlib.sha256(files["night.png"]).hexdigest()=="2a6d7393bb7477c6769bc310cb6c887d391c10f4a37c83a5a318c3e64a2a204d"
    return files


def run(args, bridge, tmp, campaign=None, *, coexistence=None):
    rig, count, mode = args.rig, args.count, args.mode
    # Three-card measurements are private performance probes only. Keep the
    # existing qualification matrix and all customer package sizes unchanged.
    assert count in TARGETS[rig] or (count==3 and rig in ("rig2","rig3","rig4") and campaign is not None
                                    and campaign.prefix=="video30profile-")
    batches = jobs(count, mode) if campaign is None else campaign.batches
    files = campaign.files if campaign is not None else original_inputs(args)
    def api(path, body=None, label=None):
        code, result = bridge.request("GET" if body is None else "POST","/api/v1/"+path,
                                      body=body,idempotency=label)
        if not 200 <= code < 300:
            raise RuntimeError(f"Scheduler {code} {result.get('error','')[:180]}")
        return result
    def inventory():
        view = api("overview")
        host = next(h for h in view["hosts"] if h["host_id"]==rig)
        return host, [g for g in view["gpus"] if g["host_id"]==rig], view["instances"]
    before = host_snapshot(rig,AUDIT)
    limit = {"post":180, "short":240, "text":240, "long":390, "comparison":360, "film":950, "duration":850, "director":1060, "edit":340}.get(mode)
    if campaign is None:
        used = reserve_cost(api("usage")["intervals"],rig,count,limit)
    else:
        limit = campaign.limit
        used = campaign.reserve(api("usage")["intervals"],rig,count,limit)
    host, boards, instances = inventory()
    assert not any(i["name"].startswith((PREFIX+rig+"-", "video297-"+rig+"-")) and i["status"]!="TERMINATED" for i in instances)
    # The ordinary qualification path requires an entirely idle host. A separate
    # one-board control also witnesses a stable, independent Ready allocation.
    def neighbors(selected=()):
        _, current, active = inventory()
        return coexistence(rig,current,active,api("usage")["intervals"],selected)
    if coexistence is not None:
        assert rig=="rig1" and count==1 and campaign is not None and campaign.mode=="coexist"
        witness = coexistence(rig,boards,instances,api("usage")["intervals"])
        assert len(witness)==1
        boards = [g for g in boards if g["uuid"] not in {row[0] for row in witness}]
    assert all(g["state"]=="MINING" and not g.get("instance_id") and not g.get("orphaned_local_claim") for g in boards)
    assert set(before["miners"]) == {miner_name(g["uuid"]) for g in boards}
    available = [g for g in boards if not reason(host,g) and g["commercial_qualified"]]
    if args.base4080:
        assert rig=="rig1" and count==1
        available = [g for g in available if g["model"].endswith("4080")]
    devices = sorted(available,key=lambda g:(g["model"].endswith("4080"),g["temperature_c"]))[:count]
    assert len(devices)==count, "Insufficient eligible devices. Leave thermal policy in control."
    selected = [g["uuid"] for g in devices]
    models = sorted(set(g["model"] for g in devices))
    assert len(set(selected))==count
    pins = dict([caps.WAN_CACHE]) if campaign is None else campaign.pins
    if campaign is None and mode=="director":
        from coresome import creator_storyboard_cpu
        pins["qwen3-0.6b"]=creator_storyboard_cpu.REVISION
    current = {e["cache_id"]:e["revision"] for e in host["model_cache"]["entries"] if e["state"]=="ready"}
    assert pins.items() <= current.items()
    storage = host["storage"]
    cpu = cpu_range(storage["free_vcpus"],len(storage["included_eligible_gpu_uuids"]),count)[1]
    memory = 1024*sum(included_system_ram_gib(rig,g["model"],g["vram_mb"],True) for g in devices)
    disk = count*storage["included_workspace_gib_per_gpu"]
    assert cpu and disk>=count*5 and storage["cpu_policy_version"]==2
    unaffected = {k:v for k,v in before["miners"].items() if k not in map(miner_name,selected)}
    digest = caps.WAN_IMAGE
    image = "100.106.202.56:9500/phase20/comfyui-remediated@"+digest
    label = (PREFIX if campaign is None else campaign.prefix)+rig+"-"+uuid.uuid4().hex[:12]
    local = digest if rig in ("rig1","rig2") else caps.CLASSIC_CREATIVE_IMAGE
    template = "comfyui-image" if campaign is not None and campaign.mode == "stills" else "comfyui-video"
    contract = dict(qualification_id=label, template_id=template,template_version="phase5s",
        image=image,registry_digest=digest,image_digest=local, gpu_count=count,
        gpu_model=models[0] if len(models)==1 else "__MIXED__",gpu_models=models,
        driver_min="580.178.04",driver_max_exclusive="581.0.0",cuda_version="12.8",
        allow_shared_pcie=True,allow_shared_iommu=True,require_same_numa=False,
        signature_required=True,sbom_required=True,cache_revisions=pins)
    key = tmp/"probe"
    subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(key)],check=True)
    body = {k:storage[k] for k in ("included_resources_effective_at","adaptive_cpu_effective_at","included_system_ram_effective_at")}
    body.update(owner="customer:"+label,name=label,preferred_host=rig,gpu_uuids=selected,gpu_count=count,
                image=image,vcpus=cpu,memory_mb=memory,storage_gb=disk,stop_mode="storage_only",
                same_model_only=len(models)==1,template_qualification=contract,
                ssh_public_key=key.with_suffix(".pub").read_text().strip(),model_cache_ids=list(pins))
    if pins:
        body.update(model_id=caps.WAN_SCOPE)
    if campaign is not None:
        body.update(model_id=campaign.scope)
        script = campaign.script(selected)
    else:
        script = script_for(selected,files,batches,limit)
    report = dict(rig=rig,count=count,mode=mode,models=models,cpu=cpu,ram_mib=memory,ssd_gib=disk,
                  gpu_seconds_before=used,manifest=digest,local=local,pins=pins,
                  devices=[hashlib.sha256(uid.encode()).hexdigest()[:16] for uid in selected],
                  input_sha256={k:hashlib.sha256(v).hexdigest() for k,v in files.items()},
                  probe_sha256=hashlib.sha256((HERE/"probe.py").read_bytes()).hexdigest())
    if campaign is not None:
        report.update(probe_sha256=campaign.digest, billing_group=campaign.prefix)
    def save():
        (args.output/"trial.json").write_text(json.dumps(report,indent=2)+"\n")
    save()
    def wait(path,target):
        def read():
            state = api(path)
            if state["status"]==target:
                return state
            if target=="READY" and state["status"] in ("INTERRUPTED","TERMINATED","FAILED"):
                raise RuntimeError("Provisioning stopped: "+str(state.get("status_reason"))[:180])
        return wait_for(read,timeout=320,interval=3,label=target)
    created = None
    try:
        if coexistence is not None:
            assert neighbors()==witness
        created = api("instances",body,label)
        path = "instances/"+created["id"]
        print(rig,count,"reserved",flush=True)
        ready = wait(path,"READY")
        assert {g["gpu_uuid"] for g in ready["gpus"]}==set(selected)
        assert host_snapshot(rig,AUDIT)["miners"]==unaffected
        if coexistence is not None:
            assert neighbors(selected)==witness
            report["neighbor_ready_during"]=True
        known = tmp/"hosts"
        verify_instance_host_key(key,ready,known)
        print(rig,count,"ready",flush=True)
        result = remote_script(key,ready,script,known,timeout=limit+65)
        media = result.pop("files")
        report.update(result)
        save()
        if campaign is not None:
            campaign.collect(args.output, result, media)
            return
        for name, receipt in result.get("films",{}).items():
            assert name in ("daylight-30.mp4","daylight-60.mp4","arrival-30.mp4","retaken.mp4","dusk-cut.mp4","detail-4x.mp4")
            raw = base64.b64decode(media.pop(name),validate=True)
            assert hashlib.sha256(raw).hexdigest()==receipt["sha256"]
            (args.output/name).write_bytes(raw)
        for batch in result["batches"]:
            for shot in batch["shots"]:
                if "sha256" in shot:
                    name = shot["output"]
                    assert name in {job["output"] for group in batches for job in group}
                    data = base64.b64decode(media[name],validate=True)
                    assert hashlib.sha256(data).hexdigest()==shot["sha256"]
                    (args.output/name).write_bytes(data)
        if mode=="film":
            assert len(result["films"])==2
        if mode=="post":
            assert len(result["films"])==1
        if mode=="edit":
            assert len(result["films"])==2
        if mode=="director":
            assert len(result["films"])==1 and result["storyboard"]
        assert len(media)==sum(map(len,batches)), "Review worker failures"
    finally:
        signal.signal(signal.SIGTERM,signal.SIG_IGN)
        signal.signal(signal.SIGINT,signal.SIG_IGN)
        if created is None:
            matches = [i for i in inventory()[2] if i["name"]==label]
            assert len(matches)<=1
            if matches:
                created = matches[0]
        if created:
            path = "instances/"+created["id"]
            if api(path)["status"]!="TERMINATED":
                api(path+"/terminate",{})
            closed = wait(path,"TERMINATED")
            assert closed["storage_state"]=="RELEASED"
            def restored():
                current = inventory()[1]
                return all(g["state"]=="MINING" and not g.get("instance_id") and not g.get("orphaned_local_claim")
                           for g in current if g["uuid"] in selected)
            wait_for(restored,timeout=180,interval=3,label="mining recovery")
            after = host_snapshot(rig,AUDIT)
            assert unaffected.items()<=after["miners"].items() and set(before["miners"])==set(after["miners"])
            usage = [i for i in api("usage")["intervals"] if i["instance_id"]==created["id"]]
            assert all(i["stopped_at"] for i in usage)
            if campaign is not None:
                report.update(intervals=[dict(started_at=x["started_at"],stopped_at=x["stopped_at"],
                    seconds=x["billable_seconds"],count=x["gpu_count"]) for x in usage])
            report.update(ready_seconds=sum(float(i["billable_seconds"]) for i in usage),closed_intervals=len(usage),
                          mining_restored=True,storage_released=True,unaffected_miners=len(unaffected),
                          adaptive_changes=sum(after["power_limits"][k]!=v for k,v in before["power_limits"].items()))
            save()
            if coexistence is not None:
                report["neighbor_unchanged"]=neighbors()==witness
                save()
                assert report["neighbor_unchanged"]
            print(rig,count,"released",round(report["ready_seconds"],2),flush=True)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig",choices=TARGETS)
    parser.add_argument("count",type=int)
    parser.add_argument("mode",choices=("post","short","text","long","comparison","film","duration","director","edit"))
    parser.add_argument("--night", type=Path)
    parser.add_argument("--original", type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--base4080",action="store_true")
    parser.add_argument("--attended-internal-trial",action="store_true",required=True)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions required")
    os.umask(0o077)
    args.output.mkdir(mode=0o700)
    def interrupt(*args):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    with (Path.home()/(".coresome-video29-"+args.rig+".lock")).open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        bridge = ControlBridge(KEY,CONTROL)
        try:
            with tempfile.TemporaryDirectory() as work:
                run(args,bridge,Path(work))
        finally:
            bridge.close()
