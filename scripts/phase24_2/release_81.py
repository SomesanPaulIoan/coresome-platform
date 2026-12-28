"""Install only the measured Rig 2 landscape manifest with the existing fenced updater."""
import argparse
from pathlib import Path
import json
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22_3.release_agent import EVIDENCE, exact_replace, package, verify_mounted_imports, rollout, wan
from tools.live_qualification import ControlBridge, ssh_base

BASE = "0.4.43-creator-unified-ada"
VERSION = "0.4.44-creator-ada-81"
MANIFEST = "coresome/creator_capabilities.py"


def verify(take, record, baseline):
    import av
    job = record["workload"]
    files = baseline["deployed_file_sha256"]
    if not (record["suite"] == "phase242-native81" and record["terminated"] and record["exact_gpu_scope"]
            and record["unrelated_miners_verified"] == 1 and record["power_limits_unchanged"]
            and record["gpu_count"] == 4 and record["gpu_driver_versions"] == ["580.178.04"]
            and record["gpu_model"] == "NVIDIA GeForce RTX 4090" and record["closed_intervals"] == 1
            and record["registry_digest"] == record["image_id"] == wan.caps.WAN_IMAGE
            and record["model_id"] == wan.caps.A14B_SCOPE and job["private_candidate"]
            and job["native"] == [832,480] and job["encoded"] == [832,468]
            and (job["frames"], job["fps"], job["steps"]) == (81,16,20)
            and max(t for _,t,_ in job["driver_peak_mib_c_w"]) < 82
            and len(job["driver_peak_mib_c_w"]) == 4 and job["stages"][-1] == "completed"
            and wan.digest(take) == job["sha256"]["sample.mp4"]):
        raise RuntimeError("The physical profile or its evidence changed.")
    for name in ("creator_a14b.py", "creator_media.py", "creator_wan_i2v.py"):
        if job["module_sha256"][name] != files["coresome/"+name]:
            raise RuntimeError("The deployed worker must match the measured worker.")
    with av.open(str(take)) as movie:
        video = movie.streams.video[0]
        if ((video.codec_context.width, video.codec_context.height, video.average_rate) != (832,468,16)
                or [f.pts * f.time_base for f in movie.decode(video=0)] != [i/16 for i in range(81)]):
            raise RuntimeError("Incorrect native cadence or frame count.")


def prepare(directory, baseline, proof):
    current = subprocess.check_output(["sudo", "-n", "readlink", "-f", "/opt/coresome/current"], text=True).strip()
    if current != "/opt/coresome/releases/" + BASE or baseline["release"] != BASE:
        raise RuntimeError("Unexpected installed release.")
    source = directory / "source"
    source.mkdir(mode=0o700)
    stream = subprocess.check_output(["sudo", "-n", "tar", "-cf", "-", "-C", current, "coresome", "agent-entrypoint.py"])
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=stream, check=True)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    if wan.digest(package(source, directory, BASE)) != baseline["archive_sha256"]:
        raise RuntimeError("The installed agent package drifted.")
    before = baseline["deployed_file_sha256"]
    exact_replace(source / "coresome/__init__.py", BASE, VERSION)
    exact_replace(source / MANIFEST, "(832, 480): (49, 121)", "(832, 480): (49, 81, 121)")
    after = {path:wan.digest(source / path) for path in before}
    if (after[MANIFEST] != proof["workload"]["module_sha256"]["creator_capabilities.py"]
            or after[MANIFEST] != wan.digest(ROOT / MANIFEST)
            or {k for k in before if before[k] != after[k]} != {"coresome/__init__.py", MANIFEST}):
        raise RuntimeError("Only the measured manifest and agent version may change.")
    verify_mounted_imports(directory, source / "coresome")
    subprocess.run([sys.executable, "-B", "-c", """
from coresome import creator_capabilities as c
for scope in c.VIDEO_SCOPES:
    if scope.model_id == c.A14B_SCOPE:
        limits = c.capability(scope.renderer, studio=True)
        assert {tuple(row["size"]): row["frames"] for row in limits["native_sizes"]}[(832,480)] == (
            (49,81,121) if scope.count == 4 else (49,))
assert c.studio_resolution(dict(aspect="16:9",length=81),c.A14B)["length"] == 81
try:
    c.studio_resolution(dict(aspect="16:9 HD",length=81),c.A14B)
except ValueError:
    pass
else:
    raise RuntimeError("Unqualified HD duration")
"""], cwd=source, check=True)
    return package(source, directory, VERSION), before, after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("take", type=Path)
    parser.add_argument("record", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--activate-reviewed-sha256")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a fresh evidence path.")
    baseline = json.loads((EVIDENCE / "phase22-3/agent-rig2-final.json").read_bytes())
    proof = json.loads(args.record.read_bytes())
    verify(args.take, proof, baseline)
    with tempfile.TemporaryDirectory(prefix="coresome-81-") as directory:
        archive, before, after = prepare(Path(directory),baseline,proof)
        result = {"activated": False, "archive_sha256": wan.digest(archive), "deployed_file_sha256": after,
                  "native_sample_sha256": wan.digest(args.take)}
        if args.activate_reviewed_sha256:
            if result["archive_sha256"] != args.activate_reviewed_sha256:
                raise RuntimeError("The candidate differs from the reviewed build.")
            operator = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            controller = ssh_base(operator,"root",wan.CONTROLLER)
            result["backup"] = rollout.verify_agent_backup(controller)
            bridge = ControlBridge(operator,wan.CONTROLLER)
            try:
                result.update(rollout.activate(bridge, [], controller, audit, archive, before, after,
                    rig="rig2", baseline=BASE, version=VERSION, miner_count=5, feature="81-frame 832x480 landscape"))
                result["activated"] = True
            finally:
                bridge.close()
        else:
            args.output.with_suffix(".tar.gz").open("xb").write(archive.read_bytes())
        with args.output.open("x") as output:
            json.dump(result, output, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
