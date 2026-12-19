from __future__ import annotations

import argparse
import json
import os
import ssl
import urllib.error
import urllib.request
from pathlib import Path

from . import __version__
from .common import atomic_write_json, run


def main() -> int:
    parser = argparse.ArgumentParser(prog="coresome-enroll")
    parser.add_argument("--host-id", required=True)
    parser.add_argument("--control-url", required=True)
    parser.add_argument("--ca-file", required=True)
    parser.add_argument("--token-file", required=True)
    parser.add_argument("--output-dir", default="/etc/coresome-agent")
    parser.add_argument("--tailscale-ip", required=True)
    parser.add_argument("--instances-dir", default="/var/lib/coresome-agent/instances")
    parser.add_argument("--state-file", default="/var/lib/coresome-agent/state.json")
    args = parser.parse_args()
    os.umask(0o077)
    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(output, 0o700)
    key_file = output / "agent.key"
    cert_file = output / "agent.crt"
    ca_file = output / "ca.crt"
    csr_file = output / ".agent.csr"
    token = Path(args.token_file).read_text(encoding="utf-8").strip()
    if not token:
        raise RuntimeError("enrollment token is empty")
    result = run(
        [
            "openssl",
            "req",
            "-new",
            "-newkey",
            "ec",
            "-pkeyopt",
            "ec_paramgen_curve:prime256v1",
            "-nodes",
            "-keyout",
            str(key_file),
            "-out",
            str(csr_file),
            "-subj",
            f"/CN={args.host_id}",
        ],
        timeout=30,
    )
    if result.returncode != 0:
        raise RuntimeError(f"CSR generation failed: {result.stderr}")
    os.chmod(key_file, 0o600)
    payload = json.dumps(
        {
            "host_id": args.host_id,
            "token": token,
            "csr_pem": csr_file.read_text(encoding="utf-8"),
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        args.control_url.rstrip("/") + "/api/v1/enroll",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    context = ssl.create_default_context(cafile=args.ca_file)
    try:
        with urllib.request.urlopen(request, context=context, timeout=30) as response:
            body = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        text = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"enrollment failed: HTTP {error.code}: {text}") from error
    cert_file.write_text(body["certificate"], encoding="utf-8")
    os.chmod(cert_file, 0o600)
    ca_file.write_text(body["ca_certificate"], encoding="utf-8")
    os.chmod(ca_file, 0o644)
    csr_file.unlink(missing_ok=True)
    Path(args.token_file).unlink(missing_ok=True)
    config = {
        "host_id": args.host_id,
        "control_url": args.control_url.rstrip("/"),
        "ca_file": str(ca_file),
        "certificate_file": str(cert_file),
        "private_key_file": str(key_file),
        "state_file": args.state_file,
        "instances_dir": args.instances_dir,
        "miner_cli": "/usr/local/sbin/coresome-gpu-miner",
        "docker_bin": "/usr/bin/docker",
        "nft_bin": "/usr/sbin/nft",
        "cosign_bin": "/opt/coresome-security-tools/cosign",
        "docker_network": "coresome-instances",
        "instance_rate_limit_enabled": True,
        "instance_upload_limit_mbps": 250,
        "instance_download_limit_mbps": 1000,
        "image_signature_required": False,
        "image_sbom_required": False,
        "image_verification_key": "/etc/coresome-agent/image-signing.pub",
        "registry_ca_file": "/etc/coresome-agent/registry-ca.crt",
        "registry_docker_config": "/etc/coresome-agent/registry-config/config.json",
        "instance_port_min": 22000,
        "instance_port_max": 22999,
        "tailscale_ip": args.tailscale_ip,
        "heartbeat_interval_s": 5,
        "poll_interval_s": 1,
        "claim_wait_s": 10,
        "ssh_ready_timeout_s": 45,
        "image_pull_timeout_s": 1800,
        "mining_recovery_timeout_s": 75,
        "storage_infrastructure_reserve_gb": 50,
        "docker_root": "/var/lib/docker",
        "docker_loop_file": "/var/lib/docker-loop.xfs",
        "model_cache_dir": "/var/lib/coresome-model-cache",
        "model_cache_budget_gib": 200,
        "model_cache_min_free_gib": 250,
        "model_cache_rate_mbps": 20,
        "model_cache_auto_sync": True,
        "model_cache_auto_interval_s": 300,
        "model_cache_auto_initial_delay_s": 60,
        "storage_port_min": 23000,
        "storage_port_max": 23999,
        "storage_access_cpus": 0.25,
        "agent_version": __version__,
    }
    atomic_write_json(output / "config.json", config, mode=0o600)
    print(
        json.dumps(
            {
                "enrolled": True,
                "host_id": args.host_id,
                "certificate_fingerprint": body.get("fingerprint"),
                "config": str(output / "config.json"),
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

