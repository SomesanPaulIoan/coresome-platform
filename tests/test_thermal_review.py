"""Offline interlock, supervised miner, and authoritative heartbeat checks."""

import contextlib
import io
import json
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from test_phase1_core import CoreFixture

from coresome import thermal_host as h
from coresome import thermal_review as review
from coresome import thermal_supervisor as sup
from coresome.thermal_policy import DEFAULTS


def reading(**overrides):
    return dict(
        {
            "core": 69,
            "fan": 53,
            "margin": 19,
            "minimum": 250,
            "maximum": 380,
            "core_max": 88,
            "slowdown_max": 90,
            "draw": 319,
            "requested": 320,
            "enforced": 320,
            "hw": False,
            "sw": False,
            "brake": False,
            "hw_us": 0,
            "sw_us": 0,
            "brake_us": 0,
        },
        **overrides,
    )


class Controller(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        d = Path(stack.enter_context(tempfile.TemporaryDirectory()))
        self.u = "GPU-12345678-0000-0000-0000-000000000001"
        self.other = self.u[:-1] + "2"
        self.rows = {self.u: reading(), self.other: reading()}
        self.owners = {
            u: {"role": "mining", "container": str(i) * 64}
            for i, u in enumerate(self.rows, 1)
        }
        self.now = 100
        self.ticket = "safety-test-1234"
        self.wall = time.time()

        def write(uid, watts):
            self.assertEqual(uid, self.u)
            self.rows[uid].update(enforced=watts, requested=watts)

        paths = {
            k: d / k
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
        stack.enter_context(
            mock.patch.multiple(
                h,
                **paths,
                policy=lambda cfg: {u: {"mining": 320, "ai": 320} for u in self.rows},
                ownership=lambda cfg: self.owners,
                stop=mock.Mock(return_value=False),
                sensors=lambda prev, wall: {u: dict(r) for u, r in self.rows.items()},
                query=lambda **kwargs: self.rows,
                set_limit=mock.Mock(side_effect=write),
                _run=mock.Mock(return_value="inactive"),
            )
        )
        stack.enter_context(mock.patch.object(sup, "SHARES", d / "shares"))
        stack.enter_context(mock.patch.object(sup, "_services"))
        stack.enter_context(mock.patch.object(time, "monotonic", lambda: self.now))
        stack.enter_context(
            mock.patch.object(time, "time", lambda: self.wall + self.now)
        )
        stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        h.ENABLED.touch()
        h.BOOT.write_text("test-a")
        self.local = d / "local"
        self.local.write_text('{"gpu_claims":{}}')
        h.CONFIG.write_text(json.dumps({"state_file": str(self.local)}))
        for _ in range(14):
            self.tick()

    def tick(self):
        self.now += 5
        h.tick()
        self.assertTrue(h.allowed(self.other, new=True))
        self.assertEqual(self.rows[self.other]["requested"], 320)

    def test_automatic_return_only_after_verified_cooling_and_new_load_window(self):
        self.rows[self.u].update(core=80)
        self.tick()
        h.stop.assert_called_once_with(self.u, self.owners.pop(self.u))
        self.assertEqual(self.rows[self.u]["requested"], 250)
        self.assertFalse(h.allowed(self.u))
        self.rows[self.u].update(core=54, draw=14)
        for _ in range(60):
            self.tick()
            self.assertFalse(h.allowed(self.u))
        with mock.patch.object(h, "_run", side_effect=["enabled", "inactive", "allow-miner", ""]) as run:
            self.tick()
            run.assert_called_with("/usr/bin/systemctl", "--no-block", "start",
                                   "coresome-miner@" + self.u + ".service")
        self.assertTrue(h.allowed(self.u))
        self.assertFalse(h.allowed(self.u, new=True))
        self.owners[self.u] = {"role": "mining", "container": "1" * 64}
        self.rows[self.u].update(core=73, draw=249)
        for _ in range(60):
            self.tick()
            self.assertFalse(h.allowed(self.u, new=True))
        self.tick()
        self.assertTrue(h.allowed(self.u, new=True))
        self.assertEqual(self.rows[self.u]["requested"], 250)

    def trip(self, **kw):
        self.rows[self.u].update(dict({"core": 83, "margin": 4}, **kw))
        self.tick()
        self.assertFalse(h.allowed(self.u))
        h.stop.assert_called_once_with(self.u, self.owners[self.u])
        self.assertEqual(self.rows[self.u]["enforced"], 250)
        return h.snapshot()[self.u].get("review_id")

    def grant(self, incident=None):
        h.review_permissions(
            {
                "server_time": time.time(),
                "thermal_review_ids": {self.u: incident or self.id},
            }
        )

    def cool(self):
        self.id = self.trip()
        self.assertTrue(self.id)
        self.owners.pop(self.u)
        self.rows[self.u].update(core=30, margin=58, draw=19, fan=0)
        for _ in range(62):
            self.tick()
        self.grant()
        self.assertEqual(h.snapshot()[self.u]["review_id"], self.id)
        self.assertFalse(h.allowed(self.u))
        self.assertFalse(h.allowed(self.u, new=True))

    def start(self):
        self.cool()
        sup._arm(self.u, self.id, self.ticket)
        self.assertTrue(sup.consume_start(self.u))
        self.assertFalse(sup.consume_start(self.u))
        self.assertFalse(sup.consume_start(self.other))
        self.owners[self.u] = {"role": "mining", "container": "3" * 64}
        self.rows[self.u].update(core=67, margin=21, draw=249, fan=54)
        h.stop.reset_mock()

    def test_isolated_trip_supervision_and_fresh_ramp(self):
        self.start()
        self.assertFalse(sup._sample(self.u, self.id))
        for i in range(1, 126):
            self.now += 1
            if i % 5 == 0:
                self.grant()
                h.tick()
                self.assertFalse(h.allowed(self.u, new=True))
                self.assertTrue(h.allowed(self.other, new=True))
                self.assertEqual(self.rows[self.u]["requested"], 250)
            if i == 125:
                sup.SHARES.write_text(
                    json.dumps(
                        {"gpus": {self.u: {"last_accepted_epoch": time.time() - 1}}}
                    )
                )
            self.assertEqual(sup._sample(self.u, self.id), i == 125)
        h.stop.assert_not_called()
        rec = json.loads(h.STATE.read_text())["boards"][self.u]
        self.assertFalse(rec["inspection"])
        self.assertNotIn("review_id", rec)
        self.assertIn("review_passed", [r["kind"] for r in rec["events"]])
        self.assertNotIn("inspected", [r["kind"] for r in rec["events"]])
        self.assertFalse(h.allowed(self.u, new=True))
        for _ in range(60):
            self.tick()
            self.assertFalse(h.allowed(self.u, new=True))
            self.assertEqual(self.rows[self.u]["enforced"], 250)
        self.tick()
        self.assertTrue(h.allowed(self.u, new=True))
        self.assertEqual(self.rows[self.u]["enforced"], 260)
        # A recurrence remains physical even after cooldown and episode expiry.
        for _ in range(14):
            self.tick()
        h.stop.reset_mock()
        self.assertIsNone(self.trip(draw=258))

    def test_incomplete_cooling_evidence_is_mandatory(self):
        self.assertIsNone(self.trip(fan=None))
        self.owners.pop(self.u)
        self.rows[self.u].update(core=30, margin=58, draw=18, fan=0)
        for _ in range(62):
            self.tick()
        self.grant("a" * 32)
        with self.assertRaises(ValueError):
            sup._arm(self.u, "a" * 32, self.ticket)
        self.assertFalse(h.allowed(self.u))

    def test_gap_in_coverage_requires_inspection(self):
        self.now += 5
        self.tick()
        self.assertIsNone(self.trip())

    def test_sensor_loss_revokes_pending_review(self):
        self.cool()
        self.rows[self.u]["fan"] = None
        self.tick()
        self.assertNotIn("review_id", h.snapshot()[self.u])
        self.assertFalse(h.allowed(self.u))

    def test_new_claim_or_unapproved_start_denied(self):
        self.cool()
        for incident in ("0" * 32, self.id):
            self.grant(incident)
            if incident == self.id:
                self.local.write_text(json.dumps({"gpu_claims": {self.u: "new"}}))
            with self.assertRaises(ValueError):
                sup._arm(self.u, self.id, self.ticket)
        self.assertFalse(sup.consume_start(self.u))

    def test_disconnected_monitor_lease_revoked(self):
        self.start()
        self.tick()
        self.assertFalse(h.allowed(self.u, new=True))
        self.assertNotIn("review_id", h.snapshot()[self.u])
        h.stop.assert_called_once_with(self.u, {"role": "mining"})

    def test_reboot_invalidates_pending_authority(self):
        self.cool()
        h.BOOT.write_text("test-b")
        self.tick()
        self.assertFalse(h.allowed(self.u))
        self.assertFalse(h.authorized(self.u, self.id))
        self.assertNotIn("review_id", h.snapshot()[self.u])

    def test_revocation_and_expiry(self):
        self.start()
        self.assertTrue(h.authorized(self.u, self.id))
        h.review_permissions({"server_time": time.time()})
        self.assertFalse(h.authorized(self.u, self.id))
        with self.assertRaises(ValueError):
            sup._sample(self.u, self.id)
        self.grant()
        self.now += 16
        self.assertFalse(h.authorized(self.u, self.id))

    def test_no_start_for_stale_or_mismatched_ticket(self):
        self.cool()
        for t in ("", "bad ref", "x" * 65):
            with self.assertRaises(ValueError):
                sup._arm(self.u, self.id, t)
        with self.assertRaises(ValueError):
            sup._arm(self.u, "0" * 32, self.ticket)
        self.assertFalse(sup.consume_start(self.u))

    def test_fan_loss_does_not_allow_retry(self):
        self.start()
        self.assertFalse(sup._sample(self.u, self.id))
        self.rows[self.u].update(fan=0)
        with self.assertRaises(ValueError):
            sup._sample(self.u, self.id)
        sup._abort(self.u, self.id, self.ticket)
        h.stop.assert_called_once_with(self.u, {"role": "mining"})
        rec = json.loads(h.STATE.read_text())["boards"][self.u]
        self.assertTrue(rec["inspection"])
        self.assertNotIn("review_id", rec)
        self.assertEqual(rec["events"][-1]["kind"], "review_aborted")

    def test_timing_out_is_not_a_pass(self):
        self.start()
        self.now += review.TIMEOUT
        with self.assertRaises(ValueError):
            sup._sample(self.u, self.id)
        self.tick()
        self.assertNotIn("review_id", h.snapshot()[self.u])

    def test_controlled_stop_immediately_targets_only_verified_miner(self):
        cid = "7" * 64
        owner = {"role": "mining", "container": cid}
        h._run.return_value = cid
        h.abort_miner(self.u, owner)
        self.assertIn(
            "label=coresome.gpu.uuid=" + self.u, h._run.call_args_list[0].args
        )
        self.assertEqual(
            h._run.call_args_list[-1].args,
            ("/usr/bin/docker", "stop", "--time", "1", cid),
        )
        h._run.reset_mock()
        h._run.return_value = "8" * 64
        h.abort_miner(self.u, owner)
        self.assertEqual(h._run.call_count, 1)
        self.assertFalse(any("stop" in c.args for c in h._run.call_args_list))

    def test_full_foreground_run_aborts_overtemperature(self):
        self.cool()

        def fake_systemctl(*command, **kwargs):
            if "start" in command:
                self.assertEqual(command[-1], sup._unit(self.u))
                self.assertTrue(sup.consume_start(self.u))
                self.owners[self.u] = {"role": "mining", "container": "4" * 64}
                self.rows[self.u].update(core=76, margin=12, draw=249, fan=80)
            return "inactive"

        h._run.side_effect = fake_systemctl
        h.stop.reset_mock()
        with (
            mock.patch.object(sup.os, "geteuid", return_value=0),
            self.assertRaises(ValueError),
        ):
            sup.run(self.u, self.id, self.ticket)
        h.stop.assert_called_once_with(self.u, {"role": "mining"})
        rec = json.loads(h.STATE.read_text())["boards"][self.u]
        self.assertTrue(rec["inspection"])
        self.assertNotIn("trial", rec)
        self.assertNotIn("review_id", rec)
        self.assertEqual(rec["events"][-1]["kind"], "review_aborted")

    def test_no_retry_after_repeat_or_regulator_failure(self):
        self.cool()
        self.rows[self.u].update(core=83, fan=75, margin=4, draw=249)
        self.tick()
        self.assertFalse(h.allowed(self.u))
        self.assertNotIn("review_id", h.snapshot()[self.u])

    def test_early_cap_drift_during_trial_aborts_even_if_corrected(self):
        self.start()
        self.rows[self.u].update(requested=270, enforced=270)
        self.now += 1
        self.grant()
        h.tick()
        self.assertEqual(self.rows[self.u]["enforced"], 250)
        self.assertNotIn("review_id", h.snapshot()[self.u])
        self.assertTrue(h.snapshot()[self.u]["isolate"])

    def test_power_write_failure_cannot_create_review(self):
        h.set_limit.side_effect = RuntimeError()
        self.rows[self.u].update(core=83, margin=4)
        self.tick()
        self.assertNotIn("review_id", h.snapshot()[self.u])
        self.assertTrue(h.snapshot()[self.u]["isolate"])


class Classification(unittest.TestCase):
    def test_rig4_incident_missing_measurements_are_not_inferred(self):
        path = (
            Path(__file__).resolve().parents[1]
            / "docs/evidence/rig4-thermal-20261229/incident.json"
        )
        record = json.loads(path.read_bytes())
        trip = record["thermal_events"][0]
        self.assertEqual(trip["core"], 83)
        self.assertNotIn("fan", trip)
        self.assertFalse(review.sound(trip, DEFAULTS))
        self.assertEqual(
            review.review_reason(
                record["held_state"], {}, 0, owned=False, permitted=True
            ),
            "Physical inspection required",
        )

    def test_clock_movement_or_stale_lease_cannot_authorize(self):
        for now in (9, 14, 251):
            with self.assertRaises(ValueError):
                review.observe(
                    {"started": 10, "seen": 10}, reading(), DEFAULTS, now, None, None
                )

    def test_faults_and_ambiguous_events(self):
        prior = {"coverage_since": 1, "status": "healthy", "cap": 320, "at": 95}
        event = {"status": "critical", "role": "mining", "episodes": [100]}
        r = reading(core=83, margin=4)
        self.assertTrue(review.isolated(prior, event, r, DEFAULTS, 100))
        for override in [
            {"hw": True},
            {"sw": True},
            {"brake": True},
            {"brake_us": 1},
            {"hw_us": None},
            {"sw_us": 2},
            {"fan": 0},
            {"fan": None},
            {"fan": float("nan")},
            {"xid": 79},
            {"core": 84},
            {"core_max": 83},
            {"slowdown_max": None},
            {"margin": 3},
            {"memory": 95},
            {"hotspot": 95},
            {"draw": 340},
            {"failure": "lost"},
        ]:
            with self.subTest(override=override):
                self.assertFalse(
                    review.isolated(prior, event, dict(r, **override), DEFAULTS, 100)
                )
        for key in (
            "maintenance",
            "blocked",
            "inspection",
            "isolate",
            "remote_passed_at",
            "episodes",
        ):
            self.assertFalse(
                review.isolated(dict(prior, **{key: True}), event, r, DEFAULTS, 100)
            )
        self.assertFalse(
            review.isolated(prior, dict(event, role="ai"), r, DEFAULTS, 100)
        )

    def test_trial_abort_conditions(self):
        trial = {
            "seen": 10,
            "started": 10,
            "wall": 100,
            "floor": 250,
            "peak": 25,
            "samples": 0,
            "container": "x",
        }
        sample = reading(requested=250, enforced=250, draw=249)
        for k, v in (
            ("xid", 31),
            ("core", 76),
            ("fan", 0),
            ("hw", True),
            ("enforced", 270),
            ("requested", 320),
            ("margin", 4),
            ("sw_us", 5),
            ("minimum", 200),
        ):
            with self.assertRaises(ValueError):
                review.observe(
                    dict(trial), dict(sample, **{k: v}), DEFAULTS, 11, "x", None
                )
        with self.assertRaises(ValueError):
            review.observe(dict(trial), sample, DEFAULTS, 11, "y", None)
        self.assertFalse(review.observe(dict(trial), sample, DEFAULTS, 11, "x", 102))


class Authorization(unittest.TestCase):
    def test_authority_scoped_to_healthy_unclaimed_board(self):
        f = CoreFixture()
        self.addCleanup(f.close)
        uid, other = f.add_host("rig-a", "aa000000", 2)
        incident = "a" * 32

        def beat(*, health="ok", age=0, mining=True):
            gpu = {
                "uuid": uid,
                "model": "Test GPU",
                "health": {"status": health},
                "mining_enabled": mining,
                "thermal": {
                    "review_id": incident,
                    "blocked": True,
                    "isolate": True,
                    "sample_at": time.time() - age,
                    "status": "inspection",
                },
            }
            return f.core.heartbeat(
                "rig-a",
                {
                    "cpu_threads": 48,
                    "memory_total_mb": 128000,
                    "disk_free_gb": 1800,
                    "gpus": [gpu, dict(gpu, uuid=other)],
                    "local_claims": [],
                },
            ).get("thermal_review_ids", {})

        self.assertEqual(beat(), {})
        f.core.config["thermal_review_uuids_by_host"] = {"rig-a": [uid]}
        self.assertEqual(beat(), {uid: incident})
        self.assertEqual(beat(age=20), {})
        self.assertEqual(beat(mining=False), {})
        self.assertEqual(beat(health="warning"), {})
        f.core.config["quarantined_gpu_uuids"] = {uid: "service"}
        self.assertEqual(beat(), {})
        f.core.config["quarantined_gpu_uuids"] = {}
        self.assertEqual(beat(), {uid: incident})
        self.assertFalse(
            any(g["commercial_qualified"] for g in f.core.overview()["gpus"])
        )
        f.core.set_gpu_operator_state(
            uid, "quarantine", "hardware check", actor="safety"
        )
        self.assertEqual(beat(), {})
