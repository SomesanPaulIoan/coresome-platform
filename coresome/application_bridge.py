"""Bridge a gateway SSH channel to the loopback application API.

The gateway authenticates the customer and strips its own cookies and
credentials before invoking this helper. The bridge only connects to the
fixed loopback application service at port 8899.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
from http.client import HTTPConnection
from pathlib import Path


MAX_HEADER_BYTES = 65_536
UPSTREAM_HOST = "127.0.0.1"
UPSTREAM_PORT = 8899
INFERENCE_TOKEN_PATH = Path("/run/coresome/inference-token")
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
    kept = []
    for item in value.split(";"):
        name = item.strip().split("=", 1)[0]
        if not name or name.startswith("coresome_"):
            continue
        kept.append(item.strip())
    return "; ".join(kept)


def _prepare_headers(raw: bytes) -> bytes:
    lines = raw.split(b"\r\n")
    if not lines or not lines[0]:
        raise BridgeError("missing HTTP request line")
    request_parts = lines[0].split(b" ")
    if len(request_parts) != 3 or request_parts[2] not in {b"HTTP/1.1", b"HTTP/1.0"}:
        raise BridgeError("invalid HTTP request line")
    output = [lines[0]]
    upgrade = False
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
            output.append(f"Origin: http://{UPSTREAM_HOST}:{UPSTREAM_PORT}".encode("ascii"))
            continue
        if lower == "cookie":
            filtered = _filter_cookies(value)
            if filtered:
                output.append(("Cookie: " + filtered).encode("latin-1"))
            continue
        if lower in {
            "connection",
            "upgrade",
            "sec-websocket-key",
            "sec-websocket-version",
            "sec-websocket-protocol",
            "sec-websocket-extensions",
        }:
            if lower in {"connection", "upgrade"} and "upgrade" in value.casefold():
                upgrade = True
            if lower != "connection":
                output.append(f"{name}: {value}".encode("latin-1"))
            continue
        output.append(f"{name}: {value}".encode("latin-1"))
    if INFERENCE_TOKEN_PATH.is_file():
        route = (request_parts[0], request_parts[1])
        if route not in {(b"GET", b"/v1/models"), (b"POST", b"/v1/chat/completions")} or upgrade:
            raise BridgeError("unsupported inference route")
        output.append(b"Authorization: Bearer " + _inference_token())
    output.append(b"Connection: Upgrade" if upgrade else b"Connection: close")
    return b"\r\n".join(output) + b"\r\n\r\n"


def _write_all(fd: int, data: bytes) -> None:
    view = memoryview(data)
    while view:
        written = os.write(fd, view)
        view = view[written:]


def _proxy(sock: socket.socket, *, close_on_eof: bool = False) -> None:
    def upstream_to_gateway() -> None:
        try:
            while True:
                chunk = sock.recv(65_536)
                if not chunk:
                    break
                _write_all(1, chunk)
        except OSError:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    reader = threading.Thread(target=upstream_to_gateway, daemon=True)
    reader.start()
    try:
        while True:
            chunk = os.read(0, 65_536)
            if not chunk:
                break
            sock.sendall(chunk)
    except OSError:
        pass
    if close_on_eof and reader.is_alive():
        try:
            sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
    reader.join()


def _inference_token() -> bytes:
    token = INFERENCE_TOKEN_PATH.read_bytes()
    if len(token) != 43 or not all(char in b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for char in token):
        raise BridgeError("invalid inference authentication material")
    return token


def _inference_ready() -> int:
    connection = HTTPConnection(UPSTREAM_HOST, UPSTREAM_PORT, timeout=3)
    try:
        config = json.loads(INFERENCE_TOKEN_PATH.with_name("application.json").read_bytes())
        connection.request("GET", "/v1/models", headers={"Authorization": f"Bearer {_inference_token().decode()}"})
        with connection.getresponse() as response:
            if response.status != 200:
                return 1
            payload = json.loads(response.read(32768))
            if [model["id"] for model in payload["data"]] != [config["model"]]:
                return 1
        print(json.dumps({"kind": "inference", "upstream_healthy": True}))
        return 0
    except Exception:
        return 1
    finally:
        connection.close()


def main() -> int:
    if sys.argv[1:] == ["--inference-ready"]:
        return _inference_ready()
    try:
        raw, leftover = _read_headers(0)
        headers = _prepare_headers(raw)
        sock = socket.create_connection((UPSTREAM_HOST, UPSTREAM_PORT), timeout=10)
        sock.settimeout(None)
        sock.sendall(headers + leftover)
        _proxy(sock, close_on_eof=INFERENCE_TOKEN_PATH.is_file())
        sock.close()
        return 0
    except Exception:
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
