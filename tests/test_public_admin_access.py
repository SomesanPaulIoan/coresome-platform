from __future__ import annotations

import http.client
import json
import threading
import time
import unittest
from unittest import mock

from commercial.security import totp_code
from commercial.server import CommercialHTTPServer, Handler
from commercial.service import ServiceError
from scripts.security.deploy_public_admin_access import (
    render_caddy_candidate,
    select_public_jupyter_origin,
)
from tests.test_commercial_platform import CommercialFixture


class PublicAdminAccessTests(unittest.TestCase):
    admin_email = "owner@coresome.test"
    admin_password = "Owner-Test-Password-42!"

    def setUp(self) -> None:
        self.f = CommercialFixture()
        self.f.config.update(
            {
                "public_origin": "https://coresome.eu",
                # A private recovery origin may remain allowed, but it must not
                # become the browser administration destination.
                "admin_origin": "https://private-admin.invalid",
                "allowed_origins": [
                    "https://coresome.eu",
                    "https://private-admin.invalid",
                ],
                "secure_origins": ["https://coresome.eu"],
                "trusted_forwarded_hosts": ["coresome.eu"],
                "cookie_secure": False,
                "session_cookie": "coresome_session",
                "csrf_cookie": "coresome_csrf",
                "mfa_cookie": "coresome_mfa",
                "admin_sensitive_mfa_ttl_s": 600,
                "admin_write_rate_limit_per_minute": 60,
            }
        )
        setup = self.f.service.admin_mfa_begin(self.admin_email)
        confirmed = self.f.service.admin_mfa_confirm(
            self.admin_email,
            totp_code(setup["secret"], time.time()),
        )
        self.secret = setup["secret"]
        self.recovery_codes = confirmed["recovery_codes"]
        self.server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {"service": self.f.service, "config": self.f.config},
        )
        self.thread = threading.Thread(
            target=self.server.serve_forever, daemon=True
        )
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=3)
        self.f.close()

    def request(
        self,
        method: str,
        path: str,
        *,
        body: dict | None = None,
        cookies: dict[str, str] | None = None,
        csrf: str = "",
    ) -> tuple[int, list[tuple[str, str]], dict]:
        headers = {
            "Host": "coresome.eu",
            "Origin": "https://coresome.eu",
            "X-Forwarded-Proto": "https",
            "X-Forwarded-For": "203.0.113.25",
            "Accept": "application/json",
            "User-Agent": "Coresome public-admin regression test",
        }
        if cookies:
            headers["Cookie"] = "; ".join(
                f"{name}={value}" for name, value in sorted(cookies.items())
            )
        if method in {"POST", "PUT", "DELETE"}:
            headers["Content-Type"] = "application/json"
            if csrf:
                headers["X-CSRF-Token"] = csrf
        encoded = None if body is None else json.dumps(body).encode("utf-8")
        connection = http.client.HTTPConnection(
            "127.0.0.1", self.port, timeout=5
        )
        try:
            connection.request(method, path, body=encoded, headers=headers)
            response = connection.getresponse()
            raw = response.read()
            payload = json.loads(raw.decode("utf-8")) if raw else {}
            return response.status, response.getheaders(), payload
        finally:
            connection.close()

    @staticmethod
    def cookies_from(headers: list[tuple[str, str]]) -> dict[str, str]:
        cookies: dict[str, str] = {}
        for name, value in headers:
            if name.lower() != "set-cookie":
                continue
            pair = value.split(";", 1)[0]
            key, _, cookie_value = pair.partition("=")
            if key:
                cookies[key] = cookie_value
        return cookies

    @staticmethod
    def set_cookie_header(headers: list[tuple[str, str]], prefix: str) -> str:
        return next(
            value
            for name, value in headers
            if name.lower() == "set-cookie" and value.startswith(prefix)
        )

    def login_admin(self) -> tuple[dict[str, str], dict[str, str]]:
        code = totp_code(self.secret, time.time() + 30)
        status, headers, payload = self.request(
            "POST",
            "/api/v1/auth/login",
            body={
                "email": self.admin_email,
                "password": self.admin_password,
                "mfa_code": code,
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["user"]["admin_origin"], "https://coresome.eu")
        return self.cookies_from(headers), headers

    def test_public_login_requires_mfa_and_customer_cannot_enter_admin(self) -> None:
        status, headers, payload = self.request(
            "POST",
            "/api/v1/auth/login",
            body={
                "email": self.admin_email,
                "password": self.admin_password,
            },
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "MFA_REQUIRED")
        self.assertFalse(
            any(name.lower() == "set-cookie" for name, _ in headers)
        )

        status, _, payload = self.request("GET", "/api/v1/admin/overview")
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "AUTH_REQUIRED")

        admin_cookies, admin_headers = self.login_admin()
        session_cookie = self.set_cookie_header(
            admin_headers, "coresome_session="
        )
        mfa_cookie = self.set_cookie_header(admin_headers, "coresome_mfa=")
        self.assertIn("HttpOnly", session_cookie)
        self.assertIn("SameSite=Strict", session_cookie)
        self.assertIn("; Secure", session_cookie)
        self.assertIn("Path=/api/v1/admin", mfa_cookie)
        self.assertIn("HttpOnly", mfa_cookie)
        self.assertIn("SameSite=Strict", mfa_cookie)
        self.assertIn("; Secure", mfa_cookie)

        status, _, overview = self.request(
            "GET", "/api/v1/admin/overview", cookies=admin_cookies
        )
        self.assertEqual(status, 200)
        self.assertIn("infrastructure", overview)

        status, customer_headers, customer = self.request(
            "POST",
            "/api/v1/auth/login",
            body={
                "email": "customer-a@coresome.test",
                "password": "Customer-A-Password-42!",
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(customer["user"]["role"], "customer")
        customer_cookies = self.cookies_from(customer_headers)
        self.assertNotIn("coresome_mfa", customer_cookies)

        status, _, denied = self.request(
            "GET", "/api/v1/admin/overview", cookies=customer_cookies
        )
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"], "ADMIN_REQUIRED")

        connection = self.f.service._connection()
        try:
            connection.execute(
                "UPDATE users SET email = ? WHERE id = ?",
                ("renamed-owner@coresome.test", self.f.admin["id"]),
            )
            connection.commit()
        finally:
            connection.close()
        status, _, renamed_overview = self.request(
            "GET", "/api/v1/admin/overview", cookies=admin_cookies
        )
        self.assertEqual(status, 200)
        self.assertIn("infrastructure", renamed_overview)

        status, _, denied = self.request(
            "POST",
            f"/api/v1/admin/accounts/{self.f.customer['id']}/status",
            cookies=customer_cookies,
            csrf=customer_cookies["coresome_csrf"],
            body={"role": "admin", "status": "APPROVED"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"], "ADMIN_REQUIRED")

    def test_logout_revokes_session_and_clears_mfa_proof(self) -> None:
        cookies, _ = self.login_admin()
        status, headers, payload = self.request(
            "POST",
            "/api/v1/auth/logout",
            cookies=cookies,
            csrf=cookies["coresome_csrf"],
            body={},
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["logged_out"])
        cleared = self.set_cookie_header(headers, "coresome_mfa=")
        self.assertIn("Path=/api/v1/admin", cleared)
        self.assertIn("Max-Age=0", cleared)
        status, _, payload = self.request(
            "GET", "/api/v1/admin/overview", cookies=cookies
        )
        self.assertEqual(status, 401)
        self.assertEqual(payload["error"], "AUTH_REQUIRED")

    def test_stale_proof_requires_step_up_once_and_reuses_session(self) -> None:
        cookies, _ = self.login_admin()
        status, _, notification_payload = self.request(
            "GET", "/api/v1/admin/notifications", cookies=cookies
        )
        self.assertEqual(status, 200)
        settings = notification_payload["settings"]

        stale = dict(cookies)
        stale["coresome_mfa"] = Handler._mfa_cookie_value(
            cookies["coresome_session"], time.time() - 601
        )
        status, _, payload = self.request(
            "PUT",
            "/api/v1/admin/notifications",
            cookies=stale,
            csrf=stale["coresome_csrf"],
            body={"settings": settings},
        )
        self.assertEqual(status, 403)
        self.assertEqual(payload["error"], "MFA_STEP_UP_REQUIRED")
        self.assertTrue(payload["mfa_step_up_required"])

        # Ordinary navigation remains available with the existing session.
        status, _, _ = self.request(
            "GET", "/api/v1/admin/overview", cookies=stale
        )
        self.assertEqual(status, 200)

        status, headers, stepped = self.request(
            "POST",
            "/api/v1/admin/mfa/step-up",
            cookies=stale,
            csrf=stale["coresome_csrf"],
            body={"mfa_code": self.recovery_codes[0]},
        )
        self.assertEqual(status, 200)
        self.assertEqual(stepped["method"], "recovery_code")
        proof = self.set_cookie_header(headers, "coresome_mfa=")
        self.assertIn("Path=/api/v1/admin", proof)
        self.assertIn("HttpOnly", proof)
        fresh = dict(cookies)
        fresh["coresome_mfa"] = self.cookies_from(headers)["coresome_mfa"]

        status, _, saved = self.request(
            "PUT",
            "/api/v1/admin/notifications",
            cookies=fresh,
            csrf=fresh["coresome_csrf"],
            body={"settings": settings},
        )
        self.assertEqual(status, 200)
        self.assertIn("settings", saved)

        # The same recovery code cannot be reused for another step-up.
        status, _, rejected = self.request(
            "POST",
            "/api/v1/admin/mfa/step-up",
            cookies=fresh,
            csrf=fresh["coresome_csrf"],
            body={"mfa_code": self.recovery_codes[0]},
        )
        self.assertEqual(status, 401)
        self.assertEqual(rejected["error"], "INVALID_MFA_CODE")

        connection = self.f.service._connection()
        try:
            rows = connection.execute(
                """
                SELECT outcome, detail_json FROM audit_events
                WHERE action = 'admin.mfa_step_up' ORDER BY id
                """
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual([row["outcome"] for row in rows], ["success", "failed"])
        self.assertIn('"mfa": "recovery_code"', rows[0]["detail_json"])

    def test_founder_notification_configuration_and_test_require_fresh_admin_mfa(self) -> None:
        cookies, _ = self.login_admin()
        status, _, initial = self.request(
            "GET", "/api/v1/admin/founder-notifications", cookies=cookies
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            initial["settings"]["recipient_email"],
            "paul.somesan02@gmail.com",
        )
        self.assertEqual(
            initial["settings"]["sender_address"],
            "alerts@coresome.eu",
        )
        self.assertTrue(initial["templates"])

        stale = dict(cookies)
        stale["coresome_mfa"] = Handler._mfa_cookie_value(
            cookies["coresome_session"], time.time() - 601
        )
        status, _, denied = self.request(
            "PUT",
            "/api/v1/admin/founder-notifications",
            cookies=stale,
            csrf=stale["coresome_csrf"],
            body={"recipient_email": "blocked@example.test"},
        )
        self.assertEqual(status, 403)
        self.assertEqual(denied["error"], "MFA_STEP_UP_REQUIRED")
        status, _, denied_test = self.request(
            "POST",
            "/api/v1/admin/founder-notifications/test",
            cookies=stale,
            csrf=stale["coresome_csrf"],
            body={"category": "customer_registration", "confirm_test": True},
        )
        self.assertEqual(status, 403)
        self.assertEqual(denied_test["error"], "MFA_STEP_UP_REQUIRED")

        status, _, saved = self.request(
            "PUT",
            "/api/v1/admin/founder-notifications",
            cookies=cookies,
            csrf=cookies["coresome_csrf"],
            body={
                "recipient_email": "owner.notifications@example.test",
                "digest_enabled": False,
                "categories": {
                    "customer_registration": {
                        "enabled": True,
                        "delivery_mode": "digest",
                    }
                },
            },
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            saved["settings"]["recipient_email"],
            "owner.notifications@example.test",
        )
        status, _, queued = self.request(
            "POST",
            "/api/v1/admin/founder-notifications/test",
            cookies=cookies,
            csrf=cookies["coresome_csrf"],
            body={"category": "customer_registration", "confirm_test": True},
        )
        self.assertEqual(status, 202)
        self.assertTrue(queued["test"])
        self.assertIn("clearly labelled", queued["notice"].lower())

        customer_headers = self.request(
            "POST",
            "/api/v1/auth/login",
            body={
                "email": "customer-a@coresome.test",
                "password": "Customer-A-Password-42!",
            },
        )[1]
        customer = self.cookies_from(customer_headers)
        status, _, customer_denied = self.request(
            "GET", "/api/v1/admin/founder-notifications", cookies=customer
        )
        self.assertEqual(status, 403)
        self.assertEqual(customer_denied["error"], "ADMIN_REQUIRED")

    def test_totp_step_up_is_single_use_and_failed_attempts_alert(self) -> None:
        login = self.f.service.login(
            {
                "email": self.admin_email,
                "password": self.admin_password,
                "mfa_code": totp_code(self.secret, time.time() + 30),
            }
        )
        future = float(int(time.time()) + 90)
        with mock.patch("time.time", return_value=future):
            auth = self.f.service.authenticate(login["session_token"])
            self.assertIsNotNone(auth)
            verified = self.f.service.admin_mfa_verify_for_session(
                auth, totp_code(self.secret, future + 30)
            )
            self.assertEqual(verified["method"], "totp")
            with self.assertRaises(ServiceError) as replay:
                self.f.service.admin_mfa_verify_for_session(
                    auth, totp_code(self.secret, future + 30)
                )
            self.assertEqual(replay.exception.code, "INVALID_MFA_CODE")

            for _ in range(4):
                with self.assertRaises(ServiceError) as failed:
                    self.f.service.admin_mfa_verify_for_session(
                        auth, "invalid-code"
                    )
                if failed.exception.code == "RATE_LIMITED":
                    break
            with self.assertRaises(ServiceError) as limited:
                self.f.service.admin_mfa_verify_for_session(auth, "invalid-code")
            self.assertEqual(limited.exception.code, "RATE_LIMITED")

            observations = self.f.service._security_operational_observations(future)
            self.assertIn(
                "security.admin_mfa_failure",
                {item["category"] for item in observations},
            )

    def test_admin_writes_are_rate_limited_and_session_expiry_is_enforced(self) -> None:
        cookies, _ = self.login_admin()
        status, _, payload = self.request(
            "GET", "/api/v1/admin/notifications", cookies=cookies
        )
        self.assertEqual(status, 200)
        settings = payload["settings"]
        self.f.config["admin_write_rate_limit_per_minute"] = 2

        for _ in range(2):
            status, _, _ = self.request(
                "PUT",
                "/api/v1/admin/notifications",
                cookies=cookies,
                csrf=cookies["coresome_csrf"],
                body={"settings": settings},
            )
            self.assertEqual(status, 200)
        status, _, limited = self.request(
            "PUT",
            "/api/v1/admin/notifications",
            cookies=cookies,
            csrf=cookies["coresome_csrf"],
            body={"settings": settings},
        )
        self.assertEqual(status, 429)
        self.assertEqual(limited["error"], "RATE_LIMITED")

        expired_at = time.time() + int(self.f.config["session_ttl_s"]) + 1
        with mock.patch("time.time", return_value=expired_at):
            status, _, expired = self.request(
                "GET", "/api/v1/admin/overview", cookies=cookies
            )
        self.assertEqual(status, 401)
        self.assertEqual(expired["error"], "AUTH_REQUIRED")


class PublicAdminIngressCandidateTests(unittest.TestCase):
    def test_public_jupyter_origin_ignores_private_gateway_target(self) -> None:
        selected = select_public_jupyter_origin(
            {
                "jupyter_origin": "https://private-node.invalid:9445",
                "jupyter_origins": [
                    "https://private-node.invalid:9445",
                    "https://jupyter.coresome.eu/",
                ],
            },
            "https://coresome.eu",
        )
        self.assertEqual(selected, "https://jupyter.coresome.eu")

    def test_only_core_site_allows_commercial_admin_paths(self) -> None:
        original = """# unrelated production routes
https://zecelaexamene.ro {
  respond ok
}
# BEGIN CORESOME EU DOMAIN INGRESS
https://www.coresome.eu {
  redir https://coresome.eu{uri} permanent
}
https://coresome.eu {
  @blocked path /admin* /api/v1/admin* /internal*
  handle @blocked { respond 404 }
  handle { reverse_proxy http://127.0.0.1:29484 }
}
https://jupyter.coresome.eu {
  @blocked path /admin* /api/v1/admin* /internal*
  handle @blocked { respond 404 }
  handle { reverse_proxy https://127.0.0.1:29486 }
}
# END CORESOME EU DOMAIN INGRESS
"""
        candidate = render_caddy_candidate(
            original,
            "https://coresome.eu",
            "https://jupyter.coresome.eu",
        )
        core = candidate.split("https://coresome.eu {", 1)[1].split(
            "https://jupyter.coresome.eu {", 1
        )[0]
        jupyter = candidate.split("https://jupyter.coresome.eu {", 1)[1]
        self.assertIn("@blocked path /internal*", core)
        self.assertNotIn("/api/v1/admin*", core)
        self.assertIn("@blocked path /admin* /api/v1/admin* /internal*", jupyter)
        self.assertTrue(candidate.startswith("# unrelated production routes"))
        self.assertEqual(
            render_caddy_candidate(
                candidate,
                "https://coresome.eu",
                "https://jupyter.coresome.eu",
            ),
            candidate,
        )

    def test_jupyter_origin_must_keep_admin_blocked(self) -> None:
        bad = """# BEGIN CORESOME EU DOMAIN INGRESS
https://coresome.eu {
  @blocked path /internal*
}
https://jupyter.coresome.eu {
  @blocked path /internal*
}
# END CORESOME EU DOMAIN INGRESS
"""
        with self.assertRaisesRegex(RuntimeError, "Jupyter origin"):
            render_caddy_candidate(
                bad,
                "https://coresome.eu",
                "https://jupyter.coresome.eu",
            )


if __name__ == "__main__":
    unittest.main()
