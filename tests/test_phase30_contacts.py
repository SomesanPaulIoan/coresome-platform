from importlib.util import find_spec
import unittest


@unittest.skipUnless(all(find_spec(k) for k in ("av", "cv2", "numpy")), "Private media tools")
class ContactAudit(unittest.TestCase):
    def test_only_real_supported_neighbors_select_the_crop(self):
        from scripts.phase30profile.contacts import windows

        def row(x=10, confidence=.9):
            return dict(bodies=[dict(joints=[[a, 30, .9]]*15 + [[a, 350, confidence], [a+5, 335, .9]])
                                for a in (x, 310, 630)])
        pairs = windows(row(), row(12))
        self.assertEqual(len(pairs), 6)
        self.assertEqual(pairs["feet-1"], [0, 933, 123, 1080])
        self.assertEqual(pairs["face-3"], [1818, 18, 1920, 162])
        self.assertEqual(windows(row(), dict(bodies=[])), {})
        self.assertNotIn("feet-1", windows(row(), row(confidence=.1)))
        self.assertNotIn("feet-1", windows(row(), row(150)))
        for invalid in (-1, 640, float("nan")):
            self.assertNotIn("face-1", windows(row(invalid), row(invalid)))

    def test_global_motion_can_hide_a_local_hold(self):
        import numpy as np
        from scripts.phase30profile.contacts import inspect

        a = np.zeros((480, 640), dtype=np.uint8)
        b = a + 100
        m = a + 40
        m[:96, :96] = 0
        result = inspect(a, m, b, {"feet-1": [0, 0, 96, 96]})
        self.assertEqual(result["full"]["inspect"], [])
        self.assertEqual(result["feet-1"]["inspect"], ["near hold"])
        self.assertEqual(inspect(a, a, a, {})["full"]["inspect"], ["little movement"])

    def test_missing_last_source_frame(self):
        from scripts.phase30profile.contacts import review
        with self.assertRaisesRegex(ValueError, "right neighbor"):
            review(None, None, [{}]*15)

    def test_right_neighbor_and_extra_picture(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from contextlib import nullcontext
        import numpy as np
        from scripts.phase30profile.contacts import review

        def fake(n, rate):
            stream = SimpleNamespace(average_rate=rate, frames=n, codec_context=SimpleNamespace())
            return nullcontext(SimpleNamespace(streams=SimpleNamespace(video=[stream]),
                                               decode=lambda video: iter(range(n))))

        def plane(tick, i, fps):
            self.assertEqual(tick, i)
            return np.full((32, 32), i * (8 if fps == 15 else 4), dtype=np.uint8)

        for n in (16, 17):
            with patch("scripts.phase30profile.contacts.av.open", side_effect=[fake(n, 15), fake(30, 30)]), \
                    patch("scripts.phase30profile.contacts.y", side_effect=plane) as plane_mock:
                data = review("native", "play", [dict(bodies=[])]*n)
                self.assertEqual(data["visible_windows"], 0)
                self.assertEqual([r["frame"] for r in data["rows"]], list(range(1, 30, 2)))
                self.assertEqual(plane_mock.call_args.args, (15, 15, 15))
