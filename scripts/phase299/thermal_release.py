"""Reproduce the installed 0.4.74 archive and apply only the 29.9 thermal changes."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from scripts.thermal_recovery import release as prior

SOURCE = "3e57948149fc74505ee6347f61784a3e12da5a45"
FILES = (prior.INIT, prior.HOST, prior.POLICY, prior.HELPER, prior.SENSORS)


def overlay(source):
    # The current checkout contains separate experimental review and power
    # paths. Transplant the specific delta, never copy the full working tree.
    patch = prior.old.git("diff", "-U1", SOURCE+"^", SOURCE, "--", prior.POLICY, prior.HELPER)
    subprocess.run(["git", "apply", "-"], cwd=source, input=patch, check=True)
    reference = prior.old.git("show", SOURCE+":"+prior.HOST).decode()
    path = source / prior.HOST
    for start, end in (("def event(", "def tick("),
                       ("            if not prior and s[", "            if changing or u in actions:")):
        old = path.read_text()
        i, j = old.index(start), reference.index(start)
        prior.agent.exact_replace(path, old[i:old.index(end, i)], reference[j:reference.index(end, j)])
    # Run inside an isolated interpreter against this precise assembled release.
    subprocess.run([sys.executable, "-IB", "-c", """
import sys
sys.path.insert(0,'.')
from coresome import thermal_host as h, agent
assert h.CORE_STOP == 80 and h.CEILING == 320 and h.STABLE_SECONDS == 300
def step(old,t,temp,role="mining",**extra):
    watts=old.get("cap",275)
    r=dict(core=temp,fan=62,min_fan_rpm=2050,margin=88-temp,hw=False,sw=False,brake=False,
           minimum=252,maximum=360,requested=watts,enforced=watts)
    r.update(extra)
    return h.decide(old,r,320,t,role=role)
s=step(step(step({},0,70),5,74),10,75)
assert s["cap"] == 270 and not s["blocked"]
for t in range(15,301,5):
    s=step(s,t,78)
assert h.floor_warning(s,300,10000) and s["cap"] == 252
assert step(s,305,78,xid=32)["inspection"]
assert step(s,305,78,hotspot=99)["inspection"]
s=step(s,305,80)
assert s["isolate"] and s["blocked"] and not s.get("inspection")
for t in range(310,611,5):
    s=step(s,t,48,role="idle")
assert s["resume_miner"] and s["blocked"] and not s["isolate"]
s=step(s,615,80)
assert s["isolate"] and s["inspection"] and "minimum power" in s["reason"]
assert step(s,620,48,role="idle")["inspection"]
"""], cwd=source, check=True)


def run(rig, expected):
    if not __debug__ or rig not in prior.HOSTS:
        raise ValueError("Check host and assertions")
    previous = "0.4.74-export-" + rig
    version = "0.4.75-trend-" + rig
    proof = json.loads((prior.ROOT/"docs/evidence/phase28-4/agents"/(rig+".json")).read_bytes())
    assert proof["activated"] and proof["rig"] == rig and proof["release"] == previous
    remote = [] if rig == "rig2" else prior.ssh_base(prior.AUDIT, *prior.HOSTS[rig])
    prior.rollout.verify_remote(remote, previous, proof["changed_sha256"])
    with tempfile.TemporaryDirectory(prefix="thermal-299-") as directory:
        folder = Path(directory)
        source = prior.old.installed(folder, remote, previous)
        assert prior.old.digest(prior.agent.package(source, folder, previous)) == proof["archive_sha256"]
        before = {name: prior.old.digest(source/name) for name in FILES}
        overlay(source)
        prior.agent.exact_replace(source / prior.INIT, previous, version)
        after = {name: prior.old.digest(source/name) for name in FILES}
        assert before[prior.SENSORS] == after[prior.SENSORS]
        archive = prior.agent.package(source, folder, version)
        result = dict(rig=rig, source=SOURCE, baseline=previous, release=version,
                      changed_sha256=after, archive_sha256=prior.old.digest(archive), activated=False)
        if expected is None:
            return result
        if expected != result["archive_sha256"]:
            raise RuntimeError("Archive differs from reviewed dry run")
        controller = prior.ssh_base(prior.KEY, "root", prior.CONTROL)
        result["backup"] = prior.rollout.verify_agent_backup(controller)
        bridge = prior.ControlBridge(prior.KEY, prior.CONTROL)
        try:
            count, excluded = prior.verify_host(bridge, rig)
            if excluded:
                raise RuntimeError("Resolve inspection before switching the controller")
            def verify(remote, initial, final, started):
                prior.verify_changes(remote, initial, final, started)
                return True
            result.update(prior.rollout.activate(
                bridge, remote, controller, prior.AUDIT, archive, before, after, rig=rig,
                baseline=previous, version=version, miner_count=count,
                feature="Per-board rising temperature and cooling warnings", on_switch=prior.restart_controller,
                verify_power_change=verify,
            ))
            assert prior.verify_host(bridge, rig) == (count, [])
            result.update(activated=True)
            return result
        finally:
            bridge.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=prior.HOSTS)
    parser.add_argument("--activate-reviewed-sha256")
    args = parser.parse_args()
    print(json.dumps(run(args.rig, args.activate_reviewed_sha256), indent=2))
