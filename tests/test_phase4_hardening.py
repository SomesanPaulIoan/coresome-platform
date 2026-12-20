from __future__ import annotations

import json
import socket
import threading
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler

from commercial.server import Handler as CommercialHandler
from coresome.control_plane import AdminHandler, BaseHandler, CoresomeHTTPServer
from coresome.http_server import BoundedThreadingHTTPServer


class Phase4HttpHardeningTests(unittest.TestCase):
    def test_bounded_server_rejects_excess_concurrent_requests(self) -> None:
        entered = threading.Event()
        release = threading.Event()

        class SlowHandler(BaseHTTPRequestHandler):
            timeout = 2

            def do_GET(self) -> None:
                entered.set()
                release.wait(3)
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, _format: str, *_args: object) -> None:
                return

        server = BoundedThreadingHTTPServer(
            ("127.0.0.1", 0),
            SlowHandler,
            {"config": {"max_connections": 1, "listen_backlog": 16}},
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        first = socket.create_connection(server.server_address, timeout=2)
        try:
            first.sendall(b"GET / HTTP/1.0\r\nHost: localhost\r\n\r\n")
            self.assertTrue(entered.wait(2))
            with self.assertRaises(urllib.error.HTTPError) as rejected:
                urllib.request.urlopen(
                    f"http://127.0.0.1:{server.server_address[1]}/",
                    timeout=2,
                )
            self.assertEqual(rejected.exception.code, 503)
        finally:
            release.set()
            first.close()
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_control_plane_does_not_disclose_internal_errors(self) -> None:
        class BrokenCore:
            def overview(self) -> dict:
                raise RuntimeError("secret path /etc/coresome/admin.token")

        token = "a" * 40
        server = CoresomeHTTPServer(
            ("127.0.0.1", 0),
            AdminHandler,
            {
                "config": {"max_connections": 4, "listen_backlog": 16},
                "core": BrokenCore(),
                "admin_token": token,
            },
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            request = urllib.request.Request(
                f"http://127.0.0.1:{server.server_address[1]}/api/v1/overview",
                headers={"Authorization": f"Bearer {token}"},
            )
            with self.assertLogs("coresome.control", level="ERROR"):
                with self.assertRaises(urllib.error.HTTPError) as failed:
                    urllib.request.urlopen(request, timeout=3)
            self.assertEqual(failed.exception.code, 500)
            payload = json.loads(failed.exception.read().decode("utf-8"))
            self.assertEqual(payload, {"error": "internal server error"})
            self.assertNotIn("admin.token", json.dumps(payload))
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_http_servers_have_read_timeouts_and_hide_python_version(self) -> None:
        self.assertEqual(BaseHandler.timeout, 15)
        self.assertEqual(CommercialHandler.timeout, 15)
        self.assertEqual(CommercialHandler.sys_version, "")
        self.assertEqual(BaseHandler.sys_version, "")


if __name__ == "__main__":
    unittest.main()
