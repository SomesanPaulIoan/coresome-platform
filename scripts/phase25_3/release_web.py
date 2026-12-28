"""Install the MFA-protected thermal panel without changing the workspace, sites or access policy."""

import argparse
import fcntl
import json
import os
from pathlib import Path
import re
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase25_1.release_browser import commercial, digest, idle, restart, site, workspace
from scripts.phase25_1.activate_editor import health

BASE = {
    "commercial/service.py": "e9570557edaccaf23dde7057997bc5f97a3007591c499f657857bd9f58be0f99",
    "commercial/infra.py": "afd33c1f1435e948558775a92e7f9614fad19cd2f7ef21cb1d85117905fea511",
    "commercial/server.py": "97855037e5f26f0b79dc3cd8661f7e94b7c343d7c2f1dad0c46b24326da3be46",
}


def deploy(revision, activate):
    prior = (commercial.APP_ROOT / "current").resolve(strict=True)
    for name, value in BASE.items():
        if digest(prior / name) != value:
            raise RuntimeError("Review production baseline: " + name)
        compile((ROOT / name).read_bytes(), name, "exec")
    if not any(
        b"/api/v1/admin/thermal" in f.read_bytes() for f in (ROOT / "web/dist/assets").glob("*.js")
    ):
        raise RuntimeError("Console build missing")
    idle()
    report = dict(
        previous=prior.name,
        backup=site.verify_backup(),
        activated=False,
        sha256={k: digest(ROOT / k) for k in [*BASE, "web/dist/index.html"]},
        **health(),
    )
    if not activate:
        return report
    protected = workspace.protected_state()
    if len(protected[0]) < 4:
        raise RuntimeError("Check protected services")
    name = "phase253-web-" + revision
    release = commercial.install_release(
        ROOT, name, activate=False, retain_assets=True, backend_overlay=tuple(BASE)
    )
    if (
        Path(release["previous"]) != prior
        or workspace.protected_state() != protected
        or any(digest(Path(release["release"]) / f) != v for f, v in report["sha256"].items())
    ):
        raise RuntimeError("Review staged release")
    idle()
    try:
        commercial.switch_release(release["release"])
        restart()
        for attempt in range(3):
            try:
                status = health()
                denied = site.docs.fetch("https://coresome.eu/api/v1/admin/thermal")[0]
                if denied != 401:
                    raise RuntimeError("Unexpected anonymous thermal response")
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2)
        if workspace.protected_state() != protected:
            raise RuntimeError("Protected services or financial snapshot changed")
        report.update(
            status,
            activated=True,
            protected_state_preserved=True,
            anonymous_thermal=denied,
            release=name,
        )
        return report
    except BaseException:
        commercial.switch_release(release["previous"])
        restart()
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a committed release on the control host")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(deploy(args.revision, args.activate), indent=2))
