"""Read-only comparison of Pearl progress and thermal history for a mining window.

Use a completed interval within the controller's rolling history. Output contains
board aliases and measurements only. No raw journal messages leave the host.
"""

import argparse
import hashlib
import itertools
import json
import re
import statistics
import subprocess
from pathlib import Path

PROGRESS = re.compile(r'\bevent=large\.progress\b.*?proof_per_sec="?(\d+(?:\.\d+)?)\s*([TGMK]?)/s')
ACK = re.compile(r"\bevent=submit\.ack\b.*?\bid=(\d+)\b.*?\baccepted=(true|false)\b")
SCALE = {"T": 1, "G": 1e-3, "M": 1e-6, "K": 1e-9, "": 1e-12}


def progress(uuid, start, end):
    unit = f"coresome-miner@{uuid}.service"
    lines = subprocess.check_output(
        [
            "/usr/bin/journalctl",
            "--no-pager",
            "-o",
            "json",
            "-u",
            unit,
            "--since",
            f"@{start}",
            "--until",
            f"@{end}",
            "--output-fields=__REALTIME_TIMESTAMP,MESSAGE,_PID",
        ],
        text=True,
        timeout=20,
    )
    rates = []
    accepted = rejected = 0
    last = start
    for line in lines.splitlines():
        event = json.loads(line)
        at = int(event["__REALTIME_TIMESTAMP"]) / 1e6
        if not start <= at < end:
            continue
        msg = event["MESSAGE"]
        if isinstance(msg, list):
            msg = bytes(msg).decode(errors="replace")
        if event.get("_PID") == "1" and re.search("Starting|Started|Stopped|Stopping|Failed", msg):
            raise ValueError("Miner changed during the sample")
        if match := PROGRESS.search(msg):
            if at - last > 60:
                raise ValueError("Miner progress gap")
            rates.append(float(match[1]) * SCALE[match[2]])
            last = at
        if match := ACK.search(msg):
            if match[2] == "true":
                accepted += 1
            else:
                rejected += 1
    if not rates or end - last > 60:
        raise ValueError("Missing or incomplete miner progress")
    return {
        "progress_samples": len(rates),
        "mean_t_per_s": round(statistics.mean(rates), 2),
        "accepted": accepted,
        "rejected": rejected,
    }


def summarize(history, start, end):
    samples = [v for v in history if start <= v[0] < end]
    times = [start, *(v[0] for v in samples), end]
    if not samples or any(b - a > 40 for a, b in itertools.pairwise(times)):
        raise ValueError("Missing or discontinuous thermal history")
    margins = [v[4] for v in samples if v[4] is not None]
    return {
        "thermal_samples": len(samples),
        "limit_min_w": min(v[3] for v in samples),
        "limit_max_w": max(v[3] for v in samples),
        "mean_board_w": round(statistics.mean(v[2] for v in samples), 2),
        "peak_core_c": max(v[1] for v in samples),
        "minimum_margin_c": min(margins) if len(margins) == len(samples) else None,
    }


def measure(boards, start, end):
    if not boards or not 60 <= end - start <= 1800:
        raise ValueError("Expected a complete 1–30 minute window")
    rows = {}
    for uuid, sensor in boards.items():
        if not re.fullmatch(r"GPU-[A-Fa-f0-9-]{36}", uuid):
            raise ValueError("Expected a physical GPU UUID")
        alias = hashlib.sha256(uuid.encode()).hexdigest()[:12]
        rows[alias] = {
            **summarize(sensor["history"], start, end),
            **progress(uuid, start, end),
        }
    return {"start_utc_epoch": start, "end_utc_epoch_exclusive": end, "boards": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=int, help="Unix seconds, inclusive")
    parser.add_argument("end", type=int, help="Unix seconds, exclusive")
    args = parser.parse_args()
    state = json.loads(Path("/run/coresome-thermal/snapshot.json").read_bytes())
    print(json.dumps(measure(state["boards"], args.start, args.end), indent=2))
