#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import socket
import ssl
import sys
import time
import urllib.request
from pathlib import Path


PUBLIC_IP = "31.97.46.227"
PUBLIC_PORT = 8443
JUPYTER_HOST = "srv1988733.hstgr.cloud"
JUPYTER_PORT = 9445
MIN_CERT_REMAINING_S = 24 * 60 * 60
STATE_PATH = Path(
    os.environ.get(
        "CORESOME_PUBLIC_MONITOR_STATE",
        "/var/lib/coresome-public-monitor/state.json",
    )
)


def certificate_expiry(
    host: str, port: int, *, address: str | None = None
) -> tuple[float, str]:
    context = ssl.create_default_context()
    with socket.create_connection((address or host, port), timeout=10) as raw:
        with context.wrap_socket(raw, server_hostname=host) as tls:
            certificate = tls.getpeercert()
    if not certificate:
        raise RuntimeError("peer certificate is unavailable")
    expires_at = float(ssl.cert_time_to_seconds(certificate["notAfter"]))
    remaining = expires_at - time.time()
    if remaining < MIN_CERT_REMAINING_S:
        raise RuntimeError(
            f"certificate for {host} expires in {remaining / 3600:.1f} hours"
        )
    return expires_at, str(certificate["notAfter"])


def https_status(url: str) -> int:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "CoresomePublicMonitor/1"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        response.read(512)
        return int(response.status)


def jupyter_addresses() -> list[str]:
    addresses: list[str] = []
    for item in socket.getaddrinfo(
        JUPYTER_HOST,
        JUPYTER_PORT,
        type=socket.SOCK_STREAM,
    ):
        address = str(item[4][0])
        if address not in addresses:
            addresses.append(address)
    return sorted(addresses)


def main() -> int:
    state: dict[str, object] = {
        "checked_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "ok": False,
    }
    try:
        dashboard_expiry, dashboard_text = certificate_expiry(
            PUBLIC_IP, PUBLIC_PORT
        )
        jupyter_ips = jupyter_addresses()
        if not jupyter_ips:
            raise RuntimeError("Jupyter public hostname has no address")
        for address in jupyter_ips:
            certificate_expiry(JUPYTER_HOST, JUPYTER_PORT, address=address)
        jupyter_expiry, jupyter_text = certificate_expiry(
            JUPYTER_HOST, JUPYTER_PORT, address=jupyter_ips[0]
        )
        dashboard_status = https_status(
            f"https://{PUBLIC_IP}:{PUBLIC_PORT}/healthz"
        )
        jupyter_status = https_status(
            f"https://{JUPYTER_HOST}:{JUPYTER_PORT}/healthz"
        )
        zecela_status = https_status("https://zecelaexamene.ro/")
        if dashboard_status != 200 or jupyter_status != 200:
            raise RuntimeError("Coresome public health endpoint is not HTTP 200")
        if zecela_status != 200:
            raise RuntimeError("zecelaexamene.ro is not HTTP 200")
        state.update(
            {
                "ok": True,
                "dashboard": {
                    "url": f"https://{PUBLIC_IP}:{PUBLIC_PORT}",
                    "status": dashboard_status,
                    "certificate_not_after": dashboard_text,
                    "certificate_expires_epoch": dashboard_expiry,
                },
                "jupyter": {
                    "url": f"https://{JUPYTER_HOST}:{JUPYTER_PORT}",
                    "status": jupyter_status,
                    "certificate_not_after": jupyter_text,
                    "certificate_expires_epoch": jupyter_expiry,
                    "addresses": jupyter_ips,
                },
                "zecelaexamene": {"status": zecela_status},
            }
        )
    except Exception as error:
        state["error"] = str(error)
        print(json.dumps(state, sort_keys=True))
        STATE_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        STATE_PATH.write_text(
            json.dumps(state, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )
        return 1
    STATE_PATH.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    STATE_PATH.write_text(
        json.dumps(state, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(state, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
