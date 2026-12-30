"""Isolated signed-image canaries via the production scheduler, never a customer wallet."""
import argparse
import concurrent.futures
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from tools.live_qualification import ControlBridge, host_snapshot, miner_name, remote_script, verify_instance_host_key
from coresome.included_resources import included_system_ram_gib

KEY = Path.home()/".ssh/pcg-hostinger-edge-ed25519"
AUDIT = Path.home()/".ssh/pcg-rig-audit-ed25519"
CONTROL = "100.119.169.43"
PROBE = Path(__file__).with_name("probe.py").read_text()
SQL = """
SELECT json_agg(json_build_object('host_id',q.host_id,'qualification_id',q.id,'template_id',q.template_id,
  'template_version',q.template_version,'cuda_version',q.cuda_version,'image',t.image,
  'registry_digest',q.registry_digest,'image_digest',q.image_digest,
  'signature_required',q.signature_required=1,'sbom_required',q.sbom_required=1,
  'gpu_model',q.gpu_model,'driver_min',q.driver_min,'driver_max_exclusive',q.driver_max_exclusive,
  'allow_shared_pcie',q.allow_shared_pcie=1,'allow_shared_iommu',q.allow_shared_iommu=1,
  'min_vcpus',q.min_vcpus,'min_memory_mb',q.min_memory_mb,'min_storage_bytes',q.min_storage_bytes,
  'require_same_numa',q.require_same_numa=1,'min_gpu_count',q.min_gpu_count,'max_gpu_count',q.max_gpu_count))
FROM template_qualifications q JOIN templates t ON t.id=q.template_id
WHERE q.template_id IN ('ubuntu-cuda', 'pytorch-cuda') AND q.active=1 AND t.active=1 AND q.signature_required=1
AND q.sbom_required=1 AND q.qualification_state='production-qualified';
"""


def contracts():
    return json.loads(subprocess.check_output(["ssh","-oBatchMode=yes","-oStrictHostKeyChecking=yes",
        "-i",str(KEY),"root@"+CONTROL,"docker exec -i coresome-postgres psql -XAt -U postgres -d coresome_commercial"],
        text=True, input=SQL, timeout=30))


def perform(args, bridge, tmp):
    rig = args.rig
    run = "cpu-qa-" + uuid.uuid4().hex[:12]
    owned = {}
    report = {"run":run,"host":rig,"template":args.template,"observations":[],"cleanup":{}}
    def save():
        args.output.write_text(json.dumps(report,indent=2)+"\n")
    def api(path, body=None, key=None):
        status, response = bridge.request("GET" if body is None else "POST", "/api/v1/"+path,
                                          body=body, idempotency=key)
        if not 200 <= status < 300:
            reason = str(response.get("error",""))[:160] if isinstance(response,dict) else ""
            raise RuntimeError(f"Scheduler {status} {path}: {reason}")
        return response
    def host(view):
        return next(v for v in view["hosts"] if v["host_id"]==rig)
    def wait(i, target, verb=None):
        if verb:
            api("instances/"+i+"/"+verb,{})
        end = time.monotonic()+420
        while time.monotonic()<end:
            row = api("instances/"+i)
            if row["status"]==target:
                return row
            if target!="TERMINATED" and row["status"] in ("INTERRUPTED","TERMINATED","FAILED"):
                raise RuntimeError(f"{i} failed while awaiting {target}: {row.get('status_reason')}")
            time.sleep(3)
        raise TimeoutError(f"{i} did not reach {target}")
    def usage(i,total,opened):
        intervals = [x for x in api("usage")["intervals"] if x["instance_id"]==i]
        assert len(intervals)==total and sum(x["stopped_at"] is None for x in intervals)==opened
    def probe(i, item):
        key, selected, cpu, ram = owned[i]
        known = key.with_suffix(".hosts")
        verify_instance_host_key(key, item, known)
        script = f"PYTORCH = {args.template == 'pytorch-cuda'}\n" + PROBE
        result = remote_script(key,item,script,known,timeout=120)
        assert sorted(result.pop("ids"))==sorted(selected)
        assert result["cpu"]==cpu and result["ram"]==ram*1024**2
        return dict(result, exact_uuid_set=True, gpus=len(selected), ssd_gib=item["storage_bytes"]//1024**3)
    rules = [r for r in contracts() if r["template_id"] == args.template]
    baseline = host_snapshot(rig,AUDIT)
    initial = api("overview")
    initial_host = host(initial)
    assert initial_host["storage"]["cpu_policy_version"] == 2 and initial_host["operator_state"]=="NORMAL"
    boards = [g for g in initial["gpus"] if g["host_id"]==rig]
    assert len(boards)==len(baseline["miners"]) and all(g["state"]=="MINING" and not g["instance_id"] for g in boards)
    initial_ids = set(initial_host["storage"]["included_eligible_gpu_uuids"])
    assert len(initial_ids)>=sum(n for n, cpu in args.groups)
    selected_all = []
    save()
    try:
        for index,(count, cpu) in enumerate(args.groups):
            # Filesystem sampling intentionally pauses under the lifecycle
            # lock. Never reuse yesterday's or an intervening stale SSD quote.
            end = time.monotonic()+480
            while time.monotonic()<end:
                view = api("overview")
                storage = host(view)["storage"]
                if storage["included_workspace_gib_per_gpu"]>=5:
                    break
                time.sleep(4)
            else:
                raise TimeoutError("Awaiting a fresh reservable workspace share")
            pool = [g for g in view["gpus"] if g["host_id"]==rig and g["state"]=="MINING" and
                    g["uuid"] in storage["included_eligible_gpu_uuids"] and not g["instance_id"]]
            devices = sorted(pool, key=lambda g: (g["temperature_c"],g["uuid"]))[:count]
            assert len(devices)==count
            selected = [g["uuid"] for g in devices]
            assert not set(selected).intersection(selected_all)
            models = sorted(set(g["model"] for g in devices))
            model = models[0] if len(models)==1 else "__MIXED__"
            rule, = [r for r in rules if r["host_id"]==rig and r["gpu_model"]==model and
                     r["min_gpu_count"]<=count<=r["max_gpu_count"]]
            contract = dict(rule, gpu_models=models, gpu_count=count)
            ram = sum(included_system_ram_gib(rig, g["model"], g["vram_mb"], True) for g in devices)*1024
            disk = count*storage["included_workspace_gib_per_gpu"]
            assert cpu>=rule["min_vcpus"] and ram>=rule["min_memory_mb"] and disk*1024**3>=rule["min_storage_bytes"]
            key = tmp/str(index)
            subprocess.run(["ssh-keygen","-q","-t","ed25519","-N","","-f",str(key)],check=True)
            label = f"{run}-{index}"
            body = {k:storage[k] for k in ("included_resources_effective_at","adaptive_cpu_effective_at",
                                         "included_system_ram_effective_at")}
            body.update(owner="customer:"+label, name=label, preferred_host=rig, gpu_uuids=selected, gpu_count=count,
                        ssh_public_key=key.with_suffix(".pub").read_text().strip(), image=rule["image"],
                        vcpus=cpu, memory_mb=ram, storage_gb=disk, stop_mode="storage_only",
                        template_qualification=contract, same_model_only=len(models)==1)
            while True:
                try:
                    i = api("instances",body,label+"-"+str(body["storage_gb"]))["id"]
                    break
                except RuntimeError as err:
                    if not (str(err).startswith("Scheduler 409 instances:") and
                            ("SSD capacity changed" in str(err) or "insufficient SSD capacity" in str(err))):
                        raise
                    while time.monotonic()<end:
                        time.sleep(4)
                        storage = host(api("overview"))["storage"]
                        if (storage["included_workspace_gib_per_gpu"]>=5 and
                              set(selected).issubset(storage["included_eligible_gpu_uuids"])):
                            disk = count*storage["included_workspace_gib_per_gpu"]
                            body.update(storage_gb=disk)
                            break
                    else:
                        raise
            owned[i]=(key,selected,cpu,ram)
            selected_all.extend(selected)
            report["cleanup"][i]="pending"
            save()
            print(rig,index,"reserved",count,"GPU",cpu,"vCPU",disk,"GiB",flush=True)
            usage(i,0,0)
        ready = {i:wait(i,"READY") for i in owned}
        print(rig,len(ready),"independent READY allocations",flush=True)
        for i in ready:
            usage(i,1,1)
        state = host(api("overview"))["storage"]
        assert state["reserved_vcpus"]==sum(x[2] for x in owned.values())
        untouched = {k:v for k,v in baseline["miners"].items() if k not in map(miner_name,selected_all)}
        during = host_snapshot(rig,AUDIT)
        assert during["miners"]==untouched
        for uid, power in baseline["power_limits"].items():
            if uid not in selected_all:
                assert during["power_limits"][uid]==power
        report.update(simultaneous_sessions=len(ready), untouched_miners=len(untouched), unrelated_unchanged=True,
                      reserved_vcpus=state["reserved_vcpus"],remaining_vcpus=state["free_vcpus"])
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(ready)) as executor:
            probes = [executor.submit(probe,i,row) for i,row in ready.items()]
            report["observations"] = [future.result() for future in probes]
        save()
        if args.restart:
            i = next(iter(ready))
            stopped = wait(i,"STOPPED","stop")
            assert stopped["storage_state"]=="RETAINED"
            usage(i,1,0)
            end=time.monotonic()+150
            while time.monotonic()<end:
                if set(owned[i][1]).issubset(host(api("overview"))["storage"]["included_eligible_gpu_uuids"]):
                    break
                time.sleep(4)
            started = wait(i,"READY","start")
            result = probe(i, started)
            assert result["retained"] and started["storage_bytes"]==ready[i]["storage_bytes"]
            usage(i,2,1)
            report["restart"] = result
            save()
    finally:
        problems = []
        for i in owned:
            try:
                current = api("instances/"+i)
                if current["status"]!="TERMINATED":
                    current = wait(i,"TERMINATED","terminate")
                assert current["storage_state"]=="RELEASED"
                report["cleanup"][i]="released"
                if report["observations"]:
                    usage(i,2 if "restart" in report and i==next(iter(owned)) else 1,0)
            except Exception as exc:
                problems.append((i,str(exc)[:155]))
            save()
        if problems:
            raise RuntimeError(problems)
        end=time.monotonic()+180
        while time.monotonic()<end:
            view = api("overview")
            current = host(view)["storage"]
            if (set(selected_all).issubset(current["included_eligible_gpu_uuids"]) and not current["reserved_vcpus"]
                    and all(g["state"]=="MINING" for g in view["gpus"] if g["host_id"]==rig)):
                break
            time.sleep(5)
        else:
            raise RuntimeError("Review restored eligibility")
        after=host_snapshot(rig,AUDIT)
        assert all(after["miners"].get(k)==v for k,v in baseline["miners"].items()
                   if k not in map(miner_name,selected_all))
        report.update(restored_gpus=len(current["included_eligible_gpu_uuids"]),all_intervals_closed=bool(report["observations"]))
        save()
        print(rig,"restored",report["restored_gpus"],flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig")
    parser.add_argument("groups",nargs="+",type=lambda s:tuple(map(int,s.split("x"))),help="GPU count x total vCPU")
    parser.add_argument("--template", choices=("ubuntu-cuda","pytorch-cuda"),default="ubuntu-cuda")
    parser.add_argument("--restart",action="store_true")
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    if not __debug__ or args.output.exists() or any(len(g)!=2 or min(g)<1 for g in args.groups):
        parser.error("Use positive counts, normal assertions and a new receipt path.")
    def interrupt(*args):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    bridge=ControlBridge(KEY,CONTROL)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            perform(args,bridge,Path(tmp))
    finally:
        bridge.close()
