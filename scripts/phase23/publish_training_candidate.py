#!/usr/bin/env python3
"""Publish the assessed training candidate without racing a Rig 2 allocation."""

import argparse
import json
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from scripts.phase22 import release_wan_native as rig
from tools.live_qualification import ControlBridge, host_snapshot, request_ok


TAG = "coresome/pytorch-cuda:phase23-remediation-candidate"
SOURCE_ID = "sha256:adfcc1b95474ccd0e593174ba508fc86a051dca196fbbfb2ec521fe20d10b174"
REPOSITORY = "phase23/pytorch-cuda-finetune-remediated"
REGISTRY = "100.106.202.56:9500"
REASON = "Publish assessed training runtime candidate"


def publish(bridge, audit_key, log, *, tag=TAG, source_id=SOURCE_ID, repository=REPOSITORY, reason=REASON):
    until = time.monotonic() + 180
    while True:
        host, busy = rig.host_status(bridge)
        if not busy and host["operator_state"] == "NORMAL":
            break
        if time.monotonic() >= until:
            raise RuntimeError("The registry host has production work or is unavailable for the publication window.")
        time.sleep(5)
    if subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Id}}", tag],
                               text=True, timeout=15).strip() != source_id:
        raise RuntimeError("The assessed training image changed.")
    size = int(subprocess.check_output(["docker", "image", "inspect", "--format", "{{.Size}}", source_id],
                                       text=True, timeout=15))
    storage = host["storage"]
    if min(storage["physical_available_bytes"] - storage["mandatory_reserve_bytes"],
           storage["remaining_uncommitted_bytes"]) < 2 * size:
        raise RuntimeError("Publishing this image would exceed the available storage headroom.")
    endpoint = "/api/v1/hosts/rig2/operator-state"
    request_ok(bridge, "POST", endpoint, body={"state": "MAINTENANCE", "reason": reason})
    try:
        _, busy = rig.host_status(bridge)
        if busy:
            raise RuntimeError("An allocation reached Rig 2 before the maintenance fence. Leave it undisturbed.")
        before = host_snapshot(rig.HOST, audit_key)
        command = ["sudo", "-n", "timeout", "--signal=TERM", "--kill-after=20s", "1800", "bash",
                   str(ROOT / "scripts/phase2a2/publish-signed-image.sh"), tag, repository]
        with log.open("x") as output:
            result = subprocess.run(command, cwd=ROOT, stdout=output, stderr=subprocess.STDOUT, timeout=1850)
        if result.returncode:
            raise RuntimeError(f"The existing private publisher exited with status {result.returncode}.")
        prefix = f"SIGNED_IMAGE_PUBLISHED reference={REGISTRY}/{repository}@"
        line = next((line for line in log.read_text().splitlines() if line.startswith(prefix)), "")
        digest, _, result_fields = line.removeprefix(prefix).partition(" ")
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest) or result_fields != "signature=verified sbom=signed scan=passed":
            raise RuntimeError("The publisher did not confirm the digest, signature and SPDX scan.")
        ref = f"{REGISTRY}/{repository}@{digest}"
        manifest = json.loads(subprocess.check_output(
            ["sudo", "-n", "env", "DOCKER_CONFIG=/etc/coresome-registry/docker-client",
             "SSL_CERT_FILE=/etc/coresome-registry/tls/ca.crt", "docker", "manifest", "inspect", ref],
            timeout=30,
        ))
        config_id = manifest["config"]["digest"]
        if not re.fullmatch(r"sha256:[a-f0-9]{64}", config_id):
            raise RuntimeError("The published image config digest could not be verified.")
        after = host_snapshot(rig.HOST, audit_key)
        if after["miners"] != before["miners"] or after["power_limits"] != before["power_limits"]:
            raise RuntimeError("Miner or power state changed during the training-image publication.")
        return {"source_image_id": source_id, "registry_digest": digest, "size_bytes": size,
                "signature_verified": True, "spdx_attestation_verified": True, "image_publication_blockers": 0,
                "host_image_ids": {"rig1": digest, "rig4": config_id},
                "unchanged_miner_count": len(after["miners"]), "catalog_activated": False}
    finally:
        current, _ = rig.host_status(bridge)
        if current["operator_state"] == "MAINTENANCE" and current["operator_state_reason"] == reason:
            request_ok(bridge, "POST", endpoint, body={"state": "NORMAL", "reason": "Assessed image publication finished"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--private-log", type=Path, required=True)
    args = parser.parse_args()
    if args.output.exists() or args.private_log.exists():
        parser.error("Choose new publication and private log paths.")
    bridge = ControlBridge(Path.home() / ".ssh/pcg-hostinger-edge-ed25519", rig.CONTROLLER)
    try:
        result = publish(bridge, Path.home() / ".ssh/pcg-rig-audit-ed25519", args.private_log)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
    finally:
        bridge.close()


def interrupted(*_):
    raise KeyboardInterrupt


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, interrupted)
    main()
