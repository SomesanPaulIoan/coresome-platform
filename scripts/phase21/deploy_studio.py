#!/usr/bin/env python3
"""Activate immutable Creator Studio gateway and commercial releases on the VPS."""

import argparse
import fcntl
import http.client
import json
import os
import re
import shutil
import socket
import ssl
import sys
import time
import urllib.request
from urllib.parse import urlsplit
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.phase16 import deploy_deployment_experience as commercial
from scripts.phase19.deploy_catalog_experience import protected_state, verify_public

GATEWAY = Path("/opt/coresome-gateway")
GATEWAY_SERVICE = "coresome-gateway.service"
GATEWAY_FILES = (
    "gateway/clients.py", "gateway/server.py", "gateway/store.py", "gateway/static/application.html",
    "gateway/static/application.js", "gateway/static/creator-studio.js",
)


def switch_gateway(path):
    link = GATEWAY / f".current-phase21-{os.getpid()}"
    link.symlink_to(path)
    os.replace(link, GATEWAY / "current")


def install_gateway(source, release_id):
    previous = (GATEWAY / "current").resolve(strict=True)
    release_root = GATEWAY / "releases"
    if previous.parent != release_root:
        raise RuntimeError("The gateway rollback target must be an existing managed release.")
    destination = release_root / release_id
    if destination.exists():
        raise RuntimeError("The gateway release already exists.")
    temporary = release_root / f".{release_id}-{os.getpid()}"
    shutil.copytree(previous, temporary, symlinks=True)
    group = previous.stat().st_gid
    for path in (temporary, *temporary.rglob("*")):
        os.chown(path, 0, group, follow_symlinks=False)
    for name in GATEWAY_FILES:
        target = temporary / name
        if target.is_symlink() or target.parent.is_symlink():
            raise RuntimeError("Invalid gateway release layout.")
        shutil.copyfile(source / name, target)
        target.chmod(0o640)
        os.chown(target, 0, group)
    temporary.rename(destination)
    return previous, destination


def wait_gateway():
    config = json.loads(Path("/etc/coresome-gateway/config.json").read_text())
    context = ssl.create_default_context()
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        try:
            for role, fallback_host, fallback_port in (
                ("workspace", "127.0.0.7", 29481), ("jupyter", "127.0.0.8", 29482),
                ("internal", "127.0.0.11", 29483),
            ):
                host = config.get(f"{role}_bind", fallback_host)
                port = config.get(f"{role}_port", fallback_port)
                with socket.create_connection((host, port), timeout=2) as raw:
                    hostname = urlsplit(config.get(f"{role}_origin", "")).hostname or host
                    secure = role != "internal" and not config.get("allow_insecure_loopback", False)
                    with (context.wrap_socket(raw, server_hostname=hostname) if secure else raw) as connection:
                        request = f"GET /healthz HTTP/1.1\r\nHost: {hostname}\r\nConnection: close\r\n\r\n"
                        connection.sendall(request.encode("ascii"))
                        response = http.client.HTTPResponse(connection)
                        response.begin()
                        if response.status != 200 or json.load(response)["role"] != role:
                            raise RuntimeError("Gateway roles changed.")
            return
        except (OSError, http.client.HTTPException):
            time.sleep(0.5)
    raise RuntimeError("The gateway health checks timed out.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--release-id", required=True)
    parser.add_argument("--backup-sha256", required=True)
    parser.add_argument("--enable-managed-wan", action="store_true")
    parser.add_argument("--enable-local-storyboard", action="store_true")
    parser.add_argument("--enable-managed-image", action="store_true")
    parser.add_argument("--enable-managed-i2v", action="store_true")
    parser.add_argument("--replace-ubuntu-image", action="store_true")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Run on the production VPS as root.")
    if not re.fullmatch(r"phase21-(?:creator|1-apps|2-creative)-[a-z0-9-]{1,48}", args.release_id):
        parser.error("Use an immutable Creator Studio or Apps release identifier.")
    advanced = (args.enable_managed_wan, args.enable_local_storyboard, args.enable_managed_image,
                args.enable_managed_i2v, args.replace_ubuntu_image)
    if any(advanced) and not args.release_id.startswith("phase21-2-creative-"):
        parser.error("Advanced creative profiles require a Phase 21.2 creative release.")
    if not re.fullmatch(r"[a-f0-9]{64}", args.backup_sha256):
        parser.error("Supply the SHA-256 from the verified backup.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        backup = json.loads(commercial.BACKUP_STATUS.read_text())
        age = datetime.now(timezone.utc) - datetime.fromisoformat(backup["completed_at"])
        if not (
            backup["sha256"] == args.backup_sha256 and backup["integrity"] == backup["restore_drill"] == "ok"
            and backup["second_replica_verified"] is True and backup["active_claims"] == 0
            and timedelta(0) <= age < timedelta(minutes=45)
        ):
            raise RuntimeError("A fresh encrypted backup with a verified restore and replica is required.")
        before = protected_state()
        fleet = before["fleet"]
        if fleet["gpu_claims"] or fleet["active_instances"] or not fleet["gpus"] or fleet["mining"] != fleet["gpus"]:
            raise RuntimeError("Wait for an idle fleet before restarting the gateway.")
        if len(before["docker"]) < 4:
            raise RuntimeError("Protected production containers are missing.")
        commercial.verify_schema()
        wait_gateway()
        gateway_previous, gateway_new = install_gateway(args.source, args.release_id)
        web = commercial.install_release(args.source, args.release_id, activate=False, retain_assets=True)
        if protected_state() != before:
            raise RuntimeError("Production state changed while staging the release.")
        profiles = []
        if args.enable_managed_wan:
            from scripts.phase21_2 import catalog
            profiles.append((catalog, "managed_wan_quote"))
        if args.enable_managed_image:
            from scripts.phase21_2 import catalog_qwen_image
            profiles.append((catalog_qwen_image, "managed_qwen_image_quote"))
        if args.enable_managed_i2v:
            from scripts.phase21_2 import catalog_wan_i2v
            profiles.append((catalog_wan_i2v, "managed_wan_i2v_quote"))
        for profile, _ in profiles:
            profile.stage(args.source)
        if args.replace_ubuntu_image:
            from scripts.phase21_2 import catalog_ubuntu
            catalog_ubuntu.verify_evidence(args.source)
            profiles.append((catalog_ubuntu, "ubuntu_replacement"))
        storyboard = None
        if args.enable_local_storyboard:
            from scripts.phase21_2 import catalog_storyboard
            catalog_storyboard.verify_evidence(args.source)
            storyboard = catalog_storyboard
        commercial_active = gateway_active = storyboard_active = False
        activated = []
        try:
            commercial.switch_release(web["release"])
            commercial_active = True
            commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=60)
            if not commercial.wait_health():
                raise RuntimeError("The commercial release failed its health check.")
            switch_gateway(gateway_new)
            gateway_active = True
            commercial.run(["systemctl", "restart", GATEWAY_SERVICE], timeout=60)
            wait_gateway()
            public = verify_public(args.source)
            with urllib.request.urlopen("https://coresome.eu/docs/video-generation", timeout=15) as response:
                if response.status != 200:
                    raise RuntimeError("The public video guide is unavailable.")
                public["video_guide_http_status"] = response.status
            if protected_state() != before:
                raise RuntimeError("Fleet, protected services, financial state or legal state changed during activation.")
            for profile, key in profiles:
                profile.activate(True)
                activated.append(profile)
                public[key] = profile.verify_quote()
            if storyboard:
                storyboard.set_enabled(True)
                storyboard_active = True
                public["local_storyboard_models"] = storyboard.verify_catalog()
        except BaseException:
            if storyboard_active:
                storyboard.set_enabled(False)
            for profile in reversed(activated):
                profile.activate(False)
            if gateway_active:
                switch_gateway(gateway_previous)
                commercial.run(["systemctl", "restart", GATEWAY_SERVICE], timeout=60)
                wait_gateway()
            if commercial_active:
                commercial.switch_release(web["previous"])
                commercial.run(["systemctl", "restart", commercial.SERVICE], timeout=60)
                if not commercial.wait_health():
                    raise RuntimeError("The commercial rollback release failed its health check.")
            raise
        print(json.dumps({
            "release": args.release_id, "completed_at": datetime.now(timezone.utc).isoformat(),
            "backup_sha256": args.backup_sha256, "gateway_role_health": True,
            "protected_services_and_financial_state_preserved": True,
            "fleet": {k: v for k, v in fleet.items() if not k.endswith("sha256")},
            "public_checks": public,
        }, indent=2))


if __name__ == "__main__":
    main()
