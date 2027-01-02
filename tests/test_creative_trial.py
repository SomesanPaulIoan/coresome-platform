"""Private trial admission must stay narrower than the commercial scheduler."""

import unittest
from types import SimpleNamespace

from coresome.creator_qwen_edit import graph
from scripts.creative.rental import select
from scripts.creative.trial import Trial


def gpu(uid, node, temp=62, model="5080"):
    return {
        "uuid": uid,
        "model": "NVIDIA GeForce RTX " + model,
        "topology": {"numa_node": node},
        "temperature_c": temp,
    }


class Placement(unittest.TestCase):
    def test_single_layout_preserves_every_vision_input(self):
        for count in (2, 3):
            names = [str(i) + ".png" for i in range(count)]
            reference = graph("portrait", 7, names)
            probe = graph("portrait", 7, names, portrait_anchor=True)
            for key in ("6", "7"):
                self.assertIn("vae", reference[key]["inputs"])
                self.assertNotIn("vae", probe[key]["inputs"])
                self.assertEqual(
                    {k: v for k, v in reference[key]["inputs"].items() if k != "vae"},
                    probe[key]["inputs"],
                )
            self.assertEqual(probe["30"]["inputs"]["pixels"], ["21", 0])
            self.assertEqual(probe["10"]["inputs"]["steps"], 40)
            for key, side in (("31", "positive"), ("32", "negative")):
                self.assertEqual(probe["10"]["inputs"][side], [key, 0])
                self.assertEqual(probe[key]["inputs"]["latent"], ["30", 0])
        with self.assertRaises(ValueError):
            graph("portrait", 7, ["1.png"], portrait_anchor=True)

    def test_requires_matching_distinct_5080s(self):
        for other in (
            gpu("2", 1),
            gpu("1", 0),
            gpu("2", 0, model="4090"),
            gpu("2", None),
        ):
            self.assertEqual(select([gpu("1", 0), other], 2), [])
        self.assertEqual(select([gpu("1", 0), gpu("2", False)], 2), [])
        for unknown in (None, -1, "0", False):
            self.assertEqual(select([gpu("1", unknown), gpu("2", unknown)], 2), [])
        with self.assertRaises(AssertionError):
            select([gpu("1", 0)], 3)

    def test_coolest_local_pair(self):
        boards = [gpu("a", 0, 61), gpu("b", 1, 60), gpu("c", 1, 69), gpu("d", 0, 67)]
        self.assertEqual([x["uuid"] for x in select(boards, 2)], ["a", "d"])
        self.assertEqual(select(boards, 1), [boards[1]])
        self.assertEqual(select([], 1), [])

    def test_prior_usage_is_weighted_by_actual_devices(self):
        trial = SimpleNamespace(prefix="creative-v1-")
        prior = [
            {
                "name": "creative-v1-rig3-x",
                "gpu_count": 2,
                "stopped_at": 1,
                "billable_seconds": 12.6,
            }
        ]
        self.assertEqual(Trial.reserve(trial, prior, "rig3", 2, 3200), 26)
        for kw in ({"stopped_at": None}, {"billable_seconds": 19000}):
            with self.assertRaises(AssertionError):
                Trial.reserve(trial, [dict(prior[0], **kw)], "rig3", 2, 3200)
