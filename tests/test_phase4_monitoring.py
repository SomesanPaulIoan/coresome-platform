from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest import mock

from coresome import alerting
from tests.test_alerting import MockSMTPServer


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "phase2a2" / "external-monitor.py"
SPEC = importlib.util.spec_from_file_location("external_monitor_phase41", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MONITOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MONITOR)
VPS_SPEC = importlib.util.spec_from_file_location(
    "vps_monitor_phase4", ROOT / "scripts" / "phase2a" / "monitor-control-plane.py"
)
assert VPS_SPEC is not None and VPS_SPEC.loader is not None
VPS_MONITOR = importlib.util.module_from_spec(VPS_SPEC)
VPS_SPEC.loader.exec_module(VPS_MONITOR)


def monitor_settings() -> dict:
    value = alerting.default_settings()
    value["reminder_interval_s"] = 300
    for category in ("platform.control_plane", "platform.public_website"):
        value["categories"][category]["min_duration_s"] = 0
    return alerting.public_settings(alerting.validate_settings(value))


class ExternalEmailMonitorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.healthy_checks = {
            "controller": lambda: {"ok": True, "latency_ms": 4.0},
            "production_site": lambda: {
                "ok": True,
                "status": 200,
                "certificate_days_remaining": 60.0,
            },
            "public_website": lambda: {
                "ok": True,
                "status": 200,
                "html_rendered_marker": True,
                "certificate_days_remaining": 50.0,
            },
            "commercial_api": lambda: {
                "ok": True,
                "status": 200,
                "json_contract": True,
            },
            "public_ssh": lambda: {
                "ok": True,
                "port": 2222,
                "host_key_matches": True,
            },
            "backup": lambda: {
                "ok": True,
                "age_s": 120.0,
                "checksum": True,
                "fresh": True,
            },
        }

    def test_check_mapping_tls_warning_and_exact_ssh_fingerprint(self) -> None:
        checks = {
            "controller": {"ok": False, "error": "TimeoutError"},
            "production_site": {
                "ok": True,
                "certificate_days_remaining": 9.5,
            },
            "public_website": {"ok": False, "status": 503},
            "commercial_api": {"ok": False, "json_contract": False},
            "public_ssh": {"ok": False, "host_key_matches": False},
            "backup": {
                "ok": False,
                "checksum": False,
                "fresh": True,
                "age_s": 30.0,
            },
        }
        observations = MONITOR.external_observations(
            checks, monitor_settings(), now=1_797_760_000
        )
        categories = [item["category"] for item in observations]
        self.assertIn("platform.control_plane", categories)
        self.assertIn("platform.public_website", categories)
        self.assertIn("platform.commercial_api", categories)
        self.assertIn("platform.public_ssh", categories)
        self.assertIn("backup.integrity", categories)
        self.assertIn("platform.tls_certificate", categories)
        tls = next(
            item
            for item in observations
            if item["category"] == "platform.tls_certificate"
        )
        self.assertEqual(tls["severity"], "warning")
        self.assertEqual(tls["measured"]["certificate_days_remaining"], 9.5)

        short_lived = {
            "production_site": {
                "ok": True,
                "certificate_days_remaining": 4.95,
                "certificate_lifetime_days": 6.67,
            },
            "public_website": {
                "ok": True,
                "certificate_days_remaining": 4.95,
                "certificate_lifetime_days": 6.67,
            },
        }
        self.assertNotIn(
            "platform.tls_certificate",
            [
                item["category"]
                for item in MONITOR.external_observations(
                    short_lived, monitor_settings(), now=1_797_760_000
                )
            ],
        )

        key_blob = base64.b64encode(b"synthetic-ssh-public-key-blob").decode()
        expected = "SHA256:" + base64.b64encode(
            hashlib.sha256(b"synthetic-ssh-public-key-blob").digest()
        ).rstrip(b"=").decode()
        completed = mock.Mock(
            returncode=0,
            stdout=f"31.97.46.227 ssh-ed25519 {key_blob}\n",
        )
        with mock.patch.object(
            MONITOR, "subprocess"
        ) as process, mock.patch.object(
            MONITOR, "EXPECTED_PUBLIC_SSH_FINGERPRINT", expected
        ):
            process.run.return_value = completed
            result = MONITOR.check_public_ssh()
        self.assertTrue(result["ok"])
        self.assertEqual(result["fingerprint"], expected)

    def test_founder_relay_uses_alerts_sender_and_deduplicates_after_acceptance(self) -> None:
        sent = []

        class FakeTransport:
            def __init__(self, _smtp):
                pass

            def send(self, message):
                sent.append(message)

        smtp = alerting.SMTPConfig(
            host="smtp.example.test",
            port=465,
            from_address="alerts@coresome.eu",
            security="ssl",
        )
        relay = [
            {
                "id": "mail-founder-relay-0002",
                "event_id": "fev-founder-relay-0002",
                "recipient_email": "paul.somesan02@gmail.com",
                "subject": "[Coresome] Founder activity",
                "text_body": "Plain founder message",
                "html_body": "<p>Branded founder message</p>",
                "message_id": "<founder-relay-0002@coresome.eu>",
                "attempt": 1,
            }
        ]
        with tempfile.TemporaryDirectory() as directory, mock.patch.object(
            MONITOR, "SMTPTransport", FakeTransport
        ):
            first = MONITOR.deliver_founder_messages(
                relay, smtp, Path(directory), now=1_797_760_000
            )
            second = MONITOR.deliver_founder_messages(
                relay, smtp, Path(directory), now=1_797_760_060
            )
        self.assertEqual(first[0]["status"], "delivered")
        self.assertEqual(second[0]["status"], "delivered")
        self.assertTrue(second[0].get("recovered"))
        self.assertEqual(len(sent), 1)
        self.assertEqual(
            str(sent[0]["From"]),
            "Coresome Founder Notifications <alerts@coresome.eu>",
        )
        self.assertEqual(sent[0]["To"], "paul.somesan02@gmail.com")
        self.assertEqual(
            sent[0]["Message-ID"], "<founder-relay-0002@coresome.eu>"
        )
        self.assertIn(
            "Branded founder message",
            sent[0].get_body(preferencelist=("html",)).get_content(),
        )

    def test_public_https_checks_validate_rendered_html_and_api_contract(self) -> None:
        with mock.patch.object(
            MONITOR,
            "_https_get",
            return_value={
                "status": 200,
                "content_type": "text/html",
                "body": b"<!doctype html><html><title>Coresome</title></html>",
                "latency_ms": 25.0,
                "certificate_days_remaining": 45.0,
            },
        ):
            website = MONITOR.check_public_website()
        self.assertTrue(website["ok"])
        self.assertTrue(website["html_rendered_marker"])

        api_ok = {
            "status": 200,
            "content_type": "application/json",
            "body": json.dumps(
                {
                    "platform_state": "private-internal-testing",
                    "fleet": {"gpus_installed": 20},
                }
            ).encode(),
            "latency_ms": 20.0,
            "certificate_days_remaining": 45.0,
        }
        with mock.patch.object(MONITOR, "_https_get", return_value=api_ok):
            api = MONITOR.check_commercial_api()
        self.assertTrue(api["ok"])
        self.assertTrue(api["json_contract"])

        api_ok["body"] = b"<html>wrong endpoint</html>"
        with mock.patch.object(MONITOR, "_https_get", return_value=api_ok):
            api = MONITOR.check_commercial_api()
        self.assertFalse(api["ok"])

    def test_backup_check_streams_checksum_and_detects_corruption(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            backup = root / "control-plane-20261220T120000Z.tar.gz.gpg"
            backup.write_bytes(b"synthetic encrypted backup" * 1024)
            digest = hashlib.sha256(backup.read_bytes()).hexdigest()
            Path(f"{backup}.sha256").write_text(
                f"{digest}  {backup.name}\n", encoding="utf-8"
            )
            with mock.patch.object(MONITOR, "BACKUP_DIR", root):
                result = MONITOR.check_backup()
            self.assertTrue(result["ok"])
            self.assertTrue(result["checksum"])

            backup.write_bytes(b"corrupted")
            with mock.patch.object(MONITOR, "BACKUP_DIR", root):
                result = MONITOR.check_backup()
            self.assertFalse(result["ok"])
            self.assertFalse(result["checksum"])

    def test_controller_outage_is_emailed_and_recovery_notification_is_sent(self) -> None:
        controller_ok = {"value": False}
        checks = dict(self.healthy_checks)
        checks["controller"] = lambda: {
            "ok": controller_ok["value"],
            "latency_ms": 4.0,
        }
        synced: list[dict] = []

        def fake_sync(report: dict) -> dict:
            synced.append(report)
            return {
                "settings": monitor_settings(),
                "fleet_observations": [],
                "test_requests": [],
            }

        with MockSMTPServer() as server, tempfile.TemporaryDirectory() as temp:
            smtp = alerting.SMTPConfig(
                host="127.0.0.1",
                port=server.port,
                from_address="alerts@coresome.eu",
                security="none",
                allow_insecure_loopback=True,
            )
            first = MONITOR.run_monitor(
                checkers=checks,
                control_sync=fake_sync,
                smtp_override=smtp,
                root=Path(temp),
                now=1_797_760_000,
            )
            self.assertTrue(first["notification"]["configured"])
            self.assertEqual(len(server.messages), 1)
            self.assertIn("CRITICAL", str(server.messages[0]["raw"]))

            second = MONITOR.run_monitor(
                checkers=checks,
                control_sync=fake_sync,
                smtp_override=smtp,
                root=Path(temp),
                now=1_797_760_001,
            )
            self.assertEqual(len(server.messages), 1)
            self.assertIn("control plane", str(server.messages[0]["raw"]).lower())
            self.assertEqual(
                second["control_sync"]["report"], "ok"
            )

            controller_ok["value"] = True
            third = MONITOR.run_monitor(
                checkers=checks,
                control_sync=fake_sync,
                smtp_override=smtp,
                root=Path(temp),
                now=1_797_760_002,
            )
            self.assertEqual(len(server.messages), 2)
            self.assertIn("RESOLVED", str(server.messages[-1]["raw"]))
            self.assertEqual(third["failures"], [])

    def test_test_email_and_missing_credentials_status(self) -> None:
        requests = [
            {"id": "0123456789abcdef0123456789abcdef", "requested_by": "admin"}
        ]

        def fake_sync(_report: dict) -> dict:
            pending = list(requests)
            requests.clear()
            return {
                "settings": monitor_settings(),
                "fleet_observations": [],
                "test_requests": pending,
            }

        with tempfile.TemporaryDirectory() as temp:
            pending = MONITOR.run_monitor(
                checkers=self.healthy_checks,
                control_sync=fake_sync,
                smtp_loader=lambda: None,
                root=Path(temp),
                now=1_797_760_000,
            )
        self.assertEqual(
            pending["test_results"][0]["status"], "pending_credentials"
        )
        self.assertTrue(pending["notification"]["credentials_pending"])
        self.assertFalse(pending["notification"]["ready"])

        requests.append(
            {"id": "fedcba9876543210fedcba9876543210", "requested_by": "admin"}
        )
        with MockSMTPServer() as server, tempfile.TemporaryDirectory() as temp:
            smtp = alerting.SMTPConfig(
                host="127.0.0.1",
                port=server.port,
                from_address="alerts@coresome.eu",
                security="none",
                allow_insecure_loopback=True,
            )
            delivered = MONITOR.run_monitor(
                checkers=self.healthy_checks,
                control_sync=fake_sync,
                smtp_override=smtp,
                root=Path(temp),
                now=1_797_760_000,
            )
            self.assertEqual(delivered["test_results"][0]["status"], "delivered")
            self.assertTrue(delivered["notification"]["ready"])
            self.assertEqual(len(server.messages), 1)
            self.assertIn("[Coresome] TEST", str(server.messages[0]["raw"]))

    def test_monitor_identity_and_sanitized_report_contains_no_secrets(self) -> None:
        checks = dict(self.healthy_checks)
        checks["controller"] = lambda: {
            "ok": False,
            "error": "TimeoutError",
            "password": "never-print-this",
        }
        reports: list[dict] = []

        def fake_sync(report: dict) -> dict:
            reports.append(json.loads(json.dumps(report)))
            return {
                "settings": monitor_settings(),
                "fleet_observations": [],
                "test_requests": [],
            }

        with tempfile.TemporaryDirectory() as temp:
            report = MONITOR.run_monitor(
                checkers=checks,
                control_sync=fake_sync,
                smtp_loader=lambda: None,
                root=Path(temp),
                now=1_797_760_000,
            )
        serialized = json.dumps(report, sort_keys=True)
        self.assertNotIn("never-print-this", serialized)
        self.assertTrue(reports)

    def test_fleet_monitor_has_no_fixed_host_or_gpu_count(self) -> None:
        overview = {
            "hosts": [{"status": "ONLINE"} for _ in range(7)],
            "gpus": [
                {
                    "gpu_uuid": f"GPU-{index}",
                    "state": "MINING",
                    "health_status": "ok",
                }
                for index in range(35)
            ],
            "events": [],
            "summary": {"instances_active": 3, "stopped_workspaces": 2},
        }
        observation, failures = VPS_MONITOR.observe_fleet(overview)
        self.assertEqual(failures, [])
        self.assertEqual(observation["hosts_total"], 7)
        self.assertEqual(observation["gpus_total"], 35)
        self.assertEqual(observation["platform"]["active_instances"], 3)
        overview["hosts"][0]["status"] = "OFFLINE"
        overview["gpus"][0]["health_status"] = "unhealthy"
        _, failures = VPS_MONITOR.observe_fleet(overview)
        self.assertIn("host_offline", failures)
        self.assertIn("gpu_unhealthy", failures)


if __name__ == "__main__":
    unittest.main()
