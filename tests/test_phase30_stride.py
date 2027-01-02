from importlib.util import find_spec
import unittest


@unittest.skipUnless(all(find_spec(k) for k in ("av", "cv2", "numpy")), "Private media tools")
class FirstSecond(unittest.TestCase):
    def test_native_lookahead_and_bad_receipts(self):
        from scripts.phase30profile.stride import one_second, MODEL, POSE
        rows = [dict(frame=i, bodies=[], faces=0, identical=i>=15, luma=86) for i in range(17)]
        record = dict(fps=15, frames=17, observations=rows, face=MODEL, body=POSE)
        cut = one_second(record, 15)
        self.assertEqual(cut["bodies"], {0: 15})
        self.assertEqual(cut["exact_duplicates"], [])
        for bad in (dict(record, body="other"), dict(record, face="other"), dict(record, fps=30),
                    dict(record, frames=14, observations=rows[:14]), dict(record, frames=16),
                    dict(record, observations=rows[:16]+[rows[-2]])):
            with self.assertRaises(ValueError):
                one_second(bad, 15)

    def test_no_motion_claim_when_ankles_are_hidden(self):
        from scripts.phase30profile.stride import compare
        for fps in (15, 30):
            good = dict(ankle_coverage=fps, vertical_spread=.15, changes=[9])
            still = dict(good, vertical_spread=.04, changes=[])
            hidden = dict(still, ankle_coverage=9)
            control = {"tracks": [good]*3}
            result = compare(control, {"tracks": [hidden, still, good]}, fps)
            self.assertIsNone(result[0]["ratio"])
            self.assertEqual(result[1], dict(ratio=.2667, review="check held stride"))
            self.assertEqual(result[2]["review"], "inspect foot contact")
            self.assertTrue(all(v["ratio"] is None for v in compare({"tracks": [still]*3}, control, fps)))
            with self.assertRaises(ValueError):
                compare(control, {"tracks": [good]}, fps)
