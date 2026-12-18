from __future__ import annotations

import base64
import hashlib
import socket
import struct
import threading
from typing import Any, Iterable


class WebSocketError(RuntimeError):
    pass


def accept_key(value: str) -> str:
    guid = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
    digest = hashlib.sha1((value + guid).encode("ascii")).digest()
    return base64.b64encode(digest).decode("ascii")


def validate_upgrade(
    headers: Any,
    expected_origins: str | Iterable[str],
) -> str:
    if headers.get("Upgrade", "").casefold() != "websocket":
        raise WebSocketError("WebSocket Upgrade header is required")
    connection = {
        item.strip().casefold()
        for item in headers.get("Connection", "").split(",")
    }
    if "upgrade" not in connection:
        raise WebSocketError("WebSocket Connection header is invalid")
    if headers.get("Sec-WebSocket-Version", "") != "13":
        raise WebSocketError("WebSocket version 13 is required")
    if isinstance(expected_origins, str):
        allowed = {expected_origins.rstrip("/")}
    else:
        allowed = {str(item).rstrip("/") for item in expected_origins}
    if headers.get("Origin", "").rstrip("/") not in allowed:
        raise WebSocketError("WebSocket origin is not allowed")
    key = headers.get("Sec-WebSocket-Key", "").strip()
    try:
        decoded = base64.b64decode(key, validate=True)
    except ValueError as error:
        raise WebSocketError("WebSocket key is malformed") from error
    if len(decoded) != 16:
        raise WebSocketError("WebSocket key is invalid")
    # Extensions are optional offers. We do not echo them in the 101 response,
    # so the connection proceeds without per-message compression.
    return key


class WebSocketConnection:
    def __init__(self, sock: socket.socket, max_message_bytes: int) -> None:
        self.sock = sock
        self.max_message_bytes = max_message_bytes
        self._send_lock = threading.Lock()
        self._closed = False

    def send(self, opcode: int, payload: bytes) -> None:
        if opcode not in {0x1, 0x2, 0x8, 0x9, 0xA}:
            raise WebSocketError("unsupported WebSocket opcode")
        if len(payload) > self.max_message_bytes:
            raise WebSocketError("WebSocket message is too large")
        header = bytearray([0x80 | opcode])
        length = len(payload)
        if length < 126:
            header.append(length)
        elif length <= 0xFFFF:
            header.append(126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", length))
        with self._send_lock:
            if self._closed:
                raise WebSocketError("WebSocket is closed")
            self.sock.sendall(bytes(header) + payload)

    def send_text(self, value: str) -> None:
        self.send(0x1, value.encode("utf-8"))

    def send_binary(self, value: bytes) -> None:
        self.send(0x2, value)

    def close(self, code: int = 1000, reason: str = "") -> None:
        with self._send_lock:
            if self._closed:
                return
            self._closed = True
            try:
                payload = struct.pack("!H", code) + reason.encode("utf-8")[:123]
                self.sock.sendall(bytes([0x88, len(payload)]) + payload)
            except OSError:
                pass

    def force_close(self) -> None:
        with self._send_lock:
            self._closed = True
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        try:
            self.sock.close()
        except OSError:
            pass

    def _read_exact(self, count: int) -> bytes:
        chunks = bytearray()
        while len(chunks) < count:
            chunk = self.sock.recv(count - len(chunks))
            if not chunk:
                raise WebSocketError("connection closed")
            chunks.extend(chunk)
        return bytes(chunks)

    def _frame(self) -> tuple[bool, int, bytes]:
        first, second = self._read_exact(2)
        finished = bool(first & 0x80)
        if first & 0x70:
            raise WebSocketError("reserved WebSocket bits are set")
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        if not masked:
            raise WebSocketError("client WebSocket frames must be masked")
        length = second & 0x7F
        if length == 126:
            length = struct.unpack("!H", self._read_exact(2))[0]
        elif length == 127:
            length = struct.unpack("!Q", self._read_exact(8))[0]
        if length > self.max_message_bytes:
            raise WebSocketError("WebSocket frame is too large")
        mask = self._read_exact(4)
        payload = bytearray(self._read_exact(length))
        for index in range(length):
            payload[index] ^= mask[index % 4]
        return finished, opcode, bytes(payload)

    def receive(self) -> tuple[int, bytes] | None:
        message_opcode: int | None = None
        message = bytearray()
        while True:
            try:
                finished, opcode, payload = self._frame()
            except socket.timeout:
                return None
            except (OSError, WebSocketError):
                return None
            if opcode in {0x8, 0x9, 0xA}:
                if not finished or len(payload) > 125:
                    raise WebSocketError("invalid WebSocket control frame")
                if opcode == 0x8:
                    self.close()
                    return (-1, b"")
                if opcode == 0x9:
                    self.send(0xA, payload)
                continue
            if opcode in {0x1, 0x2}:
                if message_opcode is not None:
                    raise WebSocketError("nested WebSocket message")
                message_opcode = opcode
                message.extend(payload)
            elif opcode == 0x0:
                if message_opcode is None:
                    raise WebSocketError("unexpected WebSocket continuation")
                message.extend(payload)
            else:
                raise WebSocketError("unsupported WebSocket opcode")
            if len(message) > self.max_message_bytes:
                raise WebSocketError("WebSocket message is too large")
            if finished:
                return message_opcode, bytes(message)
