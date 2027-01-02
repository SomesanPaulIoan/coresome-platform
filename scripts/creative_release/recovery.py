"""Reconcile a reconnected browser run using the scheduler, the surviving sample window and live peer IDs."""

import argparse
import itertools
import json
import os
import subprocess
from datetime import datetime
from pathlib import Path

from scripts.creative_release.live import (
    AUDIT,
    GPU,
    Bridge,
    get_receipt,
    host_snapshot,
    measured_interval,
    miner_name,
    snapshot,
)


def recover(out, bridge):
    receipt = get_receipt(out, "create")
    assert receipt["browserReconnected"] and receipt["completed"] and receipt["logout"]
    assert receipt["launches"] == 1 and receipt["finalState"] == "TERMINATED"
    assert (out / "confirmed-mining").is_file()
    final, history = snapshot(bridge)
    (instance,) = [i for i in history if i["name"] == receipt["label"]]
    assert (
        instance["status"] == "TERMINATED" and instance["storage_state"] == "RELEASED"
    )
    assert instance["gpu_count"] == 1 and instance["gpus"][0]["model"] == GPU
    uid = instance["gpus"][0]["gpu_uuid"]
    assert all(
        g["state"] == "MINING"
        and not g["orphaned_local_claim"]
        and not g["instance_id"]
        for g in final.values()
    )
    assert final[uid]["accepted_shares"] > 0 and final[uid]["hashrate_hs"] > 0
    peers = json.loads((out / "miner-baseline-private.json").read_bytes())
    assert set(peers) == {miner_name(u) for u in final if u != uid}
    after = host_snapshot("rig2", AUDIT)["miners"]
    assert len(after) == 5 and peers.items() <= after.items()
    for name, prefix in peers.items():
        state = subprocess.check_output(
            [
                "sudo",
                "-n",
                "docker",
                "inspect",
                "--format",
                "{{.Id}} {{.State.StartedAt}} {{.RestartCount}}",
                name,
            ],
            text=True,
        ).split()
        assert state[0].startswith(prefix) and state[2] == "0"
        assert datetime.fromisoformat(state[1]) < datetime.fromisoformat(
            instance["created_at"]
        )
    status, usage = bridge.request("GET", "/api/v1/usage")
    assert status == 200
    samples = [
        (stamp, {uid: values})
        for stamp, values in map(
            json.loads, (out / "observed.jsonl").read_text().splitlines()
        )
    ]
    assert len(samples) > 100
    gap = max(b[0] - a[0] for a, b in itertools.pairwise(samples))
    # The last edit finishes before the ZIP transfer. Separate the measured
    # inference window from status polling latency during the download.
    frame = out / "create/frame-13.png"
    assert frame.is_file() and not frame.is_symlink()
    import hashlib

    assert (
        hashlib.sha256(frame.read_bytes()).hexdigest()
        == receipt["operations"][-1]["sha256"]
    )
    end = frame.stat().st_mtime
    inference = [stamp for stamp, _ in samples if stamp <= end]
    assert end - inference[-1] < 20 and end - inference[0] > sum(
        x["seconds"] for x in receipt["operations"][-2:]
    )
    max_inference_gap = max(b - a for a, b in itertools.pairwise(inference))
    assert 0 < max_inference_gap < 20
    assert samples[-1][0] > end
    measurement = measured_interval(usage, instance, uid, samples, final)
    measurement.update(
        coverage="Partial. Local browser runner exited with SIGTERM. Persisted telemetry starts on reconnection.",
        first_sample_utc=samples[0][0],
        last_sample_utc=samples[-1][0],
        max_sample_gap_seconds=round(gap, 3),
        max_inference_sample_gap_seconds=round(max_inference_gap, 3),
        peak_is_lower_bound=True,
    )
    return {
        "rig": "rig2",
        "gpu": GPU,
        "measurements": {"create": measurement},
        "uninterrupted": len(peers),
        "no_orphans": True,
        "distinct": 1,
        "monitor_errors": 0,
        "monitor_scope": "Recovered series only",
        "observer_interrupted": True,
        "peer_start_before_provision": True,
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    os.umask(0o077)
    bridge = Bridge()
    try:
        result = recover(a.out, bridge)
    finally:
        bridge.close()
    with (a.out / "hardware.json").open("x") as f:
        json.dump(result, f, indent=2)
    print(json.dumps(result, indent=2))
