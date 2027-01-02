"""One internal reservation, bound to the existing host fence and signed probe."""

import argparse
import fcntl
import hashlib
import math
import os
import signal
import tempfile
import time
from pathlib import Path

from scripts.phase30profile.launch import ROOT, Bridge, Profile, archived, augment, q

HERE = Path(__file__).parent


class Dual(Profile):
    prefix = "longcat-dual-"

    def __init__(self, args):
        if args.mode == "cooperative":
            from scripts.dual.split_source import prepare

            prepare(self)
            return
        if args.mode in ("guided", "guided-buffer", "terminal"):
            from scripts.dual.compose import buffered, prepare

            prepare(self)
            if args.mode == "terminal":
                from scripts.dual.terminal import prepare as terminal
                if args.rig != "rig3":
                    raise ValueError("Terminal control requires the original 5080 host")
                terminal(self)
            if args.mode == "guided-buffer":
                if args.rig != "rig2":
                    raise ValueError("Buffer control is restricted to the 4090 pair")
                buffered(self)
            return
        if args.mode not in ("attention", "wan-attention", "queries"):
            raise ValueError("Invalid probe")
        self.limit = 390
        self.params = {"boards": 2}
        self.pins = dict([q.caps.WAN_CACHE])
        self.batches = []
        self.files = {"traffic.py": archived(ROOT, "inputs/traffic.py")}
        self.probe = augment(archived(ROOT, "inputs/probe.py").decode())
        self.mode = args.mode
        self.digest = hashlib.sha256(self.probe.encode()).hexdigest()
        if args.mode == "queries":
            from scripts.phase30.native import worker
            self.files["core.py"] = worker(archived(ROOT, "inputs/setup_case.py"))
            self.add(HERE.parent / "phase30/dense.py")
            self.add(HERE / "queries.py", "setup_case.py")
            return
        self.add(HERE.parent / "phase30profile/precision.py")
        self.params["heads"] = 32 if args.mode == "attention" else 40
        self.add(HERE / "micro.py", "setup_case.py")
        self.add(HERE / "timeline.py")
        self.add(HERE / "partition.py")

    def reserve(self, rows, rig, count, limit):
        assert rig in ("rig2","rig3","rig4") and count == 2 and limit == self.limit and 0 < limit <= 10800
        prior = [r for r in rows if r["name"].startswith(self.prefix + rig + "-")]
        assert all(r["stopped_at"] for r in prior)
        cost = sum(
            math.ceil(float(r["billable_seconds"])) * r["gpu_count"] for r in prior
        )
        assert all(r["gpu_count"] == 2 and 0 < float(r["billable_seconds"]) < math.inf for r in prior)
        assert cost + 2 * (limit + 180) <= 2 * 12000
        return cost


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=["rig1", "rig2", "rig3", "rig4"])
    parser.add_argument("mode", choices=["attention", "wan-attention", "guided", "guided-buffer", "cooperative", "queries", "terminal"])
    parser.add_argument("output", type=Path)
    parser.add_argument("--guided-reference", type=Path)
    parser.add_argument("--attended-internal-trial", action="store_true", required=True)
    parser.add_argument("--wait", action="store_true")
    args = parser.parse_args()
    if args.rig not in ("rig2", "rig3", "rig4"):
        parser.error("Use a qualified Video host. The original component canary is closed.")
    args.count = 2
    args.base4080 = False
    if not __debug__:
        parser.error("assertions required")
    os.umask(0o077)
    if args.mode in ("cooperative", "terminal"):
        from scripts.dual.split_source import reference

        control = reference(args.guided_reference, args.rig)
        if args.mode == "terminal":
            from scripts.dual.terminal import expected
            if control["receipt_sha256"] != expected()["control"]:
                parser.error("Require the original measured terminal control")
        print("Verified local comparison receipt", control["receipt_sha256"], flush=True)
    elif args.guided_reference:
        parser.error("Only cooperative and terminal modes accept a guided reference")
    task = Dual(args)
    task.script(["test", "test"])

    def stop(*_):
        raise KeyboardInterrupt

    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGTERM, stop)
    with (Path.home() / f".coresome-video29-{args.rig}.lock").open("a") as fence:
        fcntl.flock(fence, fcntl.LOCK_EX | (0 if args.wait else fcntl.LOCK_NB))
        bridge = Bridge()
        try:
            for _ in range(18):
                code, data = bridge.request("GET", "/api/v1/overview")
                if code != 200:
                    raise RuntimeError("No scheduler snapshot")
                host = next(h for h in data["hosts"] if h["host_id"] == args.rig)
                all_cards = [g for g in data["gpus"] if g["host_id"] == args.rig]
                if not all(
                    g["state"] == "MINING"
                    and not g.get("instance_id")
                    and not g.get("orphaned_local_claim")
                    for g in all_cards
                ):
                    raise RuntimeError("Independent rental present")
                eligible = [
                    g
                    for g in all_cards
                    if not q.reason(host, g) and g["commercial_qualified"]
                ]
                if (
                    host["storage"]["included_workspace_gib_per_gpu"] >= 5
                    and len(eligible) >= 2
                ):
                    break
                time.sleep(10)
            else:
                raise RuntimeError("No verified idle window")
            args.output.mkdir(mode=0o700)
            with tempfile.TemporaryDirectory() as work:
                q.run(args, bridge, Path(work), task)
        finally:
            bridge.close()


if __name__ == "__main__":
    main()
