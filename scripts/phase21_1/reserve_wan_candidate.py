#!/usr/bin/env python3
"""Stage one verified Wan cache manifest and request its existing scheduler lease."""

import json
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from coresome.model_cache import validate_manifest
from tools.live_qualification import ControlBridge, request_ok

CONTROLLER = "100.119.169.43"
CACHE_ID = "wan2.2-t2v-a14b-fp8"
MANIFEST = ROOT / "models" / "candidates" / (CACHE_ID + ".json")

INSTALL = r"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile

role = sys.argv[1]
status = Path("/var/lib/coresome/backup-status.json")
if role == "controller":
    backup = json.loads(status.read_text())
    age = datetime.now(timezone.utc) - datetime.fromisoformat(backup["completed_at"])
    if not (timedelta(0) <= age < timedelta(minutes=45)
            and backup["integrity"] == backup["restore_drill"] == "ok"
            and backup["second_replica_verified"] and backup["active_claims"] == 0):
        raise SystemExit("A fresh encrypted backup and verified restore are required.")
    config = json.loads(Path("/etc/coresome/config.json").read_text())
    directory = Path(config["model_cache_manifest_dir"])
    if directory != Path("/opt/coresome/current/coresome/model_cache_manifests"):
        raise SystemExit("Unexpected controller allowlist location.")
elif role == "agent":
    config = json.loads(Path("/etc/coresome-agent/config.json").read_text())
    directory = Path(config.get("model_cache_manifest_dir", "/etc/coresome-agent/model-cache"))
    directory.mkdir(mode=0o755, exist_ok=True)
else:
    raise SystemExit("Unexpected cache manifest role.")

raw = sys.stdin.buffer.read(16384)
manifest = json.loads(raw)
cache_id = manifest["cache_id"]
if cache_id != "wan2.2-t2v-a14b-fp8" or manifest["revision"] != "5df3a4a3ed0628002308022198249dbbbd045d09":
    raise SystemExit("Unexpected candidate identity.")
path = directory / (cache_id + ".json")
if path.is_file() and not path.is_symlink() and path.read_bytes() == raw:
    raise SystemExit(0)
with NamedTemporaryFile(dir=directory, prefix="candidate-", delete=True) as staged:
    staged.write(raw)
    staged.flush()
    os.fchmod(staged.fileno(), 0o644)
    os.fsync(staged.fileno())
    os.link(staged.name, path)
if role == "controller":
    token = config["model_cache_token_file"]
    if str(Path(token).parent) != "/etc/coresome":
        raise SystemExit("Unexpected model cache authorization configuration.")
    print(token)
"""


def main():
    key = Path.home() / ".ssh/pcg-hostinger-edge-ed25519"
    ssh = ["ssh", "-i", str(key), "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes", "root@" + CONTROLLER]
    data = MANIFEST.read_bytes()
    validate_manifest(json.loads(data), budget_bytes=200 * 1024**3)
    admin = ControlBridge(key, CONTROLLER)
    try:
        overview = request_ok(admin, "GET", "/api/v1/overview")[1]
        host = next(item for item in overview["hosts"] if item["host_id"] == "rig2")
        if host["status"] != "ONLINE" or any(
            row["host_id"] == "rig2" and row["status"] not in ("FAILED", "TERMINATED")
            for row in overview["instances"]
        ):
            raise RuntimeError("Stage the candidate while Rig 2 has no active allocations.")
        subprocess.run(["sudo", "-n", "python3", "-c", INSTALL, "agent"], input=data, timeout=15, check=True)
        remote = shlex.join(["python3", "-c", INSTALL, "controller"])
        token_file = subprocess.run(ssh + [remote], input=data, capture_output=True, timeout=25, check=True).stdout.decode().strip()
        if not token_file:
            remote = """python3 -c 'from pathlib import Path; import json; print(json.loads(Path("/etc/coresome/config.json").read_text())["model_cache_token_file"])'"""
            token_file = subprocess.check_output(ssh + [remote], timeout=10, text=True).strip()
        cache = ControlBridge(key, CONTROLLER, token_file=token_file)
        try:
            result = request_ok(cache, "POST", "/api/v1/model-cache/hosts/rig2/sync", body={"cache_ids": [CACHE_ID]})[1]
        finally:
            cache.close()
        print(json.dumps({key: value for key, value in result.items() if key != "payload"}, indent=2))
    finally:
        admin.close()


if __name__ == "__main__":
    main()
