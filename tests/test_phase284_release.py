"""Helper deployment must preserve miner ownership and rental admission holds."""

import hashlib
import unittest

from scripts.phase28_4.release_agent import check_protection


class ReleaseGateTests(unittest.TestCase):
    def setUp(self):
        uid = "fixture"
        self.alias = hashlib.sha256(uid.encode()).hexdigest()[:12]
        state = dict(
            status="protecting", blocked=True, isolate=False, reason="Verifying sustained thermal recovery"
        )
        self.gpu = dict(uuid=uid, state="MINING", thermal=state, commercial_qualified=False)
        self.row = dict(
            **state,
            role="mining",
            core=78,
            core_stop=80,
            minimum=252,
            requested=252,
            enforced=252,
            cap=252,
            baseline=320,
            sample_at=99,
            hw=False,
            sw=False,
            brake=False,
        )

    def verify(self, **kw):
        report = dict(boards={self.alias: self.row}, epoch=100, watchdog_result="success")
        return check_protection([self.gpu], {**report, **kw})

    def test_controller_and_scheduler_must_agree(self):
        self.assertEqual(self.verify(), {self.alias: 252})
        for delta in [
            dict(commercial_qualified=True),
            dict(instance_id="busy"),
            dict(orphaned_local_claim=True),
            dict(state="AVAILABLE"),
            dict(thermal={**self.gpu["thermal"], "blocked": False}),
        ]:
            with self.subTest(delta=delta), self.assertRaises(RuntimeError):
                check_protection(
                    [{**self.gpu, **delta}],
                    dict(boards={self.alias: self.row}, epoch=100, watchdog_result="success"),
                )

    def test_thermal_faults_do_not_pass(self):
        for delta in [
            dict(isolate=True),
            dict(core=80),
            dict(status="inspection"),
            dict(reason="Critical"),
            dict(hw=True),
            dict(sw=True),
            dict(brake=True),
            dict(enforced=253),
            dict(role="ai"),
            dict(sample_at=90),
        ]:
            with self.subTest(delta=delta), self.assertRaises(RuntimeError):
                self.verify(boards={self.alias: {**self.row, **delta}})
        with self.assertRaises(RuntimeError):
            self.verify(watchdog_result="failed")
