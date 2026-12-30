"""Reconcile per-board mining, GPU memory and scheduler state without exposing device identities."""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase27.health import alias, read, snapshot


def measure():
    state = snapshot()
    boards = state["boards"]
    for host in sorted({b["host"] for b in boards.values()}):
        for row in read(
            host, "nvidia-smi --query-gpu=uuid,memory.used,memory.total --format=csv,noheader,nounits"
        ):
            uid, used, total = row.split(", ")
            board = boards[alias(uid)]
            if board["host"] != host:
                raise RuntimeError("Review fleet membership")
            board.update(used_mib=int(used), total_mib=int(total))
    if not all(
        b["miner"]
        and not b["claimed"]
        and not b["orphan"]
        and b["hashrate"]
        and b["shares"]
        and 0 < b["used_mib"] <= b["total_mib"]
        for b in boards.values()
    ):
        raise RuntimeError("Check fleet activity before continuing")
    return state


if __name__ == "__main__":
    print(json.dumps(measure(), indent=2))
