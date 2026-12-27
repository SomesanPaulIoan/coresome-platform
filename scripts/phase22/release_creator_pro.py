#!/usr/bin/env python3
"""Package the measured Creator Studio workflow without changing other app routes."""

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
from coresome import creator_capabilities as caps
from scripts.phase22 import release_wan_native as wan
from tools.live_qualification import ControlBridge, ssh_base


VERSION = "0.4.29-creator-studio"
HELPERS = ("application_server.py", "creator_media.py", "creator_queue.py", "creator_storyboard.py")
QUEUE_DEPENDENCY = "creator_wan_i2v.py"
ASSETS = ("application.html", "application.js", "creator-studio.js")


def committed_file(revision, name):
    return subprocess.check_output(["git", "show", f"{revision}:{name}"], cwd=ROOT, timeout=15)


def owned_device(result):
    return (result["rig"] == wan.HOST and result["gpu_count"] == 1 and result["gpu_models"] == [wan.GPU]
            and result["registry_digest"] == result["image_id"] == caps.WAN_IMAGE
            and result["model_id"] == caps.WAN_SCOPE and result["terminated"]
            and result["power_limits_unchanged"] and result["unrelated_miners_verified"] == 4)


def verify_demonstration(record, result):
    report = result["workload"]
    if not (owned_device(result) and report["export"]["duration_seconds"] >= 30 and report["exact_native_frame_handoffs"] >= 8
            and report["earlier_sequence_and_clip_preserved"] and report["confirmed_gpu_job_cancellation"]
            and report["stop_start"]["workspace_storage_retained"]):
        raise RuntimeError("The exact physical Creator Studio test is incomplete.")
    if wan.digest(record.parent / "flight-captioned.mp4") != result["artifacts"]["flight-captioned.mp4"]:
        raise RuntimeError("The measured demonstration export failed its content check.")


def qualify_workflow(record, revision, demonstration=None):
    result = json.loads(record.read_text())
    if demonstration is None:
        verify_demonstration(record, result)
    else:
        verify_demonstration(demonstration, json.loads(demonstration.read_text()))
        report = result["workload"]
        if not (owned_device(result) and report["candidate_creator_routes"] and report["confirmed_gpu_job_cancellation"]
                and report["extension_frames"] >= 90 and report["ambient_frames"] == 3 * report["extension_frames"]
                and report["stop_start"]["workspace_storage_retained"] and report["stop_start"]["outputs_verified"] >= 4):
            raise RuntimeError("The pinned candidate did not pass the physical release check.")
    if not result["source_commit"].startswith(revision):
        raise RuntimeError("The physical record identifies a different source commit.")
    helpers = {name: committed_file(revision, "coresome/" + name) for name in (*HELPERS, QUEUE_DEPENDENCY)}
    for name, code in helpers.items():
        if hashlib.sha256(code).hexdigest() != result["source_sha256"][name]:
            raise RuntimeError(f"The measured candidate helper changed: {name}")
    return helpers


def selected_routes(base, candidate):
    names = ("_creator_controls", "_get_creator", "_post_creator")
    base_functions = {node.name: node for node in ast.walk(ast.parse(base))
                      if isinstance(node, ast.FunctionDef) and node.name in names}
    candidate_functions = {node.name: node for node in ast.walk(ast.parse(candidate))
                           if isinstance(node, ast.FunctionDef) and node.name in names}
    source_lines, candidate_lines = base.splitlines(keepends=True), candidate.splitlines(keepends=True)
    for name, old in sorted(base_functions.items(), key=lambda item: item[1].lineno, reverse=True):
        new = candidate_functions[name]
        original = "".join(source_lines[old.lineno - 1:old.end_lineno])
        selected = "".join(candidate_lines[new.lineno - 1:new.end_lineno])
        fallback_name = "_baseline" + name
        original = original.replace(f"def {name}(", f"def {fallback_name}(", 1)
        if name == "_creator_controls":
            header = "def _creator_controls(model):\n"
            gate = "    if model != creator_capabilities.WAN:\n        return _baseline_creator_controls(model)\n"
        else:
            argument = "parsed" if name == "_get_creator" else "path"
            signature = "parsed" if name == "_get_creator" else "path: str"
            header = f"    def {name}(self, {signature}) -> None:\n"
            gate = ("        if _creator_model() != creator_capabilities.WAN:\n"
                    f"            return self.{fallback_name}({argument})\n")
        if not selected.startswith(header):
            raise RuntimeError(f"The qualified Creator Studio route signature changed: {name}")
        source_lines[old.lineno - 1:old.end_lineno] = [original, "\n", header, gate, selected[len(header):]]
    if set(base_functions) != set(names) or set(candidate_functions) != set(names):
        raise RuntimeError("The qualified Creator Studio routes are incomplete.")
    result = "".join(source_lines)
    compile(result, "<creator-studio-release>", "exec")
    return result


def make_archive(root, helpers, additional=(), baseline=wan.LANDSCAPE_RELEASE):
    wan.make_archive(root, wan.source_proof(480, 832, 81), wan.source_proof(832, 480, 121), additional, version=baseline)
    source = root / "source"
    checked = dict.fromkeys((wan.PROFILE_PATH, wan.WORKER_PATH, "coresome/workloads.py",
                            *("coresome/" + name for name in HELPERS)))
    before = {name: wan.digest(source / name) for name in checked}
    for name, code in helpers.items():
        target = source / "coresome" / name
        if name == "application_server.py":
            code = selected_routes(target.read_text(), code.decode()).encode()
        if name == "creator_queue.py":
            native_metrics = re.compile(rb"caps\.A14B:\s*\{[^}]*\}")
            baseline_metrics = re.findall(rb"BENCHMARK_SECONDS if model == caps\.WAN else (\{[^}]*\})",
                                          target.read_bytes())
            if len(baseline_metrics) != 1 or len(native_metrics.findall(code)) != 1:
                raise RuntimeError("The A14B benchmark table does not match the reviewed layout.")
            code = native_metrics.sub(lambda _: b"caps.A14B: " + baseline_metrics[0], code)
        target.write_bytes(code)
    # The queue imports the Wan I2V definitions. The Rig 2 baseline predates
    # that helper, so extend its protected file materialization and hash checks.
    workloads = source / "coresome/workloads.py"
    contents = workloads.read_text()
    for existing, extra in (
        ('            ("creator_a14b.py", "creator_a14b.py"),\n',
         '            ("creator_wan_i2v.py", "creator_wan_i2v.py"),\n'),
        ('                "creator_a14b.py",\n', '                "creator_wan_i2v.py",\n'),
    ):
        if contents.count(existing) != 1:
            raise RuntimeError("The workload helper allowlist has an unexpected layout.")
        contents = contents.replace(existing, existing + extra)
    workloads.write_text(contents)
    init = source / "coresome/__init__.py"
    before_version = f'__version__ = "{baseline}"'
    if init.read_text().count(before_version) != 1:
        raise RuntimeError("Unexpected baseline Creator Studio version.")
    init.write_text(init.read_text().replace(before_version, f'__version__ = "{VERSION}"'))
    subprocess.run([sys.executable, "-B", "-c",
                    "from coresome import application_server as app; from coresome import creator_capabilities as caps; "
                    "assert app._creator_controls(caps.WAN)['video_extension']; "
                    "assert not app._creator_controls(caps.A14B).get('video_extension')"],
                   cwd=source, check=True, timeout=20)
    subprocess.run(["bash", str(source / "scripts/phase2b2/build-agent-release.sh"), str(source), str(root)],
                   cwd=source, check=True, timeout=60, stdout=subprocess.DEVNULL)
    installed = (*checked, "coresome/" + QUEUE_DEPENDENCY)
    return root / f"coresome-agent-{VERSION}.tar.gz", before, {name: wan.digest(source / name) for name in installed}, baseline


def verify_gateway(path, revision):
    gateway = json.loads(path.read_text())
    expected = {"gateway/static/" + name: hashlib.sha256(committed_file(revision, "gateway/static/" + name)).hexdigest()
                for name in ASSETS}
    if gateway["asset_sha256"] != expected or gateway["gateway_role_health"] is not True:
        raise RuntimeError("The matching Creator Studio browser assets must be released first.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--physical-evidence", type=Path, required=True)
    parser.add_argument("--demonstration", type=Path, help="Use the full physical demonstration alongside a pinned release smoke record.")
    parser.add_argument("--gateway-evidence", type=Path)
    parser.add_argument("--native-extension-release", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if args.output.exists() or not re.fullmatch(r"[a-f0-9]{7,40}", args.source_commit):
        parser.error("Provide a managed source revision and a new evidence path.")
    if args.activate and args.gateway_evidence is None:
        parser.error("Supply matching released gateway evidence for activation.")
    helpers = qualify_workflow(args.physical_evidence, args.source_commit, args.demonstration)
    additional = ()
    baseline = wan.LANDSCAPE_RELEASE
    if args.native_extension_release:
        native = json.loads(args.native_extension_release.read_text())
        if native["release"] not in (wan.EXTENDED_RELEASE, wan.SUPPLEMENTAL_RELEASE) or native["activated"] is not True:
            raise RuntimeError("The extended native release must be active before layering Creator Studio.")
        additional = tuple(native["additional_profiles"])
        baseline = native["release"]
    with tempfile.TemporaryDirectory(prefix="coresome-creator-pro-release-") as directory:
        archive, before, after, baseline = make_archive(Path(directory), helpers, additional, baseline=baseline)
        result = {"release": VERSION, "source_commit": args.source_commit,
                  "archive_sha256": wan.digest(archive), "activated": False}
        if args.activate:
            verify_gateway(args.gateway_evidence, args.source_commit)
            key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                result.update(wan.activate(bridge, ssh_base(key, "root", wan.CONTROLLER),
                                           Path.home() / ".ssh/pcg-rig-audit-ed25519", archive,
                                           before, after, VERSION, baseline),
                              activated=True)
            finally:
                bridge.close()
        args.output.write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
