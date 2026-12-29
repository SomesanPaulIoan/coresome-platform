"""Static-only follow-up for the discovery UI. Keep the commercial service running."""
import argparse
import fcntl
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22 import deploy_docs as site


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    args = parser.parse_args()
    if os.geteuid() or not re.fullmatch("[a-f0-9]{12}", args.revision):
        parser.error("Use a committed release and the authorized release operator.")
    with Path("/run/lock/coresome-commercial-deploy.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if site.docs.CURRENT.resolve(strict=True).name != "discovery-web-a7037f4d4944":
            raise RuntimeError("Review any intervening changes before updating the UI")
        site.deploy(ROOT, "discovery-web-" + args.revision)
