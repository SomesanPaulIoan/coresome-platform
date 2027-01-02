"""Attended commercial QA. The browser owns lifecycle and cleanup. The observer never schedules or stops a workload."""

import argparse
import fcntl
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

from scripts.creative_release.catalog import GPU, ROOT
from scripts.creative_release.verify import manifests
from scripts.phase28_1.cache import AUDIT, host_snapshot
from scripts.phase298.trials import Bridge
from tools.live_qualification import miner_name

FENCE = Path.home() / ".coresome-video29-rig2.lock"


def snapshot(bridge):
    status, view = bridge.request("GET", "/api/v1/overview")
    assert status == 200
    devices = {g["uuid"]: g for g in view["gpus"] if g["host_id"] == "rig2"}
    assert len(devices) == 5 and all(g["model"] == GPU for g in devices.values())
    return devices, [x for x in view["instances"] if x["host_id"] == "rig2"]


def device_readings():
    fields = "uuid,memory.used,temperature.gpu,power.draw,power.limit,pcie.link.gen.current,pcie.link.width.current"
    result = subprocess.check_output(
        ["nvidia-smi", "--query-gpu=" + fields, "--format=csv,noheader,nounits"],
        text=True,
        timeout=10,
    )
    return {
        uid: [float(s) for s in readings]
        for uid, *readings in (l.split(", ") for l in result.splitlines())
    }


def get_receipt(out, mode):
    try:
        return json.loads((out / mode / "receipt.json").read_bytes())
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def start(out, mode, archive, anchor):
    return subprocess.Popen(
        [
            "node",
            "web/e2e/creative-live.mjs",
            str(out / mode),
            mode,
            str(archive),
            str(anchor),
        ],
        cwd=ROOT,
    )


def measured_interval(usage, instance, uid, samples, final):
    intervals = [i for i in usage["intervals"] if i["instance_id"] == instance["id"]]
    assert len(intervals) == 1 and intervals[0]["stopped_at"]
    interval = intervals[0]
    assert set(instance["model_cache_ids"]) == set(manifests())
    rows = [
        boards[uid]
        for stamp, boards in samples
        if interval["started_at"] <= stamp <= interval["stopped_at"]
    ]
    assert rows and max(r[1] for r in rows) < 80
    return {
        "board": hashlib.sha256(uid.encode()).hexdigest()[:12],
        "peak_mib": max(r[0] for r in rows),
        "samples": len(rows),
        "peak_c": max(r[1] for r in rows),
        "peak_w": max(r[2] for r in rows),
        "caps_w": sorted({r[3] for r in rows}),
        "pcie": sorted({f"Gen{int(r[4])} x{int(r[5])}" for r in rows}),
        "ready_seconds": interval["billable_seconds"],
        "closed_intervals": len(intervals),
        "storage_released": True,
        "mining_restored": True,
        "hashrate_hs": final[uid]["hashrate_hs"],
        "accepted_shares": final[uid]["accepted_shares"],
    }


def campaign(bridge, out, action, archive, anchor):
    out.mkdir(mode=0o700)
    before, history = snapshot(bridge)
    assert all(
        g["state"] == "MINING"
        and not g["instance_id"]
        and not g["orphaned_local_claim"]
        for g in before.values()
    )
    capacity = sum(bool(g["commercial_qualified"]) for g in before.values())
    assert capacity >= (2 if action == "pair" else 1)
    original = host_snapshot("rig2", AUDIT)
    assert set(original["miners"]) == {miner_name(u) for u in before}
    if action == "pair":
        assert archive.is_file()
    if action == "create":
        assert anchor.is_file()
    mode = "isolate" if action == "pair" else action
    samples = []
    raw = (out / "observations.private.jsonl").open("x")
    launch = {mode: start(out, mode, archive, anchor)}
    failures = 0
    try:
        while any(p.poll() is None for p in launch.values()):
            if action == "pair" and "restore" not in launch:
                state = get_receipt(out, mode)
                if state.get("phase") in (
                    "open editor",
                    "check archive",
                    "owner protection verified",
                ):
                    launch["restore"] = start(out, "restore", archive, anchor)
            try:
                samples.append((time.time(), device_readings()))
                print(json.dumps(samples[-1]), file=raw, flush=True)
            except (OSError, ValueError, subprocess.SubprocessError):
                failures += 1
            time.sleep(2)
    finally:
        raw.close()
        for proc in launch.values():
            proc.wait()
    attempts = {k: get_receipt(out, k) for k in launch}
    labels = {v["label"]: k for k, v in attempts.items()}
    for k, item in attempts.items():
        print(
            k,
            item.get("finalState"),
            item.get("failedStage"),
            item.get("creditDebit"),
            flush=True,
        )
    assert not any(i["name"] in labels for i in history)
    final, instances = snapshot(bridge)
    ours = [i for i in instances if i["name"] in labels]
    selected = set()
    measurements = {}
    for instance in ours:
        assert (
            instance["status"] == "TERMINATED"
            and instance["storage_state"] == "RELEASED"
        )
        assert instance["gpu_count"] == 1 and instance["gpus"][0]["model"] == GPU
        uid = instance["gpus"][0]["gpu_uuid"]
        assert uid in before
        selected.add(uid)
    # Recovery is acknowledged separately by the miner and monitoring services.
    deadline = time.monotonic() + 210
    while not all(
        final[u]["state"] == "MINING"
        and not final[u]["instance_id"]
        and not final[u]["orphaned_local_claim"]
        and (final[u]["hashrate_hs"] or 0) > 0
        and (final[u]["accepted_shares"] or 0) > 0
        for u in selected
    ):
        if time.monotonic() > deadline:
            raise RuntimeError("Verify release and Pearl recovery")
        time.sleep(10)
        final, _ = snapshot(bridge)
    after = host_snapshot("rig2", AUDIT)
    unaffected = {
        k: v
        for k, v in original["miners"].items()
        if k not in map(miner_name, selected)
    }
    assert unaffected.items() <= after["miners"].items() and set(
        original["miners"]
    ) == set(after["miners"])
    status, usage = bridge.request("GET", "/api/v1/usage")
    assert status == 200
    for instance in ours:
        scope = labels[instance["name"]]
        uid = instance["gpus"][0]["gpu_uuid"]
        measurements[scope] = measured_interval(usage, instance, uid, samples, final)
    result = {
        "rig": "rig2",
        "gpu": GPU,
        "measurements": measurements,
        "uninterrupted": len(unaffected),
        "monitor_errors": failures,
        "no_orphans": all(not g["orphaned_local_claim"] for g in final.values()),
        "distinct": len(selected),
    }
    (out / "hardware.json").write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    assert len(ours) == (0 if action == "expired" else 2 if action == "pair" else 1)
    assert all(p.returncode == 0 for p in launch.values())
    assert all(
        x.get("completed") and x.get("logout") and not x.get("reconcileRequired")
        for x in attempts.values()
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("expired", "create", "pair", "restore"))
    p.add_argument("out", type=Path)
    p.add_argument("--archive", type=Path)
    p.add_argument("--anchor", type=Path)
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    os.umask(0o077)
    with FENCE.open("a") as fence:
        fcntl.flock(fence, fcntl.LOCK_EX | fcntl.LOCK_NB)
        bridge = Bridge()
        try:
            campaign(bridge, args.out.resolve(), args.action, args.archive, args.anchor)
        finally:
            bridge.close()
