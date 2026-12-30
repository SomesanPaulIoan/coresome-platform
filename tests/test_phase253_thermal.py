import json
from pathlib import Path
import tempfile
import time
import threading
from unittest import mock
from coresome import thermal_host as host
from coresome.alerting_store import build_fleet_observations
from coresome.core import CoreError
from coresome.scheduler import SchedulingError
from test_phase1_core import CoreFixture, SSH_KEY
import unittest
from coresome.thermal_policy import decide, eligible, limits


def row(core=74, **kw):
    return dict(
        dict(
            core=core,
            hw=False,
            sw=False,
            brake=False,
            minimum=150,
            maximum=600,
            requested=320,
            enforced=320,
            margin=10,
        ),
        **kw,
    )


def sample(state, now, core=74, **kwargs):
    return decide(state, row(core, requested=state.get("cap", 320), **kwargs), 320, now)


class Feedback(unittest.TestCase):
    def test_device_minimum_profile_survives_cooldown_without_clearing_inspection(self):
        from coresome import power_profiles

        target = "GPU-11111111-2222-3333-4444-555555555555"
        peer = "GPU-11111111-2222-3333-4444-555555555556"
        profiles = power_profiles.parse(
            [f"{target}|pearl|01|250", f"{peer}|pearl|02|320"], {}
        )
        model = "NVIDIA GeForce RTX 5080"
        reading = row(62, model=model, minimum=250, maximum=380, requested=250, enforced=250)
        for role in ("idle", "ai", "mining"):
            baseline = host.workload_limit({}, target, model, profiles[target], role)
            self.assertEqual(baseline, 250)
            self.assertEqual(host.workload_limit({}, peer, model, profiles[peer], role), 320)
            for held in (False, True):
                state = {"inspection": held, "cap": 320}
                for t in range(0, 1201, 5):
                    state = decide(state, reading, baseline, t, reset=t == 0)
                    self.assertEqual(state["cap"], 250)
                    self.assertEqual(state["isolate"], held)
                    self.assertEqual(state["blocked"], held)
                trip = decide(state, {**reading, "core": 83}, baseline, 1205)
                self.assertTrue(trip["inspection"] and trip["isolate"] and trip["blocked"])

    def test_deadband_and_stabilization(self):
        s = {}
        for t in range(0, 100, 5):
            s = sample(s, t, 72 + t % 4)
            self.assertEqual(s["cap"], 320)
        s = sample(s, 100, 76)
        self.assertEqual(s["cap"], 310)
        for t in range(105, 130, 5):
            s = sample(s, t, 76)
            self.assertEqual(s["cap"], 310)
        for t in range(130, 155, 5):
            s = sample(s, t, 76)
        self.assertEqual(s["cap"], 300)
        self.assertFalse(s["blocked"])
        for t in range(155, 350, 5):
            s = sample(s, t, 75)
        self.assertEqual(s["cap"], 300)

    def test_urgent_and_recovery(self):
        for kw in [dict(core=79), dict(margin=0), dict(sw=True), dict(brake=True)]:
            s = sample({}, 0, **kw)
            self.assertTrue(s["blocked"])
            self.assertLessEqual(s["cap"], 300)
            before = s["cap"]
            for t in range(5, 305, 5):
                s = sample(s, t, 71)
                self.assertEqual(s["cap"], before)
            s = sample(s, 305, 71)
            self.assertEqual(s["cap"], before + 10)
            for t in range(310, 365, 5):
                s = sample(s, t, 70)
                self.assertEqual(s["cap"], before + 10)
            self.assertEqual(sample(s, 365, 70)["cap"], before + 20)

    def test_slowdown_and_critical(self):
        for kw in [
            dict(core=83),
            dict(core=77, core_max=77),
            dict(memory=93, memory_max=92),
            dict(hotspot=95),
        ]:
            s = sample({}, 0, **kw)
            self.assertTrue(s["isolate"])
            self.assertEqual(s["cap"], 150)
            self.assertTrue(sample(s, 5, 50)["inspection"])
        for key, duration in (("hw", 15), ("sw", 60)):
            s = {}
            for t in range(0, duration, 5):
                s = sample(s, t, 65, **{key: True})
                self.assertFalse(s["isolate"])
            self.assertTrue(sample(s, duration, 65, **{key: True})["isolate"])

    def test_unavailable_stale_or_restarted(self):
        s = sample({}, 0, 76)
        for t in range(5, 305, 5):
            s = sample(s, t, 67)
        self.assertEqual(sample(s, 340, 65)["cap"], 310)
        for t in [345, 350, 355]:
            s = sample(s, t, None)
            self.assertTrue(s["blocked"])
            self.assertLessEqual(s["cap"], 310)
        self.assertTrue(s["isolate"])
        self.assertFalse(eligible({"blocked": False, "sample_at": 0}, 16))
        self.assertFalse(eligible(None, 0))
        self.assertFalse(eligible({"blocked": False, "sample_at": 20}, 0))

    def test_profile_envelope_and_chatter(self):
        s = decide({}, row(76, minimum=315), 320, 5)
        self.assertEqual(s["cap"], 315)
        self.assertEqual(decide({}, row(), 600, 0)["cap"], 320)
        self.assertTrue(decide({}, row(minimum=330), 320, 0)["blocked"])
        self.assertEqual(decide({}, row(), 240, 10)["cap"], 240)
        self.assertTrue(sample(sample({}, 0, 70, memory=80), 5, 70, memory=None)["blocked"])
        for bad in [
            dict(target=80),
            dict(target=True),
            dict(margin=1),
            dict(critical=70),
            dict(watts=360),
        ]:
            with self.assertRaises(ValueError):
                limits(bad)


class LocalProtection(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        base = Path(d.name)
        self.uid = "GPU-12345678-0000-0000-0000-000000000001"
        self.other = self.uid[:-1] + "2"
        paths = {
            k: base / k
            for k in (
                "LATEST",
                "STATE",
                "ROOT",
                "RUNTIME",
                "ENABLED",
                "BOOT",
                "CONFIG",
                "SETTINGS",
            )
        }
        self.rows = {self.uid: row(), self.other: row(73)}
        self.owners = {u: {"role": "mining"} for u in self.rows}
        self.profiles = {u: dict(ai=300, mining=320) for u in self.rows}

        def write(uid, watts):
            self.rows[uid].update(enforced=watts, requested=watts)

        self.resolve = host.ownership
        patch = mock.patch.multiple(
            host,
            **paths,
            policy=lambda cfg: self.profiles,
            ownership=lambda cfg: self.owners,
            sensors=lambda prev, wall: {u: dict(v) for u, v in self.rows.items()},
            query=lambda: self.rows,
            set_limit=mock.Mock(side_effect=write),
            stop=mock.Mock(side_effect=lambda uid, owner: owner["role"] == "ai"),
        )
        patch.start()
        self.addCleanup(patch.stop)
        host.ENABLED.touch()
        host.BOOT.write_text("test-a")
        host.CONFIG.write_text("{}")

    def test_reboot_role_change_and_foreign_change(self):
        self.rows[self.uid].update(core=76)
        host.tick()
        self.assertTrue(host.thermal_change(self.uid, 320, 310))
        self.assertFalse(host.thermal_change(self.uid, 290, 310))
        self.assertEqual(self.rows[self.other]["requested"], 320)
        host.transition(self.profiles, [self.uid], "ai", False)
        self.assertEqual(self.rows[self.uid]["requested"], 300)
        host.transition(self.profiles, [self.uid], "mining", False)
        host.tick()
        self.assertEqual(self.rows[self.uid]["requested"], 300)
        host.BOOT.write_text("test-b")
        self.assertFalse(host.allowed(self.uid))
        self.rows[self.uid].update(requested=320, enforced=320, core=65)
        with mock.patch.object(host, "_run"):
            host.tick(boot=True)
        self.assertEqual(self.rows[self.uid]["requested"], 300)
        self.assertEqual(self.rows[self.other]["requested"], 300)
        host.stop.assert_not_called()

    def test_emergency_isolation_and_stop_receipt(self):
        self.owners[self.uid] = dict(role="ai", instance="inst", allocation="a", container="c")
        self.rows[self.uid].update(core=84)
        host.tick()
        host.stop.assert_called_once_with(self.uid, self.owners[self.uid])
        self.assertFalse(host.allowed(self.uid))
        self.assertTrue(host.allowed(self.other))
        self.assertEqual(self.rows[self.uid]["requested"], 150)
        payload = dict(
            gpus=[{"uuid": self.uid}],
            instances=[
                dict(instance_id="inst", allocation_id=a, running=False) for a in ("a", "b")
            ],
        )
        host.attach(payload)
        self.assertIn("thermal_stop_at", payload["instances"][0])
        self.assertNotIn("thermal_stop_at", payload["instances"][1])
        with self.assertRaises(ValueError):
            host.transition(self.profiles, [self.uid], "ai", False)

    def test_disappearance_and_unverified_write(self):
        del self.rows[self.uid]
        self.rows[self.other]["core"] = 78
        host.set_limit.side_effect = RuntimeError()
        host.tick()
        self.assertEqual(host.stop.call_count, 2)
        for u in self.profiles:
            self.assertFalse(host.allowed(u, new=True))

    def test_guard_does_not_duplicate_a_fresh_sample(self):
        host.tick()
        with mock.patch.object(host, "sensors", side_effect=AssertionError()):
            host.tick(watchdog=True)
        self.assertTrue(host.allowed(self.uid, new=True))

    def test_containment_requires_matching_owner(self):
        host.CONFIG.write_text(
            json.dumps(
                {
                    "gpu_claims": {self.uid: "a"},
                    "allocations": {
                        "a": {
                            "allocation_id": "a",
                            "instance_id": "i",
                            "desired_state": "RUNNING",
                        }
                    },
                }
            )
        )
        for label in ["other", "a"]:
            line = "c" * 64 + "||" + label + "|i|" + self.uid + "|instance|true"
            with mock.patch.object(host, "_run", return_value=line):
                if label == "other":
                    with self.assertRaises(ValueError):
                        self.resolve({"state_file": str(host.CONFIG)})
                else:
                    self.assertEqual(
                        self.resolve({"state_file": str(host.CONFIG)})[self.uid]["container"],
                        "c" * 64,
                    )


class Admission(unittest.TestCase):
    def setUp(self):
        self.f = CoreFixture()
        self.addCleanup(self.f.close)
        self.core = self.f.core
        (self.uid,) = self.f.add_host("rig-a", "aa000000", 1)
        self.request = dict(
            name="canary",
            image="coresome/cuda-ubuntu:phase1",
            gpu_count=1,
            ssh_public_key=SSH_KEY,
        )
        self.report = dict(
            row(),
            sample_at=time.time(),
            status="healthy",
            cap=320,
            baseline=320,
            blocked=False,
            isolate=False,
        )

    def beat(self, report):
        gpu = dict(
            uuid=self.uid,
            model="Test GPU",
            vram_mb=16000,
            health={"status": "ok"},
            mining_active=True,
            mining_enabled=True,
        )
        if report is not None:
            gpu["thermal"] = report
        return self.core.heartbeat(
            "rig-a",
            dict(cpu_threads=48, memory_total_mb=128000, disk_free_gb=1800, gpus=[gpu]),
        )

    def test_block_stale_missing_and_readmit(self):
        for r in [
            dict(self.report, blocked=True),
            dict(self.report, sample_at=time.time() - 17),
            None,
            dict(self.report, isolate=True),
            dict(self.report, core=None),
        ]:
            self.beat(r)
            self.assertFalse(self.core.overview()["gpus"][0]["commercial_qualified"])
            with self.assertRaises(SchedulingError):
                self.core.scheduler.create_instance(self.request)
        self.beat(self.report)
        self.assertTrue(self.core.overview()["gpus"][0]["commercial_qualified"])
        self.assertNotIn("thermal", self.core.overview()["gpus"][0]["topology"])
        self.assertEqual(
            self.core.scheduler.create_instance(self.request)["status"], "PROVISIONING"
        )

    def test_adaptive_board_allocates_only_after_recovery(self):
        report = dict(
            self.report,
            status="protecting",
            cap=240,
            requested=240,
            enforced=240,
            cooling_advisory=True,
            core=69,
            margin=8,
        )
        self.beat(dict(report, blocked=True))
        with self.assertRaises(SchedulingError):
            self.core.scheduler.create_instance(self.request)
        self.beat(report)
        self.assertTrue(self.core.overview()["gpus"][0]["commercial_qualified"])
        self.assertEqual(
            self.core.scheduler.create_instance(self.request)["status"], "PROVISIONING"
        )

    def test_stricter_settings_survive_heartbeat(self):
        for scope, threshold in (("host", 74), ("gpu", 73)):
            change = dict(
                reason="Inspection ticket",
                scope=scope,
                limits={"target": threshold, "recover": threshold - 3},
            )
            self.core.tighten_thermal_policy(self.uid, change, "admin")
            self.assertEqual(
                self.beat(self.report)["thermal_limits"][self.uid]["target"], threshold
            )
        for values in (
            {"target": 74},
            {"target": 76},
            {"watts": 320},
            {"margin": 1},
            {"critical": 65},
        ):
            with self.assertRaises(CoreError):
                self.core.tighten_thermal_policy(self.uid, dict(change, limits=values), "admin")

    def test_dedup_and_billing_interruption(self):
        event = dict(at=time.time(), kind="urgent", reason="Low margin", role="mining")
        for _ in range(2):
            self.beat(dict(self.report, events=[event]))
        alerts = build_fleet_observations(self.core.overview(), {})
        self.assertEqual(sum(a["condition"] == "thermal_urgent" for a in alerts), 1)
        inst = self.core.scheduler.create_instance(self.request)
        self.f.complete("rig-a", "prepare_gpus", {"prepared_at": time.time()})
        ready = time.time()
        self.f.complete(
            "rig-a",
            "provision_instance",
            dict(
                ready_at=ready,
                ssh_host="100.64.0.1",
                ssh_port=22000,
                container_name="coresome-instance-test",
                latencies_s={},
            ),
        )
        db = self.core.database.connect()
        self.addCleanup(db.close)
        self.assertEqual(
            db.execute(
                "SELECT COUNT(*) FROM system_events WHERE kind='thermal_protection'"
            ).fetchone()[0],
            1,
        )
        allocation = db.execute(
            "SELECT allocation_id FROM instances WHERE id=?", (inst["id"],)
        ).fetchone()[0]
        metric = dict(
            instance_id=inst["id"],
            running=False,
            thermal_stop_at=ready + 2,
            allocation_id=allocation,
        )
        with self.core.database.transaction(db):
            self.core._ingest_instance_metrics(
                db, "rig-a", [dict(metric, allocation_id="another")], ready + 3
            )
            self.assertIsNone(db.execute("SELECT stopped_at FROM usage_intervals").fetchone()[0])
            self.core._ingest_instance_metrics(db, "rig-a", [metric], ready + 7)
            self.core._ingest_instance_metrics(db, "rig-a", [metric], ready + 10)
        state = db.execute("SELECT status FROM instances WHERE id=?", (inst["id"],)).fetchone()[0]
        self.assertEqual(state, "INTERRUPTED")
        self.assertEqual(db.execute("SELECT COUNT(*) FROM gpu_claims").fetchone()[0], 1)
        self.assertEqual(
            db.execute("SELECT stopped_at FROM usage_intervals").fetchone()[0],
            ready + 2,
        )


class Escalation(unittest.TestCase):
    def test_hot_episode_cooldown_and_maintenance(self):
        state = {}
        for t in range(0, 945, 5):
            state = sample(state, t, 79 if t in (0, 315, 630) else 70)
        self.assertTrue(state["maintenance"])
        self.assertEqual(state["status"], "protecting")
        self.assertFalse(state["blocked"])
        cap = state["cap"]
        for t in range(945, 1535, 5):
            state = sample(state, t, 60)
            self.assertEqual(cap, state["cap"])
        self.assertEqual(sample(state, 1535, 60)["cap"], cap + 5)
        for t in range(1535, 4250, 5):
            state = sample(state, t, 60)
        self.assertFalse(state["maintenance"])
        self.assertEqual(state["episodes"], [])

    def test_existing_advisory_requires_fresh_stability_at_reduced_power(self):
        old = dict(
            maintenance=True,
            urgent_latch=True,
            status="inspection",
            at=995,
            steady_since=0,
            cap=240,
            last_change=0,
            cool=0,
            blocked=True,
        )
        s = old
        for t in range(1000, 1300, 5):
            s = sample(s, t, 75, margin=6)
            self.assertTrue(s["blocked"])
            self.assertEqual(s["cap"], 240)
        s = sample(s, 1300, 75, margin=6)
        self.assertFalse(s["blocked"])
        self.assertTrue(s["maintenance"])
        self.assertEqual(s["cap"], 240)
        self.assertTrue(sample(s, 1305, 70, margin=3)["blocked"])
        for t in range(1000, 1350, 5):
            old = sample(dict(old, inspection=True), t, 60)
        self.assertTrue(old["blocked"] and old["isolate"])
        self.assertEqual(old["cap"], 150)

    def test_recovery_interruption_and_counters(self):
        for interrupt in [
            dict(margin=5),
            dict(hw=True),
            dict(brake=True),
            dict(hw_us=1001),
            dict(brake_us=1001),
            dict(margin=None),
        ]:
            s = dict(hw_us=1000, brake_us=1000)
            s = sample(s, 0, margin=3)
            for t in range(5, 305, 5):
                s = sample(s, t, 74)
            s = sample(s, 305, 74, **interrupt)
            self.assertTrue(s["blocked"])
            self.assertTrue(sample(s, 310, 74)["blocked"])
        s = sample({}, 0, 74, hw=False, brake=False, sw=False)
        self.assertTrue(sample(s, 5, 74, hw=None, brake=False, sw=False)["blocked"])

    def test_reboot_and_gap_do_not_clear_safety_hold(self):
        s = sample({}, 0, 81)
        for t in range(5, 305, 5):
            s = sample(s, t, 70)
        for t, reset in [(500, False), (10, True)]:
            self.assertTrue(decide(s, row(70), 320, t, reset=reset)["blocked"])

    def test_fast_rise_reacts_before_declining_temperature(self):
        warm = cooling = sample({}, 0, 77)
        for t in range(5, 35, 5):
            warm = sample(warm, t, 77 + t // 15)
            cooling = sample(cooling, t, 77 if t < 15 else 76)
        self.assertLess(warm["cap"], cooling["cap"])
        self.assertEqual(cooling["cap"], 310)
        self.assertEqual(warm["cap"], 280)
        self.assertEqual(sample({}, 0, 75)["cap"], 320)
        self.assertEqual(sample({}, 0, 80)["cap"], 150)
        self.assertTrue(sample({}, 0, 80)["isolate"])
        self.assertTrue(sample({}, 0, 55, memory=94)["blocked"])

    def test_previous_cool_time_does_not_authorize_recovery_after_loss(self):
        state = sample({}, 0, 77)
        for t in range(5, 305, 5):
            state = sample(state, t, 62)
        state = sample(state, 305, 62, margin=None)
        self.assertTrue(state["blocked"])
        self.assertEqual(sample(state, 310, 62)["cap"], state["cap"])

    def test_unavailable_sensor_and_floor(self):
        bad = dict(row(), requested=None)
        for i in range(3):
            s = decide({} if i == 0 else s, bad, 320, 5 * i)
        self.assertTrue(s["isolate"])
        s = sample({}, 0, 81, minimum=310)
        for t in range(5, 125, 5):
            s = sample(s, t, 81, minimum=310)
        self.assertEqual(s["cap"], 310)
        self.assertTrue(s["inspection"])

    def test_admin_only_read_and_confirmed_change(self):
        from commercial.service import CommercialService, ServiceError

        api = CommercialService.__new__(CommercialService)
        api.infra = mock.Mock()
        api.infra.overview.return_value = {
            "gpus": [dict(uuid="board", thermal={"core": 72}, secret="hidden")]
        }
        for auth in (None, {"user": {"role": "customer", "status": "APPROVED"}}):
            with self.assertRaises(ServiceError):
                api.admin_thermal(auth)
            with self.assertRaises(ServiceError):
                api.admin_tighten_thermal_policy(auth, "board", {})
        admin = {"user": {"role": "admin", "status": "APPROVED", "id": "operator"}}
        self.assertNotIn("secret", api.admin_thermal(admin)["boards"][0])
        with self.assertRaises(ServiceError):
            api.admin_tighten_thermal_policy(admin, "board", dict(confirm_gpu_uuid="different"))
        api.infra.thermal_policy.assert_not_called()
        api.database = mock.MagicMock()
        api._connection = mock.MagicMock()
        api._audit = mock.Mock()
        update = dict(reason="Inspection", scope="gpu", limits={"urgent": 79})
        api.admin_tighten_thermal_policy(admin, "board", dict(confirm_gpu_uuid="board", **update))
        api.infra.thermal_policy.assert_called_once_with("board", update)
        api._audit.assert_called_once()


class HeartbeatDuringProvisioning(unittest.TestCase):
    def test_locked_lifecycle_does_not_stop_fresh_heartbeat(self):
        from coresome.agent import Agent

        agent = object.__new__(Agent)
        agent.stop_event = threading.Event()
        agent.config_lock = threading.Lock()
        agent.heartbeat_interval = 0.01
        blocked, release, sent = (threading.Event() for _ in range(3))
        samples = []

        def hold():
            blocked.set()
            release.wait(3)

        def sample_host():
            if blocked.is_set() and not release.is_set():
                samples.append(time.monotonic())
                if len(samples) >= 3:
                    sent.set()

        def run_commands():
            try:
                self.assertTrue(sent.wait(2))
                self.assertGreater(samples[-1], samples[0])
            finally:
                release.set()

        agent.heartbeat_once = sample_host
        agent.command_loop = run_commands
        agent.workloads = mock.Mock()
        agent.workloads.reconcile_local.return_value = {}
        agent.workloads.ensure_miners_disabled_for_claims.side_effect = hold
        agent.workloads.reconcile_running_containers.return_value = {"restarted": [], "errors": []}
        agent.run()
        agent.workloads.prune_expired_access_keys.assert_called_once()
        agent.workloads.reconcile_running_containers.assert_called_once()
