from __future__ import annotations

import json
import ipaddress
import logging
import os
import shutil
import subprocess
import tempfile
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .clients import AccessEndpoint, ControlPlaneAccessClient, ServiceClientError


LOG = logging.getLogger("coresome.gateway.ssh")


class SshTransportError(RuntimeError):
    pass


def ssh_environment() -> dict[str, str]:
    # OpenSSH runs ProxyCommand through the account shell. The gateway service
    # intentionally has /usr/sbin/nologin as its login shell.
    return {**os.environ, "SHELL": "/bin/sh"}


@dataclass
class SshLease:
    browser_session_id: str
    tool: str
    endpoint: AccessEndpoint
    directory: Path
    private_key_path: Path
    known_hosts_path: Path
    control_socket: Path
    socks5_proxy: str | None = None
    master: subprocess.Popen[bytes] | None = None
    created_at: float = field(default_factory=time.time)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def usable(self) -> bool:
        return (
            self.endpoint.expires_at > time.time() + 90
            and self.directory.is_dir()
            and self.private_key_path.is_file()
            and self.known_hosts_path.is_file()
        )

    def ssh_options(self) -> list[str]:
        options = [
            "-i",
            str(self.private_key_path),
            "-p",
            str(self.endpoint.ssh_port),
            "-o",
            "BatchMode=yes",
            "-o",
            "IdentitiesOnly=yes",
            "-o",
            "PreferredAuthentications=publickey",
            "-o",
            "PasswordAuthentication=no",
            "-o",
            "KbdInteractiveAuthentication=no",
            "-o",
            "ClearAllForwardings=yes",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"UserKnownHostsFile={self.known_hosts_path}",
            "-o",
            "GlobalKnownHostsFile=/dev/null",
            "-o",
            "ConnectTimeout=8",
            "-o",
            "ServerAliveInterval=15",
            "-o",
            "ServerAliveCountMax=4",
            "-o",
            "LogLevel=ERROR",
        ]
        if self.socks5_proxy:
            options.extend(
                [
                    "-o",
                    (
                        "ProxyCommand=/usr/bin/nc -X 5 -x "
                        f"{self.socks5_proxy} %h %p"
                    ),
                ]
            )
        return options

    def master_alive(self) -> bool:
        return bool(
            self.master
            and self.master.poll() is None
            and self.control_socket.exists()
        )

    def command_argv(
        self, *, allocate_pty: bool = False
    ) -> list[str]:
        remote: list[str] = []
        if not allocate_pty:
            if self.tool == "files":
                remote = [
                    "/usr/bin/python3 -I /run/coresome/workspace_bridge.py serve"
                ]
            elif self.tool == "jupyter":
                remote = [
                    "/usr/bin/python3 -I /run/coresome/jupyter_bridge.py"
                ]
            elif self.tool == "application":
                remote = [
                    "/usr/bin/python3 -I /run/coresome/application_bridge.py"
                ]
        if allocate_pty:
            return [
                "/usr/bin/ssh",
                *self.ssh_options(),
                "-tt",
                f"root@{self.endpoint.ssh_host}",
            ]
        if self.tool not in {"jupyter", "application"} and self.master_alive():
            return [
                "/usr/bin/ssh",
                "-S",
                str(self.control_socket),
                "-T",
                f"root@{self.endpoint.ssh_host}",
                *remote,
            ]
        return [
            "/usr/bin/ssh",
            *self.ssh_options(),
            "-T",
            f"root@{self.endpoint.ssh_host}",
            *remote,
        ]

    def close(self) -> None:
        with self.lock:
            if self.master and self.master.poll() is None:
                self.master.terminate()
                try:
                    self.master.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    self.master.kill()
                    self.master.wait(timeout=2)
            self.master = None
            if self.control_socket.exists():
                self.control_socket.unlink(missing_ok=True)
            if self.directory.exists():
                shutil.rmtree(self.directory, ignore_errors=True)


class LeaseManager:
    def __init__(
        self,
        *,
        access_client: ControlPlaneAccessClient,
        runtime_dir: str,
        connect_timeout_s: float = 8,
        socks5_proxy: str | None = None,
    ) -> None:
        self.access_client = access_client
        self.runtime_dir = Path(runtime_dir)
        self.runtime_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.connect_timeout_s = float(connect_timeout_s)
        if socks5_proxy:
            try:
                proxy_host, proxy_port_text = socks5_proxy.rsplit(":", 1)
                proxy_port = int(proxy_port_text)
                if not ipaddress.ip_address(proxy_host).is_loopback:
                    raise ValueError("SOCKS5 proxy must be loopback")
                if not (1024 <= proxy_port <= 65_535):
                    raise ValueError("SOCKS5 proxy port is invalid")
            except ValueError as error:
                raise RuntimeError(
                    "gateway SSH SOCKS5 proxy configuration is invalid"
                ) from error
            socks5_proxy = f"{proxy_host}:{proxy_port}"
        self.socks5_proxy = socks5_proxy
        self._lock = threading.RLock()
        self._leases: dict[str, SshLease] = {}

    @staticmethod
    def _write_private(path: Path, value: bytes) -> None:
        fd = os.open(
            path,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC,
            0o600,
        )
        try:
            view = memoryview(value)
            while view:
                written = os.write(fd, view)
                view = view[written:]
            os.fsync(fd)
        finally:
            os.close(fd)

    def _known_hosts(
        self, endpoint: AccessEndpoint
    ) -> str:
        host = (
            endpoint.ssh_host
            if endpoint.ssh_port == 22
            else f"[{endpoint.ssh_host}]:{endpoint.ssh_port}"
        )
        return f"{host} {endpoint.host_public_key}\n"

    def _start_master(self, lease: SshLease) -> None:
        args = [
            "/usr/bin/ssh",
            "-M",
            "-S",
            str(lease.control_socket),
            "-N",
            *lease.ssh_options(),
            f"root@{lease.endpoint.ssh_host}",
        ]
        lease.master = subprocess.Popen(
            args,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            env=ssh_environment(),
        )
        deadline = time.monotonic() + self.connect_timeout_s
        while time.monotonic() < deadline:
            if lease.master.poll() is not None:
                lease.master = None
                return
            if lease.control_socket.exists():
                return
            time.sleep(0.05)
        lease.master.terminate()
        lease.master.wait(timeout=2)
        lease.master = None
        lease.control_socket.unlink(missing_ok=True)

    def acquire(
        self, browser_session_id: str, instance_id: str, tool: str, *, ttl_s: int | None = None
    ) -> SshLease:
        with self._lock:
            existing = self._leases.get(browser_session_id)
            if existing and existing.tool == tool and existing.usable():
                return existing
            if existing:
                self._drop_locked(browser_session_id)
        endpoint = (
            self.access_client.prepare(instance_id, tool, ttl_s=ttl_s)
            if ttl_s is not None else self.access_client.prepare(instance_id, tool)
        )
        directory = Path(
            tempfile.mkdtemp(
                prefix="lease-", dir=self.runtime_dir
            )
        )
        os.chmod(directory, 0o700)
        private_key = directory / "access_ed25519"
        known_hosts = directory / "known_hosts"
        socket_path = directory / "control"
        self._write_private(private_key, endpoint.private_key)
        self._write_private(
            known_hosts,
            self._known_hosts(endpoint).encode("utf-8"),
        )
        lease = SshLease(
            browser_session_id=browser_session_id,
            tool=tool,
            endpoint=endpoint,
            directory=directory,
            private_key_path=private_key,
            known_hosts_path=known_hosts,
            control_socket=socket_path,
            socks5_proxy=self.socks5_proxy,
        )
        if lease.tool not in {"jupyter", "application"}:
            self._start_master(lease)
        with self._lock:
            previous = self._leases.get(browser_session_id)
            if previous is not None:
                self._drop_locked(browser_session_id, revoke=False)
            self._leases[browser_session_id] = lease
        return lease

    def _drop_locked(
        self, browser_session_id: str, *, revoke: bool = True
    ) -> None:
        lease = self._leases.pop(browser_session_id, None)
        if lease is None:
            return
        lease.close()
        if revoke:
            self.access_client.revoke(lease.endpoint.access_id)

    def release(
        self, browser_session_id: str, *, revoke: bool = True, expected: SshLease | None = None
    ) -> None:
        with self._lock:
            if expected is not None and self._leases.get(browser_session_id) is not expected:
                return
            self._drop_locked(
                browser_session_id, revoke=revoke
            )

    def release_many(
        self, session_ids: list[str], *, revoke: bool = True
    ) -> None:
        with self._lock:
            targets = set(session_ids)
            matching = [
                key
                for key in self._leases
                if key in targets
                or any(key.startswith(target + ":") for target in targets)
            ]
            for session_id in matching:
                self._drop_locked(session_id, revoke=revoke)

    def prune_expired(self, prefix: str) -> None:
        with self._lock:
            expired = [
                key for key, lease in self._leases.items()
                if key.startswith(prefix) and lease.endpoint.expires_at <= time.time()
            ]
            for key in expired:
                self._drop_locked(key, revoke=False)

    def close_all(self) -> None:
        with self._lock:
            for session_id in list(self._leases):
                self._drop_locked(session_id)


def spawn_workspace_command(
    lease: SshLease,
    request: dict[str, Any],
    *,
    body: bytes | None = None,
    timeout: float = 30,
    on_process=None,
) -> tuple[dict[str, Any], subprocess.Popen[bytes]]:
    """Run one bounded workspace bridge operation over the forced SSH command."""
    process = subprocess.Popen(
        lease.command_argv(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        close_fds=True,
        env=ssh_environment(),
    )
    assert process.stdin is not None
    assert process.stdout is not None
    assert process.stderr is not None
    if on_process is not None:
        on_process(process)
    payload = (
        json.dumps(request, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        )
        + b"\n"
        + (body or b"")
    )
    try:
        stdout, stderr = process.communicate(
            payload, timeout=timeout
        )
    except subprocess.TimeoutExpired as error:
        process.kill()
        process.wait(timeout=2)
        raise SshTransportError("workspace operation timed out") from error
    except OSError as error:
        process.kill()
        raise SshTransportError(
            "workspace SSH transport failed"
        ) from error
    if process.returncode != 0 and not stdout:
        raise SshTransportError("workspace SSH command failed")
    line = stdout.split(b"\n", 1)[0]
    try:
        value = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise SshTransportError(
            "workspace bridge returned an invalid response"
        ) from error
    if not isinstance(value, dict):
        raise SshTransportError("workspace bridge response is invalid")
    if not value.get("ok"):
        raise SshTransportError(
            str(value.get("message") or "workspace operation failed")
        )
    return value, process


def start_download(
    lease: SshLease, request: dict[str, Any]
) -> tuple[dict[str, Any], subprocess.Popen[bytes]]:
    process = subprocess.Popen(
        lease.command_argv(),
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        close_fds=True,
        env=ssh_environment(),
    )
    assert process.stdin is not None
    assert process.stdout is not None
    process.stdin.write(
        json.dumps(request, separators=(",", ":"), sort_keys=True).encode(
            "utf-8"
        )
        + b"\n"
    )
    process.stdin.close()
    line = process.stdout.readline(65_537)
    if not line or len(line) > 65_536:
        process.kill()
        raise SshTransportError("workspace bridge did not return a header")
    try:
        value = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        process.kill()
        raise SshTransportError(
            "workspace bridge returned an invalid header"
        ) from error
    if not isinstance(value, dict) or not value.get("ok"):
        process.kill()
        raise SshTransportError(
            str(
                (value.get("message") if isinstance(value, dict) else None)
                or "download could not start"
            )
        )
    return value, process
