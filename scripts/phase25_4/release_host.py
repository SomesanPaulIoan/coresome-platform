"""Upgrade the measured, read-only media helpers on an idle, fenced Studio host."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_3 import release_agent as agent
from scripts.phase22_3.release_agent import verify_mounted_imports

FILES = ("coresome/creator_queue.py", "coresome/creator_timeline.py")


def prepare(directory, rig, remote, commit, *, serial=64):
    folder = ROOT / "docs/evidence/phase25-4"
    media = folder / f"{rig}-media.json"
    baseline = media if media.exists() else folder / f"{rig}-continuation.json"
    proof = json.loads(baseline.read_bytes())
    if not proof["activated"] or proof["rig"] != rig:
        raise RuntimeError("Verify the host release receipt.")
    base = proof["release"]
    agent.rollout.verify_remote(remote, base, {})
    fetch = ["sudo", "-n", "tar", "-cf", "-", "-C", "/opt/coresome/releases/" + base,
             "coresome", "agent-entrypoint.py"]
    archive = subprocess.check_output(remote + [shlex.join(fetch)] if remote else fetch, timeout=45)
    source = directory / "source"
    source.mkdir(mode=0o700)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=archive, check=True)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    digest = agent.wan.digest
    if digest(agent.package(source, directory, base)) != proof["archive_sha256"]:
        raise RuntimeError("Host archive differs from the accepted release")
    names = (*FILES, "coresome/__init__.py")
    before = {n: digest(source / n) for n in names}
    version = f"0.4.{serial}-media-{rig}"
    for name in FILES:
        if (source / name).read_bytes() != agent.rollout.git_file(proof["source"], name):
            raise RuntimeError("Unexpected baseline for " + name)
        (source / name).write_bytes(agent.rollout.git_file(commit, name))
    agent.exact_replace(source / names[-1], base, version)
    verify_mounted_imports(directory, source / "coresome")
    subprocess.run([sys.executable, "-B", "-c",
        "from coresome import agent, application_server, creator_queue as q, creator_timeline as t; "
        "assert q.CreatorQueue._handoff and t.prepare_reference"], cwd=source, check=True)
    return agent.package(source, directory, version), base, version, before, {n: digest(source/n) for n in names}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=("rig1","rig2","rig3"))
    parser.add_argument("commit")
    # Update commands are idempotent by host and version, even after an
    # automatic rollback. Each retry must have a fresh reviewed digest.
    parser.add_argument("--serial", type=int, choices=range(64,70), default=64)
    parser.add_argument("--activate-reviewed-sha256")
    args = parser.parse_args()
    print(json.dumps(agent.execute(args.rig, args.commit, args.activate_reviewed_sha256,
                                   workspace_prepare=lambda *a: prepare(*a, serial=args.serial)), indent=2))
