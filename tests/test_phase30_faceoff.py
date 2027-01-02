"""Cross-host checks must keep the original two seeds and all three precision arms."""
from copy import deepcopy
import unittest

from scripts.phase30profile.faceoff import CASES, SEEDS, TRIALS, ballot, compare, validate_ballot


def studies():
    def case(i):
        return dict(rig="rig2" if i < 2 else "rig3", family="longcat" if not i else "i2v",
                    boards=3 if i == 2 else 2, shot={"steps": 40 if i else 50},
                    source="pixels", prompts=["walk", "blur"], model="wan" if i else "cat",
                    receipt_sha256=str(i), anchor=str(i), text="same", seeds=list(SEEDS),
                    samples={f"{p}-{s}": dict(initial=str(s), latent=str(i),
                                              denoising=dict(wall_s=(i+1)*20),
                                              video=dict(sha256=str(i))) for p, s in CASES})
    return {name: case(i) for i, name in enumerate(TRIALS)}


class HostComparisonTests(unittest.TestCase):
    def test_blind_assignment_exhaustive(self):
        for _ in range(10):
            key = ballot()
            validate_ballot(key)
        duplicate = deepcopy(key)
        duplicate["01"] = duplicate["02"]
        with self.assertRaises(ValueError):
            validate_ballot(duplicate)
        key["03"]["order"] = [TRIALS[0]] * 3
        with self.assertRaises(ValueError):
            validate_ballot(key)

    def test_distinguish_numerical_variation_from_quality(self):
        result = compare(studies())
        self.assertFalse(result["wan_anchor_equal"])
        self.assertTrue(result["wan_text_equal"])
        self.assertIsNone(result["creative_acceptance"])
        self.assertEqual(len(result["cases"]), 6)
        for row in result["cases"].values():
            self.assertTrue(row["wan_initial_equal"])
            self.assertFalse(row["wan_latent_equal"])
            self.assertEqual(row["wan_ratio_trio_over_pair"], 1.5)

    def test_reject_confounded_studies(self):
        for field, value in (("source", "different"), ("prompts", ["walk", "other"]),
                             ("family", "t2v"), ("boards", 2), ("shot", {"steps": 50}),
                             ("samples", {}), ("model", "different"), ("seeds", [31100])):
            with self.subTest(field=field):
                group = studies()
                group[TRIALS[2]][field] = value
                with self.assertRaises(ValueError):
                    compare(group)


if __name__ == "__main__":
    unittest.main()
