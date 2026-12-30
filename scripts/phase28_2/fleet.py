"""Private operator check. Report hashes of device identities and container IDs only."""
from pathlib import Path
import json
import sys
from collections import Counter
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase27.health import alias, read, snapshot
from scripts.phase28.qualify import ControlBridge, KEY, CONTROL, request_ok


def audit(before,placements):
    after=snapshot()
    a,b=before["boards"],after["boards"]
    assert a.keys()==b.keys() and len(b)==20
    bridge=ControlBridge(KEY,CONTROL)
    try:
        fleet=request_ok(bridge,"GET","/api/v1/overview")[1]
        rows=[x for x in fleet["instances"] if x.get("name","").startswith("image282-")]
        assert rows and all(x["status"]=="TERMINATED" and x["storage_state"]=="RELEASED" for x in rows)
        assert all(not x.get("orphaned_local_claim") for x in fleet["gpus"])
        assert all(h["status"]=="ONLINE" and h["operator_state"]=="NORMAL" and h["scheduling_enabled"]
                   and not h["storage"]["cache_outstanding_bytes"] for h in fleet["hosts"])
        usage=request_ok(bridge,"GET","/api/v1/usage")[1]["intervals"]
        history=[x for x in usage if x["name"].startswith("image282-")]
        assert history and all(x["stopped_at"] for x in history)
    finally:
        bridge.close()
    # A storage-only Stop surrenders the first GPU. The terminal list alone
    # misses it if the scheduler places the resumed instance on a new board.
    assert len(history)==len(placements)==len({p["started_at"] for p in placements})
    used=Counter()
    latest={}
    for interval,record in zip(sorted(history,key=lambda r:r["started_at"]),placements,strict=True):
        assert abs(interval["started_at"]-record["started_at"])<.0001
        assert abs(interval["stopped_at"]-record["stopped_at"])<.0001
        key=alias(interval["instance_id"])
        assert record["workspace"]==key and record["status"]=="TERMINATED"
        assert record["devices"]==record["gpu_count"]==1 and record["storage_state"]=="RELEASED"
        assert record["preparation"]=="completed" and record["prepared_at"]<=record["started_at"]
        device=record["device"]
        assert b[device]["host"]==record["rig"] and interval["gpu_models"]==[b[device]["gpu"]]
        used[device]+=1
        latest[key]=device
    assert len(latest)==len(rows)
    for row in rows:
        assert [alias(g["gpu_uuid"]) for g in row["gpus"]]==[latest[alias(row["id"])]]
    changed={k for k in a if b[k]["miner"]!=a[k]["miner"]}
    holds=[k for k in b if b[k]["thermal"]=="inspection"]
    assert holds==["cf1e9164e91a2844"] and not set(holds)&set(used)
    assert changed<=set(used)
    assert all(not v["orphan"] and not v["claimed"] for v in b.values())
    assert all(bool(v["miner"])==v["eligible"]==(k not in holds) for k,v in b.items())
    faults={}
    for i in range(1,5):
        node="rig"+str(i)
        lines=read(node,"sudo -n journalctl -k --since '2026-12-30 19:07:43 UTC' --no-pager -q --grep 'NVRM: Xid|GPU has fallen off the bus' ; rc=$?; test $rc -le 1")
        faults[node]=len(lines)
    return dict(observed=after,closed_instances=len(rows),unreleased_storage=0,unclosed_usage=0,
                used_device_counts=used,changed_miners=sorted(changed),unrelated_changes=0,inspection=holds,
                kernel_events=faults)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable assertions")
    print(json.dumps(audit(json.loads(Path(sys.argv[1]).read_bytes()),
                           json.loads(Path(sys.argv[2]).read_bytes())),indent=2))
