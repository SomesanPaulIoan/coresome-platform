"""Attended coexistence control. No writes or tenant access. Compare scheduler metadata in memory only."""


def witness(host, boards, instances, usage, selected=()):
    if not __debug__ or host != "rig1" or len(selected)>1:
        raise ValueError("Unexpected coexistence control")
    neighbors = set()
    for gpu in boards:
        assert gpu["host_id"]==host and not gpu.get("orphaned_local_claim")
        if gpu["uuid"] in selected:
            assert gpu["state"]=="RENTED" and gpu["instance_id"]
            continue
        if gpu["state"]=="MINING":
            assert not gpu.get("instance_id")
            continue
        assert gpu["state"]=="RENTED" and gpu["instance_id"]
        other, = [i for i in instances if i["id"]==gpu["instance_id"]]
        assert other["host_id"]==host and other["status"]=="READY" and other["gpu_count"]==1
        assert [x["gpu_uuid"] for x in other["gpus"]]==[gpu["uuid"]]
        assert not other["name"].startswith("video2912-") and other["ready_at"]
        interval, = [i for i in usage if i["instance_id"]==other["id"] and not i["stopped_at"]]
        assert interval["gpu_count"]==1
        neighbors.add((gpu["uuid"],other["id"],other["compute_generation"],other["ready_at"],interval["started_at"]))
    if len(neighbors)!=1:
        raise ValueError("Expected one independently active single-board allocation")
    return neighbors


def reconcile_turnover(root):
    """Read-only reconciliation when the other tenant ended service during the trial.

    Keep the failed coexistence gate. An independently returned GPU changes the
    miner set, so the common harness cannot attest closure by set equality.
    """
    import json
    from datetime import datetime
    from scripts.phase27.health import alias, snapshot
    from scripts.phase298.trials import Bridge
    if not __debug__:
        raise ValueError("Assertions required")
    path=root/"rig1-super/trial.json"
    r=json.loads(path.read_bytes())
    assert r["mode"]=="coexist" and r["neighbor_ready_during"] and "intervals" not in r
    assert r["models"]==["NVIDIA GeForce RTX 4080 SUPER"] and r["count"]==1
    selected,=r["devices"]
    before,during=[json.loads((root/name).read_bytes()) for name in ("before.json","during-super.json")]
    after=snapshot()
    def boards(data):
        return {k:g for k,g in data["boards"].items() if g["host"]=="rig1"}
    first,mid,last=map(boards,(before,during,after))
    assert len(first)==4 and first.keys()==mid.keys()==last.keys()
    other,=[k for k,g in first.items() if g["claimed"] and not g["miner"]]
    assert first[other]["gpu"].endswith("4080") and selected!=other
    assert first[selected]["miner"] and mid[selected]["claimed"] and not mid[selected]["miner"]
    assert mid[other]["miner"] and not mid[other]["claimed"]
    for k,g in last.items():
        assert g["miner"] and not g["claimed"] and not g["orphan"]
        if k!=selected:
            assert mid[k]["miner"]==g["miner"]
        if k not in (selected,other):
            assert first[k]["miner"]==g["miner"]
    bridge=Bridge()
    try:
        code,v=bridge.request("GET","/api/v1/overview")
        assert code==200
        code,usage=bridge.request("GET","/api/v1/usage")
        assert code==200
    finally:
        bridge.close()
    ours,=[i for i in v["instances"] if i["name"].startswith("video2912-rig1-")]
    assert ours["status"]=="TERMINATED" and ours["storage_state"]=="RELEASED"
    assert [alias(g["gpu_uuid"]) for g in ours["gpus"]]==[selected]
    row,=[i for i in usage["intervals"] if i["instance_id"]==ours["id"]]
    assert row["gpu_count"]==1 and row["stopped_at"]
    t0,t1=[datetime.fromisoformat(x["utc"]).timestamp() for x in (before,during)]
    third,=[i for i in usage["intervals"] if i["started_at"]<=t0 and i["stopped_at"]
            and row["started_at"]<i["stopped_at"]<t1<row["stopped_at"] and i["gpu_count"]==1
            and not i["name"].startswith("video2912-") and any(z["host_id"]=="rig1" and z["status"]=="TERMINATED"
            and z["id"]==i["instance_id"] and [alias(g["gpu_uuid"]) for g in z["gpus"]]==[other] for z in v["instances"])]
    assert third["instance_id"]!=ours["id"]
    r.update(intervals=[dict(started_at=row["started_at"],stopped_at=row["stopped_at"],
        seconds=row["billable_seconds"],count=1)],ready_seconds=float(row["billable_seconds"]),
        closed_intervals=1,mining_restored=True,storage_released=True,unaffected_miners=2,
        neighbor_unchanged=False,coexistence_gate="failed, independent interval closed during test",
        reconciliation="Separate scheduler, usage and three miner snapshots. Original postcondition failed.",
        adaptive_changes=sum(g["limit"]!=first[k]["limit"] for k,g in last.items()))
    with (root/"after-super.json").open("x") as f:
        json.dump(after,f)
    with path.with_name("unreconciled.json").open("xb") as f:
        f.write(path.read_bytes())
    path.write_text(json.dumps(r,indent=2)+"\n")
    print("Rig 1 release verified",r["ready_seconds"],r["coexistence_gate"])
