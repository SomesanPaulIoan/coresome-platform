#!/usr/bin/env python3
"""Release the exact managed Blackwell candidate to the idle six-GPU host."""

import argparse
import hashlib
import json
import re
import shlex
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps
from scripts.phase22 import release_wan_native as wan
from scripts.phase22.deploy_docs import BACKUP_STATUS, verify_backup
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


def verify_evidence(revision=None):
    candidate = {}
    for name in HELPERS:
        path = f"coresome/{name}.py"
        candidate[name] = git_file(revision, path) if revision else (ROOT / path).read_bytes()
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


def make_archive(root, revision, helpers, *, baseline=BASE, baseline_version=BASE_VERSION, version=VERSION,
                 extra_helpers=()):
    source = root / "source"
    source.mkdir()
    files = ("coresome", "packaging", "examples", "models/cache", "containers/jupyter/examples", "scripts/phase2b2")
    archive = subprocess.check_output(["git", "archive", baseline, *files], cwd=ROOT, timeout=20)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=archive, check=True, timeout=15)
    paths = {f"coresome/{name}.py": data for name, data in helpers.items()}
    paths["coresome/workloads.py"] = git_file(revision, "coresome/workloads.py")
    paths["coresome/training_studio.py"] = git_file(revision, "coresome/training_studio.py")
    paths.update({f"coresome/{name}.py": git_file(revision, f"coresome/{name}.py") for name in extra_helpers})
    paths["coresome/__init__.py"] = git_file(baseline, "coresome/__init__.py").replace(
        baseline_version.encode(), version.encode(),
    )
    before = {name: wan.digest(source / name) for name in paths if (source / name).is_file()}
    for name, data in paths.items():
        (source / name).write_bytes(data)
    if "runtime_supervisor" in extra_helpers:
        training = source / "coresome/training_helpers"
        training.mkdir(exist_ok=True)
        for name in ("finetune_lora.py", "training_dataset.py"):
            (training / name).write_bytes(git_file(revision, f"examples/{name}"))
    subprocess.run(["bash", str(source / "scripts/phase2b2/build-agent-release.sh"), str(source), str(root)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    package = root / f"coresome-agent-{version}.tar.gz"
    installed = {name: wan.digest(source / name) for name in paths}
    if "runtime_supervisor" in extra_helpers:
        for name in ("finetune_lora.py", "training_dataset.py"):
            packed = f"coresome/training_helpers/{name}"
            expected = wan.digest(source / packed)
            bundled = subprocess.check_output(["tar", "-xzOf", str(package), "./" + packed], timeout=10)
            if hashlib.sha256(bundled).hexdigest() != expected:
                raise RuntimeError(f"The packaged training helper does not match the candidate: {name}")
            installed[packed] = expected
    return package, before, installed


def status(bridge, rig):
    overview = request_ok(bridge, "GET", "/api/v1/overview")[1]
    host = next(item for item in overview["hosts"] if item["host_id"] == rig)
    active = any(item["host_id"] == rig and item["status"] in {
        "RESERVED", "PROVISIONING", "READY", "STOPPING", "STARTING", "TERMINATING", "INTERRUPTED",
    } for item in overview["instances"])
    claims = any(item["host_id"] == rig and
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
    sudo_run(remote, ["python3", "-c", script, version, json.dumps(files)], timeout=20)


def sudo_run(remote, command, *, timeout):
    command = ["sudo", "-n", *command]
    subprocess.run(remote + [shlex.join(command)] if remote else command, check=True, timeout=timeout)


def verify_agent_backup(controller):
    status_bytes = subprocess.check_output(controller + [shlex.join(["cat", str(BACKUP_STATUS)])], timeout=20)
    return verify_backup(json.loads(status_bytes))


def activate(bridge, remote, controller, audit, archive, before, after, *, rig=HOST, baseline=BASE_VERSION,
             version=VERSION, miner_count=6, feature="Wan Blackwell", on_switch=None, verify_power_change=None):
    host, busy = status(bridge, rig)
    if busy or host["operator_state"] != "NORMAL" or host["agent_version"] != baseline:
        raise RuntimeError("The target host is in use or the baseline changed.")
    verify_remote(remote, baseline, before)
    wan.stage(archive, controller, version)
    endpoint = f"/api/v1/hosts/{rig}/operator-state"
    request_ok(bridge, "POST", endpoint, body={"state": "MAINTENANCE", "reason": f"Install measured {feature} profile"})
    restore_scheduling = True
    changing = False
    try:
        if status(bridge, rig)[1]:
            raise RuntimeError("An allocation arrived before the update fence.")
        started = time.time()
        initial = host_snapshot(rig, audit)
        if len(initial["miners"]) != miner_count:
            raise RuntimeError("The target host is not fully restored from its qualification.")
        changing = True
        request_ok(bridge, "POST", f"/api/v1/hosts/{rig}/update",
                   body={"version": version, "sha256": wan.digest(archive)})
        wait_for(lambda: status(bridge, rig)[0]["agent_version"] == version, timeout=120, interval=3,
                 label="the updated agent heartbeat")
        verify_remote(remote, version, after)
        if on_switch:
            on_switch(remote, version)
        final = host_snapshot(rig, audit)
        if final["miners"] != initial["miners"]:
            raise RuntimeError("Miner or power state changed during the fenced rollout.")
        unchanged = final["power_limits"] == initial["power_limits"]
        if not unchanged and (verify_power_change is None or not verify_power_change(
                remote, initial["power_limits"], final["power_limits"], started)):
            raise RuntimeError("Miner or power state changed during the fenced rollout.")
        return {"release": version, "baseline": baseline, "agent_online": True, "rig": rig,
                "archive_sha256": wan.digest(archive), "uninterrupted_miners": miner_count, "power_limits_unchanged": unchanged}
    except BaseException:
        if changing:
            restore_scheduling = False
            rollback = """
import os
import sys
from pathlib import Path
root = Path('/opt/coresome')
target = root / 'releases' / sys.argv[1]
assert target.is_dir() and not target.is_symlink()
link = root / ('.wan-rollback-' + str(os.getpid()))
link.symlink_to(target)
os.replace(link, root / 'current')
"""
            sudo_run(remote, ["python3", "-c", rollback, baseline], timeout=20)
            sudo_run(remote, ["systemctl", "restart", "coresome-agent.service"], timeout=30)
            wait_for(lambda: status(bridge, rig)[0]["agent_version"] == baseline, timeout=120, interval=3,
                     label="the restored agent heartbeat")
            verify_remote(remote, baseline, before)
            if on_switch:
                on_switch(remote, baseline)
            restore_scheduling = True
        raise
    finally:
        if restore_scheduling:
            request_ok(bridge, "POST", endpoint, body={"state": "NORMAL", "reason": f"{feature} maintenance complete"})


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
            key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            controller = ssh_base(key, "root", wan.CONTROLLER)
            backup = verify_agent_backup(controller)
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                record.update(activate(bridge, ssh_base(audit, *HOSTS[HOST]), controller, audit, archive, before, after),
                              activated=True, backup=backup)
            finally:
                bridge.close()
        with args.output.open("x") as output:
            json.dump(record, output, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
