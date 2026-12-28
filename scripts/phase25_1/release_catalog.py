"""Install account-specific Studio model visibility. Preserve the active editor cohort."""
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
                                                qa_policy, restart, site, workspace)

BASE = "49f7edc73d28"
FILES = {
    "commercial/server.py": "7e54d53dbdcbd47de79459592d8f12a6566fb88fe2b23cec0ed4ffddc791fc25",
    "commercial/service.py": "193083facf4197428f503cf5d7a5c32951b0a291a2f12b7a9519cbff20071d8f",
    "coresome/creator_capabilities.py": "051740070be3e4e69ac4b0ff1970d7f39db08525555d759c3b8327b2f80007ed",
}


def deploy(revision, activate):
    previous = site.docs.CURRENT.resolve(strict=True)
    gateway = (EDGE.GATEWAY/"current").resolve(strict=True)
    if previous.name != "phase251-web-"+BASE or gateway.name != "phase251-workspace-"+BASE:
        raise RuntimeError("Verify the current web and workspace builds.")
    for name, value in FILES.items():
        if digest(previous/name) != value:
            raise RuntimeError("Unexpected baseline for "+name)
        compile((ROOT/name).read_bytes(), name, "exec")
    if json.loads(CONFIG.read_bytes()).get("creator_editor") != qa_policy():
        raise RuntimeError("The admission policy changed.")
    if any(f.is_symlink() for f in (ROOT/"web/dist").rglob("*")):
        raise RuntimeError("Unexpected symlink in web build.")
    result = dict(services=check_health(), backup=site.verify_backup(), qa_only=True,
                  previous=previous.name, gateway=gateway.name,
                  sha256={k:digest(ROOT/k) for k in (*FILES, "web/dist/index.html")})
    if not activate:
        return result
    idle()
    before = workspace.protected_state()
    if len(before[0]) < 4:
        raise RuntimeError("Protected services changed.")
    name = "phase251-offers-"+revision
    release = commercial.install_release(ROOT, name, activate=False, retain_assets=True, backend_overlay=tuple(FILES))
    if Path(release["previous"]) != previous or workspace.protected_state() != before:
        raise RuntimeError("State changed during staging.")
    idle()
    try:
        commercial.switch_release(release["release"])
        restart()
        result["services"] = check_health()
        result["private_status"] = site.docs.fetch("https://coresome.eu/api/v1/workspace/models")[0]
        if result["private_status"] != 401:
            raise RuntimeError("Private catalog requires authentication.")
        if any(site.docs.fetch(url)[0] != 200 for url in
               ("https://coresome.eu/apps/video", "https://zecelaexamene.ro/", "https://zecelainfo.ro/")):
            raise RuntimeError("Public site health changed.")
        if workspace.protected_state() != before:
            raise RuntimeError("Workloads, financial state or protected services changed.")
        return dict(**result, web=name, protected_state_preserved=True)
    except BaseException:
        commercial.switch_release(str(previous))
        restart()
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
