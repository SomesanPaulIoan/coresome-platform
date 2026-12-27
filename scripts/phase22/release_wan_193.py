#!/usr/bin/env python3
"""Extend the measured RTX 4090 compact vertical profile on its existing agent."""

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome import creator_capabilities as caps
from scripts.phase22 import release_wan_blackwell as agent
from scripts.phase22 import release_wan_native as wan
from tools.live_qualification import ControlBridge, ssh_base


HOST = "rig2"
BASELINE = "0.4.29-creator-studio"
VERSION = "0.4.33-wan-193"
PROOF = ROOT / "docs/evidence/phase22-1/native-4090/384x672-193"
INSTALLED = Path("/opt/coresome/current")


def exact_replace(path, old, new):
    source = path.read_text()
    if source.count(old) != 1:
        raise RuntimeError(f"The deployed source differs: {path.name}")
    path.write_text(source.replace(old, new))


def make_archive(root, revision):
    record = json.loads((PROOF / "benchmark.json").read_bytes())
    job = record["workload"]
    worker = agent.git_file(revision, "coresome/creator_a14b.py")
    if not (record["rig"] == HOST and record["gpu_count"] == 4 and record["terminated"]
            and record["power_limits_unchanged"] and record["unrelated_miners_verified"] == 1
            and record["registry_digest"] == record["image_id"] == caps.WAN_IMAGE
            and (job["native_width"], job["native_height"], job["native_frames"], job["native_fps"]) == (384, 672, 193, 16)
            and job["full_decode_frames"] == 193 and job["export"]["duration_seconds"] == 193 / 16
            and job["export"]["width"] == 378 and job["export"]["height"] == 672
            and hashlib.sha256(worker).hexdigest() == record["source_sha256"]["creator_a14b.py"]
            and wan.digest(PROOF / "sample.mp4") == job["sha256"]):
        raise RuntimeError("The exact physical native-duration evidence is incomplete.")
    target = subprocess.check_output(["sudo", "-n", "readlink", "-f", str(INSTALLED)], timeout=10, text=True).strip()
    if Path(target) != Path("/opt/coresome/releases") / BASELINE:
        raise RuntimeError("The production Creator Studio baseline changed.")
    initial = json.loads((ROOT / "docs/evidence/phase22/production-creator-pro-agent.json").read_bytes())
    source = root / "source"
    source.mkdir()
    baseline = subprocess.check_output(["sudo", "-n", "tar", "-cf", "-", "-C", target, "coresome", "agent-entrypoint.py"], timeout=15)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=baseline, check=True, timeout=15)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    if any(wan.digest(source / path) != checksum for path, checksum in initial["installed_helper_sha256"].items()):
        raise RuntimeError("The installed agent does not match its rollout record.")
    paths = ("coresome/__init__.py", "coresome/creator_a14b.py", "coresome/creator_capabilities.py",
             "coresome/creator_queue.py", "coresome/creator_media.py")
    before = {name: wan.digest(source / name) for name in paths}
    (source / paths[1]).write_bytes(worker)
    exact_replace(source / paths[0], BASELINE, VERSION)
    exact_replace(source / paths[2], "A14B_CACHE =", "A14B_BLACKWELL = {}\nA14B_CACHE =")
    exact_replace(source / paths[2], "{'size': (384, 672), 'frames': (161,)}",
                  "{'size': (384, 672), 'frames': (161, 193)}")
    exact_replace(source / paths[3], "(384, 672, 161, 20, False): 630.648,",
                  f"(384, 672, 161, 20, False): 630.648, (384, 672, 193, 20, False): {job['elapsed_seconds']},")
    if '"movie_timescale": "48000"' not in (source / paths[4]).read_text():
        raise RuntimeError("The deployed media path lacks the qualified exact MP4 clock.")
    subprocess.run([sys.executable, "-B", "-c",
                    "from coresome import creator_a14b, creator_capabilities as caps; "
                    "p = caps.studio_resolution({'aspect': '9:16 Compact', 'length': 193}, caps.A14B); "
                    "assert (p['output_width'], p['output_height'], p['fps']) == (378, 672, 16)"],
                   cwd=source, check=True, timeout=20)
    subprocess.run(["bash", str(ROOT / "scripts/phase2b2/build-agent-release.sh"), str(source), str(root)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    return root / f"coresome-agent-{VERSION}.tar.gz", before, {name: wan.digest(source / name) for name in paths}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new release record path.")
    with tempfile.TemporaryDirectory(prefix="coresome-wan-193-release-") as directory:
        archive, before, after = make_archive(Path(directory), args.source_commit)
        result = {"release": VERSION, "baseline": BASELINE, "archive_sha256": wan.digest(archive), "activated": False}
        if args.activate:
            audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            controller = ssh_base(key, "root", wan.CONTROLLER)
            backup = agent.verify_agent_backup(controller)
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                # This command targets the locally verified Rig 2 agent.
                result.update(agent.activate(bridge, [], controller, audit, archive, before, after, rig=HOST,
                                             baseline=BASELINE, version=VERSION, miner_count=5, feature="Wan native 193"),
                              activated=True, backup=backup)
            finally:
                bridge.close()
        with args.output.open("x") as output:
            json.dump(result, output, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
