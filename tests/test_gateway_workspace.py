from __future__ import annotations

import base64
import io
import json
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from gateway.config import load_config
from gateway.server import (
    GatewayHTTPServer,
    GatewayRuntime,
    Handler,
    ServiceClientError,
    _dos_datetime,
    _zip_central_header,
    _zip_data_descriptor,
    _zip_end_record,
    _zip_local_header,
)
from gateway.ssh import SshLease, ssh_environment
from gateway.clients import AccessEndpoint
from gateway.store import GatewayStore
from gateway.websocket import (
    WebSocketConnection,
    accept_key,
    validate_upgrade,
)
from coresome import jupyter_bridge


ROOT = Path(__file__).resolve().parents[1]


class FakeRuntime:
    def __init__(self) -> None:
        self.storyboard_slots = threading.BoundedSemaphore(2)
        self.active = True
        self.disconnected: list[list[str]] = []
        self.rate = True

    def authorize(self, session: dict) -> dict:
        return {"active": self.active}

    def disconnect(self, ids: list[str]) -> None:
        self.disconnected.append(list(ids))

    def rate_allowed(self, _session_id: str, _bucket: str) -> bool:
        return self.rate

    def register_closer(self, **_kwargs: object) -> None:
        return None

    def unregister_closer(self, **_kwargs: object) -> None:
        return None


class FakeLeases:
    def acquire(self, _session_id: str, _instance_id: str, _tool: str) -> object:
        return object()

    def release(self, _session_id: str, **_kwargs: object) -> None:
        return None


class GatewayStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.store = GatewayStore(
            str(Path(self.temporary.name) / "gateway.db"),
            str(ROOT / "gateway" / "migrations"),
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _payload(self, *, tool: str = "terminal") -> dict:
        return {
            "authorization_id": "auth-test",
            "user_id": "usr-test",
            "session_hash": "session-hash",
            "deployment_id": "dep-test",
            "infra_instance_id": "inst-test",
            "workspace_path_id": "a" * 32,
            "tool": tool,
            "expires_at": time.time() + 3600,
        }

    def test_one_time_grant_replay_and_scope_revocation(self) -> None:
        payload = self._payload()
        code, grant = self.store.create_grant(
            payload,
            origin_role="workspace",
            connect_ttl_s=60,
        )
        self.assertEqual(grant["session_expires_at"], payload["expires_at"])
        with self.assertRaises(LookupError):
            self.store.consume_grant(
                code,
                origin_role="jupyter",
                session_max_s=28_800,
            )
        session = self.store.consume_grant(
            code,
            origin_role="workspace",
            session_max_s=28_800,
        )
        with self.assertRaisesRegex(LookupError, "replayed"):
            self.store.consume_grant(
                code,
                origin_role="workspace",
                session_max_s=28_800,
            )
        self.assertIsNotNone(
            self.store.authenticate_session(session["browser_token"])
        )
        revoked = self.store.revoke_scope(
            deployment_id="dep-test", reason="logout"
        )
        self.assertEqual(revoked, [session["id"]])
        self.assertIsNone(
            self.store.authenticate_session(session["browser_token"])
        )

    def test_application_grant_preserves_kind_on_the_isolated_origin(self) -> None:
        payload = self._payload(tool="jupyter")
        payload["application_kind"] = "comfyui"
        code, _grant = self.store.create_grant(
            payload,
            origin_role="jupyter",
            connect_ttl_s=60,
        )
        session = self.store.consume_grant(
            code,
            origin_role="jupyter",
            session_max_s=28_800,
        )
        self.assertEqual(session["application_kind"], "comfyui")
        stored = self.store.authenticate_session(session["browser_token"])
        self.assertEqual(stored["application_kind"], "comfyui")


class GatewayApplicationProxyTests(unittest.TestCase):
    def test_application_theme_prepaint_is_external_for_strict_csp(self) -> None:
        html = (ROOT / "gateway/static/application.html").read_text(
            encoding="utf-8"
        )
        self.assertIn(
            '<script src="application-theme-init.js"></script>', html
        )
        self.assertNotIn("localStorage.getItem", html)
        self.assertNotIn(">Theme</button>", html)
        self.assertIn('id="theme-toggle"', html)
        self.assertIn("<svg", html)
        self.assertIn('id="theme-favicon"', html)
        self.assertIn("brand/coresome-horizontal-dark.svg", html)
        self.assertNotIn("Coresome.ai", html)
        script = (
            ROOT / "gateway/static/application-theme-init.js"
        ).read_text(encoding="utf-8")
        self.assertIn("document.documentElement.dataset.theme", script)
        self.assertNotIn("system", script)
        self.assertNotIn("prefers-color-scheme", script)
        application = (
            ROOT / "gateway/static/application.js"
        ).read_text(encoding="utf-8")
        self.assertIn('image.addEventListener("error"', application)
        self.assertIn("previewAttempts >= 2", application)
        self.assertIn("themeIcon(theme)", application)
        self.assertNotIn('=== "System"', application)
        self.assertNotIn('["system", "light", "dark"]', application)
        connect = (ROOT / "gateway/static/connect.html").read_text(
            encoding="utf-8"
        )
        self.assertIn("/static-brand/coresome-eu-horizontal-dark.svg", connect)
        self.assertIn("/static-brand/favicon-dark.svg", connect)
        self.assertNotIn("Coresome.ai", connect)
        for asset in (
            "coresome-eu-horizontal-dark.svg",
            "coresome-eu-horizontal-light.svg",
            "coresome-horizontal-dark.svg",
            "coresome-horizontal-light.svg",
            "coresome-symbol-dark.svg",
            "coresome-symbol-light.svg",
            "favicon-dark.svg",
            "favicon-light.svg",
        ):
            self.assertTrue((ROOT / "gateway/static/brand" / asset).is_file())

    def test_proxy_strips_credentials_and_rejects_traversal(self) -> None:
        headers = Message()
        headers["Host"] = "public.example"
        headers["Cookie"] = "coresome_session=secret; app=value"
        headers["Authorization"] = "Bearer secret"
        headers["X-Coresome-CSRF"] = "secret"
        headers["Origin"] = "https://public.example"
        headers["Referer"] = "https://public.example/dashboard"
        headers["Range"] = "bytes=0-99"
        handler = SimpleNamespace(command="GET", headers=headers)
        session = {
            "workspace_path_id": "a" * 32,
            "infra_instance_id": "inst-1",
        }
        request = Handler._application_request_bytes(
            handler,
            session,
            urllib.parse.urlsplit(
                f"/workspace/{'a' * 32}/proxy/api/output?filename=result.png&token=secret"
            ),
            upgrade=False,
            body=b"",
        )
        self.assertIn(
            b"GET /api/output?filename=result.png HTTP/1.1", request
        )
        self.assertIn(b"Host: 127.0.0.1:8899", request)
        self.assertIn(b"Origin: http://127.0.0.1:8899", request)
        self.assertIn(b"Range: bytes=0-99", request)
        self.assertNotIn(b"coresome_", request)
        self.assertNotIn(b"Authorization", request)
        self.assertNotIn(b"Referer", request)
        self.assertNotIn(b"token=secret", request)
        with self.assertRaises(ServiceClientError) as raised:
            Handler._application_request_bytes(
                handler,
                session,
                urllib.parse.urlsplit(
                    f"/workspace/{'a' * 32}/proxy/api/%2e%2e/secret"
                ),
                upgrade=False,
                body=b"",
            )
        self.assertEqual(raised.exception.status, 400)

    def test_application_file_paths_and_names_are_constrained(self) -> None:
        self.assertEqual(
            Handler._application_file_path("/ComfyUI/input/source image.png"),
            "/ComfyUI/input/source image.png",
        )
        self.assertEqual(
            Handler._application_file_path("/ComfyUI/output", allow_root=True),
            "/ComfyUI/output",
        )
        for invalid in (
            "/ComfyUI/output/../secret",
            "/workspace/projects/file.txt",
            "/ComfyUI/input/.coresome-transfers/part",
            "relative.png",
        ):
            with self.assertRaises(ServiceClientError):
                Handler._application_file_path(invalid)
        self.assertEqual(
            Handler._application_filename("../My Image (final).png"),
            "My Image _final_.png",
        )
        with self.assertRaises(ServiceClientError):
            Handler._application_filename("\n")
        self.assertEqual(
            Handler._application_file_path("/Training/input/customer.jsonl", application_kind="training"),
            "/Training/input/customer.jsonl",
        )
        for path in ("/Training/runs/result.safetensors", "/ComfyUI/input/image.png", "/Training/input/../result"):
            with self.assertRaises(ServiceClientError):
                Handler._application_file_path(path, application_kind="training")

    def test_streaming_zip_records_round_trip(self) -> None:
        payload = b"real generated image bytes"
        name = b"result.png"
        dos_time, dos_date = _dos_datetime(1_700_000_000)
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        offset = len(_zip_local_header(name, dos_time, dos_date))
        output = io.BytesIO()
        output.write(_zip_local_header(name, dos_time, dos_date))
        output.write(payload)
        output.write(_zip_data_descriptor(crc, len(payload)))
        central_offset = output.tell()
        output.write(
            _zip_central_header(
                name, dos_time, dos_date, crc, len(payload), 0
            )
        )
        output.write(
            _zip_end_record(
                1,
                output.tell() - central_offset,
                central_offset,
            )
        )
        with zipfile.ZipFile(io.BytesIO(output.getvalue())) as archive:
            self.assertEqual(archive.namelist(), ["result.png"])
            self.assertEqual(archive.read("result.png"), payload)
            self.assertIsNone(archive.testzip())
        self.assertGreater(offset, 0)

    def test_archive_tokens_are_session_bound_and_consumed_once(self) -> None:
        runtime = GatewayRuntime(
            {"max_global_uploads": 1},
            mock.Mock(),
            mock.Mock(),
            mock.Mock(),
        )
        try:
            entries = [("/ComfyUI/output/result.png", "result.png", 12)]
            token, expires = runtime.issue_application_archive(
                "session-a", entries
            )
            self.assertGreater(expires, time.time())
            with self.assertRaises(ServiceClientError):
                runtime.consume_application_archive(token, "session-b")
            token, _expires = runtime.issue_application_archive(
                "session-a", entries
            )
            self.assertEqual(
                runtime.consume_application_archive(token, "session-a"),
                entries,
            )
            with self.assertRaises(ServiceClientError):
                runtime.consume_application_archive(token, "session-a")
        finally:
            runtime.close()

    def test_revocation_closes_prefixed_file_leases(self) -> None:
        runtime = GatewayRuntime(
            {"max_global_uploads": 1},
            mock.Mock(),
            mock.Mock(),
            mock.Mock(),
        )
        closed = []
        try:
            runtime.register_closer(
                session_id="session-a:application-files",
                closer=lambda: closed.append(True),
            )
            runtime.disconnect(["session-a"])
            self.assertEqual(closed, [True])
        finally:
            runtime.close()

    def test_application_csrf_uses_isolated_workspace_cookie_scope(self) -> None:
        session = {
            "deployment_id": "dep-app",
            "workspace_path_id": "b" * 32,
            "tool": "jupyter",
            "csrf_token": "csrf-token-value",
        }
        cookie_name = Handler._csrf_cookie_name(
            session["workspace_path_id"], "jupyter"
        )
        headers = Message()
        headers["Origin"] = "https://app-origin.example.test"
        headers["X-Coresome-CSRF"] = "csrf-token-value"
        handler = SimpleNamespace(
            headers=headers,
            allowed_origins={"https://app-origin.example.test"},
            _check_origin=lambda required=True: None,
            _cookies=lambda: {cookie_name: "csrf-token-value"},
            _csrf_cookie_name=Handler._csrf_cookie_name,
        )
        Handler._require_csrf(handler, session)

    def test_application_archive_streams_valid_multi_file_zip(self) -> None:
        class ArchiveRuntime:
            def __init__(self) -> None:
                self.closers = []
                self.upload_slots = 0

            def acquire_jupyter_http(self) -> bool:
                self.upload_slots += 1
                return True

            def release_jupyter_http(self) -> None:
                self.upload_slots -= 1

            def authorize(self, _session: dict) -> dict:
                return {"active": True}

            def register_closer(self, **value: object) -> None:
                self.closers.append(value)

            def unregister_closer(self, **value: object) -> None:
                self.closers = [
                    item for item in self.closers if item != value
                ]

        class FakeProcess:
            def __init__(self, payload: bytes) -> None:
                self.stdout = io.BytesIO(payload)
                self.returncode = 0

            def poll(self) -> int:
                return 0

            def wait(self, timeout: float | None = None) -> int:
                return 0

            def kill(self) -> None:
                return None

        files = {
            "/ComfyUI/output/one.png": b"first-image",
            "/ComfyUI/output/two.webm": b"second-video",
        }
        headers: list[tuple[str, str]] = []
        runtime = ArchiveRuntime()
        store = SimpleNamespace(audit=mock.Mock())
        handler = SimpleNamespace(
            runtime=runtime,
            leases=SimpleNamespace(acquire=lambda *args: object()),
            wfile=io.BytesIO(),
            send_response=lambda status: headers.append(("status", str(status))),
            send_header=lambda name, value: headers.append((name, value)),
            end_headers=lambda: None,
            _common_headers=lambda **_kwargs: None,
            _application_file_path=Handler._application_file_path,
            _ip_hash=lambda: "hash",
            store=store,
        )
        original = {
            "id": "session",
            "user_id": "user",
            "deployment_id": "dep",
        }
        transport = {
            "id": "session:application-files",
            "infra_instance_id": "inst",
        }

        def fake_download(_lease: object, request: dict) -> tuple[dict, FakeProcess]:
            payload = files[request["path"]]
            return {"size": len(payload), "length": len(payload)}, FakeProcess(payload)

        with mock.patch(
            "gateway.server.start_download", side_effect=fake_download
        ):
            Handler._stream_application_archive(
                handler,
                transport,
                original,
                [
                    ("/ComfyUI/output/one.png", "one.png", len(files["/ComfyUI/output/one.png"])),
                    ("/ComfyUI/output/two.webm", "two.webm", len(files["/ComfyUI/output/two.webm"])),
                ],
            )
        with zipfile.ZipFile(io.BytesIO(handler.wfile.getvalue())) as archive:
            self.assertEqual(archive.testzip(), None)
            self.assertEqual(archive.namelist(), ["one.png", "two.webm"])
            self.assertEqual(archive.read("one.png"), b"first-image")
            self.assertEqual(archive.read("two.webm"), b"second-video")
        self.assertIn(
            ("Content-Disposition", 'attachment; filename="coresome-files.zip"'),
            headers,
        )
        self.assertEqual(runtime.upload_slots, 0)
        store.audit.assert_called_once()


class GatewayHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        token_path = root / "service.token"
        token_path.write_text("s" * 48, encoding="utf-8")
        os.chmod(token_path, 0o600)
        static_root = root / "static"
        (static_root / "assets").mkdir(parents=True)
        (static_root / "assets" / "workspace.js").write_text(
            "console.log('workspace');",
            encoding="utf-8",
        )
        (static_root / "index.html").write_text(
            "<!doctype html><title>workspace</title>",
            encoding="utf-8",
        )
        self.config = {
            "database": str(root / "gateway.db"),
            "migrations_dir": str(ROOT / "gateway" / "migrations"),
            "static_dir": str(static_root),
            "service_token_file": str(token_path),
            "workspace_origin": "https://workspace.example.test",
            "jupyter_origin": "https://jupyter.example.test",
            "commercial_origin": "https://app.example.test",
            "cookie_secure": True,
            "connect_code_ttl_s": 60,
            "workspace_session_max_s": 28_800,
            "json_max_bytes": 262_144,
        }
        self.store = GatewayStore(
            self.config["database"], self.config["migrations_dir"]
        )
        self.runtime = FakeRuntime()
        self.server = GatewayHTTPServer(
            ("127.0.0.1", 0),
            "workspace",
            {
                "config": self.config,
                "store": self.store,
                "runtime": self.runtime,
                "leases": FakeLeases(),
                "service_token": "s" * 48,
            },
        )
        port = self.server.server_address[1]
        self.config["workspace_origin"] = f"http://127.0.0.1:{port}"
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.temporary.cleanup()

    def _post(
        self,
        path: str,
        payload: dict,
        *,
        token: str = "",
        origin: str = "",
    ) -> tuple[int, dict, object]:
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        if origin:
            headers["Origin"] = origin
        request = urllib.request.Request(
            f"{self.config['workspace_origin']}{path}",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return (
                    response.status,
                    json.loads(response.read()),
                    response.headers,
                )
        except urllib.error.HTTPError as error:
            return (
                error.code,
                json.loads(error.read()),
                error.headers,
            )

    def test_internal_grant_requires_service_token_and_is_single_use(self) -> None:
        payload = {
            "authorization_id": "auth-http",
            "user_id": "usr-http",
            "session_hash": "login-hash",
            "deployment_id": "dep-http",
            "infra_instance_id": "inst-http",
            "workspace_path_id": "b" * 32,
            "tool": "files",
            "expires_at": time.time() + 3600,
        }
        status, _body, _headers = self._post(
            "/internal/v1/grants", payload, token="wrong"
        )
        self.assertEqual(status, 403)
        status, grant, _headers = self._post(
            "/internal/v1/grants", payload, token="s" * 48
        )
        self.assertEqual(status, 201)
        code = grant["url"].split("#", 1)[1]
        status, _body, _headers = self._post(
            "/session/consume",
            {"code": code},
            origin="https://evil.example",
        )
        self.assertEqual(status, 403)
        status, session, headers = self._post(
            "/session/consume",
            {"code": code},
            origin=self.config["workspace_origin"],
        )
        self.assertEqual(status, 201)
        self.assertEqual(session["next"], "/w/dep-http/files")
        cookies = headers.get_all("Set-Cookie") or []
        self.assertTrue(any("HttpOnly" in value for value in cookies))
        self.assertTrue(any("SameSite=Strict" in value for value in cookies))
        status, _body, _headers = self._post(
            "/session/consume",
            {"code": code},
            origin=self.config["workspace_origin"],
        )
        self.assertEqual(status, 403)
        status, revoked, _headers = self._post(
            "/internal/v1/revoke-scope",
            {"deployment_id": "dep-http", "reason": "test_cleanup"},
            token="s" * 48,
        )
        self.assertEqual(status, 200)
        self.assertEqual(revoked["revoked_sessions"], 1)

    def test_unified_tool_frames_allow_only_configured_coresome_origins(self) -> None:
        public_origin = "https://31.97.46.227:8443"
        self.config["workspace_origins"] = [
            self.config["workspace_origin"],
            public_origin,
        ]
        with urllib.request.urlopen(
            f"{self.config['workspace_origin']}/connect", timeout=5
        ) as response:
            connect_headers = response.headers
        self.assertEqual(connect_headers.get("X-Frame-Options"), "SAMEORIGIN")
        connect_csp = connect_headers.get("Content-Security-Policy") or ""
        self.assertIn("frame-ancestors 'self' https://app.example.test", connect_csp)
        self.assertIn(public_origin, connect_csp)
        self.assertNotIn("evil.example", connect_csp)

        payload = {
            "authorization_id": "auth-frame",
            "user_id": "usr-frame",
            "session_hash": "login-frame",
            "deployment_id": "dep-frame",
            "infra_instance_id": "inst-frame",
            "workspace_path_id": "e" * 32,
            "tool": "terminal",
            "expires_at": time.time() + 3600,
            "grant_origin": public_origin,
        }
        status, grant, _headers = self._post(
            "/internal/v1/grants", payload, token="s" * 48
        )
        self.assertEqual(status, 201)
        code = grant["url"].split("#", 1)[1]
        status, _session, headers = self._post(
            "/session/consume",
            {"code": code},
            origin=public_origin,
        )
        self.assertEqual(status, 201)
        cookie = (headers.get_all("Set-Cookie") or [""])[0].split(";", 1)[0]
        request = urllib.request.Request(
            f"{self.config['workspace_origin']}/w/dep-frame/terminal",
            headers={"Cookie": cookie},
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get("X-Frame-Options"), "SAMEORIGIN")
            csp = response.headers.get("Content-Security-Policy") or ""
        self.assertIn("frame-ancestors 'self' https://app.example.test", csp)
        self.assertIn(public_origin, csp)

    def test_grant_origin_is_scoped_to_configured_public_origins(self) -> None:
        public_origin = "https://31.97.46.227:8443"
        self.config["workspace_origins"] = [
            self.config["workspace_origin"],
            public_origin,
        ]
        payload = {
            "authorization_id": "auth-public",
            "user_id": "usr-public",
            "session_hash": "login-public",
            "deployment_id": "dep-public",
            "infra_instance_id": "inst-public",
            "workspace_path_id": "d" * 32,
            "tool": "files",
            "grant_origin": public_origin,
            "expires_at": time.time() + 3600,
        }
        status, grant, _headers = self._post(
            "/internal/v1/grants", payload, token="s" * 48
        )
        self.assertEqual(status, 201)
        self.assertTrue(grant["url"].startswith(f"{public_origin}/connect#"))
        code = grant["url"].split("#", 1)[1]
        status, _body, _headers = self._post(
            "/session/consume",
            {"code": code},
            origin=public_origin,
        )
        self.assertEqual(status, 201)
        disallowed = {
            **payload,
            "authorization_id": "auth-disallowed",
            "grant_origin": "https://evil.example",
        }
        status, _body, _headers = self._post(
            "/internal/v1/grants", disallowed, token="s" * 48
        )
        self.assertEqual(status, 400)

    def test_public_workspace_assets_are_served_under_the_dedicated_prefix(self) -> None:
        request = urllib.request.Request(
            f"{self.config['workspace_origin']}/workspace-ui/assets/workspace.js"
        )
        with urllib.request.urlopen(request, timeout=5) as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b"workspace", response.read())
            self.assertIn(
                "public, max-age=31536000, immutable",
                response.headers.get("Cache-Control", ""),
            )

    def test_file_api_requires_exact_instance_cookie_and_csrf(self) -> None:
        payload = {
            "authorization_id": "auth-files",
            "user_id": "usr-files",
            "session_hash": "login-files",
            "deployment_id": "dep-files",
            "infra_instance_id": "inst-files",
            "workspace_path_id": "c" * 32,
            "tool": "files",
            "expires_at": time.time() + 3600,
        }
        _status, grant, _headers = self._post(
            "/internal/v1/grants", payload, token="s" * 48
        )
        code = grant["url"].split("#", 1)[1]
        status, _body, headers = self._post(
            "/session/consume",
            {"code": code},
            origin=self.config["workspace_origin"],
        )
        self.assertEqual(status, 201)
        cookie_values = headers.get_all("Set-Cookie") or []
        cookies = [value.split(";", 1)[0] for value in cookie_values]
        cookie_header = "; ".join(cookies)
        csrf = next(
            value.split(";", 1)[0]
            for value in cookie_values
            if "coresome_csrf_" in value
        ).split("=", 1)[1]
        base = (
            f"{self.config['workspace_origin']}/w/dep-files/files/api"
        )
        with mock.patch(
            "gateway.server.spawn_workspace_command",
            return_value=(
                {
                    "ok": True,
                    "path": "/",
                    "entries": [],
                    "truncated": False,
                    "storage": {
                        "total_bytes": 100,
                        "free_bytes": 90,
                        "used_bytes": 10,
                        "reserved_bytes": 0,
                        "block_size": 1,
                    },
                },
                None,
            ),
        ) as transport:
            request = urllib.request.Request(
                base + "/list?path=%2F",
                headers={"Cookie": cookie_header},
            )
            with urllib.request.urlopen(request, timeout=5) as response:
                listing = json.loads(response.read())
            self.assertEqual(listing["path"], "/")
            request = urllib.request.Request(
                base + "/list?path=%2F",
                headers={"Cookie": cookie_header},
            )
            cross_instance = request.full_url.replace(
                "/w/dep-files/", "/w/dep-other/"
            )
            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(
                    urllib.request.Request(
                        cross_instance,
                        headers={"Cookie": cookie_header},
                    ),
                    timeout=5,
                )
            self.assertIn(raised.exception.code, {401, 403})

            without_csrf = urllib.request.Request(
                base + "/mkdir",
                data=b'{"path":"/new"}',
                method="POST",
                headers={
                    "Cookie": cookie_header,
                    "Origin": self.config["workspace_origin"],
                    "Content-Type": "application/json",
                },
            )
            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(without_csrf, timeout=5)
            self.assertEqual(raised.exception.code, 403)

            allowed = urllib.request.Request(
                base + "/mkdir",
                data=b'{"path":"/new"}',
                method="POST",
                headers={
                    "Cookie": cookie_header,
                    "Origin": self.config["workspace_origin"],
                    "X-Coresome-CSRF": csrf,
                    "Content-Type": "application/json",
                },
            )
            with urllib.request.urlopen(allowed, timeout=5) as response:
                self.assertEqual(response.status, 200)
            self.assertGreaterEqual(transport.call_count, 2)


    def test_creator_preview_download_and_queue_require_the_owning_workspace(self) -> None:
        self.server.role = "jupyter"
        self.config["jupyter_origin"] = self.config["workspace_origin"]

        def create_session(owner: str, scope: str) -> dict:
            payload = {
                "authorization_id": "auth-" + owner, "user_id": owner,
                "session_hash": "login-" + owner, "deployment_id": "dep-" + owner,
                "infra_instance_id": "inst-" + owner, "workspace_path_id": scope,
                "tool": "jupyter", "application_kind": "comfyui", "expires_at": time.time() + 3600,
            }
            code, _ = self.store.create_grant(payload, origin_role="jupyter", connect_ttl_s=60)
            return self.store.consume_grant(code, origin_role="jupyter", session_max_s=3600)

        scope = "f" * 32
        owner = create_session("owner", scope)
        other = create_session("other", "e" * 32)

        def headers(session, *, csrf=False):
            path_id = session["workspace_path_id"]
            cookie = Handler._session_cookie_name(path_id, "jupyter")
            csrf_cookie = Handler._csrf_cookie_name(path_id, "jupyter")
            values = {
                "Origin": self.config["jupyter_origin"],
                "Cookie": f"{cookie}={session['browser_token']}; {csrf_cookie}={session['csrf_token']}",
            }
            if csrf:
                values["X-Coresome-CSRF"] = session["csrf_token"]
            return values

        url = f"{self.config['jupyter_origin']}/workspace/{scope}/proxy/api/creator"

        def authorized_response(handler, session, _lease, raw_request):
            self.assertEqual(session["user_id"], "owner")
            self.assertNotIn(b"Cookie:", raw_request)
            self.assertNotIn(b"X-Coresome-CSRF", raw_request)
            handler.send_json(200, {"ok": True})

        with mock.patch.object(Handler, "_jupyter_http", autospec=True, side_effect=authorized_response) as transport:
            with self.assertRaises(urllib.error.HTTPError) as denied:
                urllib.request.urlopen(urllib.request.Request(
                    url + "/media/abcd/video?download=1", headers=headers(other),
                ), timeout=5)
            self.assertEqual(denied.exception.code, 401)
            with self.assertRaises(urllib.error.HTTPError) as denied:
                urllib.request.urlopen(urllib.request.Request(
                    url + "/jobs", data=b"{}", headers=headers(owner),
                ), timeout=5)
            self.assertEqual(denied.exception.code, 403)
            for path in ("chat/stream", "training/validate"):
                with self.assertRaises(urllib.error.HTTPError) as denied:
                    urllib.request.urlopen(urllib.request.Request(
                        url.removesuffix("creator") + path, data=b"{}", headers=headers(owner, csrf=True),
                    ), timeout=5)
                self.assertEqual(denied.exception.code, 404)
            transport.assert_not_called()
            for request in (
                urllib.request.Request(url + "/media/abcd/video?download=1", headers=headers(owner)),
                urllib.request.Request(url + "/jobs", data=b"{}", headers=headers(owner, csrf=True)),
            ):
                with urllib.request.urlopen(request, timeout=5) as response:
                    self.assertEqual(json.load(response), {"ok": True})
            self.assertEqual(transport.call_count, 2)

    def test_storyboard_relay_uses_established_ollama_sessions_for_the_same_login(self):
        self.server.role = "jupyter"
        self.config["jupyter_origin"] = self.config["workspace_origin"]

        def create(name, scope, user="owner", login="current-login", kind="ollama"):
            payload = {
                "authorization_id": "auth-" + name, "user_id": user,
                "session_hash": login, "deployment_id": "dep-" + name,
                "infra_instance_id": "inst-" + name, "workspace_path_id": scope,
                "tool": "jupyter", "application_kind": kind, "expires_at": time.time() + 3600,
            }
            code, _ = self.store.create_grant(payload, origin_role="jupyter", connect_ttl_s=60)
            return self.store.consume_grant(code, origin_role="jupyter", session_max_s=3600)

        scope = "1" * 32
        studio = create("studio", scope, kind="comfyui")
        create("planner", "2" * 32)
        create("other-login", "3" * 32, login="separate-login")
        create("other-account", "4" * 32, user="other-account")
        denied = create("revoked-planner", "5" * 32)
        self.store.revoke_authorization(denied["authorization_id"], "test revocation")

        cookie = Handler._session_cookie_name(scope, "jupyter")
        csrf_cookie = Handler._csrf_cookie_name(scope, "jupyter")
        headers = {
            "Origin": self.config["jupyter_origin"],
            "Cookie": f"{cookie}={studio['browser_token']}; {csrf_cookie}={studio['csrf_token']}",
            "Content-Type": "application/json",
        }
        url = f"{self.config['jupyter_origin']}/workspace/{scope}/creator-planners"
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=5) as response:
            self.assertEqual([item["id"] for item in json.load(response)["workspaces"]], ["dep-planner"])

        def submit(workspace, csrf=True):
            body = json.dumps({
                "workspace": "dep-" + workspace, "prompt": "A bright morning", "count": 1,
                "durations": [2.0417], "model": "client-supplied-model",
            }).encode()
            request_headers = {**headers, **({"X-Coresome-CSRF": studio["csrf_token"]} if csrf else {})}
            return urllib.request.urlopen(urllib.request.Request(url, data=body, headers=request_headers), timeout=5)

        with mock.patch.object(Handler, "_request_storyboard", return_value=(200, {"scenes": []})) as relay:
            for name, code, csrf in (
                ("other-account", 404, True), ("other-login", 404, True),
                ("revoked-planner", 404, True), ("planner", 403, False),
            ):
                with self.assertRaises(urllib.error.HTTPError) as error:
                    submit(name, csrf)
                self.assertEqual(error.exception.code, code)
            relay.assert_not_called()
            with submit("planner") as response:
                self.assertEqual(response.status, 200)
            source, planner, _, raw = relay.call_args.args
            self.assertEqual(source["deployment_id"], "dep-studio")
            self.assertEqual(planner["deployment_id"], "dep-planner")
            self.assertEqual(json.loads(raw), {
                "model": "qwen2.5-coder:7b", "prompt": "A bright morning",
                "count": 1, "durations": [2.0417],
            })


class GatewayWebSocketTests(unittest.TestCase):
    def test_handshake_and_frame_rules(self) -> None:
        self.assertEqual(
            accept_key("dGhlIHNhbXBsZSBub25jZQ=="),
            "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=",
        )
        headers = Message()
        headers["Upgrade"] = "websocket"
        headers["Connection"] = "keep-alive, Upgrade"
        headers["Sec-WebSocket-Version"] = "13"
        headers["Sec-WebSocket-Key"] = "dGhlIHNhbXBsZSBub25jZQ=="
        headers["Origin"] = "https://workspace.example.test"
        headers["Sec-WebSocket-Extensions"] = "permessage-deflate"
        self.assertEqual(
            validate_upgrade(headers, "https://workspace.example.test"),
            "dGhlIHNhbXBsZSBub25jZQ==",
        )
        with self.assertRaisesRegex(Exception, "origin"):
            validate_upgrade(headers, "https://evil.example.test")
        headers.replace_header("Origin", "https://31.97.46.227:8443")
        self.assertEqual(
            validate_upgrade(
                headers,
                {
                    "https://workspace.example.test",
                    "https://31.97.46.227:8443",
                },
            ),
            "dGhlIHNhbXBsZSBub25jZQ==",
        )

        client, server_socket = socket.socketpair()
        try:
            websocket = WebSocketConnection(server_socket, 1024)
            payload = b"hello"
            mask = b"\x01\x02\x03\x04"
            masked = bytes(
                value ^ mask[index % 4]
                for index, value in enumerate(payload)
            )
            client.sendall(bytes([0x82, 0x80 | len(payload)]) + mask + masked)
            self.assertEqual(websocket.receive(), (2, b"hello"))
        finally:
            client.close()
            server_socket.close()

    def test_jupyter_bridge_rewrites_origin_and_never_forwards_gateway_cookies(self) -> None:
        raw = (
            b"POST /workspace/test/api HTTP/1.1\r\n"
            b"Host: public.example\r\n"
            b"Origin: https://public.example\r\n"
            b"Cookie: coresome_ws_session=secret; _xsrf=keep-me\r\n"
            b"Authorization: Bearer browser-supplied\r\n"
            b"X-Coresome-Session: forged\r\n"
            b"Content-Length: 4\r\n\r\n"
        )
        prepared = jupyter_bridge._prepare_headers(
            raw, "instance-jupyter-token"
        )
        self.assertIn(b"Host: 127.0.0.1:8888", prepared)
        self.assertIn(b"Origin: http://127.0.0.1:8888", prepared)
        self.assertIn(
            b"X-Coresome-Jupyter-Token: instance-jupyter-token",
            prepared,
        )
        self.assertNotIn(b"Authorization:", prepared)
        self.assertIn(b"_xsrf=keep-me", prepared)
        self.assertNotIn(b"coresome_ws_session", prepared)
        self.assertNotIn(b"browser-supplied", prepared)
        self.assertNotIn(b"X-Coresome-Session", prepared)
        self.assertIn(b"Connection: close", prepared)

        upgrade = jupyter_bridge._prepare_headers(
            (
                b"GET /workspace/test/api/kernels/ws HTTP/1.1\r\n"
                b"Host: public.example\r\n"
                b"Origin: https://public.example\r\n"
                b"Connection: keep-alive, Upgrade\r\n"
                b"Upgrade: websocket\r\n"
                b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                b"Sec-WebSocket-Version: 13\r\n\r\n"
            ),
            "instance-jupyter-token",
        )
        self.assertIn(b"Connection: Upgrade", upgrade)
        self.assertNotIn(b"Connection: close", upgrade)
        self.assertIn(b"Upgrade: websocket", upgrade)

        with mock.patch.object(
            jupyter_bridge.os,
            "read",
            return_value=(
                b"POST /x HTTP/1.1\r\nHost: x\r\nContent-Length: 4\r\n\r\nbody"
            ),
        ):
            headers, leftover = jupyter_bridge._read_headers(0)
        self.assertTrue(headers.endswith(b"\r\n\r\n"))
        self.assertEqual(leftover, b"body")


class GatewayConfigTests(unittest.TestCase):
    def test_tailscale_userspace_socks_proxy_is_used_for_workload_ssh(self) -> None:
        self.assertEqual(ssh_environment()["SHELL"], "/bin/sh")
        lease = SshLease(
            browser_session_id="test",
            tool="files",
            endpoint=AccessEndpoint(
                access_id="access-test",
                ssh_host="100.106.202.56",
                ssh_port=22001,
                host_public_key="ssh-ed25519 AAAA test",
                host_key_fingerprint="SHA256:test",
                expires_at=time.time() + 3600,
                private_key=b"private",
                public_key="ssh-ed25519 AAAA test",
            ),
            directory=Path("/tmp/unused"),
            private_key_path=Path("/tmp/unused/key"),
            known_hosts_path=Path("/tmp/unused/known_hosts"),
            control_socket=Path("/tmp/unused/control"),
            socks5_proxy="127.0.0.1:11055",
        )
        self.assertIn(
            "ProxyCommand=/usr/bin/nc -X 5 -x 127.0.0.1:11055 %h %p",
            lease.ssh_options(),
        )
        self.assertEqual(
            lease.command_argv()[-1],
            "/usr/bin/python3 -I /run/coresome/workspace_bridge.py serve",
        )
        jupyter = SshLease(
            browser_session_id="test-jupyter",
            tool="jupyter",
            endpoint=lease.endpoint,
            directory=lease.directory,
            private_key_path=lease.private_key_path,
            known_hosts_path=lease.known_hosts_path,
            control_socket=lease.control_socket,
            socks5_proxy="127.0.0.1:11055",
        )
        self.assertEqual(
            jupyter.command_argv()[-1],
            "/usr/bin/python3 -I /run/coresome/jupyter_bridge.py",
        )
        self.assertNotIn("-S", jupyter.command_argv())

    def test_jupyter_requires_a_distinct_hostname_origin(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            token = root / "token"
            token.write_text("t" * 48, encoding="utf-8")
            config = root / "config.json"
            config.write_text(
                json.dumps(
                    {
                        "database": str(root / "gateway.db"),
                        "migrations_dir": str(root / "migrations"),
                        "static_dir": str(root / "static"),
                        "service_token_file": str(token),
                        "commercial": {"base_url": "http://x"},
                        "control_plane": {"base_url": "https://x"},
                        "commercial_origin": "https://app.example.test",
                        "workspace_origin": "https://app.example.test:9444",
                        "jupyter_origin": "https://app.example.test:9445",
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(RuntimeError, "distinct hostname"):
                load_config(config)

    def test_public_origins_require_explicit_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            token = root / "token"
            token.write_text("t" * 48, encoding="utf-8")
            config = root / "config.json"
            payload = {
                "database": str(root / "gateway.db"),
                "migrations_dir": str(root / "migrations"),
                "static_dir": str(root / "static"),
                "service_token_file": str(token),
                "commercial": {"base_url": "http://x"},
                "control_plane": {"base_url": "https://x"},
                "commercial_origin": "https://100.119.169.43:8443",
                "workspace_origin": "https://gateway.private.ts.net:9444",
                "jupyter_origin": "https://gateway.private.ts.net:9445",
                "workspace_origins": ["https://31.97.46.227:8443"],
                "jupyter_origins": [
                    "https://srv1988733.hstgr.cloud:9445"
                ],
                "allow_insecure_loopback": True,
                "allow_public_origins": False,
            }
            config.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaisesRegex(RuntimeError, "allow_public_origins"):
                load_config(config)
            payload["allow_public_origins"] = True
            config.write_text(json.dumps(payload), encoding="utf-8")
            loaded = load_config(config)
            self.assertEqual(
                loaded["workspace_origins"],
                [
                    "https://gateway.private.ts.net:9444",
                    "https://31.97.46.227:8443",
                ],
            )
            self.assertEqual(
                loaded["jupyter_origins"],
                [
                    "https://gateway.private.ts.net:9445",
                    "https://srv1988733.hstgr.cloud:9445",
                ],
            )


class JupyterBridgeTransportTests(unittest.TestCase):
    def test_bridge_streams_response_body_without_losing_final_bytes(self) -> None:
        listener = socket.socket()
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        port = listener.getsockname()[1]

        def serve() -> None:
            connection, _ = listener.accept()
            connection.recv(65_536)
            connection.sendall(
                b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n"
                b"Connection: close\r\n\r\nhello"
            )
            connection.close()
            listener.close()

        thread = threading.Thread(target=serve, daemon=True)
        thread.start()
        with tempfile.TemporaryDirectory() as temporary:
            token = Path(temporary) / "token"
            token.write_text("x" * 48, encoding="utf-8")
            code = (
                "import pathlib; "
                "from coresome import jupyter_bridge as b; "
                f"b.TOKEN_PATH=pathlib.Path({str(token)!r}); "
                f"b.UPSTREAM_PORT={port}; "
                "raise SystemExit(b.main())"
            )
            process = subprocess.Popen(
                [sys.executable, "-c", code],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )
            assert process.stdin is not None
            assert process.stdout is not None
            out, _err = process.communicate(
                b"GET /api/status HTTP/1.1\r\n"
                b"Host: public\r\n"
                b"Connection: close\r\n\r\n",
                timeout=10,
            )
            self.assertEqual(process.returncode, 0)
            self.assertIn(b"HTTP/1.1 200 OK", out)
            self.assertTrue(out.endswith(b"hello"))
        thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
