"""Install the core stop delta on the attested 0.4.72 builds, one idle host at a time."""
import argparse
import hashlib
import inspect
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_3.release_agent import restart_controller
from scripts.phase28_1.release_agent import (
    AUDIT, CONTROL, HOSTS, KEY, ControlBridge, agent, old, ssh_base, verify_host,
)

BASE = "79166c38f20971c14dc015b7b0631037e9ae3a06"
LIVE = "165d7a7480e9f6970ace88c93c61fb6fc96fbe41"
POLICY = "coresome/thermal_policy.py"
SENSORS = "coresome/thermal_sensors.py"
HOST = "coresome/thermal_host.py"
HELPER = "coresome/thermal_recovery.py"
INIT = "coresome/__init__.py"
rollout = agent.rollout


def overlay(source, commit):
    # The newer remote-review and experimental power stages were never enabled.
    # Preserve the actual production base and apply only the tested delta.
    for name in (HOST, POLICY, SENSORS):
        if (source / name).read_bytes() != old.git("show", LIVE + ":" + name):
            raise RuntimeError("Unexpected installed thermal code")
    patch = old.git("diff", "-U1", BASE, commit, "--", POLICY, SENSORS)
    subprocess.run(["git", "apply", "-"], cwd=source, input=patch, check=True)
    agent.exact_replace(source / POLICY, "cfg=None, *, reset=False):",
                        "cfg=None, *, reset=False, role=None):")
    with (source / HELPER).open("xb") as f:
        f.write(old.git("show", commit + ":" + HELPER))
    path = source / HOST
    reference = old.git("show", commit + ":" + HOST).decode()
    def block(start, end):
        text = path.read_text()
        i = text.index(start)
        j = reference.index(start)
        agent.exact_replace(path, text[i:text.index(end, i)], reference[j:reference.index(end, j)])
    block("def stop(uuid, owner):", "def event(")
    block('            if s["blocked"]:', '            if not s["isolate"] and s.get("maintenance")')
    block("                limits=limits(configured.get(u,", "                cool_seconds=")
    block('        atomic_write_json(RUNTIME / "state.json", current)', 'def fallback(')
    agent.exact_replace(path, "from .thermal_sensors import", "from .thermal_recovery import CORE_STOP\nfrom .thermal_sensors import")
    agent.exact_replace(path, "config, reset=changed_boot)", "config, reset=changed_boot, role=role)")
    subprocess.run([sys.executable, "-IB", "-c", """
import sys
sys.path.insert(0,'.')
from coresome import thermal_host as h, agent
assert h.CORE_STOP == 80
r=dict(core=73,fan=42,requested=320,enforced=320,minimum=150,maximum=352,
       hw=False,sw=False,brake=False,core_max=90,slowdown_max=96)
s=h.decide({},r,320,0,role='mining')
s=h.decide(s,dict(r,core=80),320,5,role='mining')
assert s['isolate'] and s['blocked'] and s['cap']==150 and not s.get('inspection')
for t in range(10,315,5):
    s=h.decide(s,dict(r,core=50,requested=150,enforced=150),320,t,role='idle')
assert s['resume_miner'] and s['blocked'] and not s['isolate']
assert h.decide(s,dict(r,xid=32),320,315,role='mining')['inspection']
"""], cwd=source, check=True)


def verified_steps(initial, final, started, now, rows):
    """Match every changed UUID to its fresh, controller-recorded power steps."""
    if not initial or initial.keys() != final.keys() or rows.keys() != final.keys():
        return False
    if not 0 <= now - started < 180:
        return False
    for uid, watts in final.items():
        row = rows[uid]
        if (row["role"] != "mining" or row["blocked"] or row["isolate"]
                or not 0 <= now - row["sample_at"] < 10
                or not row["enforced"] == row["requested"] == row["cap"] == watts
                or not 0 < row["minimum"] <= watts <= row["baseline"] <= 320):
            return False
        value = initial[uid]
        previous = started
        for change in row.get("changes") or []:
            if change["at"] < started:
                continue
            if (not previous <= change["at"] <= now or change["from"] != value
                    or not row["minimum"] <= change["to"] <= row["baseline"]
                    or not -30 <= change["to"] - value <= 10):
                return False
            previous, value = change["at"], change["to"]
        if value != watts:
            return False
    return True


def verify_changes(remote, initial, final, started):
    # Reuse the live controller's fresh-boot snapshot and corroborate every
    # driver reading. Failure, ambiguity, or an unexplained watt rolls back.
    probe = """import os,sys,json,time
os.chdir("/opt/coresome/current")
sys.path.insert(0, os.getcwd())
from coresome.thermal_host import snapshot
""" + inspect.getsource(verified_steps) + """
before,after,started = json.loads(sys.argv[1])
assert verified_steps(before, after, started, time.time(), snapshot())
"""
    rollout.sudo_run(remote, ["python3", "-IB", "-c", probe,
                             json.dumps([initial, final, started])], timeout=10)
    return True


def run(rig, commit, expected, attempt=1):
    remote = [] if rig == "rig2" else ssh_base(AUDIT, *HOSTS[rig])
    previous = "0.4.72-documents-" + rig
    # Update commands are idempotent by host and version, even after rollback.
    if attempt not in (1, 2, 3):
        raise ValueError("Invalid attempt")
    version = "0.4.73-core-stop-" + rig + (f"-r{attempt}" if attempt > 1 else "")
    proof = json.loads((ROOT / "docs/evidence/phase28-2/agents" / (rig + ".json")).read_bytes())
    assert proof["activated"] and proof["rig"] == rig and proof["release"] == previous
    rollout.verify_remote(remote, previous, {})
    with tempfile.TemporaryDirectory(prefix="coresome-core-stop-") as directory:
        folder = Path(directory)
        source = old.installed(folder, remote, previous)
        assert old.digest(agent.package(source, folder, previous)) == proof["archive_sha256"]
        before = {name: old.digest(source / name) for name in (INIT, HOST, POLICY, SENSORS)}
        overlay(source, commit)
        agent.exact_replace(source / INIT, previous, version)
        after = {name: old.digest(source / name) for name in (*before, HELPER)}
        archive = agent.package(source, folder, version)
        result = dict(rig=rig, source=commit, baseline=previous, release=version,
                      changed_sha256=after, archive_sha256=old.digest(archive), activated=False)
        if expected is None:
            return result
        if expected != result["archive_sha256"]:
            raise RuntimeError("Archive differs from reviewed dry run")
        controller = ssh_base(KEY, "root", CONTROL)
        result["backup"] = rollout.verify_agent_backup(controller)
        bridge = ControlBridge(KEY, CONTROL)
        try:
            count, excluded = verify_host(bridge, rig)
            if excluded:
                raise RuntimeError("Resolve inspection before switching the controller")
            def verify(remote, initial, final, started):
                verify_changes(remote, initial, final, started)
                result["adaptive_changes"] = {
                    hashlib.sha256(u.encode()).hexdigest()[:16]: [initial[u], final[u]]
                    for u in initial if initial[u] != final[u]
                }
                return True
            result.update(rollout.activate(
                bridge, remote, controller, AUDIT, archive, before, after, rig=rig,
                baseline=previous, version=version, miner_count=count,
                feature="80 C per-GPU thermal stop", on_switch=restart_controller,
                verify_power_change=verify,
            ))
            assert verify_host(bridge, rig) == (count, [])
            result.update(activated=True)
            return result
        finally:
            bridge.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=HOSTS)
    parser.add_argument("commit")
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument("--activate-reviewed-sha256")
    args = parser.parse_args()
    if not __debug__ or not re.fullmatch("[a-f0-9]{40}", args.commit):
        parser.error("Use a full committed revision with assertions enabled")
    print(json.dumps(run(args.rig, args.commit, args.activate_reviewed_sha256, args.attempt), indent=2))
