"""Private billing evidence must remain complete even if the worker has no result."""
from importlib.util import find_spec
import json
import unittest


@unittest.skipUnless(all(find_spec(k) for k in ("av", "numpy")), "Media environment required")
class Reconcile(unittest.TestCase):
    def setUp(self):
        self.model = "NVIDIA GeForce RTX 4090"
        self.row = dict(name="longcat-dual-rig2-private", started_at=200, stopped_at=3800,
                        gpu_models=[self.model]*2, gpu_count=2, billable_seconds=3600,
                        billable_gpu_seconds=7200, instance_status="TERMINATED", owner="internal-test-owner")
        self.attempt = dict(billing_group="longcat-dual-", rig="rig2", mode="guided",
                            storage_released=True, mining_restored=True, count=2,
                            models=[self.model], closed_intervals=1, ready_seconds=3600,
                            unaffected_miners=3, intervals=[dict(started_at=200, stopped_at=3800,
                                                                 count=2, seconds=3600)])

    def test_count_failures_and_isolate_open_and_unrelated_work(self):
        from scripts.phase30profile.ledger import reconcile
        active = dict(self.row, name="video30profile-rig2-another", instance_status="READY", stopped_at=None)
        other = dict(self.row, name="creative-unrelated")
        data = reconcile([(self.attempt, "hash")], [self.row, other, active])
        self.assertAlmostEqual(data["closed_equivalent_usd"], .7)
        self.assertAlmostEqual(data["accrued_open_equivalent_usd"], .7)
        self.assertEqual(data["closed_intervals"], 1)
        self.assertEqual(data["missing_energy_intervals"], 1)
        self.assertIsNone(data["closed"][0]["observed_gpu_kWh"])
        self.assertNotIn("private", json.dumps(data))
        self.assertNotIn("internal-test-owner", json.dumps(data))
        self.assertFalse(data["closed"][0]["reported_return"])
        with self.assertRaises(ValueError):
            reconcile([], [active, active])
        with self.assertRaises(ValueError):
            reconcile([], [other])

    def test_missing_duplicate_or_unreconciled_receipts_block_accounting(self):
        from scripts.phase30profile.ledger import reconcile
        case = [(self.attempt, "hash")]
        for records, rows in (([], [self.row]), (case, []), (case * 2, [self.row]), (case, [self.row]*2),
                              (case, [dict(self.row, billable_gpu_seconds=3600)]),
                              (case, [dict(self.row, gpu_models=[self.model])]),
                              (case, [dict(self.row, instance_status="READY")]),
                              (case, [dict(self.row, name="longcat-dual-rig3-private")]),
                              ([(dict(self.attempt, mining_restored=False), "hash")], [self.row]),
                              ([(dict(self.attempt, storage_released=False), "hash")], [self.row])):
            with self.assertRaises(ValueError):
                reconcile(records, rows)
