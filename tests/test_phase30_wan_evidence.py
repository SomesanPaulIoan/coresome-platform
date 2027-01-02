"""Both CFG passes must visit every partition, with one resident expert at a time."""
from importlib.util import find_spec
import os
from pathlib import Path
import unittest


@unittest.skipUnless(all(find_spec(k) for k in ("torch", "av", "cv2", "numpy")), "Media tools required")
class WanStages(unittest.TestCase):
    def fixture(self):
        names = ("high", "low")
        state = dict(count=3, release_checks=[], conversions=[], experts=[],
                     runs=[dict(stages=[])], shot=dict(steps=2))
        for index, name in enumerate(names):
            state["release_checks"].append(dict(before=name, after=[dict(allocated=10) for _ in range(3)]))
            state["conversions"].extend(dict(expert=name, precision=k) for k in ("bf16", "mixed", "fp8"))
            order = [0] * 13 + [1] * 13 + [2] * 14
            shards = [dict(name=f"{name}-{i}.safetensors") for i in range(1, 7)]
            state["experts"].append(dict(expert=name, order=order, shards=shards))
            hops = [dict(src=i, dst=i+1, one_way=40, seconds=.1) for i in (0, 1, 0, 1)]
            state["runs"][0]["stages"].append(dict(expert=name, first=index, blocks=[26, 26, 28],
                                                   steps=[dict(expert=name, hops=hops)]))
        return state

    def test_require_complete_paths_for_each_step(self):
        from scripts.phase30profile.wan_evidence import verify_stages
        verify_stages(self.fixture())
        for test in ("repeat", "block", "jump", "release", "coefficients", "shards", "swap"):
            t = self.fixture()
            low = t["runs"][0]["stages"][1]
            if test == "repeat":
                low["steps"][0]["hops"][-1].update(src=0, dst=1)
            if test == "block":
                low["blocks"] = [26, 28, 26]
            if test == "jump":
                low["first"] = 0
            if test == "release":
                t["release_checks"][0]["after"][2]["allocated"] = 2**31
            if test == "coefficients":
                t["conversions"][3]["precision"] = "fp8"
            if test == "shards":
                t["experts"][0]["shards"].pop()
            if test == "swap":
                low["steps"][0]["expert"] = "high"
            with self.subTest(case=test), self.assertRaises(ValueError):
                verify_stages(t)

    @unittest.skipUnless(os.environ.get("WAN_CLOCK_FIXTURES"), "Private trial fixtures")
    def test_rebuild_records_without_credentials_or_device_ids(self):
        import json
        from scripts.phase30profile.wan_evidence import report
        data, csv = report(Path(os.environ["WAN_CLOCK_FIXTURES"]))
        result = json.loads(data)
        self.assertEqual(len(result["takes"]), 6)
        self.assertEqual(len(csv.splitlines()), 19)
        self.assertEqual(result["closed_intervals"], 1)
        self.assertTrue(result["mining_restored"])
        self.assertIsNone(result["creative_acceptance"])
        for take in result["takes"].values():
            self.assertEqual((take["high"]["steps"], take["low"]["steps"]), (26, 14))
        for key in ("devices", "intervals", "billing_group", "manifest", "local", "pins"):
            self.assertNotIn(key, result)
