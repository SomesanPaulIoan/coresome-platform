"""Release only the tested workspace helper on the reviewed, idle host."""
import argparse
import hashlib
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22_3.release_agent import rollout, wan, package, verify_mounted_imports, exact_replace, replace_functions
from tools.live_qualification import ControlBridge, HOSTS, ssh_base

EVIDENCE = ROOT / "docs/evidence"
BASE = "29ce2b7a9f88842beda0729156583cf3e1c3c01c"
SCOPES = {
    "rig1": ("phase23-2/inference-agent-ada-ready", "0.4.47-training-ada", 4, "guided-ada-fixed"),
    "rig4": ("phase23-2/inference-agent-blackwell-ready", "0.4.47-training-blackwell", 5, "guided-bw"),
    "rig3": ("phase24-2/agent-blackwell-release", "0.4.47-playground-blackwell", 6, "play-rig3"),
}


RESUME_SCOPES = {
    "rig1": ("phase24-3/rig1-release", "0.4.49-resume-ada", 4, "guided-ada-fixed"),
    "rig4": ("phase24-3/rig4-release", "0.4.49-resume-blackwell", 5, "guided-bw"),
}


HISTORY_SCOPES = {
    "rig4": ("phase24-3/paid/roll-rig4", "0.4.52-playground-blackwell", 5, "play"),
}


def history_overlay(path):
    # This host predates even the single-conversation API. Use the already
    # tested Ollama code without importing unrelated Studio dependencies.
    if wan.digest(path) != "4684d9707016f1a7c88828c776b907d99d03f87970bd9f9b2d89b7073984ddff":
        raise RuntimeError("Unexpected Playground helper baseline.")
    reviewed = rollout.git_file("bc67525", "coresome/application_server.py").decode()
    old = path.read_text()
    for start, end in (("CHAT_DEADLINE = ", "TRAINING = None"),
                       ("def _playground_payload(", "def _stop_playground(")):
        old = old[:old.index(start)] + reviewed[reviewed.index(start):reviewed.index(end)] + old[old.index(end):]
    old = replace_functions(old, reviewed, ("do_GET", "do_POST", "_stream_playground"), class_name="Handler")
    old = replace_functions(old, reviewed, ("_meta",))
    compile(old, str(path), "exec")
    path.write_text(old)


def prepare(directory, remote, rig, commit, *, resume_guard=False, history=False):
    record, version, _, _ = (HISTORY_SCOPES if history else RESUME_SCOPES if resume_guard else SCOPES)[rig]
    baseline = json.loads((EVIDENCE / (record + ".json")).read_bytes())
    previous = baseline["release"]
    rollout.verify_remote(remote, previous, {})
    fetch = ["sudo", "-n", "tar", "-cf", "-", "-C", "/opt/coresome/releases/" + previous,
             "coresome", "agent-entrypoint.py"]
    data = subprocess.check_output(remote + [shlex.join(fetch)], timeout=40)
    source = directory / "source"
    source.mkdir(mode=0o700)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=data, check=True, timeout=30)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    if wan.digest(package(source, directory, previous)) != baseline["archive_sha256"]:
        raise RuntimeError("The installed agent package drifted.")
    if history:
        files = ("coresome/__init__.py", "coresome/application_server.py")
        before = {name: wan.digest(source / name) for name in files}
        history_overlay(source / files[1])
        exact_replace(source / files[0], previous, version)
        verify_mounted_imports(directory, source / "coresome")
        after = {name: wan.digest(source / name) for name in files}
        return package(source, directory, version), previous, before, after
    if resume_guard:
        files = ("coresome/__init__.py", "coresome/training_studio.py")
        before = {name: wan.digest(source / name) for name in files}
        target = source / files[1]
        old = target.read_text()
        methods = ("detail", "resume")
        reviewed = rollout.git_file("54c9452", files[1]).decode()
        if replace_functions(old, reviewed, methods, class_name="TrainingStudio") != old:
            raise RuntimeError("The installed checkpoint implementation differs from the reviewed baseline.")
        changed = replace_functions(old, rollout.git_file(commit, files[1]).decode(),
                                    methods, class_name="TrainingStudio")
        if "steps <= completed" not in changed or "os.fstat" not in changed:
            raise RuntimeError("Missing resume guards.")
        compile(changed, files[1], "exec")
        target.write_text(changed)
        exact_replace(source / files[0], previous, version)
        after = {name: wan.digest(source / name) for name in files}
        return package(source, directory, version), previous, before, after
    files = ("coresome/__init__.py", "coresome/application_server.py" if rig == "rig3" else
             "coresome/training_helpers/finetune_lora.py")
    if rig != "rig3":
        files += ("coresome/training_helpers/training_dataset.py",)
    before = {name: wan.digest(source / name) for name in files}
    exact_replace(source / files[0], previous, version)
    target = source / files[1]
    if rig == "rig3":
        diff = subprocess.check_output(["git", "diff", "--no-ext-diff", BASE, commit, "--", files[1]], cwd=ROOT)
        if not diff or b"named_conversations" not in diff:
            raise RuntimeError("Missing chat qualification.")
        subprocess.run(["git", "apply", "--check", "-"], cwd=source, input=diff, check=True)
        subprocess.run(["git", "apply", "-"], cwd=source, input=diff, check=True)
        verify_mounted_imports(directory, source / "coresome")
    else:
        for name in files[1:]:
            example = "examples/" + Path(name).name
            if (source / name).read_bytes() != rollout.git_file("cdd1bd7", example):
                raise RuntimeError("The previous trainer differs from the reviewed source.")
            (source / name).write_bytes(rollout.git_file(commit, example))
            compile((source / name).read_bytes(), name, "exec")
    compile(target.read_bytes(), str(target), "exec")
    after = {name: wan.digest(source / name) for name in files}
    if any(before[name] == after[name] for name in files):
        raise RuntimeError("No measured change.")
    return package(source, directory, version), previous, before, after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=SCOPES)
    parser.add_argument("--activate", action="store_true")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resume-guard", action="store_true")
    mode.add_argument("--history", action="store_true", help="Deploy the tested named Playground on Rig 4.")
    parser.add_argument("--reviewed-sha256")
    args = parser.parse_args()
    rig = args.rig
    if args.resume_guard and rig not in RESUME_SCOPES:
        parser.error("The resume guard is for the two guided Training Studio hosts.")
    if args.history and rig not in HISTORY_SCOPES:
        parser.error("The history migration is specific to Rig 4.")
    _, version, miners, test = (HISTORY_SCOPES if args.history else RESUME_SCOPES if args.resume_guard else SCOPES)[rig]
    audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
    remote = ssh_base(audit, *HOSTS[rig])
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="coresome-helpers-") as directory:
        archive, previous, before, after = prepare(Path(directory), remote, rig, commit, resume_guard=args.resume_guard, history=args.history)
        evidence = dict(source_commit=commit, baseline=previous, release=version, activated=False,
                        archive_sha256=wan.digest(archive), changed_sha256=after)
        if args.activate:
            job = json.loads((EVIDENCE / "phase24-3" / (test + ".json")).read_bytes())
            if not (job["terminated"] and job["power_limits_unchanged"] and job["gpu_count"] == 1
                    and job["unrelated_miners_verified"] == miners - 1 and job["rig"] == rig):
                raise RuntimeError("Missing physical acceptance for this host.")
            if args.history and args.reviewed_sha256 != evidence["archive_sha256"]:
                raise RuntimeError("Verify the exact candidate before activating history.")
            if rig == "rig3" or args.history:
                if not job["workload"]["named_create_rename_switch_delete"]:
                    raise RuntimeError("Missing history qualification.")
            elif not (job["workload"]["guided_routes"] and job["workload"]["final_step"] == 20
                      and job["workload"]["resumed_from"] and job["workload"]["metrics"]["adapter_bytes"] > 0):
                raise RuntimeError("Missing guided qualification.")
            controller = ssh_base(key, "root", wan.CONTROLLER)
            evidence["backup"] = rollout.verify_agent_backup(controller)
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                evidence.update(rollout.activate(bridge, remote, controller, audit, archive, before, after,
                    rig=rig, baseline=previous, version=version, miner_count=miners, feature="workspace helper"))
            finally:
                bridge.close()
            evidence["activated"] = True
        print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
