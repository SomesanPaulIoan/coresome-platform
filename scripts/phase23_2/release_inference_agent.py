#!/usr/bin/env python3
"""Stage or install the managed inference agent on one idle qualified host."""

import argparse
import ast
import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22 import release_wan_blackwell as agent
from scripts.phase22 import release_wan_native as wan
from scripts.phase22.release_wan_193 import exact_replace
from scripts.phase23.release_guided_training import PROFILES
from tools.live_qualification import ControlBridge, HOSTS, ssh_base

OVERLAY = ("workloads", "runtime_supervisor", "application_bridge", "inference_profiles", "creator_narration")



def prepare_legacy_creator_workloads(path, current):
    """Apply the inference paths to the installed Creator Studio agent's runtime contract."""
    original = path.read_text()
    update = current.decode()

    def method(source, name):
        tree = ast.parse(source)
        manager = next(node for node in tree.body if isinstance(node, ast.ClassDef) and node.name == "InstancesManager")
        item = next(node for node in manager.body if isinstance(node, ast.FunctionDef) and node.name == name)
        return "\n".join(source.splitlines()[item.lineno - 1:item.end_lineno])

    def inference_branch(name):
        lines = method(update, name).splitlines(keepends=True)
        start = next(index for index, line in enumerate(lines) if 'contract.get("managed_inference")' in line)
        end = next(index for index in range(start + 1, len(lines)) if lines[index].startswith("        if template_id"))
        return "\n".join(line.rstrip() for line in lines[start:end]) + "\n"

    exact_replace(path, "from .creator_capabilities import", "from .inference_profiles import PROFILES, matched_profile\nfrom .creator_capabilities import")
    for method_name in ("_application_kind", "_application_profile"):
        old = method(original, method_name)
        position = old.index("        return APPLICATION_TEMPLATE_")
        exact_replace(path, old, old[:position] + inference_branch(method_name) + old[position:])
    old_probe = method(original, "_wait_application")
    exact_replace(path, old_probe, method(update, "_wait_application"))
    config_helper = method(update, "_application_runtime_config")
    exact_replace(path,
                  "    @staticmethod\n    def _valid_access_path_id",
                  "    @staticmethod\n" + config_helper + "\n\n    @staticmethod\n    def _valid_access_path_id")
    exact_replace(path,
                  '            configured = {"kind": application_kind}\n            if creator_enabled:\n                configured["creator_studio"] = True',
                  '            configured = self._application_runtime_config(\n'
                  '                application_kind, application_profile, {"creator_studio": True} if creator_enabled else None,\n'
                  '            )')
    old = method(update, "_prepare_runtime")
    start = old.index('        inference_token = runtime / "inference-token"')
    end = old.index('        if application_kind == "ollama":', start)
    exact_replace(path, '        if application_kind == "ollama":\n            self._prepare_ollama_model_store(',
                  old[start:end] + '        if application_kind == "ollama":\n            self._prepare_ollama_model_store(')
    old = method(update, "_verify_runtime_ssh_profile")
    start = old.index('                if application_kind == "inference":')
    end = old.index('                if configured != expected_config:', start)
    exact_replace(path,
                  '                expected_config = {"kind": application_kind}\n'
                  '                if creator_qualified_scope(self.config.get("host_id"), spec):\n'
                  '                    expected_config["creator_studio"] = True\n',
                  '                expected_config = self._application_runtime_config(\n'
                  '                    application_kind, self._application_profile(spec),\n'
                  '                    {"creator_studio": True} if creator_qualified_scope(self.config.get("host_id"), spec) else None,\n'
                  '                )\n' + old[start:end])
    return path.read_bytes()


def prepare_overlay(root, revision, version, previous_version):
    source = root / "source"
    paths = {}
    for name in OVERLAY:
        path = f"coresome/{name}.py"
        data = agent.git_file(revision, path)
        if name == "workloads" and previous_version.startswith((
            "0.4.34-wan", "0.4.38-inference-rtx4090", "0.4.39-inference-rtx4090",
        )):
            if previous_version == "0.4.34-wan-long-native":
                data = prepare_legacy_creator_workloads(source / path, data)
            else:
                data = (source / path).read_bytes()
        compile(data, path, "exec")
        (source / path).write_bytes(data)
        paths[path] = hashlib.sha256(data).hexdigest()
    version_path = source / "coresome/__init__.py"
    version_path.write_bytes(version_path.read_bytes().replace(previous_version.encode(), version.encode()))
    paths["coresome/__init__.py"] = wan.digest(version_path)
    subprocess.run([sys.executable, "-B", "-c", "from coresome.workloads import InstancesManager"],
                   cwd=source, check=True, timeout=15)
    for bytecode in (source / "coresome" / "__pycache__").glob("__init__.*.pyc"):
        bytecode.unlink()
    packager = source / "scripts/phase2b2/build-agent-release.sh"
    if not packager.is_file():
        packager = ROOT / "scripts/phase2b2/build-agent-release.sh"
    subprocess.run(["bash", str(packager), str(source), str(root)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    return root / f"coresome-agent-{version}.tar.gz", paths


def prepare_local_creator(root, installed_version=None):
    previous_version = "0.4.34-wan-long-native"
    target = Path("/opt/coresome/releases") / previous_version
    current = subprocess.check_output(["sudo", "-n", "readlink", "-f", "/opt/coresome/current"],
                                      timeout=15, text=True).strip()
    if Path(current) != Path("/opt/coresome/releases") / (installed_version or previous_version):
        raise RuntimeError("The four-card Creator Studio agent differs from the verified baseline.")
    source = root / "source"
    source.mkdir()
    baseline = subprocess.check_output(
        ["sudo", "-n", "tar", "-cf", "-", "-C", str(target), "coresome", "agent-entrypoint.py"], timeout=20,
    )
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=baseline, check=True, timeout=20)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    subprocess.run(["bash", str(ROOT / "scripts/phase2b2/build-agent-release.sh"), str(source), str(root)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    record = json.loads((ROOT / "docs/evidence/phase22-1/production-agent-long-native.json").read_text())
    archive = root / f"coresome-agent-{previous_version}.tar.gz"
    if wan.digest(archive) != record["archive_sha256"]:
        raise RuntimeError("The installed Creator Studio agent archive differs from the verified baseline.")
    baseline = {
        str(path.relative_to(source)): wan.digest(path)
        for path in (source / "coresome").glob("*.py")
    }
    return previous_version, baseline


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--host", choices=(*PROFILES, "rig2"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    parser.add_argument("--replace-candidate", type=Path, help="Verified evidence for the installed initial inference agent.")
    args = parser.parse_args()
    if args.output.exists() or not re.fullmatch(r"[a-f0-9]{7,40}", args.source_commit):
        parser.error("Provide a committed source revision and a new evidence path.")
    with tempfile.TemporaryDirectory(prefix="coresome-inference-agent-") as directory:
        root = Path(directory)
        if args.host == "rig2":
            miners = 5
            candidates = ("0.4.38-inference-rtx4090", "0.4.39-inference-rtx4090", "0.4.40-inference-rtx4090")
            record = json.loads(args.replace_candidate.read_text()) if args.replace_candidate else None
            if record and (record.get("rig") != "rig2" or record.get("release") not in candidates[:-1]
                           or record.get("activated") is not True):
                raise RuntimeError("The replacement requires the actual RTX 4090 inference release record.")
            previous_version, baseline = prepare_local_creator(root, record["release"] if record else None)
            version = candidates[0]
            if record:
                installed_index = candidates.index(record["release"])
                release_chain = [record]
                if installed_index == 1:
                    initial_path = ROOT / "docs/evidence/phase23-2/inference-agent-rtx4090.json"
                    release_chain.insert(0, json.loads(initial_path.read_text()))
                for release in release_chain:
                    archive, history = prepare_overlay(root, release["source_commit"], release["release"], previous_version)
                    if wan.digest(archive) != release["archive_sha256"]:
                        raise RuntimeError("The installed RTX 4090 inference archive could not be reconstructed.")
                    baseline.update(history)
                    previous_version = release["release"]
                version = candidates[installed_index + 1]
        else:
            base, baseline_version, previous_version, label, _method, miners, _gpu = PROFILES[args.host]
            architecture = label.split("-", 1)[0]
            initial_candidate = "0.4.35-inference-" + architecture
            version = "0.4.36-inference-" + architecture if args.replace_candidate else initial_candidate
            previous_commit = "cdd1bd7"
            helpers = {name: agent.git_file(previous_commit, f"coresome/{name}.py") for name in agent.HELPERS}
            old_package, _, baseline = agent.make_archive(
                root, previous_commit, helpers, baseline=base, baseline_version=baseline_version,
                version=previous_version, extra_helpers=("runtime_supervisor",),
            )
            expected_previous = json.loads(
                (ROOT / f"docs/evidence/phase23-1/guided-training-agent-fixed-{architecture}.json").read_text()
            )
            if wan.digest(old_package) != expected_previous["archive_sha256"]:
                raise RuntimeError("The reconstructed agent release differs from the verified production baseline.")
            if args.replace_candidate:
                record = json.loads(args.replace_candidate.read_text())
                if (record.get("rig") != args.host or record.get("release") != initial_candidate
                        or record.get("activated") is not True):
                    raise RuntimeError("The replacement requires the actual installed inference release evidence.")
                archive, history = prepare_overlay(root, record["source_commit"], initial_candidate, previous_version)
                if wan.digest(archive) != record["archive_sha256"]:
                    raise RuntimeError("The installed inference archive could not be reconstructed.")
                baseline = {**baseline, **history}
                previous_version = initial_candidate
        package, installed = prepare_overlay(root, args.source_commit, version, previous_version)
        evidence = {"source_commit": args.source_commit, "release": version,
                    "archive_sha256": wan.digest(package), "activated": False}
        if args.activate:
            operator_key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            audit_key = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            controller = ssh_base(operator_key, "root", wan.CONTROLLER)
            backup = agent.verify_agent_backup(controller)
            bridge = ControlBridge(operator_key, wan.CONTROLLER)
            try:
                evidence.update(agent.activate(
                    bridge, [] if args.host == "rig2" else ssh_base(audit_key, *HOSTS[args.host]),
                    controller, audit_key, package, baseline,
                    {**baseline, **installed}, rig=args.host, baseline=previous_version, version=version,
                    miner_count=miners, feature="managed inference candidate",
                ))
                evidence.update({"activated": True, "backup": backup})
            finally:
                bridge.close()
    with args.output.open("x") as destination:
        json.dump(evidence, destination, indent=2)
        destination.write("\n")


if __name__ == "__main__":
    main()
