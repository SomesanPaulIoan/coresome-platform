"""Exercise both the feedback law and the host's actual stop/restart boundary."""

import unittest
from unittest import mock

import test_thermal_review as rig
from coresome import thermal_host as host
from coresome.thermal_policy import decide


def step(old, now, temp, role="mining", **kw):
    watts = old.get("cap", 320)
    row = rig.reading(core=temp, minimum=150, requested=watts, enforced=watts, draw=watts - 1)
    row.update(kw)
    return decide(old, row, 320, now, role=role)


class Emergency(unittest.TestCase):
    def setUp(self):
        self.base = step({}, 0, 74)
        self.trip = step(self.base, 5, 80)

    def test_exact_boundary_and_independent_interlocks(self):
        for temp in (76, 77, 78, 79):
            warm = step(self.base, 5, temp)
            self.assertFalse(warm["isolate"])
        for temp in (80, 81, 82):
            s = step(self.base, 5, temp)
            self.assertTrue(s["isolate"] and s["blocked"])
            self.assertEqual(s["cap"], 150)
            self.assertFalse(s.get("inspection"))
        for kwargs in (dict(fan=0), dict(fan=None), dict(xid=32), dict(hw=True), dict(sw=True),
                       dict(brake=True), dict(memory=96), dict(hotspot=95), dict(enforced=300)):
            self.assertTrue(step(self.base, 5, 80, **kwargs)["inspection"])
        for kwargs in (dict(core_max=76), dict(slowdown_max=76)):
            self.assertTrue(step(self.base, 5, 76, **kwargs)["inspection"])
        for kwargs in (dict(hw=None), dict(xid=32), dict(failure="lost"), dict(brake_us=1)):
            self.assertTrue(step(dict(self.trip, brake_us=0), 10, 55, "idle", **kwargs)["inspection"])
        self.assertTrue(step(self.trip, 30, 55, "idle")["inspection"])
        self.assertTrue(step(dict(self.base, inspection=True), 5, 50)["inspection"])

    def test_no_retry_loop_or_restart_of_customer(self):
        state = step(self.base, 5, 80, "ai")
        for t in range(10, 315, 5):
            state = step(state, t, 55, "idle")
            self.assertFalse(state.get("resume_miner"))
        self.assertFalse(state["isolate"])
        self.assertTrue(step(state, 315, 80)["inspection"])
        state = self.trip
        for t in (10, 15, 20):
            state = step(state, t, 80)
        self.assertTrue(state["inspection"])
        self.assertTrue(step(self.base, 5, 80, failure="lost")["inspection"])

    def test_fan_stall_and_stable_reduced_cap(self):
        state = self.base
        for t in range(5, 25, 5):
            state = step(state, t, 73, fan=0)
        self.assertTrue(state["isolate"] and state["inspection"])
        state = step(self.base, 5, 79)
        for t in range(10, 315, 5):
            state = step(state, t, 75)
        self.assertFalse(state["blocked"])
        self.assertLess(state["cap"], 320)

    def test_unit_must_be_enabled_idle_and_unowned(self):
        for value in ("disabled", "masked", "masked-runtime", "static", "enabled"):
            with mock.patch.object(host, "_run", side_effect=[value, "inactive", "allow-miner"]) as run, \
                    mock.patch.object(host, "ENABLED"), mock.patch.object(host, "ownership") as owners:
                uid = "GPU-12345678-0000-0000-0000-000000000001"
                owners.return_value = {uid: {"role": "idle", "allocation": "reserved"}}
                host.resume_miner({}, uid)
                self.assertFalse(any("start" in c.args for c in run.call_args_list))

    def test_tachometer_and_loss_of_previously_supported_telemetry(self):
        from coresome.thermal_sensors import slowest_fan
        lib = mock.Mock()

        def count(_, out):
            out._obj.value = 2
            return 0

        def tach(_, out):
            out._obj.speed = (1520, 0)[out._obj.fan]
            return 0

        lib.nvmlDeviceGetNumFans.side_effect = count
        lib.nvmlDeviceGetFanSpeedRPM.side_effect = tach
        self.assertEqual(slowest_fan(lib, None), 0)
        s = step(self.base, 5, 70, min_fan_rpm=1150)
        self.assertTrue(step(s, 10, 70, min_fan_rpm=None)["blocked"])
        self.assertTrue(step(s, 10, 80, min_fan_rpm=0)["inspection"])
        for t in range(10, 30, 5):
            s = step(s, t, 70, min_fan_rpm=0)
        self.assertTrue(s["isolate"])
        self.assertTrue(s["inspection"])

    def test_temperature_alone_below_stop_does_not_create_permanent_hold(self):
        state = self.base
        for t in range(5, 315, 5):
            state = step(state, t, 79, minimum=310)
        self.assertTrue(state["blocked"])
        self.assertFalse(state.get("inspection"))
        self.assertFalse(state["isolate"])
        for t in range(315, 620, 5):
            state = step(state, t, 74, minimum=310)
        self.assertFalse(state["blocked"])

    def test_isolated_and_recurring_xids_always_fence_the_device(self):
        first = step(self.base, 5, 65, xid=32)
        self.assertIn("First observed Xid 32", first["reason"])
        self.assertTrue(first["inspection"] and first["blocked"] and first["isolate"])
        for next_error in (step(first, 10, 52, xid=32),
                           step(self.base, 10, 52, xid=32, xid_count=2)):
            self.assertIn("Recurrent", next_error["reason"])
            self.assertTrue(next_error["inspection"])


class Rollout(unittest.TestCase):
    def test_only_documented_steps_with_the_same_inventory_and_verified_caps(self):
        from scripts.thermal_recovery.release import verified_steps

        before, after = {"a": 150, "b": 320}, {"a": 160, "b": 320}
        rows = {k: dict(role="mining", blocked=False, isolate=False, sample_at=24,
                        requested=w, enforced=w, cap=w, minimum=150, baseline=320)
                for k, w in after.items()}
        self.assertFalse(verified_steps(before, after, 10, 25, rows))
        rows["a"]["changes"] = [{"from": 150, "to": 160, "at": 18}]
        self.assertTrue(verified_steps(before, after, 10, 25, rows))
        self.assertFalse(verified_steps(before, after, 19, 25, rows))
        self.assertFalse(verified_steps(before, after, 10, 40, rows))
        self.assertFalse(verified_steps(before, dict(after, c=150), 10, 25, rows))
        for key, value in (("role", "ai"), ("blocked", True), ("isolate", True),
                           ("enforced", 151), ("baseline", 150), ("requested", 161)):
            self.assertFalse(verified_steps(before, after, 10, 25,
                                            dict(rows, a={**rows["a"], key: value})))
        rows["a"]["changes"][0]["from"] = 145
        self.assertFalse(verified_steps(before, after, 10, 25, rows))
