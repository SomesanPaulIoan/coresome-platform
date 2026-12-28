#!/usr/bin/env python3
"""Roll out the unified Creator runtime on the exact reviewed agent releases."""

import argparse
import ast
import json
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22 import release_wan_blackwell as rollout
from scripts.phase22 import release_wan_native as wan
from scripts.phase22.release_wan_193 import exact_replace
from tools.live_qualification import ControlBridge, HOSTS, ssh_base

EVIDENCE = ROOT / "docs/evidence"
HOSTS_WITH_STUDIO = {
    "rig2": ("commercial-activation/voice-agent-release.json", "0.4.43-creator-unified-ada", 5),
    "rig3": ("phase23-2/playground-history-agent-release.json", "0.4.42-creator-unified-blackwell", 6),
}
CREATOR_HELPERS = (*[name for name in rollout.HELPERS if name != "application_server"], "creator_narration")


def functions(source, class_name=None):
    nodes = ast.parse(source).body
    if class_name:
        nodes = next(node.body for node in nodes if isinstance(node, ast.ClassDef) and node.name == class_name)
    return {node.name: node for node in nodes if isinstance(node, ast.FunctionDef)}


def replace_functions(old, new, names, *, class_name=None, remove=()):
    old_nodes, new_nodes = functions(old, class_name), functions(new, class_name)
    old_lines, new_lines = old.splitlines(keepends=True), new.splitlines(keepends=True)
    for name in sorted((*names, *remove), key=lambda key: old_nodes[key].lineno, reverse=True):
        node = old_nodes[name]
        replacement = new_nodes[name] if name not in remove else None
        addition = new_lines[replacement.lineno - 1:replacement.end_lineno] if replacement else []
        old_lines[node.lineno - 1:node.end_lineno] = addition
    return "".join(old_lines)


def update_ada_app(path, new):
    old = path.read_text()
    old = replace_functions(old, new, ("_get_creator", "_post_creator"), class_name="Handler",
                            remove=("_baseline_get_creator", "_baseline_post_creator"))
    old = replace_functions(old, new, ("_creator_selected", "_creator_model", "_creator_controls"),
                            remove=("_baseline_creator_controls",))
    new_nodes = functions(new)
    extra_start, extra_end = new_nodes["_application_config"], new_nodes["_studio_enabled"]
    extra = "".join(new.splitlines(keepends=True)[extra_start.lineno - 1:extra_end.end_lineno])
    path.write_text(old.replace("def _creator_selected()", extra + "\n\n\ndef _creator_selected()", 1))


def add_runtime_helper(path, template, helper):
    declarations = (f'("{template}.py", "{template}.py"),', f'"{template}.py",')
    for declaration in declarations:
        line = next(line for line in path.read_text().splitlines() if line.strip() == declaration)
        exact_replace(path, line + "\n", line + "\n" + line.replace(template, helper) + "\n")


def update_workloads(path, canonical, rig):
    method = functions(canonical, "InstancesManager")["_prepare_creator_narration"]
    source = "".join(canonical.splitlines(keepends=True)[method.lineno - 1:method.end_lineno])
    exact_replace(path, "    def _prepare_runtime(\n", source + "\n\n    def _prepare_runtime(\n")
    if rig == "rig2":
        old = 'from .creator_capabilities import qualified_scope as creator_qualified_scope'
        new = 'from .creator_capabilities import NARRATION_BUNDLE, runtime_config as creator_runtime_config'
        exact_replace(path, old, new)
        text = path.read_text()
        text = text.replace('creator_enabled: bool = False,', 'creator_config: dict[str, Any] | None = None,')
        text = text.replace('{"creator_studio": True} if creator_enabled else None', 'creator_config')
        text = text.replace('{"creator_studio": True} if creator_qualified_scope(self.config.get("host_id"), spec) else None',
                            'creator_runtime_config(self.config.get("host_id"), spec)')
        text = text.replace('creator_enabled=creator_qualified_scope(', 'creator_config=creator_runtime_config(')
        if "creator_enabled" in text or "creator_qualified_scope" in text:
            raise RuntimeError("The reviewed Ada configuration call sites changed.")
        path.write_text(text)
    else:
        add_runtime_helper(path, "creator_media", "creator_narration")
        exact_replace(path, 'from .creator_capabilities import runtime_config as creator_runtime_config',
                      'from .creator_capabilities import NARRATION_BUNDLE, runtime_config as creator_runtime_config')
    exact_replace(path, "        if jupyter_enabled:\n            access_path_id = self._valid_access_path_id(access_path_id)",
                  '        if application_kind == "comfyui" and application_profile == "video" and (creator_config or {}).get("creator_studio"):\n'
                  '            self._prepare_creator_narration(runtime)\n'
                  '        if jupyter_enabled:\n            access_path_id = self._valid_access_path_id(access_path_id)')


def package(source, directory, version):
    subprocess.run(["bash", str(ROOT / "scripts/phase2b2/build-agent-release.sh"), str(source), str(directory)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    return directory / f"coresome-agent-{version}.tar.gz"


def verify_mounted_imports(directory, runtime):
    mount = directory / "runtime"
    mount.mkdir()
    preparation = functions((runtime / "workloads.py").read_text(), "InstancesManager")["_prepare_runtime"]
    # Only the two-variable loop contains source/destination mappings. A
    # training-only loop also iterates two filenames, each mounted separately.
    mappings, = [node.iter for node in ast.walk(preparation)
                 if isinstance(node, ast.For) and isinstance(node.target, ast.Tuple)
                 and [item.id for item in node.target.elts if isinstance(item, ast.Name)]
                 == ["source_name", "target_name"]]
    for source, target in ast.literal_eval(mappings):
        if any(Path(name).name != name or not name.endswith(".py") for name in (source, target)):
            raise RuntimeError("Unexpected runtime helper path.")
        if (mount / target).exists():
            raise RuntimeError("Duplicate runtime helper.")
        shutil.copyfile(runtime / source, mount / target)
    subprocess.run([sys.executable, "-IB", "-c", "import runpy; runpy.run_path('application_server.py')"],
                   cwd=mount, check=True, timeout=20)


def prepare(directory, rig, remote, baseline, version, repair_ada):
    source = directory / "source"
    source.mkdir()
    target = "/opt/coresome/releases/" + baseline["release"]
    current = ["sudo", "-n", "readlink", "-f", "/opt/coresome/current"]
    installed = subprocess.check_output(remote + [shlex.join(current)] if remote else current, timeout=20)
    if installed.decode().strip() != target:
        raise RuntimeError("The current host agent differs from the accepted baseline.")
    archive = ["sudo", "-n", "tar", "-cf", "-", "-C", target, "coresome", "agent-entrypoint.py"]
    saved = subprocess.check_output(remote + [shlex.join(archive)] if remote else archive, timeout=35)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=saved, check=True, timeout=20)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    if wan.digest(package(source, directory, baseline["release"])) != baseline["archive_sha256"]:
        raise RuntimeError("The installed agent package does not match the previously verified archive.")
    runtime = source / "coresome"
    files = ("__init__", "application_server", "workloads", *CREATOR_HELPERS)
    before = {f"coresome/{name}.py": wan.digest(runtime / f"{name}.py") for name in files
              if (runtime / f"{name}.py").is_file()}
    for name in CREATOR_HELPERS:
        (runtime / f"{name}.py").write_bytes((ROOT / "coresome" / f"{name}.py").read_bytes())
    app_source = (ROOT / "coresome/application_server.py").read_text()
    if not repair_ada:
        if rig == "rig2":
            update_ada_app(runtime / "application_server.py", app_source)
        else:
            (runtime / "application_server.py").write_text(app_source)
        update_workloads(runtime / "workloads.py", (ROOT / "coresome/workloads.py").read_text(), rig)
    if rig == "rig2":
        add_runtime_helper(runtime / "workloads.py", "creator_media", "creator_qwen_image")
    exact_replace(runtime / "__init__.py", baseline["release"], version)
    subprocess.run([sys.executable, "-B", "-c",
                    "from coresome.workloads import InstancesManager; from coresome import application_server"],
                   cwd=source, check=True, timeout=20)
    verify_mounted_imports(directory, runtime)
    archive = package(source, directory, version)
    return archive, before, {f"coresome/{name}.py": wan.digest(runtime / f"{name}.py") for name in files}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rig", choices=HOSTS_WITH_STUDIO, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    parser.add_argument("--repair-ada", action="store_true")
    args = parser.parse_args()
    if args.output.exists():
        parser.error("Use a new evidence path.")
    rig = args.rig
    record_name, version, miners = HOSTS_WITH_STUDIO[rig]
    if args.repair_ada:
        if rig != "rig2":
            parser.error("The helper mount correction applies to the Ada release.")
        record_name = "phase22-3/agent-rig2.json"
    baseline = json.loads((EVIDENCE / record_name).read_text())
    operator = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
    audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    remote = [] if rig == "rig2" else ssh_base(audit, *HOSTS[rig])
    with tempfile.TemporaryDirectory(prefix="coresome-creator-agent-") as directory:
        archive, before, after = prepare(Path(directory), rig, remote, baseline, version, args.repair_ada)
        evidence = {"rig": rig, "release": version, "activated": False, "archive_sha256": wan.digest(archive),
                    "deployed_file_sha256": after}
        if args.activate:
            controller = ssh_base(operator, "root", wan.CONTROLLER)
            backup = rollout.verify_agent_backup(controller)
            bridge = ControlBridge(operator, wan.CONTROLLER)
            try:
                evidence.update(rollout.activate(bridge, remote, controller, audit, archive, before, after,
                    rig=rig, baseline=baseline["release"], version=version, miner_count=miners,
                    feature="unified Creator Studio"))
                evidence.update(activated=True, backup=backup)
            finally:
                bridge.close()
        args.output.write_text(json.dumps(evidence, indent=2) + "\n")


if __name__ == "__main__":
    main()
