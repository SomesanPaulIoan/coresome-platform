#!/usr/bin/env python3
"""Stage or activate the isolated 81-frame Wan profile on the Rig 2 agent."""

import argparse
import hashlib
import json
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.live_qualification import ControlBridge, host_snapshot, request_ok, ssh_base, wait_for


BASE = "1bab4f7"
VERSION = "0.4.24-wan-native"
HOST = "rig2"
CONTROLLER = "100.119.169.43"
PROFILE_PATH = "coresome/creator_capabilities.py"
WORKER_PATH = "coresome/creator_a14b.py"
QUEUE_PATH = "coresome/creator_queue.py"
ROLLBACK_PATH = "/opt/coresome/releases/0.4.20"
RELEASE_PATH = "/opt/coresome/releases/" + VERSION


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_proof():
    folder = ROOT / "docs/evidence/phase22/wan-native/480x832-81"
    record = json.loads((folder / "benchmark.json").read_text())
    sample = record["workload"]
    if not (record["rig"] == HOST and record["gpu_count"] == 4 and record["terminated"]
            and record["unrelated_miners_verified"] == 1 and record["power_limits_unchanged"]
            and sample["full_decode_frames"] == sample["native_frames"] == 81 and sample["native_fps"] == 16
            and (sample["native_width"], sample["native_height"]) == (480, 832)
            and sample["sha256"] == digest(folder / "sample.mp4")):
        raise RuntimeError("The exact physical vertical qualification is missing.")
    return record


def make_archive(root, proof):
    source = root / "source"
    source.mkdir()
    producer = subprocess.Popen(["git", "archive", BASE], cwd=ROOT, stdout=subprocess.PIPE)
    assert producer.stdout is not None
    with producer.stdout:
        subprocess.run(["tar", "-x", "-C", str(source)], stdin=producer.stdout, check=True, timeout=60)
    if producer.wait(timeout=10) != 0:
        raise RuntimeError("The validated deployed source revision is unavailable.")
    if digest(source / WORKER_PATH) != proof["source_sha256"]["creator_a14b.py"]:
        raise RuntimeError("The deployed worker differs from the measured worker.")
    before = {name: digest(source / name) for name in (PROFILE_PATH, WORKER_PATH, QUEUE_PATH)}

    def replace(name, old, updated):
        path = source / name
        contents = path.read_text()
        if contents.count(old) != 1:
            raise RuntimeError(f"Unexpected source layout: {name}")
        path.write_text(contents.replace(old, updated))

    replace("coresome/__init__.py", '__version__ = "0.4.20"', f'__version__ = "{VERSION}"')
    replace(PROFILE_PATH, '"native_sizes": [{"size": (832, 480), "frames": (49,)}],',
            '"native_sizes": [{"size": (832, 480), "frames": (49,)}, {"size": (480, 832), "frames": (81,)}],')
    replace(PROFILE_PATH, '"presets": [_preset("16:9", "Landscape", (832, 480), (832, 468))],',
            '"presets": [_preset(*preset) for preset in WAN_ASPECTS if preset[0] in ("16:9", "9:16")],')
    replace(PROFILE_PATH, 'length = integer(body.get("length", caps["default_frames"]), "Frame count")',
            'default = caps["default_frames"] if caps["default_frames"] in allowed else allowed[0]\n'
            '        length = integer(body.get("length", default), "Frame count")')
    replace(QUEUE_PATH, "{(832, 480, 49, 20, False): 226.268}",
            "{(832, 480, 49, 20, False): 226.268, (480, 832, 81, 20, False): 446.306}")
    check = """
from coresome import creator_capabilities as caps
result = caps.studio_resolution({"aspect": "9:16"}, caps.A14B)
assert (result["width"], result["height"], result["length"], result["fps"]) == (480, 832, 81, 16)
assert (result["output_width"], result["output_height"]) == (468, 832)
assert caps.studio_resolution({"aspect": "16:9"}, caps.A14B)["length"] == 49
try:
    caps.studio_resolution({"aspect": "9:16", "length": 121}, caps.A14B)
except ValueError:
    pass
else:
    raise AssertionError("An unqualified frame count is exposed.")
"""
    subprocess.run([sys.executable, "-B", "-c", check], cwd=source, check=True, timeout=20)
    subprocess.run(["bash", str(source / "scripts/phase2b2/build-agent-release.sh"), str(source), str(root)],
                   cwd=source, check=True, timeout=60, stdout=subprocess.DEVNULL)
    after = {name: digest(source / name) for name in before}
    return root / f"coresome-agent-{VERSION}.tar.gz", before, after


def host_status(bridge):
    snapshot = request_ok(bridge, "GET", "/api/v1/overview")[1]
    host = next(item for item in snapshot["hosts"] if item["host_id"] == HOST)
    busy = any(item["host_id"] == HOST and item["status"] in {
        "RESERVED", "PROVISIONING", "READY", "STOPPING", "STARTING", "TERMINATING", "INTERRUPTED",
    } for item in snapshot["instances"])
    return host, busy or any(item["host_id"] == HOST and item.get("instance_id") for item in snapshot["gpus"])


def stage(archive, controller):
    upload = """
import hashlib, json, os, sys, tempfile
from pathlib import Path
version, expected = sys.argv[1:]
root = Path(json.loads(Path('/etc/coresome/config.json').read_text())['releases_dir'])
if not root.is_dir() or root.is_symlink():
    raise SystemExit('Unexpected agent artifact directory')
target = root / ('coresome-agent-' + version + '.tar.gz')
contents = sys.stdin.buffer.read(16 * 1024**2 + 1)
if len(contents) > 16 * 1024**2 or hashlib.sha256(contents).hexdigest() != expected:
    raise SystemExit('The uploaded release failed SHA-256 verification')
if target.exists():
    if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest() != expected:
        raise SystemExit('A conflicting agent artifact exists')
    raise SystemExit(0)
with tempfile.NamedTemporaryFile(dir=root, prefix='.wan-agent-') as staged:
    staged.write(contents)
    staged.flush()
    os.fchown(staged.fileno(), 0, root.stat().st_gid)
    os.fchmod(staged.fileno(), 0o640)
    os.fsync(staged.fileno())
    os.link(staged.name, target)
"""
    subprocess.run(controller + [shlex.join(["python3", "-c", upload, VERSION, digest(archive)])],
                   input=archive.read_bytes(), check=True, timeout=60)


def activate(bridge, controller, audit_key, archive, before, after):
    host, busy = host_status(bridge)
    if busy or host["operator_state"] != "NORMAL" or host["agent_version"] != "0.4.20":
        raise RuntimeError("Rig 2 must be idle and running its verified baseline before activation.")
    local = ["sudo", "-n", "python3"]
    roll = """
import os
from pathlib import Path
root = Path('/opt/coresome')
target = root / 'releases/0.4.20'
if not target.is_dir() or target.is_symlink():
    raise SystemExit('The rollback target is unavailable')
link = root / ('.wan-native-rollback-' + str(os.getpid()))
link.symlink_to(target)
os.replace(link, root / 'current')
"""
    stage(archive, controller)
    endpoint = "/api/v1/hosts/rig2/operator-state"
    request_ok(bridge, "POST", endpoint, body={"state": "MAINTENANCE", "reason": "Install measured Wan vertical profile"})
    restore_scheduling = True
    changed = False
    try:
        _, busy = host_status(bridge)
        if busy:
            raise RuntimeError("An allocation arrived before the update fence. Leave it undisturbed.")
        if inspect_local(ROLLBACK_PATH) != before or Path(RELEASE_PATH).exists():
            raise RuntimeError("The deployed helper checksums or release path differ from expectations.")
        initial = host_snapshot(HOST, audit_key)
        if len(initial["miners"]) != 5:
            raise RuntimeError("Expected five healthy miners during the fenced rollout.")
        changed = True
        request_ok(bridge, "POST", "/api/v1/hosts/rig2/update", body={"version": VERSION, "sha256": digest(archive)})
        wait_for(lambda: host_status(bridge)[0]["agent_version"] == VERSION, timeout=120, interval=3,
                 label="the new agent heartbeat")
        observed = host_snapshot(HOST, audit_key)
        if inspect_local(RELEASE_PATH) != after or observed["miners"] != initial["miners"] or observed["power_limits"] != initial["power_limits"]:
            raise RuntimeError("Runtime identity, miner identity or power settings changed during activation.")
        return {"release": VERSION, "source_base_commit": BASE, "rollback_release": "0.4.20",
                "archive_sha256": digest(archive), "installed_helper_sha256": after,
                "uninterrupted_miners": len(observed["miners"]), "power_limits_unchanged": True, "agent_online": True}
    except BaseException:
        if changed:
            restore_scheduling = False
            subprocess.run(local + ["-c", roll], check=True, timeout=15)
            subprocess.run(["sudo", "-n", "systemctl", "restart", "coresome-agent.service"], check=True, timeout=30)
            wait_for(lambda: host_status(bridge)[0]["agent_version"] == "0.4.20", timeout=120, interval=3,
                     label="the restored agent heartbeat")
            restore_scheduling = True
        raise
    finally:
        if restore_scheduling:
            request_ok(bridge, "POST", endpoint, body={"state": "NORMAL", "reason": "Wan vertical profile maintenance complete"})


def inspect_local(target):
    # This release helper runs on Rig 2 and never opens a remote agent shell.
    current = Path("/opt/coresome/current").resolve(strict=True)
    if str(current) != target:
        raise RuntimeError("Unexpected local current release path.")
    files = (PROFILE_PATH, WORKER_PATH, QUEUE_PATH)
    observed = subprocess.check_output(["sudo", "-n", "sha256sum", *(str(current / name) for name in files)],
                                       text=True, timeout=15).splitlines()
    return {name: row.split()[0] for name, row in zip(files, observed, strict=True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--activate", action="store_true", help="Update the idle Rig 2 agent after verification.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new release evidence path.")
    proof = source_proof()
    with tempfile.TemporaryDirectory(prefix="coresome-wan-native-release-") as directory:
        archive, before, after = make_archive(Path(directory), proof)
        result = {"release": VERSION, "source_base_commit": BASE, "archive_sha256": digest(archive), "activated": False}
        if args.activate:
            vps_key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            command = ssh_base(vps_key, "root", CONTROLLER)
            bridge = ControlBridge(vps_key, CONTROLLER)
            try:
                result.update(activate(bridge, command, Path.home() / ".ssh/pcg-rig-audit-ed25519", archive, before, after))
                result["activated"] = True
            finally:
                bridge.close()
        args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
