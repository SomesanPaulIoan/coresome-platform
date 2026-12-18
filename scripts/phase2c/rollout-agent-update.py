#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


def request(
    base_url: str,
    token: str,
    context: ssl.SSLContext,
    method: str,
    path: str,
    payload: dict | None = None,
) -> dict:
    data = None
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json",
    }
    if payload is not None:
        data = json.dumps(payload, sort_keys=True).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        base_url + path,
        data=data,
        headers=headers,
        method=method,
    )
    try:
        with urllib.request.urlopen(
            req, context=context, timeout=10
        ) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8", "replace")[:400]
        raise RuntimeError(f"HTTP {error.code}: {body}") from error


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--sha256", required=True)
    parser.add_argument(
        "--config", default="/etc/coresome/config.json"
    )
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()

    config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    token = Path(config["admin_token_file"]).read_text(
        encoding="utf-8"
    ).strip()
    context = ssl.create_default_context(
        cafile=config["pki"]["ca_cert"]
    )
    context.check_hostname = False
    base_url = f"https://{config['admin_bind']}:{config['admin_port']}"

    created = request(
        base_url,
        token,
        context,
        "POST",
        f"/api/v1/hosts/{urllib.parse.quote(args.host, safe='')}/update",
        {"version": args.version, "sha256": args.sha256},
    )
    command_id = str(created.get("command_id") or "")
    if not command_id:
        raise RuntimeError("controller returned no update command")
    deadline = time.monotonic() + args.timeout
    state = None
    while time.monotonic() < deadline:
        status = request(
            base_url,
            token,
            context,
            "GET",
            "/api/v1/commands/"
            + urllib.parse.quote(command_id, safe=""),
        )
        state = status.get("state")
        if state == "failed":
            raise RuntimeError(
                str(status.get("error") or "agent update failed")
            )
        if state == "completed":
            break
        time.sleep(1)
    if state != "completed":
        raise RuntimeError("agent update command timed out")

    deadline = time.monotonic() + args.timeout
    while time.monotonic() < deadline:
        overview = request(
            base_url, token, context, "GET", "/api/v1/overview"
        )
        host = next(
            (
                item
                for item in overview.get("hosts", [])
                if item.get("host_id") == args.host
            ),
            None,
        )
        if (
            host
            and host.get("agent_version") == args.version
            and host.get("status") == "ONLINE"
        ):
            print(
                f"AGENT_UPDATE_VERIFIED host={args.host} "
                f"version={args.version} status=ONLINE"
            )
            return 0
        time.sleep(1)
    raise RuntimeError("updated agent did not return ONLINE")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except RuntimeError as error:
        print(f"ERROR: {error}", file=sys.stderr)
        raise SystemExit(1)
