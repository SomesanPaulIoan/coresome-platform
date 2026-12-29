"""Publish only the audited homepage bundle using the existing immutable static rollout."""
import argparse
from contextlib import redirect_stdout
import fcntl
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22 import deploy_docs as site

PREVIOUS = "creator-training-docs-6f1ba06cf539"
PREVIOUS_ENTRY = "8e196982092cf47c04212cf991296a41f55cd318727af5e58cfdc491c159fea9"


def verify_home(root):
    dist = root / "web/dist"
    index = (dist / "index.html").read_bytes()
    if site.docs.fetch("https://coresome.eu/")[1] != index:
        raise RuntimeError("The live home document differs from the release.")
    files = sorted((dist / "home").iterdir())
    required = {"ridge.mp4", "ridge.webm", "ridge.vtt", "workflow.webm", "workflow.mp4",
                "coast.webm", "ridge-640.webp", "ridge-1120.webp", "ridge-1920.webp"}
    if not required.issubset({path.name for path in files}):
        raise RuntimeError("Missing home assets")
    for path in files:
        status, content, mime = site.docs.fetch("https://coresome.eu/home/" + path.name)
        expected = {".webp": "image/webp", ".mp4": "video/mp4", ".webm": "video/webm", ".vtt": "text/vtt"}
        if (status != 200 or mime.split(";")[0] != expected[path.suffix]
                or not content or content != path.read_bytes()):
            raise RuntimeError("Check published media " + path.name)
    return len(files)


def run(revision, activate):
    previous = site.docs.CURRENT.resolve(strict=True)
    predecessor = previous / "web/dist/assets/index-PwQHcjit.js"
    if previous.name != PREVIOUS or hashlib.sha256(predecessor.read_bytes()).hexdigest() != PREVIOUS_ENTRY:
        raise RuntimeError("The installed release changed. Review the rollback target.")
    backup = site.verify_backup()
    site.docs.validate_config(json.loads(site.docs.CONFIG_PATH.read_text()))
    protected = site.docs.protected_docker_ids()
    work = site.docs.active_work()
    finance = site.docs.financial_snapshot()
    if len(protected) < 4:
        raise RuntimeError("Protected services missing")
    if not activate:
        return dict(previous=previous.name, backup=backup, work=work, preflight=True)
    name = "homepage-" + revision
    receipt = io.StringIO()
    with redirect_stdout(receipt):
        site.deploy(ROOT, name)
    try:
        result = json.loads(receipt.getvalue())
        result["media_verified"] = verify_home(ROOT)
        if (protected != site.docs.protected_docker_ids() or finance != site.docs.financial_snapshot()
                or work != site.docs.active_work()):
            raise RuntimeError("Protected state changed")
        result["work"] = work
        return result
    except BaseException:
        if site.docs.CURRENT.resolve().name == name:
            site.docs.restore_release(str(previous))
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a committed release and the authorized release operator.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(run(args.revision, args.activate), indent=2))
