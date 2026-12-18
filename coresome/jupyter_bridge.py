"""Bridge one SSH exec channel to the container's loopback JupyterLab.

The gateway authenticates the browser and verifies the browser Origin. This
helper then normalizes the upstream HTTP or WebSocket handshake and injects
JupyterLab's per-instance token inside the workload. A reusable Jupyter token
never enters a browser URL, gateway response, or server access log.
"""

from __future__ import annotations

import os
import selectors
import socket
import sys
from pathlib import Path


MAX_HEADER_BYTES = 65_536
UPSTREAM_HOST = "127.0.0.1"
UPSTREAM_PORT = 8888
TOKEN_PATH = Path("/run/coresome/jupyter-token")
STRIPPED_HEADERS = {
    "authorization",
    "proxy-authorization",
    "proxy-connection",
    "x-coresome-access",
    "x-coresome-session",
    "x-coresome-csrf",
}


class BridgeError(RuntimeError):
    pass


def _read_headers(source: int) -> tuple[bytes, bytes]:
    data = bytearray()
    while b"\r\n\r\n" not in data:
        chunk = os.read(source, 4096)
        if not chunk:
            raise BridgeError("connection closed before request headers")
        data.extend(chunk)
        if len(data) > MAX_HEADER_BYTES:
            raise BridgeError("request headers are too large")
    marker = data.index(b"\r\n\r\n") + 4
    return bytes(data[:marker]), bytes(data[marker:])


def _filter_cookies(value: str) -> str:
    kept: list[str] = []
    for item in value.split(";"):
        name = item.strip().split("=", 1)[0]
        if not name or name.startswith("coresome_"):
            continue
        kept.append(item.strip())
    return "; ".join(kept)


def _prepare_headers(raw: bytes, token: str) -> bytes:
    lines = raw.split(b"\r\n")
    if not lines or not lines[0]:
        raise BridgeError("missing HTTP request line")
    request_line = lines[0]
    if len(request_line) > 8192:
        raise BridgeError("request line is too long")
    request_parts = request_line.split(b" ")
    if len(request_parts) != 3 or request_parts[2] not in {b"HTTP/1.1", b"HTTP/1.0"}:
        raise BridgeError("invalid HTTP request line")
    output = [request_line]
    upgrade_requested = False
    for line in lines[1:]:
        if not line:
            continue
        if b":" not in line:
            raise BridgeError("invalid HTTP header")
        raw_name, raw_value = line.split(b":", 1)
        try:
            name = raw_name.decode("ascii").strip()
            value = raw_value.decode("latin-1").strip()
        except UnicodeDecodeError as error:
            raise BridgeError("invalid HTTP header") from error
        lower = name.casefold()
        if lower in STRIPPED_HEADERS or lower.startswith("x-coresome-"):
            continue
        if lower == "host":
            output.append(f"Host: {UPSTREAM_HOST}:{UPSTREAM_PORT}".encode("ascii"))
            continue
        if lower in {"origin", "referer"}:
            output.append(
                f"Origin: http://{UPSTREAM_HOST}:{UPSTREAM_PORT}".encode(
                    "ascii"
                )
            )
            continue
        if lower == "cookie":
            filtered = _filter_cookies(value)
            if filtered:
                output.append(
                    ("Cookie: " + filtered).encode("latin-1")
                )
            continue
        if lower in {"connection", "upgrade", "sec-websocket-key", "sec-websocket-version", "sec-websocket-protocol", "sec-websocket-extensions"}:
            if lower in {"connection", "upgrade"} and "upgrade" in value.casefold():
                upgrade_requested = True
            output.append(f"{name}: {value}".encode("latin-1"))
            continue
        output.append(f"{name}: {value}".encode("latin-1"))
    output.append(f"Authorization: token {token}".encode("ascii"))
    if not upgrade_requested:
        output.append(b"Connection: close")
    return b"\r\n".join(output) + b"\r\n\r\n"


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        view = view[written:]


def _proxy(sock: socket.socket) -> None:
    try:
        os.set_blocking(0, False)
    except OSError:
        pass
    sock.setblocking(False)
    selector = selectors.DefaultSelector()
    selector.register(0, selectors.EVENT_READ, "stdin")
    selector.register(1, selectors.EVENT_WRITE, "stdout")
    selector.register(sock.fileno(), selectors.EVENT_READ, "upstream")
    pending_in = bytearray()
    pending_out = bytearray()
    stdin_open = True
    upstream_open = True
    stdout_open = True
    while stdin_open or upstream_open or pending_in or pending_out:
        stdin_mask = (
            selectors.EVENT_READ
            if stdin_open and len(pending_in) < 262_144
            else 0
        )
        stdout_mask = (
            selectors.EVENT_WRITE
            if stdout_open and pending_out
            else 0
        )
        upstream_mask = 0
        if pending_in and upstream_open:
            upstream_mask |= selectors.EVENT_WRITE
        if upstream_open and len(pending_out) < 262_144:
            upstream_mask |= selectors.EVENT_READ
        if not stdin_mask and not stdout_mask and not upstream_mask:
            break
        selector.modify(0, stdin_mask, "stdin")
        selector.modify(1, stdout_mask, "stdout")
        selector.modify(sock.fileno(), upstream_mask, "upstream")
        ready = selector.select(timeout=1.0)
        for key, mask in ready:
            if key.data == "stdin" and mask & selectors.EVENT_READ:
                try:
                    chunk = os.read(0, 65_536)
                except BlockingIOError:
                    continue
                if not chunk:
                    stdin_open = False
                    try:
                        sock.shutdown(socket.SHUT_WR)
                    except OSError:
                        pass
                else:
                    pending_in.extend(chunk)
            elif key.data == "stdout" and mask & selectors.EVENT_WRITE:
                try:
                    written = os.write(1, pending_out)
                except BlockingIOError:
                    continue
                except OSError:
                    stdout_open = False
                    break
                del pending_out[:written]
            elif key.data == "upstream" and mask & selectors.EVENT_READ:
                try:
                    chunk = sock.recv(65_536)
                except BlockingIOError:
                    continue
                if not chunk:
                    upstream_open = False
                else:
                    pending_out.extend(chunk)
            elif key.data == "upstream" and mask & selectors.EVENT_WRITE:
                try:
                    sent = sock.send(pending_in)
                except BlockingIOError:
                    continue
                except OSError:
                    stdin_open = False
                    pending_in.clear()
                    continue
                del pending_in[:sent]
        if not stdout_open:
            break
        if not upstream_open and not pending_out:
            break
    selector.close()


def main() -> int:
    try:
        token = TOKEN_PATH.read_text(encoding="utf-8").strip()
        if len(token) < 32:
            raise BridgeError("Jupyter access token is unavailable")
        raw_headers, leftover = _read_headers(0)
        headers = _prepare_headers(raw_headers, token)
        sock = socket.create_connection(
            (UPSTREAM_HOST, UPSTREAM_PORT), timeout=10
        )
        sock.settimeout(None)
        sock.sendall(headers + leftover)
        _proxy(sock)
        sock.close()
        return 0
    except Exception:
        # Do not print tokens, headers, or customer request data.
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
