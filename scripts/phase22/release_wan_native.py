#!/usr/bin/env python3
"""Stage or activate exact verified native Wan profiles on the Rig 2 agent."""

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
from scripts.phase22.qualify_wan_native import GPU, caps, exact_clock_exporter


BASE = "1bab4f7"
VERTICAL_RELEASE = "0.4.24-wan-native"
LANDSCAPE_RELEASE = "0.4.25-wan-native"
EXTENDED_RELEASE = "0.4.26-wan-native"
SUPPLEMENTAL_RELEASE = "0.4.28-wan-native"
HOST = "rig2"
CONTROLLER = "100.119.169.43"
PROFILE_PATH = "coresome/creator_capabilities.py"
WORKER_PATH = "coresome/creator_a14b.py"
QUEUE_PATH = "coresome/creator_queue.py"
MEDIA_PATH = "coresome/creator_media.py"
EXTENDED_CASES = {
    "vertical-161": ((384, 672), 161, "9:16 Compact", "Vertical", (378, 672)),
    "vertical-193": ((384, 672), 193, "9:16 Compact", "Vertical", (378, 672)),
    "landscape-720": ((1280, 720), 49, "16:9 HD", "720p landscape", (1280, 720)),
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_proof(width, height, frames):
    folder = ROOT / f"docs/evidence/phase22/wan-native/{width}x{height}-{frames}"
    record = json.loads((folder / "benchmark.json").read_text())
    sample = record["workload"]
    expected_placement = {"high_noise": "cuda:0", "low_noise": "cuda:1", "text_encoder": "cuda:2", "vae": "cuda:3"}
    placement = sample["runtime"]["parameter_placement"]
    if not (record["rig"] == HOST and record["gpu_count"] == 4 and record["gpu_models"] == [GPU]
            and record["image_id"] == record["registry_digest"] == caps.WAN_IMAGE
            and record["gpu_driver_versions"] == ["580.178.04"] and record["terminated"]
            and record["unrelated_miners_verified"] == 1 and record["power_limits_unchanged"]
            and len(placement) == 5 and all(stage == expected_placement for stage in placement.values())
            and sample["full_decode_frames"] == sample["native_frames"] == frames and sample["native_fps"] == 16
            and (sample["native_width"], sample["native_height"]) == (width, height)
            and sample["sha256"] == digest(folder / "sample.mp4")):
        raise RuntimeError("The exact physical native Wan qualification is missing.")
    return record


def make_archive(root, proof, landscape, additional=(), version=None):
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
    checked = (PROFILE_PATH, WORKER_PATH, QUEUE_PATH, MEDIA_PATH)
    before = {name: digest(source / name) for name in checked}

    def replace(name, old, updated):
        path = source / name
        contents = path.read_text()
        if contents.count(old) != 1:
            raise RuntimeError(f"Unexpected source layout: {name}")
        path.write_text(contents.replace(old, updated))

    version = version or (EXTENDED_RELEASE if additional else LANDSCAPE_RELEASE if landscape else VERTICAL_RELEASE)
    replace("coresome/__init__.py", '__version__ = "0.4.20"', f'__version__ = "{version}"')
    replace(PROFILE_PATH, '"native_sizes": [{"size": (832, 480), "frames": (49,)}],',
            '"native_sizes": [{"size": (832, 480), "frames": (49,)}, {"size": (480, 832), "frames": (81,)}],')
    replace(PROFILE_PATH, '"presets": [_preset("16:9", "Landscape", (832, 480), (832, 468))],',
            '"presets": [_preset(*preset) for preset in WAN_ASPECTS if preset[0] in ("16:9", "9:16")],')
    replace(PROFILE_PATH, 'length = integer(body.get("length", caps["default_frames"]), "Frame count")',
            'default = caps["default_frames"] if caps["default_frames"] in allowed else allowed[0]\n'
            '        length = integer(body.get("length", default), "Frame count")')
    replace(QUEUE_PATH, "{(832, 480, 49, 20, False): 226.268}",
            "{(832, 480, 49, 20, False): 226.268, (480, 832, 81, 20, False): 446.306}")
    if landscape:
        before = {name: digest(source / name) for name in checked}
        exporter = exact_clock_exporter()
        if (hashlib.sha256(exporter.encode()).hexdigest() != landscape["source_sha256"]["creator_media.py"]
                or before[WORKER_PATH] != landscape["source_sha256"]["creator_a14b.py"]):
            raise RuntimeError("The installed worker and exporter must match the measured landscape run.")
        (source / MEDIA_PATH).write_text(exporter)
        replace(PROFILE_PATH, '{"size": (832, 480), "frames": (49,)}',
                '{"size": (832, 480), "frames": (49, 121)}')
        replace(QUEUE_PATH, "(480, 832, 81, 20, False): 446.306}",
                "(480, 832, 81, 20, False): 446.306, "
                f"(832, 480, 121, 20, False): {float(landscape['workload']['elapsed_seconds'])!r}" + "}")
    if additional:
        before = {name: digest(source / name) for name in checked}
        original_sizes = [{"size": (832, 480), "frames": (49, 121)}, {"size": (480, 832), "frames": (81,)}]
        extra_sizes, extra_presets, extra_metrics = {}, {}, []
        for case in additional:
            (width, height), frames, preset_id, label, output = EXTENDED_CASES[case]
            verified = source_proof(width, height, frames)
            if (before[MEDIA_PATH] != verified["source_sha256"]["creator_media.py"]
                    or before[WORKER_PATH] != verified["source_sha256"]["creator_a14b.py"]):
                raise RuntimeError(f"The measured runtime differs for {case}.")
            extra_sizes.setdefault((width, height), []).append(frames)
            extra_presets[preset_id] = f"_preset({preset_id!r}, {label!r}, {(width, height)!r}, {output!r})"
            extra_metrics.append(f"{(width, height, frames, 20, False)!r}: {float(verified['workload']['elapsed_seconds'])!r}")
        sizes = original_sizes + [{"size": size, "frames": tuple(sorted(frames))} for size, frames in extra_sizes.items()]
        replace(PROFILE_PATH, '"native_sizes": [{"size": (832, 480), "frames": (49, 121)}, {"size": (480, 832), "frames": (81,)}],',
                f'"native_sizes": {sizes!r},')
        preset_code = '"presets": [_preset(*preset) for preset in WAN_ASPECTS if preset[0] in ("16:9", "9:16")],'
        replace(PROFILE_PATH, preset_code, preset_code[:-1] + " + [" + ", ".join(extra_presets.values()) + "],")
        previous_benchmark = f"(832, 480, 121, 20, False): {float(landscape['workload']['elapsed_seconds'])!r}" + "}"
        replace(QUEUE_PATH, previous_benchmark, previous_benchmark[:-1] + ", " + ", ".join(extra_metrics) + "}")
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
    if landscape:
        check += """
assert caps.studio_resolution({"aspect": "16:9", "length": 121}, caps.A14B)["length"] == 121
"""
    for case in additional:
        _, frames, preset_id, _, output = EXTENDED_CASES[case]
        check += (f'result = caps.studio_resolution({{"aspect": {preset_id!r}, "length": {frames}}}, caps.A14B)\n'
                  f'assert result["length"] == {frames} and (result["output_width"], result["output_height"]) == {output!r}\n')
    subprocess.run([sys.executable, "-B", "-c", check], cwd=source, check=True, timeout=20)
    subprocess.run(["bash", str(source / "scripts/phase2b2/build-agent-release.sh"), str(source), str(root)],
                   cwd=source, check=True, timeout=60, stdout=subprocess.DEVNULL)
    after = {name: digest(source / name) for name in before}
    return root / f"coresome-agent-{version}.tar.gz", before, after


def host_status(bridge):
    snapshot = request_ok(bridge, "GET", "/api/v1/overview")[1]
    host = next(item for item in snapshot["hosts"] if item["host_id"] == HOST)
    busy = any(item["host_id"] == HOST and item["status"] in {
        "RESERVED", "PROVISIONING", "READY", "STOPPING", "STARTING", "TERMINATING", "INTERRUPTED",
    } for item in snapshot["instances"])
    return host, busy or any(item["host_id"] == HOST and item.get("instance_id") for item in snapshot["gpus"])


def stage(archive, controller, version):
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
    subprocess.run(controller + [shlex.join(["python3", "-c", upload, version, digest(archive)])],
                   input=archive.read_bytes(), check=True, timeout=60)


def activate(bridge, controller, audit_key, archive, before, after, version, rollback):
    host, busy = host_status(bridge)
    if busy or host["operator_state"] != "NORMAL" or host["agent_version"] != rollback:
        raise RuntimeError("Rig 2 must be idle and running its verified baseline before activation.")
    local = ["sudo", "-n", "python3"]
    roll = """
import os
import sys
from pathlib import Path
root = Path('/opt/coresome')
target = root / 'releases' / sys.argv[1]
if not target.is_dir() or target.is_symlink():
    raise SystemExit('The rollback target is unavailable')
link = root / ('.wan-native-rollback-' + str(os.getpid()))
link.symlink_to(target)
os.replace(link, root / 'current')
"""
    stage(archive, controller, version)
    endpoint = "/api/v1/hosts/rig2/operator-state"
    request_ok(bridge, "POST", endpoint, body={"state": "MAINTENANCE", "reason": "Install measured Wan native video profile"})
    restore_scheduling = True
    changed = False
    try:
        _, busy = host_status(bridge)
        if busy:
            raise RuntimeError("An allocation arrived before the update fence. Leave it undisturbed.")
        if inspect_local(rollback, before) != before or Path("/opt/coresome/releases", version).exists():
            raise RuntimeError("The deployed helper checksums or release path differ from expectations.")
        initial = host_snapshot(HOST, audit_key)
        if len(initial["miners"]) != 5:
            raise RuntimeError("Expected five healthy miners during the fenced rollout.")
        changed = True
        request_ok(bridge, "POST", "/api/v1/hosts/rig2/update", body={"version": version, "sha256": digest(archive)})
        wait_for(lambda: host_status(bridge)[0]["agent_version"] == version, timeout=120, interval=3,
                 label="the new agent heartbeat")
        observed = host_snapshot(HOST, audit_key)
        if inspect_local(version, after) != after or observed["miners"] != initial["miners"] or observed["power_limits"] != initial["power_limits"]:
            raise RuntimeError("Runtime identity, miner identity or power settings changed during activation.")
        return {"release": version, "source_base_commit": BASE, "rollback_release": rollback,
                "archive_sha256": digest(archive), "installed_helper_sha256": after,
                "uninterrupted_miners": len(observed["miners"]), "power_limits_unchanged": True, "agent_online": True}
    except BaseException:
        if changed:
            restore_scheduling = False
            subprocess.run(local + ["-c", roll, rollback], check=True, timeout=15)
            subprocess.run(["sudo", "-n", "systemctl", "restart", "coresome-agent.service"], check=True, timeout=30)
            wait_for(lambda: host_status(bridge)[0]["agent_version"] == rollback, timeout=120, interval=3,
                     label="the restored agent heartbeat")
            restore_scheduling = True
        raise
    finally:
        if restore_scheduling:
            request_ok(bridge, "POST", endpoint, body={"state": "NORMAL", "reason": "Wan native video profile maintenance complete"})


def inspect_local(version, paths):
    # This release helper runs on Rig 2 and never opens a remote agent shell.
    current = Path("/opt/coresome/current").resolve(strict=True)
    if current != Path("/opt/coresome/releases", version):
        raise RuntimeError("Unexpected local current release path.")
    files = tuple(paths)
    observed = subprocess.check_output(["sudo", "-n", "sha256sum", *(str(current / name) for name in files)],
                                       text=True, timeout=15).splitlines()
    return {name: row.split()[0] for name, row in zip(files, observed, strict=True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--landscape-121", action="store_true", help="Also include the measured 121-frame landscape.")
    parser.add_argument("--include", action="append", choices=EXTENDED_CASES, default=[],
                        help="Include an additional exact case with verified physical evidence.")
    parser.add_argument("--extends", type=Path, help="Extend an already active native configuration set.")
    parser.add_argument("--activate", action="store_true", help="Update the idle Rig 2 agent after verification.")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new release evidence path.")
    if args.include and (not args.landscape_121 or len(args.include) != len(set(args.include))):
        parser.error("Extended profiles require the 121-frame baseline and unique case names.")
    proof = source_proof(480, 832, 81)
    landscape = source_proof(832, 480, 121) if args.landscape_121 else None
    version = EXTENDED_RELEASE if args.include else LANDSCAPE_RELEASE if landscape else VERTICAL_RELEASE
    rollback = LANDSCAPE_RELEASE if args.include else VERTICAL_RELEASE if landscape else "0.4.20"
    prior = None
    if args.extends:
        prior = json.loads(args.extends.read_text())
        if (prior["release"] != EXTENDED_RELEASE or prior["activated"] is not True
                or not set(prior["additional_profiles"]) < set(args.include)):
            raise RuntimeError("The supplemental release must preserve the previously verified native profiles.")
        version, rollback = SUPPLEMENTAL_RELEASE, EXTENDED_RELEASE
    with tempfile.TemporaryDirectory(prefix="coresome-wan-native-release-") as directory:
        root = Path(directory)
        archive, before, after = make_archive(root, proof, landscape, args.include, version=version)
        if prior:
            previous = root / "previous"
            previous.mkdir()
            old_archive, _, before = make_archive(previous, proof, landscape, prior["additional_profiles"])
            if digest(old_archive) != prior["archive_sha256"]:
                raise RuntimeError("The rebuilt fallback does not match the deployed native release.")
        result = {"release": version, "source_base_commit": BASE, "archive_sha256": digest(archive),
                  "activated": False, "additional_profiles": args.include}
        if args.activate:
            vps_key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            command = ssh_base(vps_key, "root", CONTROLLER)
            bridge = ControlBridge(vps_key, CONTROLLER)
            try:
                result.update(activate(bridge, command, Path.home() / ".ssh/pcg-rig-audit-ed25519",
                                       archive, before, after, version, rollback))
                result["activated"] = True
            finally:
                bridge.close()
        args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
