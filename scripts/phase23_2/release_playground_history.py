#!/usr/bin/env python3
"""Install the measured Ollama history changes in the exact Blackwell agent."""

import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase21_2.qualify_ollama_remediation import DIGEST
from scripts.phase22 import release_wan_blackwell as agent
from scripts.phase22 import release_wan_native as wan
from tools.live_qualification import ControlBridge, HOSTS, ssh_base

BASELINE = "0.4.30-wan-blackwell"
VERSION = "0.4.31-playground-history"
RELATIVE_HELPER = "coresome/application_server.py"


def apply_history(source, revision, previous):
    diff = subprocess.check_output(
        ["git", "diff", "--no-ext-diff", "--no-color", "--unified=3",
         previous, revision, "--", RELATIVE_HELPER],
        cwd=ROOT, timeout=15, text=True,
    )
    header, *hunks = re.split(r"(?m)(?=^@@ )", diff)
    anchors = (
        "CHAT_HISTORY_FILE", "def _playground_history(", "answer =",
        '"chat_history": True', 'parsed.path == "/api/chat/history"',
        'parsed.path == "/api/chat/history/clear"',
    )
    selected = [next(hunk for hunk in hunks if marker in hunk) for marker in anchors]
    if len(set(selected)) != len(anchors):
        raise RuntimeError("The Playground history patch differs from the measured release.")
    subprocess.run(["git", "apply", "--check", "-"], cwd=source, input=header + "".join(selected),
                   text=True, timeout=15, check=True)
    subprocess.run(["git", "apply", "-"], cwd=source, input=header + "".join(selected),
                   text=True, timeout=15, check=True)
    path = source / RELATIVE_HELPER
    compile(path.read_bytes(), str(path), "exec")
    return wan.digest(path)


def prepare(directory, revision):
    baseline = json.loads((agent.EVIDENCE / "production-agent-blackwell.json").read_text())
    qualification = json.loads((ROOT / "docs/evidence/phase23-1/playground-blackwell-history.json").read_text())
    security = json.loads((ROOT / "docs/evidence/phase21-2/ollama-image-security.json").read_text())
    if not (qualification["terminated"] and qualification["rig"] == "rig3"
            and qualification["registry_digest"] == security["registry_digest"] == DIGEST
            and qualification["workload"]["durable_history_roundtrip_and_clear"]
            and security["signature_verified"] and security["spdx_attestation_verified"]
            and security["blocking_findings"] == 0):
        raise RuntimeError("The exact signed Ollama history qualification is required.")
    previous = baseline["source_commit"]
    helpers = {name: agent.git_file(previous, f"coresome/{name}.py") for name in agent.HELPERS}
    old_package, _, before = agent.make_archive(directory, previous, helpers)
    if wan.digest(old_package) != baseline["archive_sha256"]:
        raise RuntimeError("The current production agent differs from the reviewed Blackwell release.")
    source = directory / "source"
    after = {**before, RELATIVE_HELPER: apply_history(source, revision, previous)}
    version_path = source / "coresome/__init__.py"
    version_path.write_bytes(version_path.read_bytes().replace(BASELINE.encode(), VERSION.encode()))
    after["coresome/__init__.py"] = wan.digest(version_path)
    subprocess.run(["bash", str(source / "scripts/phase2b2/build-agent-release.sh"), str(source), str(directory)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    return directory / f"coresome-agent-{VERSION}.tar.gz", before, after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if args.output.exists() or not re.fullmatch(r"[a-f0-9]{7,40}", args.source_commit):
        parser.error("Provide a committed source revision and a new evidence path.")
    with tempfile.TemporaryDirectory(prefix="coresome-playground-history-release-") as directory:
        archive, before, after = prepare(Path(directory), args.source_commit)
        record = {"release": VERSION, "source_commit": args.source_commit,
                  "archive_sha256": wan.digest(archive), "activated": False}
        if args.activate:
            operator = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            controller = ssh_base(operator, "root", wan.CONTROLLER)
            backup = agent.verify_agent_backup(controller)
            bridge = ControlBridge(operator, wan.CONTROLLER)
            try:
                record.update(agent.activate(
                    bridge, ssh_base(audit, *HOSTS[agent.HOST]), controller, audit, archive, before, after,
                    version=VERSION, baseline=BASELINE, feature="Playground history",
                ))
                record.update(activated=True, backup=backup)
            finally:
                bridge.close()
        with args.output.open("x") as output:
            json.dump(record, output, indent=2)
            output.write("\n")


if __name__ == "__main__":
    main()
