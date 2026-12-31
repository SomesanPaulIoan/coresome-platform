"""Acceptance of private sampling requests and local audio settings."""
import unittest

from coresome import creator_music
from scripts.phase298.trials import budget


class Sampling(unittest.TestCase):
    def test_tempo(self):
        params = dict(prompt="instrumental", seed=5, seconds=30)
        self.assertNotIn("bpm", creator_music.settings(params))
        self.assertEqual(creator_music.settings(dict(params, bpm=88))["bpm"], 88)
        self.assertEqual(creator_music.settings(dict(params, bpm=120))["bpm"], 120)
        for bpm in (True, 20, "120", 242, 120.5):
            with self.assertRaises(ValueError):
                creator_music.settings(dict(params, bpm=bpm))

    def test_no_spend_if_uncertain_or_over_cap(self):
        row = dict(name="video298-rig2-abc", stopped_at=None, gpu_count=4, billable_seconds=900)
        with self.assertRaises(ValueError):
            budget([row], "rig1", 1, 40)
        row["stopped_at"] = 1
        self.assertEqual(budget([row], "rig1", 1, 40), 350000)
        with self.assertRaises(ValueError):
            budget([row], "rig4", 5, 40)
