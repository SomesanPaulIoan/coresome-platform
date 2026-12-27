#!/usr/bin/env python3
"""Release the exact managed Blackwell candidate to the idle six-GPU host."""

import argparse
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps
from scripts.phase22 import release_wan_native as wan
from scripts.phase22.deploy_docs import verify_backup
from tools.live_qualification import ControlBridge, HOSTS, host_snapshot, request_ok, ssh_base, wait_for


HOST = "rig3"
BASE = "992a828"
BASE_VERSION = "0.4.23"
VERSION = "0.4.30-wan-blackwell"
EVIDENCE = ROOT / "docs/evidence/phase22-1"
HELPERS = (
    "application_server", "creator_a14b", "creator_capabilities", "creator_media", "creator_queue",
    "creator_qwen_image", "creator_storyboard", "creator_storyboard_cpu", "creator_wan_i2v",
)


def git_file(revision, path):
    return subprocess.check_output(["git", "show", f"{revision}:{path}"], cwd=ROOT, timeout=20)


def verify_evidence(revision):
    candidate = {name: git_file(revision, f"coresome/{name}.py") for name in HELPERS}
    fingerprints = {name: hashlib.sha256(source).hexdigest() for name, source in candidate.items()}
    for count in (5, 6):
        root = EVIDENCE / f"wan-managed-{count}x5080"
        result = json.loads((root / "benchmark.json").read_bytes())
        proof = result["workload"]
        if not (
            result["rig"] == HOST and result["gpu_count"] == count
            and result["gpu_models"] == ["NVIDIA GeForce RTX 5080"] and result["terminated"]
            and result["unrelated_miners_verified"] == 6 - count and result["power_limits_unchanged"]
            and result["registry_digest"] == caps.WAN_IMAGE and result["image_id"] == caps.CLASSIC_CREATIVE_IMAGE
            and result["model_id"] == caps.A14B_SCOPE and result["source_sha256"] == fingerprints
            and result["preflight_target_claims"] == 0 and result["managed_candidate_routes"]
            and proof["cancelled_worker_reaped"] and proof["export_full_decode"] and proof["frame_previews"]
            and proof["stop_start"]["workspace_storage_retained"] and proof["stop_start"]["outputs_verified"] == 2
            and wan.digest(root / "sample.mp4") == proof["sha256"]
        ):
            raise RuntimeError(f"The measured candidate does not match the prepared {count}-GPU release.")
    return candidate


def make_archive(root, revision, helpers):
    source = root / "source"
    source.mkdir()
    files = ("coresome", "packaging", "examples", "models/cache", "containers/jupyter/examples", "scripts/phase2b2")
    archive = subprocess.check_output(["git", "archive", BASE, *files], cwd=ROOT, timeout=20)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=archive, check=True, timeout=15)
    paths = {f"coresome/{name}.py": data for name, data in helpers.items()}
    paths["coresome/workloads.py"] = git_file(revision, "coresome/workloads.py")
    paths["coresome/training_studio.py"] = git_file(revision, "coresome/training_studio.py")
    paths["coresome/__init__.py"] = git_file(BASE, "coresome/__init__.py").replace(
        BASE_VERSION.encode(), VERSION.encode(),
    )
    before = {name: wan.digest(source / name) for name in paths if (source / name).is_file()}
    for name, data in paths.items():
        (source / name).write_bytes(data)
    subprocess.run(["bash", str(source / "scripts/phase2b2/build-agent-release.sh"), str(source), str(root)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    return root / f"coresome-agent-{VERSION}.tar.gz", before, {name: wan.digest(source / name) for name in paths}


def status(bridge):
    overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
    host = next(item for item in overview["hosts"] if item["host_id"] == HOST)
    active = any(item["host_id"] == HOST and item["status"] in {
        "RESERVED", "PROVISIONING", "READY", "STOPPING", "STARTING", "TERMINATING", "INTERRUPTED",
    } for item in overview["instances"])
    claims = any(item["host_id"] == HOST and
                 (item.get("instance_id") or item.get("orphaned_local_claim")) for item in overview["gpus"])
    return host, active or claims


def verify_remote(remote, version, files):
    script = """
import hashlib, json, sys
from pathlib import Path
expected = json.loads(sys.argv[2])
root = Path('/opt/coresome/current').resolve(strict=True)
assert root == Path('/opt/coresome/releases') / sys.argv[1]
assert all(hashlib.sha256((root / path).read_bytes()).hexdigest() == digest for path, digest in expected.items())
"""
    subprocess.run(remote + [shlex.join(["sudo", "-n", "python3", "-c", script, version, json.dumps(files)])],
                   check=True, timeout=20)


def activate(bridge, remote, controller, audit, archive, before, after):
    host, busy = status(bridge)
    if busy or host["operator_state"] != "NORMAL" or host["agent_version"] != BASE_VERSION:
        raise RuntimeError("The target host is in use or the baseline changed.")
    verify_remote(remote, BASE_VERSION, before)
    wan.stage(archive, controller, VERSION)
    endpoint = f"/api/v1/hosts/{HOST}/operator-state"
    request_ok(bridge, "POST", endpoint, body={"state": "MAINTENANCE", "reason": "Install measured Wan Blackwell profile"})
    restore_scheduling = True
    changing = False
    try:
        if status(bridge)[1]:
            raise RuntimeError("An allocation arrived before the update fence.")
        initial = host_snapshot(HOST, audit)
        if len(initial["miners"]) != 6:
            raise RuntimeError("The target host is not fully restored from its qualification.")
        changing = True
        request_ok(bridge, "POST", f"/api/v1/hosts/{HOST}/update",
                   body={"version": VERSION, "sha256": wan.digest(archive)})
        wait_for(lambda: status(bridge)[0]["agent_version"] == VERSION, timeout=120, interval=3,
                 label="the managed Wan Blackwell agent heartbeat")
        verify_remote(remote, VERSION, after)
        if host_snapshot(HOST, audit) != initial:
            raise RuntimeError("Miner or power state changed during the fenced rollout.")
        return {"release": VERSION, "baseline": BASE_VERSION, "agent_online": True,
                "archive_sha256": wan.digest(archive), "uninterrupted_miners": 6, "power_limits_unchanged": True}
    except BaseException:
        if changing:
            restore_scheduling = False
            rollback = """
import os
from pathlib import Path
root = Path('/opt/coresome')
target = root / 'releases' / '0.4.23'
assert target.is_dir() and not target.is_symlink()
link = root / ('.wan-rollback-' + str(os.getpid()))
link.symlink_to(target)
os.replace(link, root / 'current')
"""
            subprocess.run(remote + [shlex.join(["sudo", "-n", "python3", "-c", rollback])], check=True, timeout=20)
            subprocess.run(remote + ["sudo -n systemctl restart coresome-agent.service"], check=True, timeout=30)
            wait_for(lambda: status(bridge)[0]["agent_version"] == BASE_VERSION, timeout=120, interval=3,
                     label="the restored agent heartbeat")
            verify_remote(remote, BASE_VERSION, before)
            restore_scheduling = True
        raise
    finally:
        if restore_scheduling:
            request_ok(bridge, "POST", endpoint, body={"state": "NORMAL", "reason": "Wan Blackwell maintenance complete"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if args.output.exists() or not re.fullmatch(r"[a-f0-9]{7,40}", args.source_commit):
        parser.error("Provide a committed source revision and a new evidence path.")
    helpers = verify_evidence(args.source_commit)
    with tempfile.TemporaryDirectory(prefix="coresome-wan-blackwell-release-") as directory:
        archive, before, after = make_archive(Path(directory), args.source_commit, helpers)
        record = {"release": VERSION, "source_commit": args.source_commit, "activated": False,
                  "archive_sha256": wan.digest(archive)}
        if args.activate:
            backup = verify_backup()
            key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                record.update(activate(bridge, ssh_base(audit, *HOSTS[HOST]),
                                       ssh_base(key, "root", wan.CONTROLLER), audit, archive, before, after),
                              activated=True, backup=backup)
            finally:
                bridge.close()
        with args.output.open("x") as output:
            json.dump(record, output, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
