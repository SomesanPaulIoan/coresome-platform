#!/usr/bin/env python3
"""Install measured additional compact vertical presets on the existing RTX 4090 agent."""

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
from scripts.phase22.release_wan_193 import INSTALLED, exact_replace
from tools.live_qualification import ControlBridge, ssh_base


HOST = "rig2"
BASELINE = "0.4.33-wan-193"
VERSION = "0.4.34-wan-long-native"
PROOF = ROOT / "docs/evidence/phase22-1/native-4090"


def measurements(frames, revision):
    worker = hashlib.sha256(agent.git_file(revision, "coresome/creator_a14b.py")).hexdigest()
    cases = {}
    for count in frames:
        path = PROOF / f"288x512-{count}"
        record = json.loads((path / "benchmark.json").read_bytes())
        job = record["workload"]
        if not (record["rig"] == HOST and record["gpu_count"] == 4 and record["terminated"]
                and record["gpu_driver_versions"] == ["580.178.04"] and record["power_limits_unchanged"]
                and record["unrelated_miners_verified"] == 1 and record["registry_digest"] == record["image_id"] == caps.WAN_IMAGE
                and record["source_sha256"]["creator_a14b.py"] == worker and job["full_decode_frames"] == count
                and (job["native_width"], job["native_height"], job["native_frames"], job["native_fps"]) == (288, 512, count, 16)
                and job["export"]["duration_seconds"] == count / 16 and wan.digest(path / "sample.mp4") == job["sha256"]):
            raise RuntimeError(f"The measured {count}-frame allocation, export or runtime differs.")
        cases[count] = job["elapsed_seconds"]
    return worker, cases


def advanced_media(revision, evidence):
    results = json.loads(evidence.read_bytes())
    paths = ("creator_media.py", "creator_queue.py")
    helpers = {name: agent.git_file(revision, "coresome/" + name) for name in paths}
    checks = {"landscape-4k": (3840, 2160, 24), "vertical-4k": (2160, 3840, 24),
              "landscape-720p60": (1280, 720, 60), "vertical-720p60": (720, 1280, 60)}
    if not (results["image_digest"] == caps.WAN_IMAGE
            and results["media_sha256"] == hashlib.sha256(helpers["creator_media.py"]).hexdigest()
            and {run["case"] for run in results["cases"]} == checks.keys()):
        raise RuntimeError("The exact interactive media worker has no matching evidence.")
    for run in results["cases"]:
        if not ((run["width"], run["height"], run["fps"]) == checks[run["case"]]
                and run["captions_burned"] and run["upscaled"]
                and run["motion_interpolated"] == (run["fps"] == 60)
                and abs(run["audio_end_seconds"] - run["video_end_seconds"]) <= 0.05):
            raise RuntimeError("The resized or interpolated output failed its exact media contract.")
    return helpers


def make_archive(root, revision, counts, media_helpers):
    worker, cases = measurements(counts, revision)
    target = subprocess.check_output(["sudo", "-n", "readlink", "-f", str(INSTALLED)], timeout=15, text=True).strip()
    if Path(target) != Path("/opt/coresome/releases") / BASELINE:
        raise RuntimeError("The installed RTX 4090 runtime changed.")
    source = root / "source"
    source.mkdir()
    baseline = subprocess.check_output(["sudo", "-n", "tar", "-cf", "-", "-C", target, "coresome", "agent-entrypoint.py"], timeout=15)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=baseline, check=True, timeout=15)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    paths = ("coresome/__init__.py", "coresome/creator_a14b.py", "coresome/creator_capabilities.py",
             "coresome/creator_queue.py", "coresome/creator_media.py", "coresome/application_server.py")
    before = {name: wan.digest(source / name) for name in paths}
    if before[paths[1]] != worker or '"movie_timescale": "48000"' not in (source / paths[4]).read_text():
        raise RuntimeError("The installed worker or MP4 clock differs from the measured runtime.")
    exact_replace(source / paths[0], BASELINE, VERSION)
    exact_replace(source / paths[2], "{'size': (384, 672), 'frames': (161, 193)},",
                  "{'size': (384, 672), 'frames': (161, 193)}, " + f"{{'size': (288, 512), 'frames': {tuple(counts)!r}}},")
    exact_replace(source / paths[2], "_preset('9:16 Compact', 'Vertical', (384, 672), (378, 672)),",
                  "_preset('9:16 Compact', 'Vertical', (384, 672), (378, 672)), "
                  "_preset('9:16 Long', 'Vertical long', (288, 512), (288, 512)),")
    if media_helpers:
        for name, content in media_helpers.items():
            (source / "coresome" / name).write_bytes(content)
        exact_replace(source / paths[5], '"edited_exports": True,',
                      '"edited_exports": True,\n        "advanced_exports": True,\n        "project_deletion": True,')
    exact_replace(source / paths[3], "(384, 672, 193, 20, False): 839.506,",
                  "(384, 672, 193, 20, False): 839.506, "
                  + ", ".join(f"(288, 512, {count}, 20, False): {seconds!r}" for count, seconds in cases.items()) + ",")
    check = f"""
from coresome import creator_capabilities as caps
for length in {counts!r}:
    config = caps.studio_resolution({{"aspect": "9:16 Long", "length": length}}, caps.A14B)
    assert (config["output_width"], config["output_height"], config["fps"]) == (288, 512, 16)
"""
    subprocess.run([sys.executable, "-B", "-c", check], cwd=source, check=True, timeout=15)
    subprocess.run(["bash", str(ROOT / "scripts/phase2b2/build-agent-release.sh"), str(source), str(root)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    return root / f"coresome-agent-{VERSION}.tar.gz", before, {name: wan.digest(source / name) for name in paths}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--frames", type=int, choices=(241, 321), nargs="+", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--media-source-commit")
    parser.add_argument("--media-evidence", type=Path)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new release evidence path.")
    if bool(args.media_source_commit) != bool(args.media_evidence):
        parser.error("Provide the media source revision and its physical evidence together.")
    media_helpers = advanced_media(args.media_source_commit, args.media_evidence) if args.media_evidence else {}
    counts = sorted(set(args.frames))
    with tempfile.TemporaryDirectory(prefix="coresome-wan-long-release-") as directory:
        archive, before, after = make_archive(Path(directory), args.source_commit, counts, media_helpers)
        result = {"release": VERSION, "baseline": BASELINE, "archive_sha256": wan.digest(archive),
                  "native_frames": counts, "advanced_exports": bool(media_helpers), "activated": False}
        if args.activate:
            audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            controller = ssh_base(key, "root", wan.CONTROLLER)
            backup = agent.verify_agent_backup(controller)
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                result.update(agent.activate(bridge, [], controller, audit, archive, before, after, rig=HOST,
                                             baseline=BASELINE, version=VERSION, miner_count=5, feature="Wan long native"),
                              activated=True, backup=backup)
            finally:
                bridge.close()
        with args.output.open("x") as output:
            json.dump(result, output, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
