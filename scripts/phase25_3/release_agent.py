"""Reproduce the installed per-rig package, apply the narrow patch, fence and verify."""

import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_1.release_power import wan, rollout, package, exact_replace, audit
from tools.live_qualification import HOSTS, ssh_base, ControlBridge

BASE = "9296d3a7762498c3a34bf604b8cc5ff1fb986bb9"


def prepare(directory, rig, remote, commit, *, recovery=False, heartbeat=False):
    proof = "phase25-1/release-rig4.json" if rig == "rig4" else f"phase25-2/port-live-{rig}.json"
    if rig == "rig2":
        proof = "phase25-3/rig2-first-agent.json"
    if recovery:
        proof = f"phase25-3/active-{rig}.json"
    if heartbeat:
        proof = f"phase25-3/recovery/{rig}-release.json"
    evidence = json.loads((ROOT / "docs/evidence" / proof).read_bytes())
    release = evidence["release"]
    version = ("0.4.59-recovery-" if recovery else "0.4.58-thermal-") + rig
    if heartbeat:
        version = "0.4.60-heartbeat-" + rig
    rollout.verify_remote(remote, release, {})
    fetch = [
        "sudo",
        "-n",
        "tar",
        "-cf",
        "-",
        "-C",
        "/opt/coresome/releases/" + release,
        "coresome",
        "agent-entrypoint.py",
    ]
    data = subprocess.check_output(remote + [shlex.join(fetch)] if remote else fetch, timeout=45)
    source = directory / "source"
    source.mkdir(mode=0o700)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=data, check=True)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    if wan.digest(package(source, directory, release)) != evidence["archive_sha256"]:
        raise RuntimeError("Installed archive differs from the verified release.")
    files = [
        "coresome/__init__.py",
        "coresome/agent.py",
        "coresome/workloads.py",
        "coresome/power_profiles.py",
    ]
    helpers = [
        "coresome/" + name + ".py" for name in ("thermal_policy", "thermal_host", "thermal_sensors")
    ]
    if recovery:
        files = files[:1]
    if heartbeat:
        files = files[:2]
    updated = heartbeat or recovery or rig == "rig2"
    if updated:
        files.extend(helpers)
    before = {n: wan.digest(source / n) for n in files}
    patch = subprocess.check_output(
        [
            "git",
            "diff",
            "--no-ext-diff",
            evidence["source"] if updated else BASE,
            commit,
            "--",
            *files[1:],
        ],
        cwd=ROOT,
    )
    marker = b"maintenance_loop" if heartbeat else b"thermal_host"
    if not patch or marker not in patch:
        raise RuntimeError("Missing expected host changes")
    if heartbeat and patch.count(b"diff --git ") != 1:
        raise RuntimeError("Heartbeat patch must affect only the host agent")
    subprocess.run(["git", "apply", "--check", "-"], cwd=source, input=patch, check=True)
    subprocess.run(["git", "apply", "-"], cwd=source, input=patch, check=True)
    exact_replace(source / files[0], release, version)
    if not updated:
        files.extend(helpers)
        for name in helpers:
            with (source / name).open("xb") as f:
                f.write(rollout.git_file(commit, name))
    for name in helpers:
        if (source / name).read_bytes() != rollout.git_file(commit, name):
            raise RuntimeError("Unexpected thermal helper")
    for name in files:
        compile((source / name).read_bytes(), name, "exec")
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            "from coresome import agent, power_profiles, workloads, thermal_host",
        ],
        cwd=source,
        check=True,
    )
    return (
        package(source, directory, version),
        release,
        version,
        before,
        {n: wan.digest(source / n) for n in files},
    )


def restart_controller(remote, version):
    # The independent loop follows the release symlink only at startup.
    # This hook runs inside the existing scheduling fence, including rollback.
    rollout.sudo_run(remote, ["systemctl", "restart", "coresome-thermal.service"], timeout=35)
    verify = """
import json,sys,time,subprocess
from pathlib import Path
pid = int(subprocess.check_output(["systemctl","show","-p","MainPID","--value","coresome-thermal"]))
assert Path(f"/proc/{pid}/cwd").resolve(strict=True) == Path("/opt/coresome/releases")/sys.argv[1]
def sample():
    data = json.loads(Path("/run/coresome-thermal/snapshot.json").read_bytes())
    assert 0 <= time.monotonic() - data["tick"] < 10 and data["boards"]
    for row in data["boards"].values():
        assert row["role"] == "mining" and not row["isolate"]
        assert row["status"] != "unavailable"
        assert 0 < row["enforced"] <= row["cap"] <= min(row["baseline"], 320)
        if sys.argv[1].startswith("0.4.59-"):
            assert "admission_seconds" in row
    return data["tick"]
first = sample()
time.sleep(6)
assert sample() > first
subprocess.run(["systemctl","is-active","--quiet","coresome-thermal-guard.timer"],check=True)
"""
    rollout.sudo_run(remote, ["python3", "-IB", "-c", verify, version], timeout=20)


def execute(rig, commit, expected, *, recovery=False, heartbeat=False, workspace_prepare=None):
    key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
    auditor = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    remote = [] if rig == "rig2" else ssh_base(auditor, *HOSTS[rig])
    with tempfile.TemporaryDirectory(prefix="coresome-thermal-") as name:
        archive, previous, version, before, after = workspace_prepare(Path(name), rig, remote, commit) if workspace_prepare else prepare(
            Path(name), rig, remote, commit, recovery=recovery, heartbeat=heartbeat
        )
        record = dict(
            rig=rig,
            source=commit,
            release=version,
            baseline=previous,
            archive_sha256=wan.digest(archive),
            changed_sha256=after,
            activated=False,
        )
        if expected:
            if expected != record["archive_sha256"]:
                raise RuntimeError("The reviewed candidate changed.")
            controller = ssh_base(key, "root", wan.CONTROLLER)
            record["backup"] = rollout.verify_agent_backup(controller)
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                host, busy = rollout.status(bridge, rig)
                boards = audit(rig)[1]["boards"]
                if (
                    host["storage"]["cache_outstanding_bytes"]
                    or busy
                    or not boards
                    or not all(
                        0 < row["current_w"] <= row["mining_w"] <= 320 and row["rental_w"] <= 320
                        for row in boards
                    )
                ):
                    raise RuntimeError("Pending work or power outside the approved profile.")
                record.update(
                    rollout.activate(
                        bridge,
                        remote,
                        controller,
                        auditor,
                        archive,
                        before,
                        after,
                        rig=rig,
                        baseline=previous,
                        version=version,
                        miner_count=len(boards),
                        feature="Studio continuation" if workspace_prepare else "thermal heartbeat"
                        if heartbeat
                        else "thermal recovery"
                        if recovery
                        else "thermal protection",
                        on_switch=restart_controller if recovery else None,
                    )
                )
                record["activated"] = True
            finally:
                bridge.close()
        return record


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=HOSTS)
    parser.add_argument("commit")
    parser.add_argument("--activate-reviewed-sha256")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--recovery", action="store_true")
    mode.add_argument("--heartbeat", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            execute(
                args.rig,
                args.commit,
                args.activate_reviewed_sha256,
                recovery=args.recovery,
                heartbeat=args.heartbeat,
            ),
            indent=2,
        )
    )
