"""Install a narrow revision over verified idle production releases, one service at a time."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from scripts.phase23.deploy_numa_scheduler import control
from scripts.phase26_4.release import commercial, healthy, public, protected, restart, site, workspace

CONTROL = {
    "coresome/core.py": "92e0cc48fc14e855d5445bc7d9a004db5683c7bb80e8f5f19bb29bc2f81b5228",
    "coresome/cpu_pressure.py": "8a0dfa3ea72a2e6d90e0d400db806564e15811f700560487bb01cc4ef087951c",
}
COMMERCIAL = {
    "commercial/service.py": "78d54ddb9491704b939b6b4fc34c985143709e5be20add1bd2e6a80702dbde84",
}


def run(args):
    backend = args.service == "controller"
    files = CONTROL if backend else COMMERCIAL
    current = (control.APP_ROOT / "current" if backend else site.docs.CURRENT).resolve(strict=True)
    if current.name != args.previous:
        raise RuntimeError("Recheck concurrent releases")
    for key, digest in files.items():
        path = current / key
        if (hashlib.sha256(path.read_bytes()).hexdigest() if path.exists() else None) != digest:
            raise RuntimeError("Baseline changed for " + key)
        compile((ROOT/key).read_bytes(), key, "exec")
    if not backend:
        if hashlib.sha256((current/"web/dist/index.html").read_bytes()).hexdigest() != args.web_hash:
            raise RuntimeError("Review any intervening frontend deployment")
        if not (ROOT/"web/dist/index.html").is_file():
            raise RuntimeError("Missing compiled frontend")
    report = dict(backup=site.verify_backup(), services=len(healthy()), previous=current.name,
                  before=control.snapshot(), activated=False)
    before = report["before"]
    workspace.require_idle_gateway()
    initial = protected()
    if (before["claims"] or before["active"] or not before["hosts"] or before["mining"] != before["gpus"]
            or len(initial[0][0]) < 4 or any(site.docs.active_work().values()) or not control.healthy()):
        raise RuntimeError("Wait for healthy idle services")
    if not args.activate:
        return report
    name = "cpu-" + args.revision
    if backend:
        with tempfile.TemporaryDirectory(prefix="cpu-", dir="/var/tmp") as tmp:
            stage = Path(tmp)
            for directory in ("coresome", "migrations", "docs", "scripts"):
                shutil.copytree(current/directory, stage/directory, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
            for key in files:
                shutil.copyfile(ROOT/key, stage/key)
            if control.snapshot() != before or (control.APP_ROOT/"current").resolve() != current:
                raise RuntimeError("Fleet or release changed")
            control.install(stage, name)
    else:
        staged = commercial.install_release(ROOT, name, activate=False, retain_assets=True, backend_overlay=tuple(files))
        if (site.docs.CURRENT.resolve() != current or protected() != initial or any(site.docs.active_work().values())
                or control.snapshot() != before):
            raise RuntimeError("Fleet or release changed")
    try:
        if backend:
            control.run(["systemctl", "restart", control.SERVICE])
            if not control.healthy():
                raise RuntimeError("Controller failed to recover")
            time.sleep(8)
        else:
            restart(staged["release"])
            report["public"] = public()
            for prefix in ("DeployPage", "AdminPage"):
                paths = list((ROOT/"web/dist/assets").glob(prefix+"-*.js"))
                if not paths or any(site.docs.fetch("https://coresome.eu/assets/"+p.name)[1]!=p.read_bytes() for p in paths):
                    raise RuntimeError("Check frontend assets for "+prefix)
        if (len(healthy()) != report["services"] or protected() != initial or control.snapshot()!=before):
            raise RuntimeError("Protected services or fleet changed")
        return dict(report, activated=True, release=name, after=control.snapshot(), financial_records_unchanged=True)
    except BaseException:
        if backend:
            control.switch(str(current))
            control.run(["systemctl", "restart", control.SERVICE])
            if not control.healthy():
                raise RuntimeError("Controller rollback check failed")
        else:
            restart(current)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("service", choices=("controller", "commercial"))
    parser.add_argument("previous")
    parser.add_argument("revision")
    parser.add_argument("--web-hash")
    parser.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a committed release and the authorized release operator")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(run(args), indent=2))
