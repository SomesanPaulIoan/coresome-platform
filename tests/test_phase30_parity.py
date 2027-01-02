"""Private qualification, never exercise a scheduler in unit tests."""
import base64
import json
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

from scripts.phase30parity import launch, switch
from scripts.phase30parity.recipes import comparison


def step(family="longcat", stem="test", pictures=32, *, change=None):
    files = {f"{stem}.{suffix}": base64.b64encode(suffix.encode()).decode()
             for suffix in ("mp4", "npz")}
    video = dict(output=stem+".mp4", frames=pictures, distinct=pictures)
    runs = [dict(video=video)]
    raw = dict(files=files, artifacts={name: switch.digest(base64.b64decode(value))
                                       for name, value in files.items()}, time_remaining=9,
               guard=False, exact_devices=True, phase="returned", setup=dict(complete_samples=1),
               memory_events=dict(oom_kill=0), profiles=[dict(runs=runs)], runs=runs)
    if change:
        change(raw)
    code = "print(" + repr("CORESOME_QUALIFICATION_JSON=" + json.dumps(raw)) + ")"
    return family, "Masterpiece" if family == "longcat" else "Quality", code, 1000, stem, pictures


class SwitchTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def simulate(self, *steps, job=switch.worker):
        return switch.run(steps, ["board2", "board3"], 6000, self.root, b"source",
                          sample=lambda ids: [270, 19], launch=job)

    def test_return_preserves_project_and_previous_results(self):
        a = step()
        b = step("t2v", "wan", 33)
        result = self.simulate(a, b, a, step("i2v", "wan", 33))
        self.assertEqual(result["result"], "returned")
        self.assertEqual(len(result["artifacts"]), 8)
        self.assertEqual(len(result["project"]), 9)
        for previous, current in zip(result["steps"], result["steps"][1:]):
            self.assertEqual(previous["project_after"], current["previous"])
            self.assertEqual(current["before_mib"], previous["after_mib"])
        self.assertEqual(result["steps"][0]["program"], result["steps"][2]["program"])
        switch.verify_project(self.root, result["project"])

    def test_oom_preserves_last_good_take_and_failed_evidence(self):
        result = self.simulate(step(), step("i2v", change=lambda r: r["memory_events"].update(oom_kill=1)), step())
        self.assertEqual([x["status"] for x in result["steps"]], ["complete", "failed"])
        self.assertIn("01-longcat-test.mp4", result["artifacts"])
        self.assertEqual(result["result"], "partial")
        switch.verify_project(self.root, result["project"])

    def test_thermal_trip_stops_rotation(self):
        result = self.simulate(step(change=lambda r: r.update(guard=True)), step())
        self.assertTrue(result["guard"])
        self.assertEqual(len(result["steps"]), 1)

    def test_bad_output_proof(self):
        result = self.simulate(step(change=lambda r: r["artifacts"].update({"test.mp4": "wrong"})))
        self.assertFalse(result["artifacts"])
        self.assertEqual(result["fault"], "ValueError")

    def test_duplicate_pictures(self):
        result = self.simulate(step(change=lambda r: r["runs"][0]["video"].update(distinct=31)))
        self.assertEqual(result["result"], "partial")

    def test_existing_asset_changed(self):
        def modify(*args):
            (self.root / "cast0.png").write_bytes(b"unexpected")
            return switch.worker(*args)
        result = self.simulate(step(), step(), job=modify)
        self.assertEqual(result["result"], "partial")
        self.assertFalse(result["artifacts"])

    def test_asset_is_immutable(self):
        for name in ("/tmp/bad", "../bad", ".", "..", ""):
            with self.assertRaises(ValueError):
                switch.commit_asset(self.root, {}, name, b"bad")
        (self.root / "frame").symlink_to(self.root / "absent")
        with self.assertRaises(FileExistsError):
            switch.commit_asset(self.root, {}, "frame", b"video")

    def test_releases_are_per_device(self):
        with self.assertRaises(TimeoutError):
            switch.quiescent(["x", "y"], [270, 19], time.monotonic(), lambda ids: [15, 170])
        with self.assertRaises(ValueError):
            switch.quiescent(["x", "y"], [270, 19], time.monotonic(), lambda ids: [15])

    def test_unrelated_or_hot_board(self):
        for report in ("a, 11, 72\nc, 0, 68", "a, 0, 70\nb, 0, 80", "a, 0, 54\na, 0, 54"):
            with patch.object(switch.subprocess, "check_output", return_value=report):
                with self.assertRaises(ValueError):
                    switch.boards(["a", "b"])

    def test_child_time_limit(self):
        with self.assertRaises(switch.subprocess.TimeoutExpired):
            switch.worker("import time;time.sleep(5)", .1, self.root)

    def test_private_budget(self):
        self.assertEqual(0, launch.budget([], "rig3", 2, launch.LIMIT))
        for rig, count in (("rig4", 2), ("rig1", 1), ("rig3", 3)):
            with self.assertRaises(ValueError):
                launch.budget([], rig, count, launch.LIMIT)
            with self.assertRaises(ValueError):
                comparison(rig, count)
        for stopped, seconds in ((None, 1), (True, 601), (True, 0), (True, float("nan"))):
            with self.assertRaises(ValueError):
                launch.budget([dict(name=launch.PREFIX+"rig3-abc", stopped_at=stopped, gpu_count=2,
                                    billable_seconds=seconds)], "rig3", 2, launch.LIMIT)

    def test_no_shared_host(self):
        view = dict(hosts=[dict(host_id="rig3", status="ONLINE", operator_state="NORMAL", scheduling_enabled=True)],
                    gpus=[dict(host_id="rig3", state="MINING") for _ in range(6)], instances=[])
        self.assertTrue(launch.idle(view, "rig3"))
        view["instances"].append(dict(status="READY", host_id="rig3"))
        self.assertFalse(launch.idle(view, "rig3"))
        view["instances"].clear()
        view["hosts"][0]["operator_state"] = "MAINTENANCE"
        self.assertFalse(launch.idle(view, "rig3"))
