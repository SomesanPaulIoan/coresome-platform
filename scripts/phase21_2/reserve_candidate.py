#!/usr/bin/env python3
"""Import one pinned candidate on its designated idle qualification host."""

import argparse
import json
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.model_cache import validate_manifest
from tools.live_qualification import HOSTS, ControlBridge, request_ok, ssh_base

CONTROLLER = "100.119.169.43"
TARGETS = {"wan2.2-i2v-a14b-fp8": "rig3", "qwen-image-2512-fp8": "rig4",
           "qwen3-4b-instruct-2507": "rig4"}
ALTERNATIVES = {
    "wan2.2-t2v-a14b-fp8": {"rig3", "rig4"},
    "wan2.2-i2v-a14b-fp8": {"rig2"},
    "qwen-image-2512-fp8": {"rig2"},
    "flux2-klein-4b-fp8": {"rig2"},
}

INSTALL = """
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

role, cache_id, revision = sys.argv[1:]
if role == "controller":
    backup = json.loads(Path("/var/lib/coresome/backup-status.json").read_bytes())
    age = datetime.now(timezone.utc) - datetime.fromisoformat(backup["completed_at"])
    if not (timedelta(0) <= age < timedelta(minutes=45)
            and backup["integrity"] == backup["restore_drill"] == "ok"
            and backup["second_replica_verified"] is True and backup["active_claims"] == 0):
        raise SystemExit("A fresh encrypted backup and verified restore are required.")
    config = json.loads(Path("/etc/coresome/config.json").read_bytes())
    directory = Path(config["model_cache_manifest_dir"])
    if directory != Path("/opt/coresome/current/coresome/model_cache_manifests"):
        raise SystemExit("Unexpected controller allowlist location.")
else:
    config = json.loads(Path("/etc/coresome-agent/config.json").read_bytes())
    directory = Path(config.get("model_cache_manifest_dir", "/etc/coresome-agent/model-cache"))
    if directory != Path("/etc/coresome-agent/model-cache"):
        raise SystemExit("Unexpected agent allowlist location.")
    directory.mkdir(mode=0o755, exist_ok=True)

data = sys.stdin.buffer.read(16384)
manifest = json.loads(data)
if manifest["cache_id"] != cache_id or manifest["revision"] != revision:
    raise SystemExit("Unexpected model identity.")
path = directory / (cache_id + ".json")
if path.is_symlink() or (path.exists() and path.read_bytes() != data):
    raise SystemExit("A conflicting manifest already exists.")
if not path.exists():
    with NamedTemporaryFile(dir=directory, prefix="candidate-") as staged:
        staged.write(data)
        staged.flush()
        os.fchmod(staged.fileno(), 0o644)
        os.fsync(staged.fileno())
        os.link(staged.name, path)
if role == "controller":
    auth_file = Path(config["model_cache_token_file"])
    if auth_file.parent != Path("/etc/coresome"):
        raise SystemExit("Unexpected scheduler cache authorization configuration.")
    print(auth_file)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cache_id", choices=sorted(TARGETS.keys() | ALTERNATIVES.keys()))
    parser.add_argument("--rig", choices=HOSTS)
    args = parser.parse_args()
    cache_id = args.cache_id
    rig = args.rig or TARGETS.get(cache_id)
    if not rig or (rig != TARGETS.get(cache_id) and rig not in ALTERNATIVES.get(cache_id, ())):
        parser.error("Choose an explicit approved target for this qualification cache.")
    collection = "cache" if cache_id == "flux2-klein-4b-fp8" else "candidates"
    data = (ROOT / "models" / collection / (cache_id + ".json")).read_bytes()
    manifest = json.loads(data)
    vps_key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
    rig_key = Path.home() / ".ssh/pcg-rig-audit-ed25519"
    vps = ["ssh", "-i", str(vps_key), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "root@" + CONTROLLER]
    admin = ControlBridge(vps_key, CONTROLLER)
    try:
        overview = request_ok(admin, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == rig)
        if host["status"] != "ONLINE" or not host["scheduling_enabled"] or any(
            item["host_id"] == rig and item["status"] not in ("FAILED", "TERMINATED")
            for item in overview["instances"]
        ):
            raise RuntimeError(f"{rig} is not idle and eligible for the targeted candidate import.")
        cache = host["model_cache"]
        validate_manifest(manifest, budget_bytes=cache["budget_bytes"])
        if any(item["cache_id"] == cache_id and item["state"] == "ready"
               and item["revision"] == manifest["revision"] for item in cache["entries"]):
            print(json.dumps({"cache_id": cache_id, "rig": rig, "state": "ready"}))
            return
        storage = host["storage"]
        if storage["cache_outstanding_bytes"]:
            raise RuntimeError("Wait for the existing host cache reservation to complete.")
        remaining = min(cache["free_bytes"], storage["remaining_uncommitted_bytes"],
                        storage["physical_available_bytes"] - storage["mandatory_reserve_bytes"])
        if remaining <= manifest["total_bytes"]:
            raise RuntimeError("The cache cannot fit without using committed capacity or the filesystem reserve.")
        args = [cache_id, manifest["revision"]]
        remote = shlex.join(["python3", "-c", INSTALL, "controller", *args])
        token = subprocess.run(vps + [remote], input=data, capture_output=True, timeout=30, check=True).stdout.decode().strip()
        remote = shlex.join(["sudo", "-n", "python3", "-c", INSTALL, "agent", *args])
        subprocess.run(ssh_base(rig_key, *HOSTS[rig]) + [remote], input=data, timeout=30, check=True)
        scoped = ControlBridge(vps_key, CONTROLLER, token_file=token)
        try:
            response = request_ok(scoped, "POST", f"/api/v1/model-cache/hosts/{rig}/sync",
                                  body={"cache_ids": [cache_id]})[1]
        finally:
            scoped.close()
        print(json.dumps({key: value for key, value in response.items() if key != "payload"}, indent=2))
    finally:
        admin.close()


if __name__ == "__main__":
    main()
