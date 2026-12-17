from __future__ import annotations

import hashlib
import ipaddress
import json
import re
from pathlib import Path
from typing import Any, Callable


CHAIN = "CORESOME-EGRESS"
HOST_INPUT_CHAIN = "CORESOME-HOST-INPUT"
MARKER = Path("/run/coresome/container-egress-policy.json")
BRIDGE_RE = re.compile(r"^[A-Za-z0-9_.-]{1,15}$")
RATE_TABLE_PREFIX = "coresome_rate_"
PRIVATE_DESTINATIONS = (
    "0.0.0.0/8",
    "10.0.0.0/8",
    "100.64.0.0/10",
    "127.0.0.0/8",
    "169.254.0.0/16",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "224.0.0.0/4",
    "240.0.0.0/4",
)


class NetworkPolicyError(RuntimeError):
    pass


def desired_rules(
    bridge: str,
    extra_deny_networks: tuple[str, ...] = (),
) -> list[list[str]]:
    rules: list[list[str]] = [
        [
            "-i",
            bridge,
            "-m",
            "conntrack",
            "--ctstate",
            "ESTABLISHED,RELATED",
            "-j",
            "RETURN",
        ]
    ]
    networks = list(PRIVATE_DESTINATIONS)
    for raw in extra_deny_networks:
        value = str(ipaddress.IPv4Network(raw, strict=False))
        if value not in networks:
            networks.append(value)
    for network in networks:
        rules.append(["-i", bridge, "-d", network, "-j", "DROP"])
    rules.extend(
        [
            [
                "-i",
                bridge,
                "-p",
                "tcp",
                "-m",
                "conntrack",
                "--ctstate",
                "NEW",
                "-m",
                "multiport",
                "!",
                "--dports",
                "80,443",
                "-j",
                "REJECT",
                "--reject-with",
                "tcp-reset",
            ],
            [
                "-i",
                bridge,
                "-p",
                "udp",
                "-m",
                "conntrack",
                "--ctstate",
                "NEW",
                "-m",
                "multiport",
                "!",
                "--dports",
                "80,443",
                "-j",
                "REJECT",
                "--reject-with",
                "icmp-port-unreachable",
            ],
            ["-i", bridge, "-j", "RETURN"],
        ]
    )
    return rules


def desired_host_input_rules(bridge: str) -> list[list[str]]:
    return [
        [
            "-i",
            bridge,
            "-m",
            "conntrack",
            "--ctstate",
            "ESTABLISHED,RELATED",
            "-j",
            "RETURN",
        ],
        ["-i", bridge, "-j", "DROP"],
    ]


def _run(
    callback: Callable[[list[str]], Any],
    args: list[str],
    *,
    allow_failure: bool = False,
) -> Any:
    result = callback(args)
    if not allow_failure and result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()[-500:]
        raise NetworkPolicyError(
            f"network policy command failed: {' '.join(args[:6])}: {detail}"
        )
    return result


def ensure_container_egress_policy(
    docker: str,
    iptables: str,
    network: str,
    extra_deny_cidrs: list[str] | tuple[str, ...] = (),
    callback: Callable[[list[str]], Any] | None = None,
) -> dict[str, Any]:
    if callback is None:
        from .common import run

        callback = lambda args: run(args, timeout=30)  # noqa: E731
    inspected = _run(
        callback,
        [
            docker,
            "network",
            "inspect",
            "--format",
            '{{(index .IPAM.Config 0).Subnet}}|'
            '{{index .Options "com.docker.network.bridge.name"}}|'
            "{{.EnableIPv6}}",
            network,
        ],
    ).stdout.strip()
    parts = inspected.split("|")
    if len(parts) != 3:
        raise NetworkPolicyError("could not inspect Coresome container network")
    subnet_text, bridge, ipv6_text = parts
    subnet = ipaddress.IPv4Network(subnet_text, strict=True)
    if not (
        subnet.subnet_of(ipaddress.IPv4Network("10.0.0.0/8"))
        or subnet.subnet_of(ipaddress.IPv4Network("172.16.0.0/12"))
        or subnet.subnet_of(ipaddress.IPv4Network("192.168.0.0/16"))
    ):
        raise NetworkPolicyError("container network is not a private IPv4 network")
    if not BRIDGE_RE.fullmatch(bridge):
        raise NetworkPolicyError("invalid Docker bridge interface name")
    if ipv6_text.lower() != "false":
        raise NetworkPolicyError("IPv6 must be disabled on the customer bridge")

    normalized_extra = tuple(
        sorted(
            {
                str(ipaddress.IPv4Network(raw, strict=False))
                for raw in extra_deny_cidrs
            }
        )
    )
    rules = desired_rules(bridge, normalized_extra)
    host_input_rules = desired_host_input_rules(bridge)
    fingerprint_payload = {
        "network": network,
        "subnet": str(subnet),
        "bridge": bridge,
        "rules": rules,
        "host_input_rules": host_input_rules,
    }
    fingerprint = hashlib.sha256(
        json.dumps(fingerprint_payload, sort_keys=True).encode("utf-8")
    ).hexdigest()
    jump = ["-i", bridge, "-j", CHAIN]
    input_jump = ["-i", bridge, "-j", HOST_INPUT_CHAIN]

    def marker_matches() -> bool:
        try:
            marker = json.loads(MARKER.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return False
        if marker.get("fingerprint") != fingerprint:
            return False
        chain_result = _run(
            callback, [iptables, "-w", "-S", CHAIN], allow_failure=True
        )
        jump_result = _run(
            callback,
            [iptables, "-w", "-C", "DOCKER-USER", *jump],
            allow_failure=True,
        )
        input_chain_result = _run(
            callback,
            [iptables, "-w", "-S", HOST_INPUT_CHAIN],
            allow_failure=True,
        )
        input_jump_result = _run(
            callback,
            [iptables, "-w", "-C", "INPUT", *input_jump],
            allow_failure=True,
        )
        if (
            chain_result.returncode != 0
            or jump_result.returncode != 0
            or input_chain_result.returncode != 0
            or input_jump_result.returncode != 0
        ):
            return False
        lines = chain_result.stdout.splitlines()
        if any(
            line != f"-N {CHAIN}" and not line.startswith(f"-A {CHAIN} ")
            for line in lines
        ):
            return False
        for rule in rules:
            checked = _run(
                callback,
                [iptables, "-w", "-C", CHAIN, *rule],
                allow_failure=True,
            )
            if checked.returncode != 0:
                return False
        if len(lines) != len(rules) + 1:
            return False
        input_lines = input_chain_result.stdout.splitlines()
        if any(
            line != f"-N {HOST_INPUT_CHAIN}"
            and not line.startswith(f"-A {HOST_INPUT_CHAIN} ")
            for line in input_lines
        ):
            return False
        for rule in host_input_rules:
            checked = _run(
                callback,
                [iptables, "-w", "-C", HOST_INPUT_CHAIN, *rule],
                allow_failure=True,
            )
            if checked.returncode != 0:
                return False
        return len(input_lines) == len(host_input_rules) + 1

    if marker_matches():
        return {
            "network": network,
            "subnet": str(subnet),
            "bridge": bridge,
            "fingerprint": fingerprint,
            "changed": False,
        }

    active = _run(
        callback,
        [docker, "ps", "--quiet", "--filter", f"network={network}"],
    ).stdout.strip()
    if active:
        raise NetworkPolicyError(
            "egress policy differs while customer containers are active; "
            "refusing live rewrite"
        )
    chain_exists = _run(
        callback, [iptables, "-w", "-S", CHAIN], allow_failure=True
    )
    if chain_exists.returncode != 0:
        _run(callback, [iptables, "-w", "-N", CHAIN])
    else:
        _run(callback, [iptables, "-w", "-F", CHAIN])
    for rule in rules:
        _run(callback, [iptables, "-w", "-A", CHAIN, *rule])
    jump_exists = _run(
        callback,
        [iptables, "-w", "-C", "DOCKER-USER", *jump],
        allow_failure=True,
    )
    if jump_exists.returncode != 0:
        _run(callback, [iptables, "-w", "-I", "DOCKER-USER", "1", *jump])
    input_chain_exists = _run(
        callback,
        [iptables, "-w", "-S", HOST_INPUT_CHAIN],
        allow_failure=True,
    )
    if input_chain_exists.returncode != 0:
        _run(callback, [iptables, "-w", "-N", HOST_INPUT_CHAIN])
    else:
        _run(callback, [iptables, "-w", "-F", HOST_INPUT_CHAIN])
    for rule in host_input_rules:
        _run(callback, [iptables, "-w", "-A", HOST_INPUT_CHAIN, *rule])
    input_jump_exists = _run(
        callback,
        [iptables, "-w", "-C", "INPUT", *input_jump],
        allow_failure=True,
    )
    if input_jump_exists.returncode != 0:
        _run(callback, [iptables, "-w", "-I", "INPUT", "1", *input_jump])
    MARKER.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    temporary = MARKER.with_name(f".{MARKER.name}.new")
    temporary.write_text(
        json.dumps(
            {"fingerprint": fingerprint, **fingerprint_payload},
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    temporary.replace(MARKER)
    return {
        "network": network,
        "subnet": str(subnet),
        "bridge": bridge,
        "fingerprint": fingerprint,
        "changed": True,
    }


def instance_rate_table(allocation_id: str) -> str:
    if not allocation_id:
        raise NetworkPolicyError("allocation ID is required for rate policy")
    digest = hashlib.sha256(allocation_id.encode("utf-8")).hexdigest()[:12]
    return f"{RATE_TABLE_PREFIX}{digest}"


def ensure_instance_rate_limit(
    nft: str,
    allocation_id: str,
    container_ip: str,
    upload_mbps: int,
    download_mbps: int,
    bridge: str,
    callback: Callable[[list[str]], Any] | None = None,
) -> dict[str, Any]:
    if callback is None:
        from .common import run

        callback = lambda args: run(args, timeout=30)  # noqa: E731
    if not (1 <= int(upload_mbps) <= 100_000) or not (
        1 <= int(download_mbps) <= 100_000
    ):
        raise NetworkPolicyError("instance rate limits are outside the safe range")
    address = ipaddress.IPv4Address(container_ip)
    if not address.is_private:
        raise NetworkPolicyError("customer container address is not private")
    if not BRIDGE_RE.fullmatch(bridge):
        raise NetworkPolicyError("invalid customer bridge name for rate policy")
    table = instance_rate_table(allocation_id)
    upload_mbytes = max(1, (int(upload_mbps) + 7) // 8)
    download_mbytes = max(1, (int(download_mbps) + 7) // 8)
    upload_burst_kbytes = max(32, (upload_mbytes * 1024 + 7) // 8)
    download_burst_mbytes = max(12, (download_mbytes + 63) // 64)
    upload_rule = (
        f"ip saddr {address} limit rate over {upload_mbytes} mbytes/second "
        f"burst {upload_burst_kbytes} kbytes drop"
    )
    download_rule = (
        f'ip daddr {address} iifname != "{bridge}" limit rate over '
        f"{download_mbytes} mbytes/second "
        f"burst {download_burst_mbytes} mbytes drop"
    )
    listed = _run(
        callback,
        [nft, f"list table inet {table}"],
        allow_failure=True,
    )
    if listed.returncode == 0:
        lines = [
            line.strip()
            for line in listed.stdout.splitlines()
            if line.strip()
        ]
        if upload_rule in lines and download_rule in lines:
            return {
                "table": table,
                "container_ip": str(address),
                "upload_mbps": int(upload_mbps),
                "download_mbps": int(download_mbps),
                "changed": False,
            }
        _run(callback, [nft, f"delete table inet {table}"])
    _run(callback, [nft, f"add table inet {table}"])
    _run(
        callback,
        [
            nft,
            f"add chain inet {table} forward "
            "{ type filter hook forward priority -15; policy accept; }",
        ],
    )
    _run(callback, [nft, f"add rule inet {table} forward {upload_rule}"])
    _run(callback, [nft, f"add rule inet {table} forward {download_rule}"])
    return {
        "table": table,
        "container_ip": str(address),
        "upload_mbps": int(upload_mbps),
        "download_mbps": int(download_mbps),
        "changed": True,
    }


def remove_instance_rate_limit(
    nft: str,
    allocation_id: str,
    callback: Callable[[list[str]], Any] | None = None,
) -> bool:
    if callback is None:
        from .common import run

        callback = lambda args: run(args, timeout=30)  # noqa: E731
    table = instance_rate_table(allocation_id)
    result = _run(
        callback,
        [nft, f"delete table inet {table}"],
        allow_failure=True,
    )
    return result.returncode == 0
