"""Attest the running Rig 2 agent, overlay only the Image Studio delta and retain the prior package."""

import argparse
import fcntl
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.phase28.release_agent import (
    agent,
    digest,
    git,
    installed,
    verify_mounted_imports,
)
from scripts.phase28_1.cache import CONFIG
from scripts.phase28_4 import release_agent as previous

ROOT = Path(__file__).resolve().parents[2]
BASE = "a32e34a"
VERSION = "0.4.76-image-pro-rig2"
HOST = "rig2"
GIB = 1024**3
BUDGET = 288
NAMES = ["creator_asset_zip", "creator_assets", "creator_qwen_edit"]
PRIOR = json.loads((ROOT / "docs/evidence/phase299/thermal/rig2.json").read_bytes())
rollout = previous.rollout


def assemble(folder, revision):
    baseline = PRIOR["release"]
    assert baseline == "0.4.75-trend-rig2" and PRIOR["activated"]
    rollout.verify_remote([], baseline, PRIOR["changed_sha256"])
    source = installed(folder, [], baseline)
    assert digest(agent.package(source, folder, baseline)) == PRIOR["archive_sha256"]
    files = [
        "coresome/" + name + ".py"
        for name in (
            "__init__",
            "creator_capabilities",
            "application_server",
            "workloads",
            "image_studio",
        )
    ]
    before = {n: digest(source / n) for n in files}
    # Preserve the installed Video runtime, including all of its server routes.
    for module in ("application_server",):
        path = "coresome/" + module + ".py"
        diff = git("diff", "-U2", BASE, revision, "--", path)
        assert diff.count(b"diff --git ") == 1
        subprocess.run(["git", "apply", "-"], input=diff, cwd=source, check=True)
    path = source / files[-1]
    assert path.read_bytes() == git("show", "8c6671a:" + files[-1])
    path.write_bytes(git("show", revision + ":" + files[-1]))
    path = source / files[1]
    old, new = path.read_bytes(), git("show", revision + ":" + files[1])
    marker = b"\n\nIMAGE_RELEASE ="
    assert old.count(marker) == new.count(marker) == 1
    path.write_bytes(old[: old.index(marker)] + new[new.index(marker) :])
    for name in NAMES:
        rel = "coresome/" + name + ".py"
        files.append(rel)
        with (source / rel).open("xb") as f:
            f.write(git("show", revision + ":" + rel))
    for anchor in (
        '            ("image_studio.py", "image_studio.py"),\n',
        '                "image_studio.py",\n',
    ):
        agent.exact_replace(
            source / "coresome/workloads.py",
            anchor,
            "".join(anchor.replace("image_studio", x) for x in NAMES) + anchor,
        )
    agent.exact_replace(source / files[0], baseline, VERSION)
    verify_mounted_imports(folder, source / "coresome")
    subprocess.run(
        [
            sys.executable,
            "-IB",
            "-c",
            """
import sys
sys.path.insert(0,'.')
import application_server, image_studio as i, creator_asset_zip as z, creator_capabilities as c
assert len(z.SAMPLES)==4 and i.qwen_edit.MODEL==c.IMAGE_PRO_CACHE[0]
assert i.qwen_edit.graph("portrait", 100, ["1.png","2.png"])["10"]["inputs"]["steps"] == 40
assert c.IMAGE_PRO_CONFIGURATION.startswith('mc-image281-pro-')
assert i.export_size(1024,768,'4k')==(3840,2880)
""",
        ],
        cwd=folder / "runtime",
        check=True,
    )
    for path, sha in PRIOR["changed_sha256"].items():
        if path != files[0]:
            assert digest(source / path) == sha
    after = {n: digest(source / n) for n in files}
    return agent.package(source, folder, VERSION), before, after


def resize(bridge, version):
    host, busy = rollout.status(bridge, HOST)
    assert (
        not busy
        and host["operator_state"] == "MAINTENANCE"
        and host["agent_version"] == version
    )
    s = host["storage"]
    assert not s["cache_outstanding_bytes"]
    budget = host["model_cache"]["budget_bytes"] // GIB
    target = BUDGET if version == VERSION else 260
    if budget == target:
        return
    assert {budget, target} == {260, BUDGET}
    if target == BUDGET:
        assert (
            min(
                s["remaining_uncommitted_bytes"],
                s["physical_available_bytes"] - s["mandatory_reserve_bytes"],
            )
            > 150 * GIB
        )
    else:
        assert host["model_cache"]["used_bytes"] < 260 * GIB
    # Use the same root-owned hard-link backup and atomic configuration update as 28.1.
    script = CONFIG.replace("((232,240),(240,260))", "((260,288),)").replace(
        "image-studio-281", "image-pro-4090"
    )
    action = "apply" if target == BUDGET else "restore"
    subprocess.run(
        ["sudo", "-n", "python3", "-c", script, action, "260", str(BUDGET)], check=True
    )
    subprocess.run(
        ["sudo", "-n", "systemctl", "restart", "coresome-agent.service"],
        check=True,
        timeout=45,
    )

    def heartbeat():
        h, active = rollout.status(bridge, HOST)
        return (
            not active
            and h["operator_state"] == "MAINTENANCE"
            and h["agent_version"] == version
            and h["model_cache"]["budget_bytes"] == target * GIB
        )

    previous.wait_for(
        heartbeat, timeout=90, interval=3, label="new agent and cache budget"
    )


def run(revision, approved):
    assert git("rev-parse", "HEAD").decode().strip() == revision
    with tempfile.TemporaryDirectory(prefix="image-pro-") as d:
        archive, before, after = assemble(Path(d), revision)
        report = {
            "source": revision,
            "previous": PRIOR["release"],
            "release": VERSION,
            "changed_sha256": after,
            "archive_sha256": digest(archive),
            "activated": False,
        }
        if approved is None:
            return report
        assert report["archive_sha256"] == approved
        controller = previous.ssh_base(previous.KEY, "root", previous.CONTROL)
        report["backup"] = rollout.verify_agent_backup(controller)
        bridge = previous.ControlBridge(previous.KEY, previous.CONTROL)
        try:
            count, _, controllers = previous.verify_idle_agent(bridge, HOST)
            assert not Path("/opt/coresome/releases", VERSION).exists()
            host, busy = rollout.status(bridge, HOST)
            assert not busy and host["model_cache"]["budget_bytes"] == 260 * GIB
            assert (
                host["model_cache"]["free_bytes"] + (BUDGET - 260) * GIB > 30172239743
            )
            report.update(
                rollout.activate(
                    bridge,
                    [],
                    controller,
                    previous.AUDIT,
                    archive,
                    before,
                    after,
                    rig=HOST,
                    baseline=PRIOR["release"],
                    version=VERSION,
                    miner_count=count,
                    feature="Image Studio Pro 4090",
                    on_switch=lambda remote, version: resize(bridge, version),
                    verify_power_change=previous.verify_changes,
                )
            )
            final, _, units = previous.verify_idle_agent(bridge, HOST)
            assert final == count and controllers == units
            report.update(
                activated=True,
                cache_budget_gib=BUDGET,
                thermal_supervision_unchanged=True,
            )
            return report
        finally:
            bridge.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--activate-reviewed-sha256")
    args = p.parse_args()
    if not __debug__:
        p.error("Assertions required")
    os.umask(0o077)
    with (Path.home() / ".coresome-video29-rig2.lock").open("a") as fence:
        if args.activate_reviewed_sha256:
            fcntl.flock(fence, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(
            json.dumps(
                run(
                    git("rev-parse", "HEAD").decode().strip(),
                    args.activate_reviewed_sha256,
                ),
                indent=2,
            )
        )
