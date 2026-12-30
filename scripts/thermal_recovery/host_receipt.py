"""Read-only local receipt. Run with python3 -IB on the host. Never emit raw miner logs."""
import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import time


def summarize(entries):
    accepted = rejected = starts = stops = 0
    last_accepted = last_rate = None
    for line in entries:
        item = json.loads(line)
        message = item.get("MESSAGE")
        if not isinstance(message, str):
            continue
        if item.get("_PID") == "1":
            starts += message.startswith("Started ")
            stops += message.startswith("Stopped ")
        if "event=submit.ack" in message:
            if "accepted=true" in message:
                accepted += 1
                last_accepted = datetime.fromtimestamp(
                    int(item["__REALTIME_TIMESTAMP"]) / 1e6, timezone.utc
                ).isoformat(timespec="milliseconds")
            rejected += "accepted=false" in message
        if "event=large.progress" in message:
            match = re.search(r'proof_per_sec="?(\d+(?:\.\d+)?)\s*T/s', message)
            if match:
                last_rate = float(match[1])
    return dict(accepted=accepted, rejected=rejected, last_accepted=last_accepted,
                latest_ths=last_rate, starts=starts, stops=stops)


def command(*args):
    return subprocess.check_output(args, timeout=20, text=True, stderr=subprocess.DEVNULL).strip()


def alias(value):
    return hashlib.sha256(value.encode()).hexdigest()[:16]


def check_miner(uid, ident):
    """Count CUDA clients, excluding the miner's non-CUDA helper process."""
    if not re.fullmatch(r"[a-f0-9]{64}", ident):
        raise ValueError("Invalid container identity")
    managed = command("docker", "ps", "--no-trunc", "--filter", "id=" + ident,
                      "--filter", "label=coresome.managed=true",
                      "--filter", "label=coresome.gpu.uuid=" + uid, "--format", "{{.ID}}")
    if managed != ident:
        raise RuntimeError("Miner changed during audit")
    visible = command("docker", "exec", ident, "nvidia-smi", "--query-gpu=uuid", "--format=csv,noheader")
    processes = command("docker", "top", ident, "-eo", "pid,comm").splitlines()[1:]
    workers = {line.split()[0] for line in processes if line.split()[-1].startswith("miner-cuda")}
    apps = command("nvidia-smi", "--query-compute-apps=gpu_uuid,pid",
                   "--format=csv,noheader,nounits").splitlines()
    clients = [pid.strip() for gpu, pid in csv.reader(apps) if gpu.strip() == uid]
    return dict(sole_visible_uuid=visible == uid, cuda_clients=len(clients),
                sole_cuda_miner=len(clients) == 1 and clients[0] in workers)


def report(since, verify_miners=False):
    current = Path("/opt/coresome/current").resolve(strict=True)
    sys.path.insert(0, str(current))
    from coresome import thermal_host as host
    cfg = json.loads(host.CONFIG.read_bytes())
    pid = int(command("systemctl", "show", "-p", "MainPID", "--value", "coresome-thermal"))
    controller = Path(f"/proc/{pid}/cwd").resolve(strict=True)
    services = ("coresome-agent.service", "coresome-thermal.service", "coresome-thermal-guard.timer")
    active = command("systemctl", "is-active", *services).splitlines()
    guard = command("systemctl", "show", "-p", "Result", "--value", "coresome-thermal-guard")
    kernel = command("journalctl", "-k", "--since", since, "--no-pager", "-o", "cat").splitlines()
    owners = host.ownership(cfg)
    boards = host.snapshot()
    if not boards or host.policy(cfg).keys() != boards.keys():
        raise RuntimeError("Missing or stale board inventory")
    rows = {}
    for uid, sensor in boards.items():
        unit = "coresome-miner@" + uid + ".service"
        entries = command("journalctl", "-u", unit, "--since", since, "--no-pager", "-o", "json",
                          "--output-fields=__REALTIME_TIMESTAMP,MESSAGE,_PID")
        row = summarize(entries.splitlines())
        owner = owners.get(uid, {})
        if verify_miners and owner.get("role") == "mining":
            row.update(check_miner(uid, owner["container"]))
        bus = sensor["bus"].lower()[-12:-2]
        messages = [m for m in kernel if bus in m.lower() or uid in m]
        row.update(
            xids=sum("NVRM: Xid" in m for m in messages),
            pcie_errors=sum(any(key in m for key in ("AER:", "PCIe Bus Error", "fallen off"))
                            for m in messages),
            miner=alias(owner["container"]) if owner.get("role") == "mining" else None,
            miner_enabled=command("systemctl", "show", "-p", "UnitFileState", "--value", unit),
            **{k: sensor.get(k) for k in (
                "model", "role", "core", "core_stop", "draw", "minimum", "baseline",
                "requested", "enforced", "fan", "min_fan_rpm", "margin", "blocked", "isolate",
                "status", "reason", "sample_at", "hw", "sw", "brake", "brake_us", "hw_us", "sw_us",
            )},
        )
        rows[alias(uid)] = row
    return dict(host=cfg["host_id"], release=current.name, controller=controller.name,
                services=dict(zip(services, active)), guard=guard, since=since, boards=rows,
                at=datetime.now(timezone.utc).isoformat(timespec="seconds"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-miners", action="store_true",
                        help="Verify device visibility and CUDA process ownership for managed miners")
    parser.add_argument("--since", required=True, type=int, help="Unix seconds within the last hour")
    args = parser.parse_args()
    if not 0 <= time.time() - args.since <= 3600:
        parser.error("Choose a recent monitoring interval")
    print(json.dumps(report("@" + str(args.since), args.verify_miners), indent=2))
