"""Install feedback control independently, one idle host at a time."""

import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_3.release_agent import rollout, wan, HOSTS, ssh_base, ControlBridge
from scripts.phase25_3.install import UNITS
from tools.live_qualification import request_ok, host_snapshot


def enable(proof, activate, revision):
    rig = proof["rig"]
    key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
    auditor = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    remote = [] if rig == "rig2" else ssh_base(auditor, *HOSTS[rig])
    version = "0.4.58-thermal-" + rig
    if not proof["activated"] or proof["release"] != version:
        raise RuntimeError("Review installed package")
    rollout.verify_remote(remote, version, proof["changed_sha256"])

    def source(name):
        return rollout.git_file(revision, "scripts/phase25_3/" + name).decode()

    bundle = {n: source(n) for n in [*UNITS, "miner.conf"]}
    bundle.update(release=version, apply=activate)
    bundle["gpu-power-limit.sh"] = rollout.git_file(
        revision, "scripts/coresome/gpu-power-limit.sh"
    ).decode()
    command = ["sudo", "-n", "python3", "-IB", "-", json.dumps(bundle)]

    def install():
        return json.loads(
            subprocess.check_output(
                remote + [shlex.join(command)] if remote else command,
                input=source("install.py").encode(),
                timeout=135,
            )
        )

    backup = rollout.verify_agent_backup(ssh_base(key, "root", wan.CONTROLLER))
    bridge = ControlBridge(key, wan.CONTROLLER)
    try:
        host, busy = rollout.status(bridge, rig)
        if (
            busy
            or host["operator_state"] != "NORMAL"
            or host["agent_version"] != version
            or host["storage"]["cache_outstanding_bytes"]
        ):
            raise RuntimeError("Target agent must be idle and verified")
        if not activate:
            return install()
        before = host_snapshot(rig, auditor)
        endpoint = f"/api/v1/hosts/{rig}/operator-state"
        request_ok(
            bridge,
            "POST",
            endpoint,
            body=dict(state="MAINTENANCE", reason="Enable autonomous GPU protection"),
        )
        if rollout.status(bridge, rig)[1]:
            request_ok(
                bridge,
                "POST",
                endpoint,
                body=dict(state="NORMAL", reason="Thermal installation deferred"),
            )
            raise RuntimeError("A reservation arrived before the fence")
        # From here any failed verification intentionally leaves the host drained.
        receipt = install()
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            fleet = request_ok(bridge, "GET", "/api/v1/overview")[1]
            boards = [g for g in fleet["gpus"] if g["host_id"] == rig]
            if len(boards) == len(before["miners"]) and all(
                (b.get("thermal") or {}).get("status")
                in ("protecting", "recovering", "healthy", "urgent")
                and not b["instance_id"]
                and not b["orphaned_local_claim"]
                and b["thermal"]["role"] == "mining"
                and 0 < b["thermal"]["cap"] <= 320
                and (not b["thermal"]["blocked"] or not b["commercial_qualified"])
                for b in boards
            ):
                break
            time.sleep(2)
        else:
            raise RuntimeError("Controller confirmation missing, keep host in maintenance")
        if host_snapshot(rig, auditor)["miners"] != before["miners"]:
            raise RuntimeError("Miner changed, keep host in maintenance")
        request_ok(
            bridge,
            "POST",
            endpoint,
            body=dict(state="NORMAL", reason="Thermal heartbeat and miners verified"),
        )
        if rollout.status(bridge, rig)[0]["operator_state"] != "NORMAL":
            raise RuntimeError("Scheduling verification failed")
        return dict(
            receipt, backup=backup, rig=rig, revision=revision, central_heartbeat=True, normal=True
        )
    finally:
        bridge.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("proof", type=Path)
    parser.add_argument("revision")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            enable(json.loads(args.proof.read_bytes()), args.activate, args.revision), indent=2
        )
    )
