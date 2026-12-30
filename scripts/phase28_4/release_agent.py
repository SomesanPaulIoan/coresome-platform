"""Install only the Image Studio helper and version over an attested, idle agent."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase28_1.release_agent import (
    AUDIT,
    CONTROL,
    HOSTS,
    KEY,
    ControlBridge,
    agent,
    host_snapshot,
    old,
    request_ok,
    ssh_base,
    verify_host,
)
from scripts.thermal_recovery.release import verify_changes
from tools.live_qualification import wait_for

rollout = agent.rollout
FILES = ("coresome/__init__.py", "coresome/image_studio.py")
RECEIPTS = ROOT / "docs/evidence/thermal-recovery/rig1-20261230/rollout.json"


def prepare(folder, remote, rig, commit):
    (proof,) = [r for r in json.loads(RECEIPTS.read_bytes()) if r["rig"] == rig and r["activated"]]
    previous = proof["release"]
    rollout.verify_remote(remote, previous, proof["changed_sha256"])
    source = old.installed(folder, remote, previous)
    if old.digest(agent.package(source, folder, previous)) != proof["archive_sha256"]:
        raise RuntimeError("Reconcile installed agent archive")
    before = {name: old.digest(source / name) for name in FILES}
    prior = json.loads((ROOT / "docs/evidence/phase28-2/agents" / (rig + ".json")).read_bytes())
    if before[FILES[1]] != prior["changed_sha256"][FILES[1]]:
        raise RuntimeError("Unexpected previous studio helper")
    helper = old.git("show", commit + ":" + FILES[1])
    if rig == "rig4":
        assert helper.count(b"creator_media as media") == 2
        helper = helper.replace(b"creator_media as media", b"creator_image_media as media")
    (source / FILES[1]).write_bytes(helper)
    version = "0.4.74-export-" + rig
    agent.exact_replace(source / FILES[0], previous, version)
    old.verify_mounted_imports(folder, source / "coresome")
    subprocess.run(
        [
            sys.executable,
            "-IB",
            "-c",
            "import sys; sys.path.insert(0,'.'); import application_server, image_studio as i, application_bridge as b; "
            "assert i.export_size(1024,768,'4k')==(3840,2880); "
            "assert b'X-Image-Export-Seconds: 180' in b._prepare_headers(b'POST /api/creator/image/exports/start HTTP/1.1\\r\\nX-Image-Export-Seconds: 180')",
        ],
        cwd=folder / "runtime",
        check=True,
    )
    after = {name: old.digest(source / name) for name in FILES}
    return agent.package(source, folder, version), previous, version, before, after


def run(rig, commit, approved):
    remote = [] if rig == "rig2" else ssh_base(AUDIT, *HOSTS[rig])
    with tempfile.TemporaryDirectory(prefix="image-284-") as directory:
        archive, previous, version, before, after = prepare(Path(directory), remote, rig, commit)
        sha = old.digest(archive)
        result = dict(
            rig=rig,
            source=commit,
            baseline=previous,
            release=version,
            archive_sha256=sha,
            changed_sha256=after,
            activated=False,
        )
        if not approved:
            return result
        if approved != sha:
            raise RuntimeError("Candidate changed since dry run")
        controller = ssh_base(KEY, "root", CONTROL)
        result["backup"] = rollout.verify_agent_backup(controller)
        bridge = ControlBridge(KEY, CONTROL)
        try:
            # The normal update command is serialized by the host agent. Leave
            # operator state, scheduler configuration and GPU claims untouched.
            count, excluded = verify_host(bridge, rig)
            if excluded:
                raise RuntimeError("Check existing hardware hold")
            rollout.verify_remote(remote, previous, before)
            for predicate in ("-e", "-L"):
                rollout.sudo_run(
                    remote, ["test", "!", predicate, "/opt/coresome/releases/" + version], timeout=10
                )
            agent.wan.stage(archive, controller, version)
            started = time.time()
            initial = host_snapshot(rig, AUDIT)
            host, busy = rollout.status(bridge, rig)
            if (
                busy
                or host["operator_state"] != "NORMAL"
                or host["agent_version"] != previous
                or not host["scheduling_enabled"]
                or len(initial["miners"]) != count
            ):
                raise RuntimeError("Host no longer idle or baseline changed")
            request_ok(
                bridge, "POST", f"/api/v1/hosts/{rig}/update", body={"version": version, "sha256": sha}
            )
            wait_for(
                lambda: rollout.status(bridge, rig)[0]["agent_version"] == version,
                timeout=120,
                interval=3,
                label="updated agent heartbeat",
            )
            rollout.verify_remote(remote, version, after)
            final = host_snapshot(rig, AUDIT)
            if initial["miners"] != final["miners"] or verify_host(bridge, rig) != (count, excluded):
                raise RuntimeError("Check new activity or a miner identity change before proceeding")
            same = initial["power_limits"] == final["power_limits"]
            if not same:
                verify_changes(remote, initial["power_limits"], final["power_limits"], started)
            result.update(
                activated=True,
                agent_online=True,
                uninterrupted_miners=count,
                power_limits_unchanged=same,
                verified_adaptive_steps=not same,
            )
            return result
        finally:
            bridge.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=HOSTS)
    parser.add_argument("commit")
    parser.add_argument("--activate-reviewed-sha256")
    args = parser.parse_args()
    if not __debug__ or not re.fullmatch("[a-f0-9]{40}", args.commit):
        parser.error("Use a full committed revision and enabled assertions")
    print(json.dumps(run(args.rig, args.commit, args.activate_reviewed_sha256), indent=2))
