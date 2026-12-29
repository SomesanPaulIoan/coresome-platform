"""Simulated stage grants only. No driver, host profile or customer allocation is touched."""

import hashlib
import unittest
from unittest.mock import patch

from coresome import thermal_host as host
from coresome import thermal_policy as law
from coresome import thermal_sensors as driver

UID = "GPU-12345678-0000-0000-0000-000000000033"
MODEL = "NVIDIA GeForce RTX 4090"
IDENTITY = {"host_id": "rig2", "uuid": UID, "model": MODEL}
KEY = hashlib.sha256(UID.encode()).hexdigest()
PAIR = {"mining": 320, "ai": 320}


def local(value):
    return {"host_id": "rig2", "thermal_stage_w_by_uuid": {UID: {"mining": value, "ai": value}}}


def reading(watts=320, **kw):
    return dict(
        {
            "core": 69,
            "model": MODEL,
            "requested": watts,
            "enforced": watts,
            "margin": 18,
            "minimum": 150,
            "maximum": 600,
            "hw": False,
            "sw": False,
            "brake": False,
        },
        **kw,
    )


def step(state, now, base=360, **kw):
    return law.decide(
        state,
        reading(state.get("cap", 320), **kw),
        base,
        now,
        host_id="rig2",
        uuid=UID,
        role="mining",
    )


class Stages(unittest.TestCase):
    def setUp(self):
        grant = patch.dict(law.RIG2_4090_STAGES, {}, clear=True)
        grant.start()
        self.addCleanup(grant.stop)
        self.add = lambda stages: law.RIG2_4090_STAGES.update({(KEY, "mining"): stages})

    def test_requires_both_release_and_local_operator_with_ordered_stages(self):
        def limit(cfg, role="mining", pair=PAIR):
            return host.workload_limit(cfg, UID, MODEL, pair, role)

        for stages in ((), (320, 360), (320, 330, 360), (320, 340, 360, 380)):
            self.add(stages)
            self.assertEqual(limit(local(360)), 320)
        self.add((320, 340))
        self.assertEqual(limit(local(360)), 320)
        self.assertEqual(limit(local(340)), 340)
        self.add((320, 340, 360))
        self.assertEqual(limit(local(360)), 360)
        for value in (True, "360", 360.0, 350, 370, None):
            self.assertEqual(limit(local(value)), 320)
        self.assertEqual(limit({"host_id": "rig2"}), 320)
        self.assertEqual(limit(local(360), "idle"), 320)
        self.assertEqual(limit(local(360), "ai"), 320)
        self.assertEqual(limit(local(360), pair={"mining": 290, "ai": 285}), 290)
        self.assertEqual(limit(dict(local(360), host_id="rig3")), 320)

    def test_recovery_hold_regulation_and_protection_at_each_stage(self):
        for stages in ((320, 340), (320, 340, 360)):
            self.add(stages)
            state = {}
            for now in range(0, 606, 5):
                state = step(state, now, stages[-1])
                expected = 320 if now < 300 else min(stages[-1], 330 + 10 * ((now - 300) // 60))
                self.assertEqual(state["cap"], expected)
                self.assertFalse(state["blocked"])
            for i, temp in enumerate((72, 73, 74, 75)):
                state = step(state, 610 + i * 5, stages[-1], core=temp)
                self.assertEqual(state["cap"], stages[-1])
            lower = step(state, 630, stages[-1], core=76)
            self.assertEqual(lower["cap"], stages[-1] - 10)
            self.assertFalse(lower["blocked"])
            for danger in (
                {"core": 81},
                {"margin": 2},
                {"brake": True},
                {"margin": None},
                {"core": None},
            ):
                self.assertTrue(step(state, 630, stages[-1], **danger)["blocked"])
            for critical in ({"core": 83}, {"memory": 96}, {"xid": 79}):
                result = step(state, 630, stages[-1], **critical)
                self.assertTrue(result["isolate"])
                self.assertEqual(result["cap"], 150)
            self.assertEqual(step(state, 670, stages[-1])["cap"], 320)
            self.assertEqual(step(dict(state, maintenance=True), 630, stages[-1])["cap"], 320)

    def test_board_identity_role_and_readback_at_scheduler_and_write_boundary(self):
        self.add((320, 340, 360))
        report = dict(
            reading(345),
            blocked=False,
            isolate=False,
            baseline=360,
            role="mining",
            cap=345,
            status="protecting",
            sample_at=100,
        )
        self.assertFalse(law.projection(report, 100, **IDENTITY)["blocked"])
        self.assertTrue(law.projection(report, 116, **IDENTITY)["blocked"])
        self.assertTrue(law.projection(dict(report, enforced=350), 100, **IDENTITY)["blocked"])
        with patch.object(driver.subprocess, "run") as call:
            for override in (
                {"host_id": "rig1"},
                {"uuid": UID[:-1] + "4"},
                {"model": "NVIDIA GeForce RTX 4080 SUPER"},
                {"model": "NVIDIA GeForce RTX 5080"},
                {"host_id": None},
            ):
                identity = dict(IDENTITY, **override)
                self.assertTrue(law.projection(report, 100, **identity)["blocked"])
                with self.assertRaises(ValueError):
                    driver.set_limit(watts=345, role="mining", **identity)
            for role, watts in (("ai", 330), ("idle", 330), ("mining", 361)):
                with self.assertRaises(ValueError):
                    driver.set_limit(watts=watts, role=role, **IDENTITY)
            call.assert_not_called()
            driver.set_limit(watts=345, role="mining", **IDENTITY)
            call.assert_called_once()

    def test_transition_cannot_raise_or_transfer_another_roles_grant(self):
        self.add((320, 340, 360))
        info = {"blocked": False, "isolate": False, "cap": 350, "status": "protecting"}
        with (
            patch.object(host, "lock"),
            patch.object(host, "load_json", return_value=local(360)),
            patch.object(host, "snapshot", return_value={UID: info}),
            patch.object(
                host,
                "query",
                side_effect=[{UID: reading(350)}, {UID: reading(320)}, {UID: reading(240)}],
            ),
            patch.object(host, "set_limit") as write,
        ):
            host.transition({UID: PAIR}, [UID], "ai", False)
            self.assertEqual(write.call_args.args, (UID, 320))
            info["cap"] = 240
            host.transition({UID: PAIR}, [UID], "mining", False)
            write.assert_called_once()

    def test_driver_defaults_unknown_sensors_and_revocation(self):
        self.add((320, 340, 360))
        s = law.decide(
            {}, reading(500), 360, 0, reset=True, host_id="rig2", uuid=UID, role="mining"
        )
        self.assertEqual(s["cap"], 320)
        for t in range(5, 550, 5):
            s = step(s, t)
        self.assertEqual(s["cap"], 360)
        self.assertEqual(step(s, 550, maximum=360, base=340)["cap"], 340)
        self.assertEqual(step(s, 550, hw=None)["cap"], 150)
        for t in range(550, 570, 5):
            s = step(s, t, hw=True)
        self.assertTrue(s["isolate"])
        self.add(())
        self.assertEqual(step({"at": 5, "cap": 360}, 10)["cap"], 320)


class Baseline(unittest.TestCase):
    def test_requires_continuous_progress_and_safe_missing_values(self):
        from scripts.phase25_3 import mining_baseline as report

        samples = [[5, 65, 305, 310, 12], [35, 67, 315, 320, None]]
        result = report.summarize(samples, 0, 60)
        self.assertIsNone(result["minimum_margin_c"])
        self.assertEqual(result["mean_board_w"], 310)
        with self.assertRaises(ValueError):
            report.summarize(samples, 0, 120)
        events = (
            '{"__REALTIME_TIMESTAMP":"5000000","MESSAGE":"event=large.progress proof_per_sec=200T/s"}\n'
            '{"__REALTIME_TIMESTAMP":"9000000","MESSAGE":"event=submit.ack id=9 accepted=true"}'
        )
        with patch.object(report.subprocess, "check_output", return_value=events):
            data = report.progress(UID, 0, 60)
            self.assertEqual(data["mean_t_per_s"], 200)
            self.assertEqual(data["accepted"], 1)
            with self.assertRaises(ValueError):
                report.progress(UID, 0, 70)
