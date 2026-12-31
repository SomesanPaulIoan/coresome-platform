"""Read-only end-of-run reconciliation. Only pseudonymous board and miner aliases leave the host."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.phase27.health import snapshot
from scripts.phase29.qualify import ControlBridge, KEY, CONTROL, PREFIX, TARGETS, reason


def audit(before, trials):
    after = snapshot()
    bridge = ControlBridge(KEY, CONTROL)
    try:
        view = bridge.request("GET", "/api/v1/overview")[1]
        rows = bridge.request("GET", "/api/v1/usage")[1]["intervals"]
    finally:
        bridge.close()
    ledger = [i for i in rows if i["name"].startswith(PREFIX)]
    ended = [i for i in view["instances"] if i["name"].startswith(PREFIX)]
    hosts = {h["host_id"]:h for h in view["hosts"]}
    assert all(x["status"]=="TERMINATED" for x in ended)
    assert all(x["stopped_at"] for x in ledger)
    records = [json.loads(p.read_bytes()) for p in trials.glob("rig*/*trial.json")]
    # Match the entire set of receipts including interrupted attempts.
    assert sorted((x["name"].split("-")[1],x["gpu_count"],round(float(x["billable_seconds"]),4)) for x in ledger)==sorted(
        (x["rig"], x["count"],round(x["ready_seconds"],4)) for x in records)
    assert all(x["storage_released"] and x["mining_restored"] and x["closed_intervals"]==1 for x in records)
    claimed = {uid for r in records for uid in r["devices"]}
    start, finish = before["boards"], after["boards"]
    assert start.keys()==finish.keys() and len(finish)==20 and claimed<=finish.keys()
    assert all(g["miner"] and not g["claimed"] and not g["orphan"] for g in finish.values())
    assert len({g["miner"] for g in finish.values()})==20
    assert all(finish[k]["miner"]==start[k]["miner"] for k in finish if k not in claimed)
    counts = {}
    for host in TARGETS:
        boards = [g for g in view["gpus"] if g["host_id"]==host]
        holds = [reason(hosts[host],g) for g in boards if reason(hosts[host],g)]
        counts[host] = dict(physical=len(boards), eligible=len(boards)-len(holds), holds=holds,
                            attempts=sum(r["rig"]==host for r in records))
    return dict(before=before, after=after, fleet=counts, attempts=len(ledger), open_test_intervals=0,
                active_test_instances=0, unique_miners=20, untouched_devices=len(finish)-len(claimed),
                untouched_miner_changes=0, claims=0, orphans=0,
                adaptive_limit_differences=sum(start[k]["limit"]!=finish[k]["limit"] for k in finish))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before",type=Path)
    parser.add_argument("trials",type=Path)
    opts=parser.parse_args()
    if not __debug__:
        parser.error("Assertions required")
    print(json.dumps(audit(json.loads(opts.before.read_bytes()),opts.trials),indent=2))
