from __future__ import annotations

import base64
from email import message_from_string
from email.policy import default as email_policy
import json
import os
from pathlib import Path
import socket
import stat
import tempfile
import threading
import time
import unittest

from coresome import alerting


class MockSMTPServer:
    """Small SMTP/ESMTP server used to verify the real stdlib client path."""

    def __init__(self, username: str = "", password: str = "") -> None:
        self.username = username
        self.password = password
        self.messages: list[dict[str, object]] = []
        self._stop = threading.Event()
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen(8)
        self._listener.settimeout(0.1)
        self.port = int(self._listener.getsockname()[1])
        self._thread = threading.Thread(target=self._serve, daemon=True)

    def __enter__(self) -> "MockSMTPServer":
        self._thread.start()
        return self

    def __exit__(self, *_args: object) -> None:
        self._stop.set()
        self._listener.close()
        self._thread.join(timeout=2)

    @staticmethod
    def _reply(stream, value: str) -> None:
        stream.write(value.encode("ascii"))
        stream.flush()

    def _authenticate_plain(self, encoded: str) -> bool:
        try:
            decoded = base64.b64decode(encoded, validate=True).decode("utf-8")
            _identity, username, password = decoded.split("\x00", 2)
        except Exception:
            return False
        return username == self.username and password == self.password

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                connection, _address = self._listener.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                connection.settimeout(3)
                reader = connection.makefile("rb")
                writer = connection.makefile("wb")
                self._reply(writer, "220 localhost Coresome mock ESMTP\r\n")
                sender = ""
                recipients: list[str] = []
                authenticated = not self.username
                while True:
                    raw = reader.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", "replace").rstrip("\r\n")
                    command, _, argument = line.partition(" ")
                    command = command.upper()
                    if command == "EHLO":
                        self._reply(
                            writer,
                            "250-localhost\r\n250-AUTH PLAIN\r\n250 SIZE 1048576\r\n",
                        )
                    elif command == "HELO":
                        self._reply(writer, "250 localhost\r\n")
                    elif command == "AUTH":
                        if argument.upper().startswith("PLAIN "):
                            ok = self._authenticate_plain(argument.split(" ", 1)[1])
                        else:
                            ok = False
                        authenticated = ok
                        self._reply(writer, "235 authenticated\r\n" if ok else "535 denied\r\n")
                    elif command == "MAIL":
                        if not authenticated:
                            self._reply(writer, "530 authentication required\r\n")
                        else:
                            sender = argument.partition(":")[2].strip()
                            if sender.startswith("<"):
                                sender = sender[1:].split(">", 1)[0]
                            recipients = []
                            self._reply(writer, "250 sender accepted\r\n")
                    elif command == "RCPT":
                        if not authenticated:
                            self._reply(writer, "530 authentication required\r\n")
                        else:
                            recipient = argument.partition(":")[2].strip()
                            if recipient.startswith("<"):
                                recipient = recipient[1:].split(">", 1)[0]
                            recipients.append(recipient)
                            self._reply(writer, "250 recipient accepted\r\n")
                    elif command == "DATA":
                        if not authenticated or not recipients:
                            self._reply(writer, "503 sequence error\r\n")
                            continue
                        self._reply(writer, "354 end data with <CR><LF>.<CR><LF>\r\n")
                        chunks: list[bytes] = []
                        while True:
                            data_line = reader.readline()
                            if not data_line or data_line == b".\r\n":
                                break
                            if data_line.startswith(b".."):
                                data_line = data_line[1:]
                            chunks.append(data_line)
                        self.messages.append(
                            {
                                "from": sender,
                                "to": list(recipients),
                                "raw": b"".join(chunks).decode("utf-8", "replace"),
                            }
                        )
                        self._reply(writer, "250 queued\r\n")
                    elif command == "RSET":
                        sender = ""
                        recipients = []
                        self._reply(writer, "250 reset\r\n")
                    elif command == "NOOP":
                        self._reply(writer, "250 ok\r\n")
                    elif command == "QUIT":
                        self._reply(writer, "221 bye\r\n")
                        break
                    else:
                        self._reply(writer, "502 unsupported\r\n")
            except OSError:
                pass
            finally:
                try:
                    connection.close()
                except OSError:
                    pass


class RecordingTransport:
    def __init__(self, failures: int = 0) -> None:
        self.failures = failures
        self.messages: list[object] = []

    def send(self, message: object) -> None:
        if self.failures:
            self.failures -= 1
            raise OSError("synthetic SMTP outage")
        self.messages.append(message)


def observation(**overrides: object) -> dict[str, object]:
    value: dict[str, object] = {
        "category": "fleet.host_offline",
        "subject_id": "rig3",
        "subject_name": "Rig 3",
        "condition": "offline",
        "summary": "Rig 3 is not answering mTLS health checks.",
        "host": "rig3",
        "measured": {"last_seen_age_s": 180},
    }
    value.update(overrides)
    return value


class AlertingTests(unittest.TestCase):
    def settings(self, **changes: object) -> dict[str, object]:
        value = alerting.default_settings()
        value.update(changes)
        return alerting.validate_settings(value)

    def test_settings_cover_categories_and_fix_the_owner_recipient(self) -> None:
        settings = self.settings(
            reminder_interval_s=600,
            categories={
                **alerting.default_settings()["categories"],
                "fleet.host_offline": {
                    "enabled": True,
                    "severity": "critical",
                    "min_duration_s": 30,
                },
            },
        )
        self.assertEqual(settings["recipient"], "paul.somesan02@gmail.com")
        self.assertEqual(settings["categories"]["fleet.host_offline"]["min_duration_s"], 30)
        self.assertIn("fleet.host_offline", settings["categories"])
        self.assertIn("security.suspicious_auth", settings["categories"])
        with self.assertRaises(ValueError):
            self.settings(recipient="someone-else@example.invalid")

    def test_real_smtp_loopback_delivery_renders_branded_test_message(self) -> None:
        password = "synthetic-smtp-password-4f6c"
        with MockSMTPServer("mailer", password) as server, tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            password_path = root / "smtp-password"
            password_path.write_text(password + "\n", encoding="utf-8")
            password_path.chmod(0o600)
            config_path = root / "smtp.json"
            config_path.write_text(
                json.dumps(
                    {
                        "host": "127.0.0.1",
                        "port": server.port,
                        "from_address": "alerts@coresome.ai",
                        "username": "mailer",
                        "password_file": str(password_path),
                        "security": "none",
                        "timeout_s": 5,
                    }
                ),
                encoding="utf-8",
            )
            config_path.chmod(0o600)
            smtp = alerting.load_smtp_config(
                config_path, allow_insecure_loopback=True
            )
            self.assertIsNotNone(smtp)
            assert smtp is not None
            self.assertNotIn(password, repr(smtp))
            settings = self.settings(admin_url="http://100.119.169.43:8443/admin?tab=notifications")
            result = alerting.send_test_email(
                settings, smtp, "request-12345678", now=1_800_000_000
            )
            self.assertEqual(result["status"], "delivered")
            self.assertEqual(len(server.messages), 1)
            envelope = server.messages[0]
            self.assertEqual(envelope["to"], ["paul.somesan02@gmail.com"])
            self.assertEqual(envelope["from"], "alerts@coresome.ai")
            raw = str(envelope["raw"])
            message = message_from_string(raw, policy=email_policy)
            self.assertEqual(
                message["Subject"], "[Coresome] TEST — Email notification delivery"
            )
            self.assertEqual(message["To"], "paul.somesan02@gmail.com")
            self.assertEqual(message["X-Coresome-Event"], "test")
            self.assertEqual(message.get_content_type(), "multipart/alternative")
            bodies = [
                part.get_content()
                for part in message.walk()
                if part.get_content_type() in {"text/plain", "text/html"}
            ]
            combined = "\n".join(bodies)
            for required in (
                "paul.somesan02@gmail.com",
                "Coresome.ai",
                "Europe/Bucharest",
                "UTC",
                "Severity",
                "Incident",
                "Recommended operator action",
                "CNS-TEST-",
            ):
                self.assertIn(required, combined)
            self.assertNotIn(password, raw)
            self.assertNotIn(password, json.dumps(result))

    def test_smtp_configuration_rejects_loose_files_and_plaintext_remote_hosts(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "smtp.json"
            path.write_text(
                json.dumps(
                    {
                        "host": "smtp.example.invalid",
                        "from_address": "alerts@coresome.ai",
                        "security": "none",
                    }
                ),
                encoding="utf-8",
            )
            path.chmod(0o600)
            with self.assertRaises(ValueError):
                alerting.load_smtp_config(path)
            path.write_text(
                json.dumps(
                    {
                        "host": "smtp.example.invalid",
                        "from_address": "alerts@coresome.ai",
                        "security": "starttls",
                    }
                ),
                encoding="utf-8",
            )
            path.chmod(0o644)
            if os.geteuid() == 0:
                with self.assertRaises(ValueError):
                    alerting.load_smtp_config(path)

    def test_minimum_duration_deduplication_grouping_reminder_and_recovery(self) -> None:
        settings = self.settings(reminder_interval_s=600, grouping_window_s=120)
        state = alerting.new_state()
        first = observation()
        second = observation(
            category="platform.public_ssh",
            subject_id="public-ssh",
            subject_name="Coresome public SSH",
            host=None,
        )
        alerting.evaluate_observations(state, [first, second], settings, now=1_000)
        self.assertEqual(state["outbox"], [])
        self.assertEqual(state["incidents"].__len__(), 2)

        queued = alerting.evaluate_observations(
            state, [first, second], settings, now=1_061
        )
        self.assertEqual(len(queued), 2)
        self.assertEqual(len(state["outbox"]), 2)
        host_event = next(
            event
            for event in state["outbox"]
            if event["incidents"][0]["category"] == "fleet.host_offline"
        )
        host_message = alerting.render_email(
            host_event, settings, sender="alerts@coresome.ai"
        )
        self.assertEqual(host_message["Subject"], "[Coresome] CRITICAL — Rig 3 is offline")

        self.assertEqual(
            alerting.evaluate_observations(
                state, [first, second], settings, now=1_062
            ), [],
        )
        transport = RecordingTransport()
        smtp = alerting.SMTPConfig(
            host="127.0.0.1",
            port=1,
            from_address="alerts@coresome.ai",
            security="none",
            allow_insecure_loopback=True,
        )
        outcomes = alerting.deliver_outbox(
            state, settings, smtp, transport=transport, now=1_063
        )
        self.assertEqual({item["status"] for item in outcomes}, {"delivered"})
        self.assertEqual(len(transport.messages), 2)

        alerting.evaluate_observations(state, [first, second], settings, now=1_200)
        self.assertEqual(state["outbox"], [])
        alerting.evaluate_observations(state, [first, second], settings, now=1_664)
        self.assertTrue(
            any(event["kind"] == "reminder" for event in state["outbox"])
        )
        alerting.deliver_outbox(state, settings, smtp, transport=transport, now=1_665)

        alerting.evaluate_observations(state, [], settings, now=1_700)
        resolved = [event for event in state["outbox"] if event["kind"] == "resolved"]
        self.assertEqual(len(resolved), 2)
        resolved_host = next(
            event
            for event in resolved
            if event["incidents"][0]["category"] == "fleet.host_offline"
        )
        self.assertEqual(
            alerting.render_email(
                resolved_host, settings, sender="alerts@coresome.ai"
            )["Subject"],
            "[Coresome] RESOLVED — Rig 3 is back online",
        )

    def test_grouping_combines_incidents_in_the_same_category_group(self) -> None:
        settings = self.settings(grouping_window_s=300)
        settings["categories"]["fleet.host_offline"]["min_duration_s"] = 0
        settings["categories"]["fleet.gpu_failure"]["min_duration_s"] = 0
        state = alerting.new_state()
        first = observation()
        second = observation(
            category="fleet.gpu_failure",
            subject_id="GPU-synthetic",
            subject_name="GPU synthetic",
            condition="xid_79",
            gpu="GPU-synthetic",
        )
        alerting.evaluate_observations(state, [first], settings, now=2_000)
        alerting.evaluate_observations(state, [first, second], settings, now=2_030)
        self.assertEqual(len(state["outbox"]), 1)
        event = state["outbox"][0]
        self.assertTrue(event["grouped"])
        self.assertEqual(len(event["incidents"]), 2)
        rendered = alerting.render_email(
            event, settings, sender="alerts@coresome.ai"
        )
        self.assertIn("2 incidents require attention", rendered["Subject"])

    def test_maintenance_window_suppresses_expected_alerts(self) -> None:
        start = "2026-12-20T10:00:00Z"
        end = "2026-12-20T11:00:00Z"
        settings = self.settings(
            maintenance_windows=[
                {
                    "start": start,
                    "end": end,
                    "categories": ["fleet.host_offline"],
                    "subjects": ["rig3"],
                    "reason": "approved maintenance",
                }
            ]
        )
        inside = 1_797_762_600  # 2026-12-20T10:30:00Z
        state = alerting.new_state()
        alerting.evaluate_observations(state, [observation()], settings, now=inside)
        self.assertEqual(state["outbox"], [])
        incident = next(iter(state["incidents"].values()))
        self.assertTrue(incident["suppressed"])
        self.assertEqual(incident["suppressed_reason"], "approved maintenance")
        alerting.evaluate_observations(
            state, [observation()], settings, now=inside + 3_700
        )
        self.assertEqual(len(state["outbox"]), 1)

    def test_retry_is_bounded_and_next_cycle_waits_for_reminder(self) -> None:
        settings = self.settings(reminder_interval_s=3_600)
        settings["categories"]["fleet.host_offline"]["min_duration_s"] = 0
        state = alerting.new_state()
        alerting.evaluate_observations(state, [observation()], settings, now=10_000)
        transport = RecordingTransport(failures=99)
        smtp = alerting.SMTPConfig(
            host="127.0.0.1",
            port=1,
            from_address="alerts@coresome.ai",
            security="none",
            allow_insecure_loopback=True,
        )
        now = 10_000
        for delay in (0, 60, 300, 900, 3_600):
            now += delay
            alerting.deliver_outbox(
                state, settings, smtp, transport=transport, now=now
            )
        self.assertEqual(state["outbox"], [])
        self.assertEqual(state["history"][-1]["final_status"], "failed")
        self.assertEqual(state["delivery"]["failed_24h"], 1)
        incident = next(iter(state["incidents"].values()))
        self.assertEqual(incident["delivery_status"], "failed")

        self.assertEqual(
            alerting.evaluate_observations(
                state, [observation()], settings, now=now + 10
            ), [],
        )
        alerting.evaluate_observations(
            state, [observation()], settings, now=now + 3_601
        )
        self.assertEqual(state["outbox"][-1]["kind"], "reminder")

    def test_missing_credentials_are_reported_without_claiming_delivery(self) -> None:
        settings = self.settings()
        settings["categories"]["fleet.host_offline"]["min_duration_s"] = 0
        state = alerting.new_state()
        alerting.evaluate_observations(
            state, [observation()], settings, now=100_000
        )
        outcomes = alerting.deliver_outbox(state, settings, None, now=100_001)
        self.assertEqual(outcomes, [])
        self.assertEqual(state["outbox"][0]["delivery_status"], "pending_credentials")
        self.assertFalse(state["delivery"]["configured"])
        self.assertTrue(state["delivery"]["credentials_pending"])
        self.assertFalse(state["delivery"]["ready"])
        summary = alerting.snapshot_summary(
            state, settings, smtp_configured=False
        )
        self.assertEqual(summary["recipient"], "paul.somesan02@gmail.com")
        self.assertTrue(summary["delivery"]["credentials_pending"])

    def test_rendering_redacts_synthetic_secret_values_from_text_and_html(self) -> None:
        settings = self.settings()
        settings["categories"]["fleet.host_offline"]["min_duration_s"] = 0
        state = alerting.new_state()
        alerting.evaluate_observations(
            state,
            [
                observation(
                    summary="diagnostic password=SuperSecretSynthetic42 token: abc123",
                    measured={
                        "marker": "SYNTHETIC-MARKER-7e91",
                        "password": "SuperSecretSynthetic42",
                    },
                )
            ],
            settings,
            now=50_000,
        )
        message = alerting.render_email(
            state["outbox"][0], settings, sender="alerts@coresome.ai"
        )
        combined = "\n".join(
            part.get_content()
            for part in message.walk()
            if part.get_content_type() in {"text/plain", "text/html"}
        )
        self.assertIn("SYNTHETIC-MARKER-7e91", combined)
        self.assertNotIn("SuperSecretSynthetic42", combined)
        self.assertNotIn("abc123", combined)
        self.assertIn("[redacted]", combined)

    def test_state_file_is_private_and_round_trips(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "state.json"
            state = alerting.new_state()
            state["incidents"]["fingerprint"] = {"category": "fleet.host_offline"}
            alerting.save_state(path, state)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
            loaded = alerting.load_state(path)
            self.assertIn("fingerprint", loaded["incidents"])
            self.assertEqual(loaded["version"], 4)

    def test_discrete_workload_failure_notifies_once_without_false_recovery(self) -> None:
        settings = self.settings()
        settings["categories"]["workload.provisioning_failed"][
            "min_duration_s"
        ] = 0
        state = alerting.new_state()
        failed = observation(
            category="workload.provisioning_failed",
            subject_id="inst-synthetic-001",
            subject_name="Customer instance inst-synthetic",
            condition="status:FAILED",
            one_shot=True,
        )
        self.assertEqual(
            len(
                alerting.evaluate_observations(
                    state, [failed], settings, now=70_000
                )
            ),
            1,
        )
        self.assertEqual(len(state["outbox"]), 1)
        self.assertEqual(
            alerting.evaluate_observations(
                state, [failed], settings, now=70_060
            ),
            [],
        )
        self.assertEqual(len(state["outbox"]), 1)
        alerting.evaluate_observations(state, [], settings, now=70_120)
        self.assertFalse(
            any(event["kind"] == "resolved" for event in state["outbox"])
        )


if __name__ == "__main__":
    unittest.main()
