from __future__ import annotations

import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "phase2a2" / "external-monitor.py"
SPEC = importlib.util.spec_from_file_location("external_monitor_phase4", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
MONITOR = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MONITOR)
VPS_SPEC = importlib.util.spec_from_file_location(
    "vps_monitor_phase4", ROOT / "scripts" / "phase2a" / "monitor-control-plane.py"
)
assert VPS_SPEC is not None and VPS_SPEC.loader is not None
VPS_MONITOR = importlib.util.module_from_spec(VPS_SPEC)
VPS_SPEC.loader.exec_module(VPS_MONITOR)


class Phase4MonitoringTests(unittest.TestCase):
    def test_alert_config_supports_webhook_and_telegram(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "alerts.json"
            path.write_text(
                json.dumps(
                    {
                        "channels": [
                            {
                                "type": "webhook",
                                "name": "owner-webhook",
                                "url": "https://alerts.example.invalid/hook",
                                "token_file": "/etc/coresome-alerting/token",
                                "severities": ["critical"],
                            },
                            {
                                "type": "telegram",
                                "name": "owner-telegram",
                                "chat_id": "12345",
                                "bot_token_file": "/etc/coresome-alerting/telegram.token",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )
            channels = MONITOR.load_alert_channels(path)
        self.assertEqual(
            [channel["name"] for channel in channels],
            ["owner-webhook", "owner-telegram"],
        )

    def test_alert_config_rejects_insecure_webhook(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "alerts.json"
            path.write_text(
                json.dumps(
                    {
                        "channels": [
                            {
                                "type": "webhook",
                                "name": "unsafe",
                                "url": "http://alerts.example.invalid/hook",
                            }
                        ]
                    }
                ),
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                MONITOR.load_alert_channels(path)

    def test_alerts_deduplicate_remind_and_send_recovery(self) -> None:
        channels = [
            {
                "type": "webhook",
                "name": "owner",
                "url": "https://alerts.example.invalid/hook",
                "severities": ["critical"],
            }
        ]
        delivered: list[tuple[str, str]] = []

        def fake_delivery(event: dict, selected: list[dict]) -> list[dict]:
            delivered.append((event["event"], event["summary"]))
            return [
                {"channel": channel["name"], "ok": True, "status": 204}
                for channel in selected
            ]

        failing = {"controller": {"ok": False}, "production_site": {"ok": True}, "backup": {"ok": True}}
        healthy = {"controller": {"ok": True}, "production_site": {"ok": True}, "backup": {"ok": True}}
        with tempfile.TemporaryDirectory() as temp, mock.patch.object(
            MONITOR, "ALERT_ROOT", Path(temp)
        ), mock.patch.object(MONITOR, "deliver_event", side_effect=fake_delivery):
            state, attempted = MONITOR.process_alerts(
                failing, channels=channels, now=1_000_000
            )
            self.assertEqual(len(attempted), 1)
            self.assertIn("controller", state["active"])

            _, attempted = MONITOR.process_alerts(
                failing, channels=channels, now=1_000_060
            )
            self.assertEqual(attempted, [])

            _, attempted = MONITOR.process_alerts(
                failing,
                channels=channels,
                now=1_000_000 + MONITOR.REMINDER_S + 1,
            )
            self.assertEqual(len(attempted), 1)
            self.assertEqual(attempted[0]["event"], "firing")

            state, attempted = MONITOR.process_alerts(
                healthy,
                channels=channels,
                now=1_000_000 + MONITOR.REMINDER_S + 61,
            )
            self.assertEqual(len(attempted), 1)
            self.assertEqual(attempted[0]["event"], "resolved")
            self.assertEqual(state["active"], {})
        self.assertEqual([item[0] for item in delivered], ["firing", "firing", "resolved"])

    def test_failed_delivery_is_retried_without_state_secret_exposure(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            token_path = Path(temp) / "token"
            token_path.write_text("super-secret-token\n", encoding="utf-8")
            commands: list[tuple[str, dict]] = []

            def fake_post(url: str, payload: dict, headers: dict) -> dict:
                commands.append((url, headers))
                return {"ok": True, "status": 204}

            channel = {
                "type": "webhook",
                "name": "owner",
                "url": "https://alerts.example.invalid/hook",
                "token_file": str(token_path),
                "severities": ["critical"],
            }
            event = {
                "created_at": "2026-12-20T00:00:00Z",
                "event": "firing",
                "fingerprint": "controller:1",
                "severity": "critical",
                "source": "test",
                "summary": "controller failed",
                "check": "controller",
                "result": {"ok": False},
            }
            with mock.patch.object(MONITOR, "_post_json", side_effect=fake_post):
                results = MONITOR.deliver_event(event, [channel])
        self.assertEqual(results, [{"channel": "owner", "ok": True, "status": 204}])
        self.assertEqual(commands[0][1]["Authorization"], "Bearer super-secret-token")
        self.assertNotIn("super-secret-token", json.dumps(results))

    def test_fleet_monitor_has_no_fixed_host_or_gpu_count(self) -> None:
        overview = {
            "hosts": [
                {"status": "ONLINE"} for _ in range(7)
            ],
            "gpus": [
                {"gpu_uuid": f"GPU-{index}", "state": "MINING", "health_status": "ok"}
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
