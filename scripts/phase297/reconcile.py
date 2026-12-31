"""Read-only end-of-run reconciliation. Only pseudonymous board and miner aliases leave the host."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.phase27.health import snapshot, alias
from scripts.phase29.qualify import ControlBridge, KEY, CONTROL, TARGETS, reason
from scripts.phase297.trials import PREFIX


def verified_recoveries(start, finish, claimed, mining, recovered):
    """Only exempt a separately witnessed transition from inspection to mining."""
    for uid, miner in recovered.items():
        if (uid not in mining or uid in claimed or not miner or start[uid]["miner"]
                or start[uid]["thermal"]!="inspection" or start[uid]["claimed"]
                or start[uid]["orphan"] or start[uid]["eligible"]
                or finish[uid]["host"]!=start[uid]["host"] or finish[uid]["miner"]!=miner
                or finish[uid]["thermal"]=="inspection" or finish[uid]["claimed"]
                or finish[uid]["orphan"] or float(finish[uid]["hashrate"] or 0)<=0):
            raise ValueError("Recovery does not match the independent witness")
    return set(recovered)


def audit(before, trials, *, prefix=PREFIX, diagnose_inspection=False, recovered=None):
    after = snapshot()
    bridge = ControlBridge(KEY, CONTROL)
    try:
        view = bridge.request("GET", "/api/v1/overview")[1]
        rows = bridge.request("GET", "/api/v1/usage")[1]["intervals"]
    finally:
        bridge.close()
    ledger = [i for i in rows if i["name"].startswith(prefix)]
    ended = [i for i in view["instances"] if i["name"].startswith(prefix)]
    hosts = {h["host_id"]:h for h in view["hosts"]}
    assert all(x["status"]=="TERMINATED" for x in ended)
    assert all(x["stopped_at"] for x in ledger)
    records = [json.loads(p.read_bytes()) for p in trials.glob("rig*/*trial.json")]
    # Match the entire set of receipts including interrupted attempts.
    assert sorted((x["name"].split("-")[1],x["gpu_count"],round(float(x["billable_seconds"]),4)) for x in ledger)==sorted(
        (x["rig"], x["count"],round(x["ready_seconds"],4)) for x in records if x["closed_intervals"])
    assert len(ended)==len(records)
    assert all(x["storage_released"] and x["mining_restored"] and x["closed_intervals"] in (0,1) for x in records)
    claimed = {uid for r in records for uid in r["devices"]}
    start, finish = before["boards"], after["boards"]
    assert start.keys()==finish.keys() and len(finish)==20 and claimed<=finish.keys()
    # A legitimate independent rental may start after the initial snapshot. Require a
    # live authoritative READY record and a matching interval for every such device.
    other={i["id"] for i in view["instances"] if i["status"]=="READY" and not i["name"].startswith(prefix)}
    billed={r["instance_id"] for r in rows if not r["stopped_at"]}
    occupied={alias(g["uuid"]) for g in view["gpus"] if g["state"]=="RENTED" and g.get("instance_id") in other & billed}
    assert occupied=={k for k,g in finish.items() if g["claimed"]}
    # A safety isolation must still fail the fleet gate. In diagnostic mode only,
    # preserve the rest of the evidence for an independently isolated board.
    safety={}
    if diagnose_inspection:
        for g in view["gpus"]:
            key=alias(g["uuid"])
            t=g.get("thermal") or {}
            if (key not in claimed|occupied and not g.get("instance_id") and not finish[key]["miner"]
                    and t.get("status")==finish[key]["thermal"]=="inspection"
                    and t.get("blocked") and t.get("isolate") and not finish[key]["eligible"]):
                safety[key]=dict(host=g["host_id"], bus=t["bus"], reason=t["reason"],
                                 last_event_at=t["last_event_at"], events=t.get("events",[])[-3:])
    mining=set(finish)-occupied-set(safety)
    assert all(not g["orphan"] and bool(g["miner"])==(k in mining) for k,g in finish.items())
    assert len({finish[k]["miner"] for k in mining})==len(mining)
    # Include independent rentals already open at the first snapshot. A miner can legitimately
    # restart only on the exact GPUs assigned in the authoritative interval.
    boundary=datetime.fromisoformat(before["utc"]).timestamp()
    completed={r["instance_id"] for r in rows if r["stopped_at"] and float(r["stopped_at"])>=boundary
               and not r["name"].startswith(prefix)}
    independent={alias(g["gpu_uuid"]) for i in view["instances"] if i["id"] in completed
                 and i["status"]=="TERMINATED" for g in i["gpus"]}
    restored=verified_recoveries(start,finish,claimed,mining,recovered or {})
    assert not restored & independent
    untouched=mining-claimed-independent-restored
    changed={k for k in mining-claimed-restored if finish[k]["miner"]!=start[k]["miner"]}
    assert changed<=independent and all(finish[k]["miner"]==start[k]["miner"] for k in untouched)
    counts = {}
    for host in TARGETS:
        boards = [g for g in view["gpus"] if g["host_id"]==host]
        holds = [reason(hosts[host],g) for g in boards if reason(hosts[host],g)]
        counts[host] = dict(physical=len(boards), eligible=len(boards)-len(holds), holds=holds,
                            attempts=sum(r["rig"]==host for r in records))
    return dict(before=before, after=after, fleet=counts, attempts=len(ended), closed_intervals=len(ledger), open_test_intervals=0,
                all_mining=len(mining)==20, independent_inspection_holds=safety,
                active_test_instances=0, unique_miners=len(mining), untouched_devices=len(untouched),
                external_turnover_devices=len(changed), witnessed_recoveries=sorted(restored),
                untouched_miner_changes=0, test_claims=0, other_active_claims=len(occupied), orphans=0,
                positive_hashrates=sum(float(finish[k]["hashrate"] or 0)>0 for k in mining),
                adaptive_limit_differences=sum(start[k]["limit"]!=finish[k]["limit"] for k in finish))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before",type=Path)
    parser.add_argument("trials",type=Path)
    opts=parser.parse_args()
    if not __debug__:
        parser.error("Assertions required")
    print(json.dumps(audit(json.loads(opts.before.read_bytes()),opts.trials),indent=2))
