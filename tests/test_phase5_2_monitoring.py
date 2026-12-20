from __future__ import annotations

import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path

from coresome.alerting_store import AlertingStore
from coresome.database import Database


ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "migrations"


class CommercialObservationMonitoringTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.database = Database(
            Path(self.temporary.name) / "control.db", MIGRATIONS
        )
        self.database.migrate()
        self.store = AlertingStore(self.database)

    def tearDown(self) -> None:
        self.database.close()
        self.temporary.cleanup()

    def test_sanitized_commercial_observations_reach_external_monitor_context(self) -> None:
        now = time.time()
        result = self.store.record_commercial_observations(
            {
                "source": "coresome-commercial",
                "generated_at": datetime.fromtimestamp(
                    now, timezone.utc
                ).isoformat().replace("+00:00", "Z"),
                "observations": [
                    {
                        "category": "billing.payment_webhook_failed",
                        "subject_id": "revolut-webhook",
                        "condition": "retry_pending",
                        "severity": "error",
                        "summary": "Synthetic webhook failure",
                        "measured": {
                            "failed_events": 2,
                            "token": "must-be-redacted",
                        },
                    },
                    {
                        "category": "fleet.host_offline",
                        "subject_id": "not-allowed",
                        "condition": "spoofed",
                    },
                ],
            },
            now=now,
        )
        self.assertEqual(result["observations"], 1)
        context = self.store.sync_context(
            {"hosts": [], "gpus": [], "instances": []}
        )
        observed = [
            item
            for item in context["fleet_observations"]
            if item.get("category") == "billing.payment_webhook_failed"
        ]
        self.assertEqual(len(observed), 1)
        self.assertEqual(observed[0]["severity"], "error")
        self.assertNotIn("must-be-redacted", str(observed[0]))

    def test_older_or_excessively_large_observation_reports_are_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.store.record_commercial_observations(
                {"generated_at": "not-a-date", "observations": []}
            )
        with self.assertRaises(ValueError):
            self.store.record_commercial_observations(
                {
                    "generated_at": datetime.now(timezone.utc).isoformat(),
                    "observations": [{}] * 51,
                }
            )


if __name__ == "__main__":
    unittest.main()
