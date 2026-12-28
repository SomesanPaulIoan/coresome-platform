"""One-way commissioning trial. Only on the operator's specified, idle mining UUIDs."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from coresome import thermal_policy as law, thermal_sensors as driver
from coresome.power_profiles import policy


def miners():
    out = subprocess.check_output(
        [
            "docker",
            "ps",
            "--filter",
            "name=coresome-pearl-",
            "--no-trunc",
            "--format",
            '{{.ID}} {{.Label "coresome.gpu.uuid"}}',
        ],
        text=True,
        timeout=3,
    )
    return {v.split()[1]: v.split()[0] for v in out.splitlines()}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("boards", nargs="+")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    if Path("/etc/coresome/thermal-enabled").exists():
        raise RuntimeError("Controller already owns power limits")
    cfg = json.loads(Path("/etc/coresome-agent/config.json").read_bytes())
    profiles = policy(cfg)
    ids = miners()
    target = {u: hashlib.sha256(u.encode()).hexdigest()[:12] for u in ids}
    target = {u: k for u, k in target.items() if k in args.boards}
    if set(args.boards) != set(target.values()) or set(profiles) != set(ids):
        raise RuntimeError("Review miner scope")
    states = {}
    start = time.monotonic()
    for i in range(37 if args.apply else 1):
        time.sleep(max(0, start + i * 5 - time.monotonic()))
        if miners() != ids or json.loads(Path(cfg["state_file"]).read_bytes())["gpu_claims"]:
            raise RuntimeError("Fleet placement changed")
        rows = driver.query()
        driver.thresholds(rows)
        for u, alias in target.items():
            r = rows[u]
            s = law.decide(states.get(u, {}), r, profiles[u]["mining"], time.monotonic())
            states[u] = s
            if s["status"] == "unavailable" or s["cap"] > r["requested"]:
                raise RuntimeError("Check controller state")
            if args.apply and s["cap"] < r["requested"]:
                driver.set_limit(u, s["cap"])
                chk = driver.query()[u]
                if chk["requested"] != s["cap"] or chk["enforced"] > s["cap"]:
                    raise RuntimeError("Power readback failed")
            print(
                json.dumps(
                    dict(board=alias, at=time.time(), target_w=s["cap"], status=s["status"], **r)
                ),
                flush=True,
            )
            if s["isolate"] and args.apply:
                subprocess.run(
                    ["systemctl", "stop", "--no-block", f"coresome-miner@{u}.service"], check=True
                )
                raise RuntimeError("Inspection required")


if __name__ == "__main__":
    main()
