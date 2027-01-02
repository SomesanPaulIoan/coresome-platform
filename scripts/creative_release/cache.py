"""Publish only the reviewed FP8 mixed manifest through the existing capacity reservation API."""

import argparse
import fcntl
import json
import shlex
import subprocess
from pathlib import Path

from coresome.creator_capabilities import IMAGE_PRO_CACHE
from coresome.model_cache import validate_manifest
from scripts.creative.stage import compare_manifest, fetch_upstream
from scripts.creative_release.agent import BUDGET, GIB, HOST, ROOT, VERSION, rollout
from scripts.phase21_2.reserve_candidate import INSTALL, ssh_base
from scripts.phase28_1.cache import CONTROL, KEY, ControlBridge, request_ok

CACHE, REV = IMAGE_PRO_CACHE
MANIFEST = ROOT / "models/candidates" / (CACHE + ".json")


def reviewed(raw):
    data = json.loads(raw)
    assert (data["cache_id"], data["revision"]) == IMAGE_PRO_CACHE
    assert (
        data["license"]["spdx"] == "Apache-2.0"
        and data["license"]["redistribution_allowed"] is True
    )
    assert data["total_bytes"] == 30172239743 and all(
        f["path"].endswith(".safetensors") for f in data["files"]
    )
    validate_manifest(data, budget_bytes=BUDGET * GIB)
    pins = {
        (f.get("repository", data["model_id"]), f.get("revision", REV))
        for f in data["files"]
    }
    if compare_manifest(data, {k: fetch_upstream(*k) for k in sorted(pins)}):
        raise RuntimeError("Unexpected upstream LFS identity")
    return data["total_bytes"]


def submit(sync):
    raw = MANIFEST.read_bytes()
    size = reviewed(raw)
    bridge = ControlBridge(KEY, CONTROL)
    try:

        def preflight():
            h, busy = rollout.status(bridge, HOST)
            c, s = h["model_cache"], h["storage"]
            if any(
                e["cache_id"] == CACHE
                and e["revision"] == REV
                and e["state"] == "ready"
                for e in c["entries"]
            ):
                return "ready"
            if not sync:
                return "verified"
            assert (
                not busy
                and not s["cache_outstanding_bytes"]
                and h["agent_version"] == VERSION
            )
            assert (
                h["scheduling_enabled"]
                and h["operator_state"] == "NORMAL"
                and h["status"] == "ONLINE"
            )
            assert (
                c["budget_bytes"] == BUDGET * GIB
                and min(
                    c["free_bytes"],
                    s["remaining_uncommitted_bytes"],
                    s["physical_available_bytes"] - s["mandatory_reserve_bytes"],
                )
                > size
            )

        state = preflight()
        if state:
            return state
        controller = ssh_base(KEY, "root", CONTROL)
        for role in ("controller", "agent"):
            cmd = ["python3", "-c", INSTALL, role, CACHE, REV]
            result = subprocess.run(
                controller + [shlex.join(cmd)]
                if role == "controller"
                else ["sudo", "-n", *cmd],
                check=False,
                input=raw,
                capture_output=True,
                timeout=40,
            )
            if result.returncode:
                raise RuntimeError("Recheck backup and pinned manifest on " + role)
            if role == "controller":
                token = result.stdout.decode().strip()
        scoped = ControlBridge(KEY, CONTROL, token_file=token)
        try:
            assert preflight() is None
            request_ok(
                scoped,
                "POST",
                f"/api/v1/model-cache/hosts/{HOST}/sync",
                body={"cache_ids": [CACHE]},
            )
        finally:
            scoped.close()
        return "submitted"
    finally:
        bridge.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sync", action="store_true")
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    with (Path.home() / ".coresome-video29-rig2.lock").open("a") as fence:
        if args.sync:
            fcntl.flock(fence, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(submit(args.sync))
