from __future__ import annotations

import json
import http.cookiejar
from pathlib import Path
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request

from commercial.security import totp_code
from commercial.service import ServiceError
from commercial.server import CommercialHTTPServer, Handler
from coresome.alerting_store import (
    AlertingStore,
    allowed_monitor_hosts,
    build_fleet_observations,
)
from coresome.database import Database
from coresome.control_plane import AdminHandler, CoresomeHTTPServer
from tests.test_commercial_platform import CommercialFixture


ROOT = Path(__file__).resolve().parents[1]


class CommercialEmailNotificationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.f = CommercialFixture()

    def tearDown(self) -> None:
        self.f.close()

    def test_admin_settings_are_fixed_to_owner_recipient_synced_and_audited(self) -> None:
        with self.assertRaises(ServiceError) as customer_denied:
            self.f.service.admin_notification_settings(self.f.customer_auth)
        self.assertEqual(customer_denied.exception.code, "ADMIN_REQUIRED")

        initial = self.f.service.admin_notification_settings(self.f.admin_auth)
        self.assertEqual(initial["recipient"], "paul.somesan02@gmail.com")
        self.assertTrue(initial["recipient_fixed"])
        self.assertEqual(
            initial["delivery"]["status"], "awaiting_external_monitor"
        )
        self.assertIn("fleet.host_offline", initial["settings"]["categories"])
        self.assertEqual(len(initial["category_definitions"]), 45)

        settings = json.loads(json.dumps(initial["settings"]))
        settings["reminder_interval_s"] = 900
        settings["categories"]["fleet.host_offline"]["min_duration_s"] = 120
        result = self.f.service.admin_update_notification_settings(
            self.f.admin_auth, {"settings": settings}
        )
        self.assertEqual(result["settings"]["reminder_interval_s"], 900)
        self.assertEqual(
            result["settings"]["categories"]["fleet.host_offline"][
                "min_duration_s"
            ],
            120,
        )
        self.assertTrue(result["control"]["synced"])
        self.assertEqual(
            self.f.infra.notification_settings["reminder_interval_s"], 900
        )

        invalid = json.loads(json.dumps(initial["settings"]))
        invalid["recipient"] = "exfiltrate@example.invalid"
        with self.assertRaises(ServiceError) as rejected:
            self.f.service.admin_update_notification_settings(
                self.f.admin_auth, {"settings": invalid}
            )
        self.assertEqual(
            rejected.exception.code, "INVALID_NOTIFICATION_SETTINGS"
        )

        connection = self.f.service._connection()
        try:
            audit = connection.execute(
                """
                SELECT * FROM audit_events
                WHERE action = 'admin.notification_settings_updated'
                """
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNotNone(audit)
        self.assertNotIn("password", audit["detail_json"].lower())

    def test_pending_credentials_are_reported_honestly(self) -> None:
        self.f.infra.notification_external = {
            "generated_at": "2026-12-20T12:00:00Z",
            "host_id": "rig2",
            "checks": {"controller": {"ok": True}},
            "failures": [],
            "notification": {
                "configured": False,
                "ready": False,
                "credentials_pending": True,
                "sender_address": None,
            },
            "alert_state": {"history": []},
        }
        result = self.f.service.admin_notification_settings(self.f.admin_auth)
        self.assertEqual(result["delivery"]["status"], "pending_credentials")
        self.assertFalse(result["delivery"]["operational"])
        self.assertTrue(result["delivery"]["credentials_pending"])
        self.assertIn("Coresome.eu", result["delivery"]["note"])
        self.assertIn("pending", result["delivery"]["note"])

    def test_admin_test_message_is_queued_once_with_audit_reference(self) -> None:
        result = self.f.service.admin_request_notification_test(
            self.f.admin_auth
        )
        self.assertTrue(result["queued"])
        request_id = result["test"]["id"]
        self.assertRegex(request_id, r"^[0-9a-f]{32}$")
        self.assertEqual(
            self.f.infra.notification_tests[0]["id"], request_id
        )
        connection = self.f.service._connection()
        try:
            audit = connection.execute(
                """
                SELECT * FROM audit_events
                WHERE action = 'admin.notification_test_requested'
                """
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNotNone(audit)
        self.assertEqual(audit["target_id"], request_id)

    def test_mfa_enrollment_session_wrappers_require_admin_and_return_codes_once(self) -> None:
        with self.assertRaises(ServiceError) as denied:
            self.f.service.admin_mfa_begin_for_session(self.f.customer_auth)
        self.assertEqual(denied.exception.code, "ADMIN_REQUIRED")

        status = self.f.service.admin_mfa_status(self.f.admin_auth)
        self.assertFalse(status["enabled"])
        setup = self.f.service.admin_mfa_begin_for_session(
            self.f.admin_auth
        )
        self.assertIn("otpauth://totp/", setup["provisioning_uri"])
        with self.assertRaises(ServiceError) as invalid:
            self.f.service.admin_mfa_confirm_for_session(
                self.f.admin_auth, "000000"
            )
        self.assertEqual(invalid.exception.code, "INVALID_MFA_CODE")
        confirmed = self.f.service.admin_mfa_confirm_for_session(
            self.f.admin_auth,
            totp_code(setup["secret"], time.time()),
        )
        self.assertTrue(confirmed["enabled"])
        self.assertEqual(len(confirmed["recovery_codes"]), 10)
        self.assertTrue(all(len(code) >= 16 for code in confirmed["recovery_codes"]))

    def test_http_admin_routes_enforce_auth_csrf_and_customer_isolation(self) -> None:
        self.f.config.update(
            {
                "session_cookie": "coresome_session",
                "csrf_cookie": "coresome_csrf",
                "cookie_secure": False,
            }
        )
        server = CommercialHTTPServer(
            ("127.0.0.1", 0),
            Handler,
            {"service": self.f.service, "config": self.f.config},
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"

        def signed_in(
            email: str, password: str, mfa_code: str = ""
        ) -> tuple[urllib.request.OpenerDirector, http.cookiejar.CookieJar]:
            jar = http.cookiejar.CookieJar()
            opener = urllib.request.build_opener(
                urllib.request.HTTPCookieProcessor(jar)
            )
            request = urllib.request.Request(
                base + "/api/v1/auth/login",
                data=json.dumps(
                    {
                        "email": email,
                        "password": password,
                        "mfa_code": mfa_code,
                    }
                ).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with opener.open(request, timeout=5):
                pass
            return opener, jar

        try:
            admin_email = "owner@coresome.test"
            admin_password = "Owner-Test-Password-42!"
            setup = self.f.service.admin_mfa_begin(admin_email)
            self.f.service.admin_mfa_confirm(
                admin_email, totp_code(setup["secret"], time.time())
            )
            admin, jar = signed_in(
                admin_email,
                admin_password,
                totp_code(setup["secret"], time.time() + 30),
            )
            csrf = next(
                cookie.value for cookie in jar if cookie.name == "coresome_csrf"
            )
            with admin.open(base + "/api/v1/admin/notifications", timeout=5) as response:
                payload = json.loads(response.read())
            self.assertEqual(
                payload["recipient"], "paul.somesan02@gmail.com"
            )

            settings = json.loads(json.dumps(payload["settings"]))
            settings["reminder_interval_s"] = 1800
            missing_csrf = urllib.request.Request(
                base + "/api/v1/admin/notifications",
                data=json.dumps({"settings": settings}).encode(),
                headers={"Content-Type": "application/json"},
                method="PUT",
            )
            with self.assertRaises(urllib.error.HTTPError) as rejected:
                admin.open(missing_csrf, timeout=5)
            self.assertEqual(rejected.exception.code, 403)
            self.assertEqual(
                json.loads(rejected.exception.read())["error"],
                "CSRF_FAILED",
            )

            valid = urllib.request.Request(
                base + "/api/v1/admin/notifications",
                data=json.dumps({"settings": settings}).encode(),
                headers={
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrf,
                },
                method="PUT",
            )
            with admin.open(valid, timeout=5) as response:
                saved = json.loads(response.read())
            self.assertEqual(
                saved["settings"]["reminder_interval_s"], 1800
            )

            test_request = urllib.request.Request(
                base + "/api/v1/admin/notifications/test",
                data=b"{}",
                headers={
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrf,
                },
                method="POST",
            )
            with admin.open(test_request, timeout=5) as response:
                self.assertEqual(response.status, 202)
                queued = json.loads(response.read())
            self.assertTrue(queued["queued"])

            mfa_begin = urllib.request.Request(
                base + "/api/v1/admin/mfa/begin",
                data=b"{}",
                headers={
                    "Content-Type": "application/json",
                    "X-CSRF-Token": csrf,
                },
                method="POST",
            )
            with admin.open(mfa_begin, timeout=5) as response:
                setup = json.loads(response.read())
            self.assertIn("otpauth://totp/", setup["provisioning_uri"])

            customer, _ = signed_in(
                "customer-a@coresome.test", "Customer-A-Password-42!"
            )
            with self.assertRaises(urllib.error.HTTPError) as isolated:
                customer.open(
                    base + "/api/v1/admin/notifications", timeout=5
                )
            self.assertEqual(isolated.exception.code, 403)
            self.assertEqual(
                json.loads(isolated.exception.read())["error"],
                "ADMIN_REQUIRED",
            )
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)


class ControlAlertingStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.database = Database(
            Path(self.temp.name) / "control.db", ROOT / "migrations"
        )
        applied = self.database.migrate()
        self.assertIn("018_phase4_1_email_alerting", applied)
        self.store = AlertingStore(self.database)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_settings_test_queue_and_monitor_report_round_trip(self) -> None:
        defaults = self.store.get_settings()
        self.assertEqual(defaults["recipient"], "paul.somesan02@gmail.com")
        updated = dict(defaults)
        updated["reminder_interval_s"] = 1200
        stored = self.store.update_settings(
            updated, actor="commercial:notifications", now=1_797_760_000
        )
        self.assertEqual(stored["version"], 1)
        self.assertEqual(stored["settings"]["reminder_interval_s"], 1200)

        request_id = "0123456789abcdef0123456789abcdef"
        queued = self.store.enqueue_test(
            request_id, actor="commercial:admin", now=1_797_760_100
        )
        self.assertEqual(queued["status"], "queued")
        self.assertEqual(self.store.pending_tests()[0]["id"], request_id)

        payload = {
            "generated_at": "2026-12-20T12:10:00Z",
            "checks": {
                "controller": {"ok": True, "latency_ms": 12.4},
                "public_ssh": {"ok": True, "port": 2222},
            },
            "failures": [],
            "notification": {
                "configured": False,
                "ready": False,
                "credentials_pending": True,
                "password": "must-not-appear",
            },
            "alert_state": {
                "history": [
                    {
                        "kind": "firing",
                        "summary": "token=synthetic-secret",
                        "measured": {"marker": "safe-marker"},
                    }
                ]
            },
            "fleet_observations": 3,
            "test_results": [
                {
                    "id": request_id,
                    "status": "pending_credentials",
                    "message": "credentials are not configured",
                    "attempted_at": "2026-12-20T12:10:00Z",
                }
            ],
        }
        result = self.store.record_sync(
            "rig2", payload, now=1_797_760_700
        )
        self.assertEqual(result["test_results_processed"], 1)
        status = self.store.status()
        self.assertEqual(status["external"]["host_id"], "rig2")
        serialized = json.dumps(status, sort_keys=True)
        self.assertNotIn("must-not-appear", serialized)
        self.assertNotIn("synthetic-secret", serialized)
        self.assertIn("safe-marker", serialized)
        self.assertEqual(
            status["test_requests"][0]["status"], "pending_credentials"
        )
        self.assertEqual(self.store.pending_tests(), [])

        stale = dict(payload)
        stale["generated_at"] = "2026-12-20T11:59:00Z"
        with self.assertRaisesRegex(ValueError, "older"):
            self.store.record_sync("rig2", stale, now=1_797_760_800)

    def test_founder_relay_claim_delivery_and_acknowledgement_round_trip(self) -> None:
        accepted = self.store.enqueue_founder_messages(
            [
                {
                    "id": "mail-founder-relay-0001",
                    "event_id": "fev-founder-relay-0001",
                    "recipient_email": "paul.somesan02@gmail.com",
                    "subject": "[Coresome] Founder activity",
                    "text_body": "Plain founder notification",
                    "html_body": "<p>Branded founder notification</p>",
                    "message_id": "<founder-relay-0001@coresome.eu>",
                }
            ],
            now=1_797_760_800,
        )
        self.assertEqual(accepted, {"accepted": 1, "queued": 1})
        claimed = self.store.claim_founder_messages(
            "rig2", now=1_797_760_801
        )
        self.assertEqual(len(claimed), 1)
        self.assertEqual(claimed[0]["id"], "mail-founder-relay-0001")
        self.assertEqual(
            self.store.claim_founder_messages("rig2", now=1_797_760_802),
            [],
        )
        reclaimed = self.store.claim_founder_messages(
            "rig2", now=1_797_761_102
        )
        self.assertEqual(len(reclaimed), 1)
        self.assertEqual(reclaimed[0]["attempt"], 2)
        self.assertEqual(
            self.store.founder_message_status(["mail-founder-relay-0001"])[0]["status"],
            "queued",
        )
        self.store.record_sync(
            "rig2",
            {
                "generated_at": "2026-12-20T12:20:00Z",
                "checks": {},
                "failures": [],
                "founder_delivery_results": [
                    {"id": "mail-founder-relay-0001", "status": "delivered"}
                ],
            },
            now=1_797_760_900,
        )
        delivered = self.store.founder_message_status(
            ["mail-founder-relay-0001"]
        )[0]
        self.assertEqual(delivered["status"], "delivered")
        self.assertIsNotNone(delivered["delivered_at"])

    def test_monitor_identity_is_configurable_without_hardcoded_fleet_topology(self) -> None:
        self.assertEqual(allowed_monitor_hosts({}), {"rig2"})
        self.assertEqual(
            allowed_monitor_hosts(
                {"external_monitor_hosts": ["monitor-a", "monitor-b"]}
            ),
            {"monitor-a", "monitor-b"},
        )

    def test_control_plane_routes_require_admin_or_commercial_scope(self) -> None:
        server = CoresomeHTTPServer(
            ("127.0.0.1", 0),
            AdminHandler,
            {
                "config": {
                    "max_connections": 4,
                    "listen_backlog": 16,
                    "external_monitor_hosts": ["rig2"],
                },
                "core": object(),
                "alerting": self.store,
                "admin_token": "a" * 40,
                "commercial_token": "c" * 40,
                "model_cache_token": "m" * 40,
            },
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            request = urllib.request.Request(
                base + "/api/v1/notification-settings",
                headers={"Authorization": "Bearer " + "c" * 40},
            )
            with urllib.request.urlopen(request, timeout=3) as response:
                payload = json.loads(response.read())
            self.assertEqual(
                payload["settings"]["recipient"],
                "paul.somesan02@gmail.com",
            )

            updated = json.loads(json.dumps(payload["settings"]))
            updated["reminder_interval_s"] = 1500
            request = urllib.request.Request(
                base + "/api/v1/notification-settings",
                data=json.dumps({"settings": updated}).encode(),
                headers={
                    "Authorization": "Bearer " + "c" * 40,
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(request, timeout=3) as response:
                saved = json.loads(response.read())
            self.assertEqual(saved["settings"]["reminder_interval_s"], 1500)

            observation_request = urllib.request.Request(
                base + "/api/v1/commercial/observations",
                data=json.dumps(
                    {
                        "source": "coresome-commercial",
                        "generated_at": time.strftime(
                            "%Y-%m-%dT%H:%M:%SZ", time.gmtime()
                        ),
                        "observations": [],
                    }
                ).encode(),
                headers={
                    "Authorization": "Bearer " + "c" * 40,
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with urllib.request.urlopen(observation_request, timeout=3) as response:
                self.assertEqual(response.status, 202)

            denied = urllib.request.Request(
                base + "/api/v1/notification-tests",
                data=json.dumps({
                    "id": "0123456789abcdef0123456789abcdef",
                    "actor": "test",
                }).encode(),
                headers={
                    "Authorization": "Bearer " + "m" * 40,
                    "Content-Type": "application/json",
                },
                method="POST",
            )
            with self.assertRaises(urllib.error.HTTPError) as error:
                urllib.request.urlopen(denied, timeout=3)
            self.assertEqual(error.exception.code, 403)
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=3)

    def test_fleet_observations_scale_to_seventy_gpus_and_use_exact_uuids(self) -> None:
        gpus = []
        for index in range(70):
            gpus.append(
                {
                    "uuid": f"GPU-{index:04d}",
                    "host_id": "future-rig",
                    "host_name": "Future Rig",
                    "model": "NVIDIA GeForce RTX 4090",
                    "commercial_qualified": True,
                    "state": "MINING",
                    "health_status": "ok",
                    "health_detail": "",
                    "temperature_c": 62,
                    "power_draw_w": 280,
                    "instance_id": None,
                    "operator_quarantine": False,
                    "orphaned_local_claim": False,
                    "sanitization_status": "qualified_unsanitized",
                }
            )
        gpus[7]["health_status"] = "unhealthy"
        gpus[7]["health_detail"] = "NVRM Xid: 79 fallen off the bus"
        gpus[42]["temperature_c"] = 91
        overview = {
            "hosts": [
                {
                    "host_id": "future-rig",
                    "name": "Future Rig",
                    "status": "ONLINE",
                    "storage": {"physical_available_bytes": 2 * 1024**4},
                }
            ],
            "gpus": gpus,
            "instances": [],
        }
        from coresome.alerting import default_settings, validate_settings

        observations = build_fleet_observations(
            overview, validate_settings(default_settings())
        )
        categories = [item["category"] for item in observations]
        self.assertEqual(categories.count("fleet.gpu_xid"), 1)
        self.assertEqual(categories.count("fleet.gpu_temperature"), 1)
        self.assertEqual(categories.count("fleet.host_offline"), 0)
        xid = next(item for item in observations if item["category"] == "fleet.gpu_xid")
        self.assertEqual(xid["subject_id"], "GPU-0007")

    def test_old_test_failures_and_historical_gpu_warnings_do_not_page(self) -> None:
        overview = {
            "hosts": [
                {
                    "host_id": "rig2",
                    "name": "Rig 2",
                    "status": "ONLINE",
                    "storage": {"physical_available_bytes": 2 * 1024**4},
                }
            ],
            "gpus": [
                {
                    "uuid": "GPU-known-warning",
                    "host_id": "rig2",
                    "host_name": "Rig 2",
                    "model": "NVIDIA GeForce RTX 4090",
                    "commercial_qualified": True,
                    "state": "MINING",
                    "health_status": "warning",
                    "health_detail": "historical Remapped Rows uncorrectable counter=2",
                    "temperature_c": 70,
                    "operator_quarantine": False,
                    "orphaned_local_claim": False,
                }
            ],
            "instances": [
                {
                    "id": "inst-old-test",
                    "host_id": "rig2",
                    "status": "FAILED",
                    "created_at": "2026-12-19T17:39:02Z",
                    "gpus": [],
                }
            ],
        }
        from coresome.alerting import default_settings, validate_settings

        now = 1_797_760_000  # 2026-12-20T10:13:20Z
        observations = build_fleet_observations(
            overview, validate_settings(default_settings()), now=now
        )
        self.assertEqual(observations, [])

        overview["instances"][0]["created_at"] = "2026-12-20T09:55:00Z"
        recent = build_fleet_observations(
            overview, validate_settings(default_settings()), now=now
        )
        self.assertEqual(len(recent), 1)
        self.assertEqual(recent[0]["category"], "workload.provisioning_failed")
        self.assertTrue(recent[0]["one_shot"])


if __name__ == "__main__":
    unittest.main()
