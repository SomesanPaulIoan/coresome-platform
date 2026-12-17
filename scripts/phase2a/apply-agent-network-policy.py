#!/usr/bin/env python3
"""Apply and verify the scoped customer-container egress policy."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, os.environ.get("CORESOME_AGENT_LIB", "/opt/coresome/current"))

from coresome.network_policy import ensure_container_egress_policy


def main() -> int:
    if os.geteuid() != 0:
        raise SystemExit("run as root")
    path = Path(
        os.environ.get(
            "CORESOME_AGENT_CONFIG",
            "/etc/coresome-agent/config.json",
        )
    )
    config = json.loads(path.read_text(encoding="utf-8"))
    docker = str(config.get("docker_bin", "/usr/bin/docker"))
    iptables = str(config.get("iptables_bin", "/usr/sbin/iptables"))
    network = str(config.get("docker_network", "coresome-instances"))
    deny = list(config.get("egress_deny_cidrs") or ["31.97.46.227/32"])

    def callback(args: list[str]):
        return subprocess.run(
            args,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=30,
            check=False,
        )

    result = ensure_container_egress_policy(
        docker,
        iptables,
        network,
        deny,
        callback=callback,
    )
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
