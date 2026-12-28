"""Update only the two reviewed browser scripts at an idle, verified Studio gateway."""
import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_1.release_browser import (CONFIG, EDGE, check_health, commercial, digest, idle,
                                                qa_policy, site, workspace)

BASE = "phase251-workspace-49f7edc73d28"
FILES = {
    "gateway/static/creator-studio.js": "a38ccbeb7796db5f859e6d3b4c974a4514a758c791ec9ec14f4cf05d6c8104df",
    "gateway/static/creator-editor.js": "a88a7caa2189c8e066135cea77ae79c3479815174c3e2441bbef091fb7b501b0",
}


def deploy(revision, activate):
    previous = (EDGE.GATEWAY/"current").resolve(strict=True)
    if previous.name != BASE or any(digest(previous/k) != v for k,v in FILES.items()):
        raise RuntimeError("Verify the existing Studio scripts.")
    if json.loads(CONFIG.read_bytes()).get("creator_editor") != qa_policy():
        raise RuntimeError("The admission policy changed.")
    result = dict(services=check_health(), backup=site.verify_backup(), qa_only=True,
                  previous=previous.name, sha256={k:digest(ROOT/k) for k in FILES})
    if not activate:
        return result
    idle()
    before = workspace.protected_state()
    if len(before[0]) < 4:
        raise RuntimeError("Protected services changed.")
    EDGE.GATEWAY_FILES = tuple(FILES)
    old, candidate = EDGE.install_gateway(ROOT, "phase251-recovery-"+revision)
    if old != previous or workspace.protected_state() != before:
        raise RuntimeError("State changed during staging.")
    idle()

    def switch(target):
        EDGE.switch_gateway(target)
        commercial.run(["systemctl", "restart", EDGE.GATEWAY_SERVICE], timeout=50)
        EDGE.wait_gateway()

    try:
        switch(candidate)
        result["services"] = check_health()
        if workspace.protected_state() != before:
            raise RuntimeError("Workloads, financial state or protected services changed.")
        return dict(**result, gateway=candidate.name, protected_state_preserved=True)
    except BaseException:
        switch(previous)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0 or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a reviewed 12-character commit prefix on the VPS as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(deploy(args.revision, args.activate), indent=2))
