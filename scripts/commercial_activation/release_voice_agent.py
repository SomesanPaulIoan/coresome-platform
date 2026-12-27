#!/usr/bin/env python3
"""Stage and roll out narration only for the pinned one-RTX 4090 Creator scope."""

import argparse
import ast
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22 import release_wan_blackwell as rollout
from scripts.phase22 import release_wan_native as wan
from scripts.phase22.release_wan_193 import exact_replace
from scripts.phase23_2.release_inference_agent import prepare_local_creator, prepare_overlay
from tools.live_qualification import ControlBridge, ssh_base

EVIDENCE = ROOT / "docs/evidence/phase23-2"
CHAIN = ("inference-agent-rtx4090.json", "inference-agent-rtx4090-ready.json", "inference-agent-rtx4090-bounded.json")
BASELINE = "0.4.40-inference-rtx4090"
RELEASE = "0.4.41-creator-voices"


def insert_handler(path, name):
    original = path.read_text()
    handler = next(node for node in ast.parse(original).body
                   if isinstance(node, ast.ClassDef) and node.name == "Handler")
    method = next(node for node in handler.body if isinstance(node, ast.FunctionDef) and node.name == name)
    lines = original.splitlines(keepends=True)
    source = "".join(lines[method.lineno - 1:method.end_lineno])
    before = '        body = self._json_body()\n        if route == "references/import":'
    after = '''        body = self._json_body()
        if route == "narration":
            if not creator_narration.public_voices():
                raise FileNotFoundError("Narration is unavailable for this model configuration.")
            self._json(201, queue.narrate(body, creator_narration.synthesize))
            return
        if route == "references/import":'''
    if source.count(before) != 1:
        raise RuntimeError("The installed Creator Studio handler has changed.")
    lines[method.lineno - 1:method.end_lineno] = [source.replace(before, after)]
    path.write_text("".join(lines))


def stage(directory, revision, digest):
    baseline, before = prepare_local_creator(directory, BASELINE)
    for name in CHAIN:
        record = json.loads((EVIDENCE / name).read_text())
        archive, paths = prepare_overlay(directory, record["source_commit"], record["release"], baseline)
        if wan.digest(archive) != record["archive_sha256"]:
            raise RuntimeError("The existing host agent cannot be reconstructed.")
        before.update(paths)
        baseline = record["release"]
    assert baseline == BASELINE
    source = directory / "source"
    runtime = source / "coresome"
    names = ("application_server.py", "workloads.py", "creator_capabilities.py", "__init__.py")
    for name in names:
        before[f"coresome/{name}"] = wan.digest(runtime / name)
    caps = runtime / "creator_capabilities.py"
    exact_replace(caps, '        and spec.get("image_id") == WAN_IMAGE\n        and contract.get("registry_digest") == WAN_IMAGE',
                  '        and (\n'
                  '            (spec.get("image_id"), contract.get("registry_digest")) == (WAN_IMAGE, WAN_IMAGE)\n'
                  f'            or model == WAN and (spec.get("image_id"), contract.get("registry_digest")) == ({digest!r}, {digest!r})\n'
                  '        )')
    app = runtime / "application_server.py"
    exact_replace(app, "creator_media, creator_storyboard,", "creator_media, creator_narration, creator_storyboard,")
    exact_replace(app, "        import creator_media\n", "        import creator_media\n        import creator_narration\n")
    exact_replace(app, '        "advanced_exports": True,\n', '        "advanced_exports": True,\n'
                  '        "narration_voices": creator_narration.public_voices(),\n')
    insert_handler(app, "_post_creator")
    workloads = runtime / "workloads.py"
    exact_replace(workloads, '            ("creator_media.py", "creator_media.py"),\n',
                  '            ("creator_media.py", "creator_media.py"),\n'
                  '            ("creator_narration.py", "creator_narration.py"),\n')
    exact_replace(workloads, '                "creator_media.py",\n',
                  '                "creator_media.py",\n                "creator_narration.py",\n')
    (runtime / "creator_narration.py").write_bytes(rollout.git_file(revision, "coresome/creator_narration.py"))
    exact_replace(runtime / "__init__.py", BASELINE, RELEASE)
    subprocess.run([sys.executable, "-B", "-c",
                    "from coresome.workloads import InstancesManager; from coresome import application_server"],
                   cwd=source, check=True, timeout=15)
    subprocess.run(["bash", str(ROOT / "scripts/phase2b2/build-agent-release.sh"), str(source), str(directory)],
                   cwd=source, check=True, timeout=30, stdout=subprocess.DEVNULL)
    after = {**before, **{f"coresome/{name}": wan.digest(runtime / name)
                           for name in (*names, "creator_narration.py")}}
    return directory / f"coresome-agent-{RELEASE}.tar.gz", before, after


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publication", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if args.output.exists() or not re.fullmatch(r"[a-f0-9]{7,40}", args.source_commit):
        parser.error("Use a committed source revision and a new evidence path.")
    publication = json.loads(args.publication.read_text())
    digest = publication["registry_digest"]
    if not (re.fullmatch(r"sha256:[a-f0-9]{64}", digest)
            and publication["signature_verified"] and publication["sbom_verified"]
            and publication["publication_blockers"] == 0):
        parser.error("The image must be signed, attested and accepted by the vulnerability policy.")
    with tempfile.TemporaryDirectory(prefix="coresome-voice-agent-") as directory:
        archive, before, after = stage(Path(directory), args.source_commit, digest)
        evidence = {"source_commit": args.source_commit, "release": RELEASE, "registry_digest": digest,
                    "archive_sha256": wan.digest(archive), "activated": False}
        if args.activate:
            operator = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
            controller = ssh_base(operator, "root", wan.CONTROLLER)
            backup = rollout.verify_agent_backup(controller)
            bridge = ControlBridge(operator, wan.CONTROLLER)
            try:
                evidence.update(rollout.activate(bridge, [], controller, audit, archive, before, after,
                    rig="rig2", baseline=BASELINE, version=RELEASE, miner_count=5, feature="Creator Studio narration"))
                evidence.update(activated=True, backup=backup)
            finally:
                bridge.close()
        args.output.write_text(json.dumps(evidence, indent=2) + "\n")


if __name__ == "__main__":
    main()
