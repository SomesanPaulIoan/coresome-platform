"""Install disabled-by-default project transfer support on exact, idle Studio hosts."""
import argparse
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22_3.release_agent import exact_replace, package, replace_functions, rollout, verify_mounted_imports, wan
from tools.live_qualification import ControlBridge, HOSTS, ssh_base

BASES = {
    "rig2": ("phase24-2/agent-targets-release", "0.4.48-transfer-ada", 5),
    "rig3": ("phase24-3/rig3-release", "0.4.48-transfer-blackwell", 6),
}


MEDIA_BASES = {
    "rig2": ("phase24-3/resume/rig2-installed", "0.4.50-media-ada", 5),
    "rig3": ("phase24-3/resume/rig3-installed", "0.4.50-media-blackwell", 6),
}


IMPORT_BASES = {
    "rig3": ("phase24-3/paid/roll-rig3", "0.4.51-source-canvas-blackwell", 6),
}


def update_media(source, commit):
    # The two releases have different, physically qualified extension functions.
    # Patch only the shared project code and require an exact old implementation.
    path = "coresome/creator_queue.py"
    previous = rollout.git_file("45a1ee5a4d36", path).decode()
    current = rollout.git_file(commit, path).decode()
    for start, end in (("    def save_project(", "    def _editable_project("),
                       ("    def _revision(", "    def project(")):
        exact_replace(source / path, previous[previous.index(start):previous.index(end)],
                      current[current.index(start):current.index(end)])
    path = "coresome/creator_portability.py"
    if (source / path).read_bytes() != rollout.git_file("45a1ee5a4d36", path):
        raise RuntimeError("Unexpected installed archive implementation.")
    (source / path).write_bytes(rollout.git_file(commit, path))


def prepare(directory, rig, remote, commit, *, media=False, source_canvas=False):
    record, version, _ = (IMPORT_BASES if source_canvas else MEDIA_BASES if media else BASES)[rig]
    proof = json.loads((ROOT / "docs/evidence" / (record + ".json")).read_bytes())
    base = proof["release"]
    rollout.verify_remote(remote, base, {})
    fetch = ["sudo", "-n", "tar", "-cf", "-", "-C", "/opt/coresome/releases/" + base,
             "coresome", "agent-entrypoint.py"]
    data = subprocess.check_output(remote + [shlex.join(fetch)] if remote else fetch, timeout=40)
    source = directory / "source"
    source.mkdir(mode=0o700)
    subprocess.run(["tar", "-xf", "-", "-C", str(source)], input=data, check=True, timeout=30)
    (source / "packaging").mkdir()
    (source / "agent-entrypoint.py").rename(source / "packaging/agent-entrypoint.py")
    if wan.digest(package(source, directory, base)) != proof["archive_sha256"]:
        raise RuntimeError("The installed agent package drifted.")
    files = ["coresome/" + name + ".py" for name in (
        "__init__", "application_server", "creator_capabilities", "creator_queue", "workloads", "creator_portability")]
    before = {name: wan.digest(source / name) for name in files[:-1]}
    exact_replace(source / files[0], base, version)
    if source_canvas:
        before[files[-1]] = wan.digest(source / files[-1])
        # Only the foreign Ada renderer's saved defaults differ. A Blackwell
        # rendering scope must retain exactly its previous native frame counts.
        exact_replace(source / files[2], "(832, 480): (49, 121),", "(832, 480): (49, 81, 121),")
        if (source / files[2]).read_bytes() != rollout.git_file(commit, files[2]):
            raise RuntimeError("The source canvas contract differs from the verified Studio manifest.")
    elif media:
        before[files[-1]] = wan.digest(source / files[-1])
        update_media(source, commit)
    else:
        install_transfer(source, files, rig, commit)
    for file in files:
        compile((source / file).read_bytes(), file, "exec")
    verify_mounted_imports(directory, source / "coresome")
    test = """
from coresome import application_server as app, creator_capabilities as caps
from unittest.mock import patch
for scope in caps.VIDEO_SCOPES:
    if scope.host != RIG:
        continue
    contract = dict(template_id='comfyui-video', gpu_model='NVIDIA GeForce '+scope.gpu,
                    driver_min='580.178.04', driver_max_exclusive='581.0.0', gpu_count=scope.count,
                    signature_required=True, sbom_required=True, registry_digest=scope.registry_digest)
    spec = dict(template_qualification=contract, model_id=scope.model_id, image_id=scope.image_id,
                memory_mb=scope.memory_mb, vcpus=scope.vcpus, gpu_uuids=list(range(scope.count)),
                model_cache_mounts=[dict(cache_id=k,revision=v) for k,v in scope.caches])
    for authorized in (False, True):
        contract['creator_portability']=authorized
        settings = caps.runtime_config(RIG, spec)
        assert settings.get('creator_portability', False) is authorized
        with patch.object(app, '_application_config', return_value=settings):
            assert app._creator_controls(scope.renderer).get('project_portability', False) is authorized
        assert not caps.runtime_config(RIG, {**spec,'model_cache_mounts':[]})
    if scope.model_id==caps.A14B_SCOPE:
        sizes = {tuple(x['size']): x['frames'] for x in caps.capability(scope.renderer, studio=True)['native_sizes']}
        assert sizes[(832,480)] == ((49,81,121) if RIG=='rig2' else (49,81))
        assert sizes.get((1280,720)) == ((49,) if RIG=='rig2' else None)
"""
    subprocess.run([sys.executable, "-B", "-c", "RIG="+repr(rig)+"\n"+test], cwd=source, check=True)
    after = {name:wan.digest(source / name) for name in files}
    return package(source, directory, version), base, before, after


def install_transfer(source, files, rig, commit):
    server, manifest, queue, workloads, archive = [source / name for name in files[1:]]
    current = rollout.git_file(commit, files[1]).decode()
    server.write_text(replace_functions(server.read_text(), current, ["_creator_controls"]))
    exact_replace(server, "    from .creator_queue import Conflict as CreatorConflict, CreatorQueue",
                  "    from . import creator_portability\n    from .creator_queue import Conflict as CreatorConflict, CreatorQueue")
    exact_replace(server, "        import creator_narration\n", "        import creator_narration\n        import creator_portability\n")
    start = current.index('        if route.startswith("portable/"):')
    end = current.index('        if route == "narration":', start)
    exact_replace(server, '        if route == "narration":', current[start:end] + '        if route == "narration":')
    # Preserve the measured frame choices and extension options on each host.
    manifest.write_text(replace_functions(manifest.read_text(), rollout.git_file(commit, files[2]).decode(), ["runtime_config"]))
    exact_replace(queue, "from contextlib import contextmanager\n", "from contextlib import contextmanager, nullcontext\n")
    exact_replace(queue, 'if job["kind"] == "video":\n                key = self._sample_key',
                  'if job["kind"] == "video" and not job.get("imported"):\n                key = self._sample_key')
    exact_replace(queue, "def save_project(self, body):\n        with self.transaction():",
                  "def save_project(self, body, *, _in_transaction=False):\n        with nullcontext() if _in_transaction else self.transaction():")
    if rig == "rig3":
        original = '        if body.get("replace_last") is True:'
        exact_replace(queue, original, '        if not clips:\n            raise ValueError("This export has no linked native frames. Extend a source clip in the timeline.")\n' + original)
    for old in ('("creator_queue.py", "creator_queue.py"),', '                "creator_queue.py",\n'):
        extra = old.replace("creator_queue", "creator_portability")
        exact_replace(workloads, old, old + ("" if old.endswith("\n") else "\n            ") + extra)
    with archive.open("xb") as target:
        target.write(rollout.git_file(commit, files[-1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rig", choices=BASES)
    parser.add_argument("--activate-reviewed-sha256")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--source-canvas", action="store_true", help="Synchronize the Ada import metadata on Rig 3.")
    mode.add_argument("--media-guard", action="store_true", help="Update the verified transfer releases in place as new immutable packages.")
    args = parser.parse_args()
    rig = args.rig
    if args.source_canvas and rig not in IMPORT_BASES:
        parser.error("The import metadata repair applies only to Rig 3.")
    _, version, miners = (IMPORT_BASES if args.source_canvas else MEDIA_BASES if args.media_guard else BASES)[rig]
    audit = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    remote = [] if rig == "rig2" else ssh_base(audit, *HOSTS[rig])
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    with tempfile.TemporaryDirectory(prefix="coresome-transfer-") as directory:
        archive, previous, before, after = prepare(Path(directory), rig, remote, commit,
                                                    media=args.media_guard, source_canvas=args.source_canvas)
        evidence = dict(source_commit=commit, baseline=previous, release=version, activated=False,
                        archive_sha256=wan.digest(archive), changed_sha256=after, customer_access=False)
        if args.activate_reviewed_sha256:
            if args.activate_reviewed_sha256 != evidence["archive_sha256"]:
                raise RuntimeError("Candidate changed since review.")
            key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
            controller = ssh_base(key, "root", wan.CONTROLLER)
            evidence["backup"] = rollout.verify_agent_backup(controller)
            bridge = ControlBridge(key, wan.CONTROLLER)
            try:
                evidence.update(rollout.activate(bridge, remote, controller, audit, archive, before, after,
                    rig=rig, baseline=previous, version=version, miner_count=miners, feature="gated project transfer"))
            finally:
                bridge.close()
            evidence["activated"] = True
        print(json.dumps(evidence, indent=2))


if __name__ == "__main__":
    main()
