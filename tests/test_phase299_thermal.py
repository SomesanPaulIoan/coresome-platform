import unittest
from scripts.phase299 import telemetry
from coresome import thermal_host as host
from coresome.thermal_policy import decide


def read(old, seconds, core, *, role="mining", **overrides):
    w = old.get("cap", 275)
    sensor = dict(minimum=252, maximum=360, requested=w, enforced=w, core=core,
                  margin=88-core, fan=60, min_fan_rpm=2050, hw=False, sw=False, brake=False)
    sensor.update(overrides)
    return decide(old, sensor, 320, seconds, role=role)


class Cooling(unittest.TestCase):
    def test_only_reduce_for_confirmed_rise(self):
        for role, expected in (("mining", 270), ("ai", 270), ("idle", 275)):
            s = read({}, 0, 70, role=role)
            s = read(s, 5, 74, role=role)
            self.assertEqual(s["cap"], 275)
            for t, core in ((10, 73), (25, 75)):
                self.assertEqual(read(s, t, core, role=role)["cap"], 275)
            s = read(s, 10, 75, role=role)
            self.assertEqual(s["cap"], expected)
            self.assertFalse(s["isolate"])
            if role != "idle":
                for t in (15, 20, 25):
                    s = read(s, t, 77)
                self.assertLess(s["cap"], 270)
        s = {}
        for t in range(0, 601, 5):
            s = read(s, t, 74 + (t//5) % 2)
        self.assertEqual(s["cap"], 275)

    def test_alert_is_early_deduplicated_and_never_waives_shutdown(self):
        s = {"cap": 252}
        for t in range(0, 121, 5):
            s = read(s, t, 79 if t%15 else 78)
            self.assertEqual(host.floor_warning(s, t, 10000+t), t == 120)
            self.assertFalse(s.get("inspection"))
        self.assertFalse(host.floor_warning(s, 125, 10125))
        self.assertNotIn("floor_since", read(s, 125, 75))
        self.assertNotIn("floor_since", read(s, 125, 78, enforced=260))
        self.assertEqual(read(s, 160, 78)["floor_since"], 160)
        s = read(s, 125, 80)
        self.assertTrue(s["isolate"])
        self.assertFalse(host.floor_warning(s, 125, 12000))
        for t in range(130, 431, 5):
            s = read(s, t, 48, role="idle")
        self.assertTrue(s["resume_miner"])
        s = read(s, 435, 80)
        self.assertIn("minimum power", s["reason"])
        self.assertTrue(s["inspection"] and s["blocked"] and s["isolate"])
        for t in range(440, 1441, 5):
            s = read(s, t, 48, role="idle")
            self.assertFalse(s.get("resume_miner"))
            self.assertTrue(s["isolate"])

    def test_recovery_needs_headroom_and_no_heating_spike(self):
        s = {}
        for t in range(0, 300, 5):
            s = read(s, t, 66)
        s = read(s, 300, 71)
        self.assertEqual(s["cap"], 275)
        for t in range(305, 351, 5):
            s = read(s, t, 70)
        self.assertEqual(s["cap"], 285)

    def test_parse_no_freeform_data(self):
        line = {"__REALTIME_TIMESTAMP":"123456789", "_PID":"2"}
        result = telemetry.readings([
            dict(line,MESSAGE="event=submit.ack accepted=true owner=test"),
            dict(line,MESSAGE="event=submit.ack accepted=false"),
            dict(line,MESSAGE="| RTX 5080 | 1 | test | test | 215.3T | 1/2/3 | 2/0(1) | 79C | 252/252W | 62% | test |"),
            dict(line,MESSAGE=None),dict(line,MESSAGE="nothing else")])
        self.assertEqual(result["records"][0]["ths"], 215.3)
        self.assertEqual([x["accepted"] for x in result["submissions"]], [True,False])
        self.assertNotIn("test", str(result))
