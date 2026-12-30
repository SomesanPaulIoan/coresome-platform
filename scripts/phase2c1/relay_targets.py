"""Resolve the three legacy TLS relay targets once per boot, before activation."""

import ipaddress
from pathlib import Path
import subprocess
import sys


def targets(metadata: str) -> dict[str, str]:
    # Refuse ambiguous networks, a different Compose service or the host itself.
    fields = metadata.split()
    if len(fields) != 6 or fields[:5] != ["true", "zle-prod", "caddy", "1", "172.18.0.1"]:
        raise ValueError("Caddy is not running on the expected Docker bridge")
    address = ipaddress.IPv4Address(fields[5])
    network = ipaddress.IPv4Network("172.18.0.0/16")
    if address not in network or address in (network[0], network[1], network[-1]):
        raise ValueError("Invalid Caddy container address")
    return {
        "public-edge-v4": f"{address}:8443",
        "public-jupyter-v4": f"{address}:9445",
        "public-jupyter-v6": f"{address}:9445",
    }


def main() -> None:
    # Keep Docker access out of the socket proxies. Read only routing metadata.
    template = (
        '{{.State.Running}} {{index .Config.Labels "com.docker.compose.project"}} '
        '{{index .Config.Labels "com.docker.compose.service"}} {{len .NetworkSettings.Networks}} '
        '{{range .NetworkSettings.Networks}}{{.Gateway}} {{.IPAddress}}{{end}}'
    )
    metadata = subprocess.check_output(
        [
            "/usr/bin/docker",
            "--config=/run/coresome-public-relay",
            "--host=unix:///run/docker.sock",
            "inspect",
            "--type=container",
            "--format",
            template,
            "zle-prod-caddy-1",
        ],
        text=True,
        timeout=10,
    )
    destinations = targets(metadata)
    if sys.argv[1:] == ["--check"]:
        print(destinations["public-edge-v4"].split(":")[0])
        return
    if sys.argv[1:]:
        raise SystemExit("usage: relay_targets.py [--check]")
    for name, target in destinations.items():
        path = Path("/run/coresome-public-relay") / f"{name}.env"
        path.write_text(f"CORESOME_PUBLIC_PROXY_TARGET={target}\n", encoding="ascii")


if __name__ == "__main__":
    main()
