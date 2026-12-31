"""Authored-film scope and temporal boundary checks."""
import unittest
try:
    import av
except ImportError:
    av=None


@unittest.skipUnless(av is not None, "requires the private finishing runtime")
class Masters(unittest.TestCase):
    def test_hard_cut_and_fade_edges(self):
        try:
            from scripts.phase299.film_uhd import neighbors
        except ModuleNotFoundError as e:
            if e.name!="cv2":
                raise
            self.skipTest("requires OpenCV")
        self.assertEqual(list(neighbors(iter(range(6)),{0,2,4,5})),
                         [(0,[1]),(1,[0]),(2,[3]),(3,[2]),(4,[]),(5,[])])

    def test_only_the_designated_review_films(self):
        try:
            from scripts.phase299.colour_master import signal
        except ModuleNotFoundError as e:
            if e.name!="cv2":
                raise
            self.skipTest("requires OpenCV")
        for key in ("../casa","rig2-first/stride","user-upload","clip"):
            with self.assertRaisesRegex(ValueError,"authored film"):
                signal(None,key,None)
