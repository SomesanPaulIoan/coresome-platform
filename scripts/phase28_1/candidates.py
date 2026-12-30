"""Stage pinned commercial candidates sequentially through protected cache reservations."""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from scripts.phase25_1.reserve_cache import submit
from scripts.phase28.qualify import ControlBridge, CONTROL, KEY, request_ok


def wait_cache(rig, name):
    bridge = ControlBridge(KEY, CONTROL)
    try:
        until = time.monotonic() + 1800
        while time.monotonic() < until:
            state = request_ok(bridge, "GET", "/api/v1/overview")[1]
            host = next(h for h in state["hosts"] if h["host_id"] == rig)
            if not host["storage"]["cache_outstanding_bytes"]:
                if name and not any(e["cache_id"] == name and e["state"] == "ready"
                                    for e in host["model_cache"]["entries"]):
                    raise RuntimeError("Cache verification failed on " + rig)
                return
            time.sleep(8)
        raise TimeoutError("Cache still reserved on " + rig)
    finally:
        bridge.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=("rig1","rig2","rig3","rig4"))
    parser.add_argument("--sync", action="store_true")
    parser.add_argument("--generation", action="store_true")
    args = parser.parse_args()
    models = ["birefnet-lite"]
    if args.generation:
        if args.rig not in ("rig2", "rig3", "rig4"):
            parser.error("Generation trial requires a designated host")
        models += ["z-image-turbo-bf16","flux2-klein-base-4b"]
    wait_cache(args.rig, None)
    for name in models:
        result = submit(args.rig, name, sync=args.sync)
        print(time.time(), args.rig, name, result, flush=True)
        if result == "submitted":
            wait_cache(args.rig, name)
            print(time.time(), args.rig, name, submit(args.rig, name), flush=True)
