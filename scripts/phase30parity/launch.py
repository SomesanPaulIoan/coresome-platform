"""Private same-rental movie test. No production model or package registration."""
import argparse
import base64
import fcntl
import hashlib
import math
import os
from pathlib import Path
import signal
import tempfile
from types import SimpleNamespace

from scripts.phase297.trials import Trial
from scripts.phase30profile.launch import ROOT, Bridge, q
from scripts.phase30parity.recipes import comparison, HERE

PREFIX = "video30parity-"
LIMIT = 39300
OUT = ROOT / "Parity"


def budget(rows, rig, count, limit):
    if rig not in ("rig2", "rig3") or count != 2 or limit != LIMIT:
        raise ValueError("Unsupported rotation")
    total = 0
    for row in rows:
        if row["name"].startswith(PREFIX + rig + "-"):
            seconds = float(row["billable_seconds"])
            if not row["stopped_at"] or row["gpu_count"] != count or not 0 < seconds < math.inf:
                raise ValueError("Reconcile internal intervals before continuing")
            total += count * math.ceil(seconds)
    # One full attempt plus at most ten minutes of early failure handling.
    if total > 600 * count:
        raise ValueError("Review costs before repeating an experiment")
    return total


class Rotation(Trial):
    prefix = PREFIX
    reserve = staticmethod(budget)
    limit = LIMIT
    mode = "rotation"

    def __init__(self, rig):
        ref, self.plans = comparison(rig, 2)
        self.pins = dict([q.caps.WAN_CACHE])
        self.batches = []
        self.files = {"cast0.png": ref, "switch.py": (HERE / "switch.py").read_bytes()}
        for i, plan in enumerate(self.plans, 1):
            self.files[f"program{i}.py"] = plan[2].encode()
        self.digest = hashlib.sha256(self.script(["a", "b"]).encode()).hexdigest()

    def script(self, selected):
        if len(set(selected)) != 2 or len(selected) != 2:
            raise ValueError("Two distinct devices required")
        image = base64.b64encode(self.files["cast0.png"]).decode()
        source = (f"expected={selected!r}\nplans={self.plans!r}\nlimit={self.limit}\nreference={image!r}\n"
                  + self.files["switch.py"].decode())
        compile(source, "rotation", "exec")
        return source

    def collect(self, folder, result, media):
        super().collect(folder, result, media)
        if result["result"] != "returned" or len(media) != 2 * len(self.plans):
            raise RuntimeError("Review failed step and retained outputs")


def idle(view, rig):
    host, = (h for h in view["hosts"] if h["host_id"] == rig)
    cards = [g for g in view["gpus"] if g["host_id"] == rig]
    return (rig in ("rig2", "rig3") and host["scheduling_enabled"] and host["status"] == "ONLINE"
            and host["operator_state"] == "NORMAL" and len(cards) >= 2
            and all(g["state"] == "MINING" and not g.get("instance_id") for g in cards)
            and all(i["status"] == "TERMINATED" for i in view["instances"] if i["host_id"] == rig))


def execute(rig):
    if not __debug__ or rig not in ("rig2", "rig3") or ROOT.is_symlink() or OUT.is_symlink():
        raise ValueError("Check qualification scope")
    job = Rotation(rig)
    OUT.mkdir(exist_ok=True, mode=0o700)
    dest = OUT / f"{rig}-2-rotation"
    args = SimpleNamespace(rig=rig, count=2, base4080=False, output=dest, mode=job.mode)

    def cancel(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGTERM, cancel)
    signal.signal(signal.SIGINT, cancel)
    with (Path.home() / f".coresome-video29-{rig}.lock").open("a") as fence:
        fcntl.flock(fence, fcntl.LOCK_EX | fcntl.LOCK_NB)
        bridge = Bridge()
        try:
            status, view = bridge.request("GET", "/api/v1/overview")
            if status != 200 or not idle(view, rig):
                raise ValueError("Reserved or unavailable host")
            dest.mkdir(mode=0o700)
            with tempfile.TemporaryDirectory() as work:
                q.run(args, bridge, Path(work), job)
        finally:
            bridge.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rig", choices=("rig2", "rig3"))
    p.add_argument("--attended-rotation", required=True, action="store_true")
    os.umask(0o077)
    execute(p.parse_args().rig)
