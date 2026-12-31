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


class MiningClock(unittest.TestCase):
    def test_scoped_cleanup_and_ownership(self):
        from pathlib import Path
        import tempfile
        from scripts.phase299.miner_clock import manage, permit, identify
        commands = []
        sensor = dict(model="NVIDIA GeForce RTX 5080",minimum=252,enforced=252,requested=252,
                      baseline=252,isolate=False,status="healthy",core=70,core_stop=80,graphics_mhz=2242)
        with tempfile.TemporaryDirectory() as work:
            marker=Path(work)/"test"
            def run(op,id="1",owner=None,**change):
                manage(op,id*32,marker,2250,commands.append,
                       lambda:permit(dict(sensor,**change),owner or {},op,2250))
            for bad in (dict(owner={"role":"ai"}),dict(owner={"allocation":1}),dict(isolate=True),
                        dict(core_stop=82),dict(core=80),dict(enforced=300)):
                with self.assertRaises(RuntimeError):
                    run("start",**bad)
            run("stop")
            self.assertFalse(commands)
            run("start")
            run("stop","2")
            self.assertTrue(marker.exists())
            run("stop")
            run("stop")
            self.assertEqual(commands,["--lock-gpu-clocks=300,2250","--reset-gpu-clocks"])
            run("adopt",owner=dict(role="mining",container=True))
            self.assertEqual(len(commands),2)
            run("stop")
            self.assertEqual(len(commands),3)
            for device in ("81:00.0","", "GPU-"+"a"*32):
                with self.assertRaises(ValueError):
                    identify(device,"rig3")


class Witness(unittest.TestCase):
    def test_only_exact_verified_recovery_can_explain_new_miner(self):
        from scripts.phase297.reconcile import verified_recoveries
        start = dict(host="test", miner=None, thermal="inspection", orphan=False, eligible=False, claimed=False)
        finish = dict(start, miner="new", thermal="healthy", hashrate=1, eligible=True)
        def verify(a=start, b=finish, claimed=frozenset()):
            return verified_recoveries({"gpu":a},{"gpu":b},claimed,{"gpu"},{"gpu":"new"})
        self.assertEqual(verify(), {"gpu"})
        for key, value in (("miner","old"),("thermal","healthy"),("orphan",True),("claimed",True),("eligible",True)):
            with self.assertRaises(ValueError):
                verify(a={**start,key:value})
        for key, value in (("host","other"),("miner","another"),("thermal","inspection"),("hashrate",0),
                           ("orphan",True),("claimed",True)):
            with self.assertRaises(ValueError):
                verify(b={**finish,key:value})
        with self.assertRaises(ValueError):
            verify(claimed={"gpu"})


class LowMarginHandoff(unittest.TestCase):
    def test_idle_limit_is_local_and_reversible(self):
        import hashlib
        import json
        from unittest.mock import patch
        from scripts.phase299 import handoff
        uid="GPU-test-target"
        settings=dict(host_id="rig2",other={"enabled":True},idle_power_limit_w_by_uuid={"other":210})
        base=json.dumps(settings).encode()
        with patch.object(handoff,"TARGET",hashlib.sha256(uid.encode()).hexdigest()[:16]):
            updated=handoff.config_delta(base,uid)
            cfg=json.loads(updated)
            pair=dict(ai=320,mining=320)
            self.assertEqual(host.workload_limit(cfg,uid,None,pair,"idle"),190)
            for role in ("ai","mining"):
                self.assertEqual(host.workload_limit(cfg,uid,None,pair,role),320)
            self.assertEqual(host.workload_limit(cfg,"other",None,pair,"idle"),210)
            self.assertEqual(json.loads(handoff.config_delta(updated,uid,undo=True)),settings)
            for raw,key in ((base,"other"),(updated,uid),(b'{"host_id":"another"}',uid)):
                with self.assertRaises(ValueError):
                    handoff.config_delta(raw,key)

    def test_return_profiles_are_identity_scoped_and_undo_preserves_other_overrides(self):
        import hashlib
        import json
        from unittest.mock import patch
        from scripts.phase299 import handoff
        keys=("original","return-1","return-2")
        self.assertEqual(len({handoff.identity(k)[0] for k in keys}),3)
        self.assertEqual([handoff.identity(k)[1] for k in keys],["82:00.0","c1:00.0","01:00.0"])
        identity={k:(hashlib.sha256(k.encode()).hexdigest()[:16],"unused") for k in keys}
        raw=b'{"host_id":"rig2"}'
        with patch.object(handoff,"identity",identity.__getitem__):
            for key in keys:
                raw=handoff.config_delta(raw,key,profile=key)
            with self.assertRaises(ValueError):
                handoff.config_delta(raw,"return-1",profile="return-2",undo=True)
            out=json.loads(handoff.config_delta(raw,"return-2",profile="return-2",undo=True))
            self.assertEqual(out[handoff.FIELD],{"original":190,"return-1":190})
