"""Install the two disabled access gates on the exact live releases, preserving settings and assets."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase16 import deploy_deployment_experience as commercial
from scripts.phase24.deploy import check_health, site, workspace

WEB = "phase243-web-9b132fdc9399"
WORKSPACE = "phase243-workspace-66ef99918b22"
GATEWAY = workspace.gateway
BEFORE = {
    "commercial/service.py": "11573d62e23e29ca9dac88e53191baf3393dd1cfd52729394b96ff0eb5f3ad5e",
    "commercial/inference.py": "5fc4ab515bd7e6bae53d9ee43490e23101fe4979aef115c303fc59b0b020ecb9",
    "coresome/inference_profiles.py": "be9a5cf8c6fb5ef16f892eb5c729f8f3dd00e06c987d25820762d355cb5143d8",
    "gateway/server.py": "ff9ace7a71bf397cefb92e3ea754190baf8d0fecc85e71bba74a2c34b70ab5ca",
    "gateway/inference.py": "e068eddfea572f0db36f481f2e4148d7f80ae92ad41b64171a7d07d16f7ced7d",
}


def disabled():
    for service in ("commercial", "gateway"):
        cfg = json.loads(Path("/etc/coresome-"+service+"/config.json").read_bytes())
        api = cfg.get("inference_api", {})
        if (api.get("origin") or api.get("managed_profiles") or api.get("enabled")
                or cfg.get("creator_transfer_key_file") or cfg.get("creator_portability", {}).get("enabled")):
            raise RuntimeError("Verify the customer access policy separately.")


def idle():
    if any(site.docs.active_work().values()):
        raise RuntimeError("Wait for active workloads to drain.")
    workspace.require_idle_gateway()


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def verify():
    public = site.docs.CURRENT.resolve(strict=True)
    gateway = (GATEWAY.GATEWAY / "current").resolve(strict=True)
    if (public.name, gateway.name) != (WEB, WORKSPACE):
        raise RuntimeError("The live release baseline changed.")
    for name, old in BEFORE.items():
        bases = [public, gateway] if name.startswith("coresome/") else [
            public if name.startswith("commercial/") else gateway]
        if any(digest(base / name) != old for base in bases):
            raise RuntimeError("Existing module changed: "+name)
        compile((ROOT / name).read_bytes(), name, "exec")
    if digest(ROOT / "web/dist/index.html") != digest(public / "web/dist/index.html"):
        raise RuntimeError("The deployed web client changed.")
    for entry in (ROOT / "web/dist").rglob("*"):
        if entry.is_symlink() or (entry.is_file() and digest(entry) != digest(public / entry.relative_to(ROOT))):
            raise RuntimeError("Unexpected client asset change.")
    disabled()
    return dict(backup=site.verify_backup(), services=check_health(),
                customer_inference=False, customer_transfer=False,
                candidate_sha256={name: digest(ROOT / name) for name in BEFORE})


def install(revision, *, check):
    result = verify()
    if check:
        return result
    idle()
    before = workspace.protected_state()
    if len(before[0]) < 4:
        raise RuntimeError("Protected services must be healthy.")
    web_name, workspace_name = "phase243-web-"+revision, "phase243-workspace-"+revision
    previous = commercial.install_release(ROOT, web_name, activate=False, retain_assets=True,
        backend_overlay=tuple(name for name in BEFORE if not name.startswith("gateway/")))
    GATEWAY.GATEWAY_FILES = ("gateway/server.py", "gateway/inference.py", "coresome/inference_profiles.py")
    old, candidate = GATEWAY.install_gateway(ROOT, workspace_name)
    if (Path(previous["previous"]).name, old.name) != (WEB, WORKSPACE) or workspace.protected_state() != before:
        raise RuntimeError("State changed during staging.")
    idle()
    disabled()
    web_switched = gateway_switched = False
    try:
        commercial.switch_release(previous["release"])
        web_switched = True
        commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=40)
        if not commercial.wait_health():
            raise RuntimeError("Commercial service unhealthy.")
        idle()
        GATEWAY.switch_gateway(candidate)
        gateway_switched = True
        commercial.run(["systemctl", "restart", GATEWAY.GATEWAY_SERVICE], timeout=40)
        result["services"] = check_health()
        result["public"] = site.docs.verify_public(ROOT)
        url = "https://jupyter.coresome.eu/inference/dep-00000000-0000-4000-8000-000000000001/v1/models"
        status, content, mime = site.docs.fetch(url)
        if (status != 404 or "application/json" not in mime or
                json.loads(content).get("error", {}).get("code") != "unsupported_endpoint"):
            raise RuntimeError("Disabled inference route changed.")
        disabled()
        if workspace.protected_state() != before:
            raise RuntimeError("Protected services or financial snapshot changed.")
        return dict(**result, web=web_name, workspace=workspace_name, protected_state_preserved=True,
                    rollback_web=WEB, rollback_workspace=WORKSPACE, inference_https_status=status)
    except BaseException:
        try:
            if gateway_switched:
                GATEWAY.switch_gateway(old)
                commercial.run(["systemctl", "restart", GATEWAY.GATEWAY_SERVICE], timeout=40)
                GATEWAY.wait_gateway()
        finally:
            if web_switched:
                commercial.switch_release(previous["previous"])
                commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=40)
                if not commercial.wait_health():
                    raise RuntimeError("Restored commercial service needs attention.")
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a reviewed 12-character commit prefix on the release host as root.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        print(json.dumps(install(args.revision, check=args.check), indent=2))
