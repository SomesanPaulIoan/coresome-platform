"""One bounded deployment attempt from the backup host. Never stop customer work."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import time

SSH = ["ssh", "-oBatchMode=yes", "-oIdentitiesOnly=yes", "-oStrictHostKeyChecking=yes", "-oConnectTimeout=10",
       "-i", str(Path.home() / ".ssh/pcg-hostinger-edge-ed25519"), "root@100.119.169.43"]


def remote(revision, digest, action):
    command = ["python3", "-B", "scripts/studio_playback/release.py", revision, digest, action]
    raw = subprocess.check_output(SSH + [f"cd /root/studio-playback-{revision} && " + shlex.join(command)],
                                  timeout=300, text=True)
    return json.loads(raw)


def run(revision, digest, minutes):
    deadline = time.monotonic() + 60 * minutes
    while True:
        status = remote(revision, digest, "--availability")
        print(json.dumps({"utc": datetime.now(timezone.utc).isoformat(), **status}), flush=True)
        if time.monotonic() >= deadline:
            raise TimeoutError("Idle window expired without a gateway switch.")
        if status["idle"]:
            break
        time.sleep(60)
    # Refresh the offsite restore drill after the wait. The deployment operator
    # revalidates the backup, workload state and sockets under the release lock.
    subprocess.run(["sudo", "-n", "systemctl", "start", "coresome-control-plane-backup.service"],
                   check=True, timeout=600)
    if time.monotonic() >= deadline:
        raise TimeoutError("Window expired during backup.")
    receipt = remote(revision, digest, "--deploy")
    if receipt["activated"] != "studio-playback-" + revision or receipt["sha256"] != digest:
        raise RuntimeError("Review release receipt.")
    print(json.dumps(receipt), flush=True)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    parser.add_argument("sha256")
    parser.add_argument("--minutes", type=int, required=True)
    args = parser.parse_args()
    if not (re.fullmatch("[a-f0-9]{12}", args.revision) and re.fullmatch("[a-f0-9]{64}", args.sha256)
            and 1 <= args.minutes <= 240):
        parser.error("Use a verified client and a bounded deployment window.")
    run(args.revision, args.sha256, args.minutes)
