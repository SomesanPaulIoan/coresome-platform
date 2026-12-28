"""Non-heating signed CUDA probe on four available Rig 2 UUIDs. No power writes or paid checkout."""

import argparse
import hashlib
import json
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.scheduler import Scheduler
from scripts.phase21_2.catalog_ubuntu import DIGEST, NEW_IMAGE, SCOPES
from tools.live_qualification import (
    ControlBridge,
    qualify_case,
    request_ok,
    remote_script,
    host_snapshot,
    miner_name,
)

CUDA = """
import json,subprocess
from pathlib import Path
r=json.loads(subprocess.check_output(["python3","/opt/coresome/cuda_probe.py"]))
assert r.get("cuda_driver_ok") and len(r["devices"])==4
u=subprocess.check_output(["nvidia-smi","--query-gpu=uuid","--format=csv,noheader"],text=True).splitlines()
assert len(set(u))==4
Path("/workspace/thermal-canary.txt").write_text("qualification complete")
print("CORESOME_QUALIFICATION_JSON="+json.dumps({"cuda":True,"visible":u}))
"""
PROBE = """
import json
from pathlib import Path
s=Path("/workspace/thermal-canary.txt").read_text()
assert s=="qualification complete"
print("CORESOME_QUALIFICATION_JSON="+json.dumps({"outputs":[s]}))
"""


def alias(uid):
    return hashlib.sha256(uid.encode()).hexdigest()[:12]


def local():
    return json.loads(
        subprocess.check_output(
            ["sudo", "-n", "cat", "/run/coresome-thermal/snapshot.json"], timeout=5
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        raise RuntimeError("Preserve existing evidence")
    audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", "100.119.169.43")
    try:

        def overview():
            return request_ok(bridge, "GET", "/api/v1/overview")[1]

        def usage():
            return request_ok(bridge, "GET", "/api/v1/usage")[1]["intervals"]

        view = overview()
        host = next(x for x in view["hosts"] if x["host_id"] == "rig2")
        boards = sorted(
            [g for g in view["gpus"] if g["host_id"] == "rig2"],
            key=lambda g: Scheduler._topology_order(
                {"gpu_uuid": g["uuid"], "topology_json": json.dumps(g["topology"])}
            ),
        )
        models, _, local_id = SCOPES["rig2"]
        if (
            len(boards) <= 4
            or host["operator_state"] != "NORMAL"
            or host["status"] != "ONLINE"
            or host["storage"]["cache_outstanding_bytes"]
            or not host["scheduling_enabled"]
            or any(
                g.get("instance_id")
                or g.get("orphaned_local_claim")
                or not g["commercial_qualified"]
                or g["model"] not in models
                or g["state"] != "MINING"
                for g in boards
            )
            or any(i["stopped_at"] is None for i in usage())
        ):
            raise RuntimeError("Pending work, holds or metering. Reconcile before qualification.")
        selected = [g["uuid"] for g in boards[:4]]
        start = host_snapshot("rig2", audit)
        held = {k: v for k, v in start["miners"].items() if k not in map(miner_name, selected)}
        data = local()
        if (
            len(held) != len(boards) - 4
            or not 0 <= time.monotonic() - data["tick"] < 10
            or any(
                r["blocked"]
                or r["role"] != "mining"
                or r["sw"]
                or r["hw"]
                or r["brake"]
                or r["core"] > 75
                or r["margin"] <= 3
                or r["cap"] != start["power_limits"][uid]
                for uid, r in data["boards"].items()
            )
        ):
            raise RuntimeError("Wait for stable safe conditions")
        if not args.activate:
            print("Ready for a bounded signed four-GPU lifecycle probe")
            return
        evidence = []

        def check():
            if any(host_snapshot("rig2", audit)["miners"].get(k) != v for k, v in held.items()):
                raise RuntimeError("Unrelated miner changed")
            state = local()
            if not 0 <= time.monotonic() - state["tick"] < 10:
                raise RuntimeError("Stale local snapshot")
            result = {
                alias(u): {
                    k: r[k]
                    for k in (
                        "role",
                        "core",
                        "margin",
                        "requested",
                        "enforced",
                        "baseline",
                        "blocked",
                        "draw",
                    )
                }
                for u, r in state["boards"].items()
            }
            evidence.append(dict(at=time.time(), boards=result))
            return result

        def runner(key, dep, script, known, *, timeout):
            result = remote_script(key, dep, script, known, timeout=timeout)
            if set(result.pop("visible")) != set(selected):
                raise RuntimeError("Exact CUDA device assignment failed")
            time.sleep(6)
            active = check()
            if any(
                active[alias(u)]["role"] != "ai"
                or active[alias(u)]["enforced"] > start["power_limits"][u]
                for u in selected
            ):
                raise RuntimeError("Host telemetry did not confirm the reduced AI caps")
            return result

        def wait_for_mining():
            # Acknowledging retained storage and sampling the restored mining steady state are separate.
            stopped = time.time()
            while time.time() - stopped < 60:
                time.sleep(2)
                fresh = [g for g in overview()["gpus"] if g["host_id"] == "rig2"]
                if {b["uuid"] for b in fresh} != set(start["power_limits"]):
                    raise RuntimeError("Inventory changed")
                if all(
                    b["state"] == "MINING"
                    and not b["instance_id"]
                    and not b["orphaned_local_claim"]
                    and b["commercial_qualified"]
                    and (b.get("thermal") or {}).get("role") == "mining"
                    and b["thermal"]["sample_at"] > stopped + 10
                    and time.time() - b["thermal"]["sample_at"] < 9
                    and not b["thermal"]["blocked"]
                    for b in fresh
                ):
                    measured = check()
                    if any(m["blocked"] or m["role"] != "mining" for m in measured.values()):
                        raise RuntimeError("Local hold, leave stopped")
                    return
            raise RuntimeError("No fresh controller acknowledgement of eligible, restored mining")

        check()
        with tempfile.TemporaryDirectory() as work:
            key = Path(work) / "key"
            subprocess.run(
                ["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True
            )
            result = qualify_case(
                bridge,
                audit,
                key,
                key.with_suffix(".pub").read_text().strip(),
                image_ref=NEW_IMAGE,
                image_id=local_id,
                registry_digest=DIGEST,
                template_id="ubuntu-cuda",
                template_version="phase5s",
                cuda_version="12.8.1",
                suite="phase253-thermal",
                rig="rig2",
                gpu_models=sorted(models),
                gpu_count=4,
                exact_gpu_uuids=selected,
                custom_script=CUDA,
                workload_runner=runner,
                workload_timeout_s=60,
                persistent_output_probe=PROBE,
                before_restart=wait_for_mining,
            )
        own = [i for i in usage() if i["instance_id"] == result["deployment_id"]]
        if len(own) != 2 or any(i["stopped_at"] is None for i in own):
            raise RuntimeError("Inspect meter intervals")
        time.sleep(6)
        after = check()
        if not all(r["role"] == "mining" for r in after.values()):
            raise RuntimeError("Review restored miner ownership")
        seconds = sum(i["billable_seconds"] for i in own)
        receipt = dict(
            ready_seconds=seconds,
            rate_usd=1.40,
            equivalent_usd=round(seconds * 1.40 / 3600, 8),
            customer_charge_usd=0,
            closed_intervals=len(own),
            measurements=evidence,
            extra_miner_preserved=True,
            exact_gpu_scope=True,
            **{
                k: result[k]
                for k in (
                    "rig",
                    "gpu_count",
                    "registry_digest",
                    "unrelated_miners_verified",
                    "power_limits_unchanged",
                    "workload",
                    "provisioning_seconds",
                    "terminated",
                )
            },
        )
        with args.output.open("x") as f:
            json.dump(receipt, f, indent=2)
            f.write("\n")
    finally:
        bridge.close()


def interrupt(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupt)
    main()
