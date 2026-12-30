"""Read-only comparison of miner containers and power limits from Rig 2."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

PROBE = """
from datetime import datetime, timezone
import json, subprocess
from pathlib import Path

state = json.loads(Path("/run/coresome/gpu-status.json").read_text())
age = datetime.now(timezone.utc) - datetime.fromisoformat(state["captured_at"])
if not 0 <= age.total_seconds() < 90:
    raise RuntimeError("Stale miner status")
miners = subprocess.check_output(
    ["docker", "ps", "--no-trunc", "--filter", "name=coresome-pearl-",
     "--format", "{{.Names}} {{.ID}}"], text=True
)
ids = dict(line.split() for line in miners.splitlines())
observations = []
for gpu in state["gpus"]:
    uid = gpu["uuid"]
    name = "coresome-pearl-" + uid.removeprefix("GPU-")[:8]
    if (gpu["container"] != name or not gpu["healthy"] or gpu["service_active"] != "active"
            or not gpu["accepted"] or not gpu["hashrate_hs"]):
        raise RuntimeError("Review miner health")
    observations.append({
        "identity": [uid, ids[name], gpu["power_limit_w"]],
        "temperature_c": gpu["temperature_c"], "draw_w": gpu["power_draw_w"],
        "vram_used_mib": gpu["memory_used_mib"], "vram_total_mib": gpu["memory_total_mib"],
        "pcie": str(gpu["pcie_gen"]) + "x" + str(gpu["pcie_width"]),
        "hashrate_hs": gpu["hashrate_hs"], "accepted": gpu["accepted"],
    })
if not observations or len(ids) != len(observations):
    raise RuntimeError("Unexpected miner count")
print(json.dumps({"captured_at": state["captured_at"], "rows": observations}))
"""


def snapshot(rig):
    cmd = ["sudo", "-n", "python3", "-"]
    if rig != 2:
        cmd = ["ssh", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes", f"coresome-rig{rig}", *cmd]
    data = json.loads(subprocess.check_output(cmd, input=PROBE, text=True, timeout=25))
    rows = data["rows"]
    identities = json.dumps(sorted(g["identity"] for g in rows)).encode()
    report = {
        "at": data["captured_at"],
        "mining": len(rows),
        "miner_and_limit_sha256": hashlib.sha256(identities).hexdigest(),
        "pcie": sorted(g["pcie"] for g in rows),
    }
    for key in ("temperature_c", "draw_w", "vram_used_mib", "vram_total_mib", "hashrate_hs", "accepted"):
        values = [g[key] for g in rows]
        report[key] = [min(values), max(values)]
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    hosts = {f"rig{rig}": snapshot(rig) for rig in (1, 2, 3, 4)}
    if args.baseline:
        before = json.loads(args.baseline.read_text())
        for rig, host in hosts.items():
            if before[rig]["miner_and_limit_sha256"] != host["miner_and_limit_sha256"]:
                raise RuntimeError(f"Miner or power setting changed on {rig}")
    print(json.dumps(hosts, indent=2))
