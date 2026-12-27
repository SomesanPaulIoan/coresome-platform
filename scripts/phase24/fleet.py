"""Read-only comparison of miner identities, board limits and GPU telemetry."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shlex
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tools.live_qualification import HOSTS, run, ssh_base

PROBE = """
import json, subprocess
def output(*args):
    return subprocess.check_output(args, text=True, timeout=20).splitlines()
cards = output("nvidia-smi", "--query-gpu=uuid,power.limit,power.draw,temperature.gpu,memory.used,pcie.link.gen.current,pcie.link.width.current", "--format=csv,noheader,nounits")
miners = output("docker", "ps", "--no-trunc", "--filter", "name=coresome-pearl-", "--format", "{{.Names}} {{.ID}}")
print(json.dumps([sorted(cards), sorted(miners)]))
"""


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def inspect(rig):
    args = ["sudo", "-n", "python3", "-"]
    if rig != "rig2":
        args = ssh_base(Path.home() / ".ssh/pcg-rig-audit-ed25519", *HOSTS[rig]) + [shlex.join(args)]
    cards, miners = json.loads(run(args, input_text=PROBE, timeout=55))
    readings = [row.split(", ") for row in cards]
    return rig, {"miner_id_set": digest(miners), "miner_count": len(miners),
                 "limits_by_uuid": digest([row[:2] for row in readings]),
                 "power_w_limit_draw_temp_c_used_mib_pcie_gen_width": [row[1:] for row in readings]}


with ThreadPoolExecutor(max_workers=4) as executor:
    report = dict(executor.map(inspect, HOSTS))
print(json.dumps(report, indent=2))
if len(sys.argv) > 1:
    baseline = json.loads(Path(sys.argv[1]).read_text())
    for rig, values in report.items():
        for key in ("miner_id_set", "limits_by_uuid"):
            if values[key] != baseline[rig][key]:
                sys.exit(f"Changed {key} on {rig}")
