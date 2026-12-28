"""Install measured Studio options on the exact idle host through the fenced updater."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase22_3.release_agent import exact_replace, package, verify_mounted_imports, rollout, wan
from scripts.phase24_2.managed_5080 import AFTER, BASELINE, BEFORE, BOTH, SCOPE
from scripts.phase24_2 import extension_targets as targets
from tools.live_qualification import ControlBridge, HOSTS, ssh_base

BASE = "0.4.42-creator-unified-blackwell"
VERSION = "0.4.45-creator-blackwell-81"
MANIFEST = "coresome/creator_capabilities.py"


def verify(physical, managed, baseline, six=None):
    import av
    samples = []
    runs = [(physical,"phase242-native81",5),(managed,"phase242-managed-bw81",5)]
    if six:
        runs.append((six,"phase242-managed-six81",6))
    for path,suite,count in runs:
        proof = json.loads((path/"run.json").read_bytes())
        work = proof["workload"]
        sample = path/"sample.mp4"
        if not (proof["suite"] == suite and proof["gpu_count"] == count
                and proof["gpu_model"] == "NVIDIA GeForce RTX 5080" and proof["terminated"]
                and proof["closed_intervals"] == 1 and proof["customer_charge_usd"] == 0
                and proof["exact_gpu_scope"] and proof["power_limits_unchanged"]
                and proof["unrelated_miners_verified"] == 6-count and proof["gpu_driver_versions"] == ["580.178.04"]
                and (proof["image_id"],proof["registry_digest"]) == (SCOPE.image_id,SCOPE.registry_digest)
                and proof["model_id"] == SCOPE.model_id
                and all(proof["cache_revisions"].get(k) == v for k,v in SCOPE.caches)
                and work["native"] == [832,480] and work["encoded"] == [832,468]
                and (work["frames"],work["fps"],work["steps"]) == (81,16,20)
                and work["stages"][-1] == "completed" and len(work["driver_peak_mib_c_w"]) == count
                and max(row[1] for row in work["driver_peak_mib_c_w"]) < 82
                and wan.digest(sample) == work["sha256"]["sample.mp4"]):
            raise ValueError("Check physical run, hardware, duration and cleanup.")
        with av.open(str(sample)) as movie:
            video = movie.streams.video[0]
            if ((video.codec_context.width, video.codec_context.height, video.average_rate) != (832,468,16)
                    or [f.pts * f.time_base * 16 for f in movie.decode(video=0)] != list(range(81))):
                raise ValueError("Invalid native output.")
        samples.append(work)
    rendered = samples[0]
    for service in samples[1:]:
        if not (rendered["private_candidate"] and service["managed_candidate"]
            and rendered["sha256"]["sample.mp4"] == service["sha256"]["sample.mp4"]
            and service["accepted_and_cancelled"] == [["16:9",49],["16:9",81]]
            and service["hd_121_rejected"] and service["standard_121_rejected"]
            and service["controls"]["native_sizes"] == [{"size":[832,480],"frames":[49,81]}]):
            raise ValueError("Check candidate agreement and managed server validation.")
    for name in ("creator_a14b.py","creator_media.py","creator_wan_i2v.py"):
        if rendered["module_sha256"][name] != baseline["deployed_file_sha256"]["coresome/"+name]:
            raise ValueError("The installed renderer differs from the measured renderer.")
    return {5+i:service for i,service in enumerate(samples[1:])}


def verify_targets(folder):
    import av
    proof = json.loads((folder/"run.json").read_bytes())
    work = proof["workload"]
    if not (proof["suite"]=="phase242-target-extension" and proof["gpu_count"]==1
            and proof["gpu_model"]=="NVIDIA GeForce RTX 4090" and proof["gpu_driver_versions"]==["580.178.04"]
            and proof["terminated"] and proof["power_limits_unchanged"] and proof["closed_intervals"]==1
            and proof["exact_gpu_scope"] and proof["unrelated_miners_verified"]==4 and proof["customer_charge_usd"]==0
            and proof["registry_digest"]==proof["image_id"]==wan.caps.VOICE_IMAGE
            and proof["model_id"]==targets.SCOPE.model_id and work["handed_off_exact_native_pixels"]==14
            and work["original_preserved"] and work["cancelled_queued_sequence"] and work["idempotent"]
            and work["replacement_queued_and_cancelled"] and len(work["driver_peak_mib_c_w"])==1
            and work["driver_peak_mib_c_w"][0][1] < 82 and work["native"]==[832,480] and work["fps"]==24):
        raise ValueError("Check extension evidence, GPU scope and release.")
    for row,(seconds,clips) in zip(work["outputs"],[(5,2),(10,5),(15,7)],strict=True):
        name = "sample.mp4" if seconds==15 else f"extension-{seconds}.mp4"
        if not (row["target"]==seconds and row["count"]==clips and row["qualified_frames_per_clip"]==49
                and 49+clips*48<=row["frames"]<=49+clips*49
                and wan.digest(folder/name)==row["sha256"]==work["sha256"][name]):
            raise ValueError("Check conditioned assembly and checksums.")
        with av.open(str(folder/name)) as movie:
            video=movie.streams.video[0]
            if ((video.codec_context.width,video.codec_context.height,video.average_rate)!=(832,468,24) or
                    [f.pts*f.time_base*24 for f in movie.decode(video=0)]!=list(range(row["frames"]))):
                raise ValueError("Unexpected cadence or frame count.")
    return work


def prepare(directory, remote, baseline, service, *, version, extensions=False):
    base = baseline["release"]
    module = "coresome/creator_queue.py" if extensions else MANIFEST
    source = directory/"source"
    source.mkdir(mode=0o700)
    before = baseline["deployed_file_sha256"]
    if base != ("0.4.44-creator-ada-81" if extensions else BASE):
        raise ValueError("Check prior qualification.")
    rollout.verify_remote(remote,base,before)
    fetch = ["sudo","-n","tar","-cf","-","-C","/opt/coresome/releases/"+base,"coresome","agent-entrypoint.py"]
    data = subprocess.check_output(remote+[shlex.join(fetch)] if remote else fetch,timeout=35)
    subprocess.run(["tar","-xf","-","-C", str(source)],input=data,check=True)
    (source/"packaging").mkdir()
    (source/"agent-entrypoint.py").rename(source/"packaging/agent-entrypoint.py")
    if wan.digest(package(source,directory,base)) != baseline["archive_sha256"]:
        raise RuntimeError("The installed agent package drifted.")
    exact_replace(source/"coresome/__init__.py",base,version)
    if extensions:
        data=(source/module).read_bytes()
        start=data.index(b"    def _extension_plan(")
        end=data.index(b"    def ambient_loop(",start)
        (source/module).write_bytes(data[:start]+targets.extension_methods()+data[end:])
        expected=service["queue_sha256_before_test_path_isolation"]
    else:
        data=(source/module).read_bytes()
        if hashlib.sha256(data.replace(BEFORE.encode(),AFTER.encode())).hexdigest()!=service[5]["manifest_sha256"]:
            raise ValueError("Five-card server does not match the reviewed manifest.")
        exact_replace(source/module,BEFORE,BOTH if 6 in service else AFTER)
        expected=service[max(service)]["manifest_sha256"]
    after = {path:wan.digest(source/path) for path in before}
    if (after[module] != expected
            or {k for k in before if before[k]!=after[k]} != {"coresome/__init__.py",module}):
        raise RuntimeError("Only the measured module and agent version may change.")
    verify_mounted_imports(directory,source/"coresome")
    test = """
from coresome import creator_capabilities as c
for count,model in c.A14B_BLACKWELL.items():
    expected = (49,81) if count in QUALIFIED else (49,)
    assert c.capability(model,studio=True)["native_sizes"] == [{"size":(832,480),"frames":expected}]
    for length in (49,81,121,161,193,241,321):
        for aspect in ("16:9","16:9 HD","9:16"):
            try:
                result = c.studio_resolution(dict(aspect=aspect,length=length),model)
            except ValueError:
                assert length not in expected or aspect != "16:9"
            else:
                assert aspect == "16:9" and length in expected and length == result["length"]
"""
    if extensions:
        test = """
from coresome.creator_queue import CreatorQueue
assert [CreatorQueue._extension_count({"length":49,"fps":24},s) for s in (5,10,15)] == [2,5,7]
"""
    else:
        test = test.replace("QUALIFIED",repr(tuple(service)))
    subprocess.run([sys.executable,"-B","-c",test],cwd=source,check=True)
    return package(source,directory,version),before,after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--blackwell",type=Path,nargs=2,metavar=("PHYSICAL","MANAGED"))
    choice.add_argument("--extensions",type=Path)
    parser.add_argument("--six",type=Path)
    parser.add_argument("output",type=Path)
    parser.add_argument("--activate-reviewed-sha256")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Choose a new evidence path.")
    audit = Path.home()/".ssh/pcg-rig-audit-ed25519"
    if args.extensions:
        if args.six:
            parser.error("Choose one host at a time.")
        baseline = json.loads(targets.BASELINE.read_bytes())
        service = verify_targets(args.extensions)
        rig,version,remote,miners = "rig2","0.4.46-creator-extension-targets",[],5
        samples = service["sha256"]
        feature = "TI2V extension targets"
    else:
        baseline = json.loads(BASELINE.read_bytes())
        service = verify(*args.blackwell,baseline,args.six)
        rig,version,remote,miners = "rig3",VERSION,ssh_base(audit,*HOSTS["rig3"]),6
        samples = {str(count):work["sha256"]["sample.mp4"] for count,work in service.items()}
        feature = "81-frame 832x480 landscape"
    with tempfile.TemporaryDirectory(prefix="coresome-bw81-") as directory:
        archive,before,after = prepare(Path(directory),remote,baseline,service,version=version,extensions=bool(args.extensions))
        result = dict(activated=False,archive_sha256=wan.digest(archive),deployed_file_sha256=after,
                      native_sample_sha256=samples)
        if args.activate_reviewed_sha256:
            if result["archive_sha256"] != args.activate_reviewed_sha256:
                raise RuntimeError("Check the reviewed archive.")
            operator = Path.home()/".ssh/pcg-hostinger-edge-ed25519"
            controller = ssh_base(operator,"root",wan.CONTROLLER)
            result["backup"] = rollout.verify_agent_backup(controller)
            bridge = ControlBridge(operator,wan.CONTROLLER)
            try:
                result.update(rollout.activate(bridge,remote,controller,audit,archive,before,after,
                    rig=rig,baseline=baseline["release"],version=version,miner_count=miners,feature=feature))
                result["activated"] = True
            finally:
                bridge.close()
        else:
            with args.output.with_suffix(".tar.gz").open("xb") as target:
                target.write(archive.read_bytes())
        with args.output.open("x") as target:
            json.dump(result,target,indent=2)
            target.write("\n")


if __name__ == "__main__":
    main()
