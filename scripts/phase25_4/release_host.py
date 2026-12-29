"""Patch only the two reviewed workspace helpers on a fenced, idle Studio host."""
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


def prepare(directory, rig, remote, commit):
    proof = json.loads((ROOT / f"docs/evidence/phase25-3/recovery/beat-{rig}-release.json").read_bytes())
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
    version = "0.4.61-continuation-" + rig
    for name in FILES:
        if (source / name).read_bytes() != agent.rollout.git_file("029eda1a6f6878fc2843411c915f847587c4f532", name):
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
    parser.add_argument("--activate-reviewed-sha256")
    args = parser.parse_args()
    print(json.dumps(agent.execute(args.rig, args.commit, args.activate_reviewed_sha256,
                                   workspace_prepare=prepare), indent=2))
