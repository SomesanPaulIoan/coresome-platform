#!/usr/bin/env python3
"""Verify the signed narration OCI payload and stage it on one Creator host."""

import argparse
import hashlib
import json
import os
import re
import stat
import subprocess
import tempfile
from pathlib import Path

PAYLOAD = ("voices", "voice-python", "voice-source")
IMAGE_DIGEST = "sha256:dda9932d1ccb2484f9803c1ea324a9c1e13152dea348cc9bad153ec0f86b9278"
AGENT_ETC = Path("/etc/coresome-agent")


def checkout(reference, target):
    docker_config = AGENT_ETC / "registry-config"
    environment = {**os.environ, "DOCKER_CONFIG": str(docker_config),
                   "SSL_CERT_FILE": str(AGENT_ETC / "registry-ca.crt")}
    cosign = "/opt/coresome-security-tools/cosign"
    verify = ["--key", str(AGENT_ETC / "image-signing.pub"), "--insecure-ignore-tlog=true"]
    for args in (["verify"], ["verify-attestation", "--type", "spdxjson"]):
        subprocess.run([cosign, *args, *verify, reference], env=environment,
                       stdout=subprocess.DEVNULL, check=True, timeout=180)
    docker = ["/usr/bin/docker", "--config", str(docker_config)]
    if subprocess.run([*docker, "image", "inspect", reference], stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, timeout=30).returncode:
        subprocess.run([*docker, "pull", reference], stdout=subprocess.DEVNULL, check=True, timeout=900)
    image = subprocess.check_output([*docker, "image", "inspect", "--format", "{{.Id}}", reference],
                                    timeout=30, text=True).strip()
    if not re.fullmatch(r"sha256:[a-f0-9]{64}", image):
        raise RuntimeError("The verified image does not have an immutable local ID.")
    container = subprocess.check_output([*docker, "create", "--pull=never", "--network", "none",
                                         "--entrypoint", "/bin/false", image], timeout=30, text=True).strip()
    if not re.fullmatch(r"[a-f0-9]{64}", container):
        raise RuntimeError("The extraction container ID is invalid.")
    try:
        for directory in PAYLOAD:
            subprocess.run([*docker, "cp", f"{container}:/opt/coresome/{directory}", str(target)],
                           check=True, timeout=180)
    finally:
        subprocess.run([*docker, "rm", "-v", container], stdout=subprocess.DEVNULL, check=True, timeout=30)
    return image


def manifest(root, *, seal=False):
    entries = []
    directories = [root]
    for path in sorted(root.rglob("*")):
        metadata = path.lstat()
        if metadata.st_uid != 0:
            raise RuntimeError("The voice package must be owned by root.")
        if path.is_dir() and not path.is_symlink():
            directories.append(path)
            continue
        if not stat.S_ISREG(metadata.st_mode):
            raise RuntimeError("The voice package contains a non-regular file.")
        mode = 0o555 if metadata.st_mode & 0o111 else 0o444
        if seal:
            path.chmod(mode)
        elif stat.S_IMODE(metadata.st_mode) != mode:
            raise RuntimeError("A voice file is writable.")
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        entries.append((path.relative_to(root).as_posix(), metadata.st_size, mode, digest))
    for directory in directories:
        if seal:
            directory.chmod(0o555)
        elif stat.S_IMODE(directory.stat().st_mode) != 0o555:
            raise RuntimeError("A voice directory is writable.")
    return {"files": len(entries), "bytes": sum(entry[1] for entry in entries),
            "payload_sha256": hashlib.sha256(json.dumps(entries, separators=(",", ":")).encode()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--registry", required=True, help="Private registry authority and repository")
    parser.add_argument("--expect-payload-sha256")
    args = parser.parse_args()
    if os.getuid() != 0:
        parser.error("Use an authorized root operator session on the target host.")
    if not re.fullmatch(r"[a-z0-9.-]+:[0-9]+/activation/creator-narration", args.registry):
        parser.error("Use the existing private narration repository.")
    config = json.loads((AGENT_ETC / "config.json").read_text())
    instances = Path(config.get("instances_dir", "/var/lib/coresome-agent/instances")).resolve(strict=True)
    capacity = os.statvfs(instances)
    if capacity.f_bavail * capacity.f_frsize < capacity.f_blocks * capacity.f_frsize // 5 + 2 * 1024**3:
        raise RuntimeError("The narration package would risk the required SSD reserve.")
    assets = instances / ".creator-assets"
    assets.mkdir(mode=0o700, exist_ok=True)
    if assets.is_symlink() or assets.stat().st_uid != 0 or stat.S_IMODE(assets.stat().st_mode) != 0o700:
        raise RuntimeError("The Creator asset root is not private and operator-owned.")
    destination = assets / ("creator-narration-" + IMAGE_DIGEST.removeprefix("sha256:"))
    with tempfile.TemporaryDirectory(prefix=".staged-", dir=assets) as directory:
        candidate = Path(directory) / "bundle"
        candidate.mkdir()
        image_id = checkout(args.registry + "@" + IMAGE_DIGEST, candidate)
        record = manifest(candidate, seal=True)
        if args.expect_payload_sha256 and record["payload_sha256"] != args.expect_payload_sha256:
            raise RuntimeError("The audio payload differs from the verified host copy.")
        if destination.exists():
            if destination.is_symlink() or manifest(destination) != record:
                raise RuntimeError("The installed voice package differs from the signed image.")
        else:
            os.rename(candidate, destination)
    print(json.dumps({**record, "registry_digest": IMAGE_DIGEST, "image_id": image_id,
                      "signature_verified": True, "spdx_attestation_verified": True}))


if __name__ == "__main__":
    main()
