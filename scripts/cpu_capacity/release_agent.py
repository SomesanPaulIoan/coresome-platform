"""Reproduce the installed package and deploy only the CPU/monitoring delta."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_3 import release_agent as agent

BASE = "20e7470"
RECEIPTS = {
    **{rig: "phase25-4/" + rig + "-guard.json" for rig in ("rig1", "rig2", "rig3")},
    "rig4": "phase25-3/recovery/beat-rig4-release.json",
}


def prepare(directory, rig, remote, commit):
    proof = json.loads((ROOT / "docs/evidence" / RECEIPTS[rig]).read_text())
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
        raise RuntimeError("The installed agent changed")
    files = ("coresome/inventory.py", "coresome/workloads.py", "coresome/__init__.py")
    before = {n: digest(source/n) for n in files}
    patch = subprocess.check_output(["git", "diff", BASE, commit, "--", *files[:2],
                                     "coresome/cpu_pressure.py"], cwd=ROOT)
    if patch.count(b"diff --git ") != 3:
        raise RuntimeError("Unexpected patch")
    subprocess.run(["git", "apply", "-"], cwd=source, input=patch, check=True)
    version = "0.4.67-cpu-" + rig
    agent.exact_replace(source / files[-1], base, version)
    subprocess.run([sys.executable, "-B", "-c",
        "from coresome import agent, inventory, workloads, cpu_pressure; "
        "assert workloads.InstancesManager._docker_breakdown and cpu_pressure.sample(2)['state']=='warming'"],
        cwd=source, check=True)
    return (agent.package(source, directory, version), base, version, before,
            {n: digest(source/n) for n in (*files, "coresome/cpu_pressure.py")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=RECEIPTS)
    parser.add_argument("commit")
    parser.add_argument("--activate-reviewed-sha256")
    args = parser.parse_args()
    print(json.dumps(agent.execute(args.rig, args.commit, args.activate_reviewed_sha256,
                                   workspace_prepare=prepare), indent=2))
