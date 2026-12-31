"""Private motion smoothing. Protect cut boundaries and constant slow travel."""
import unittest
try:
    import numpy as np
    from scripts.phase299 import steady
except ModuleNotFoundError:
    np=None


@unittest.skipIf(np is None,"Offline motion tools unavailable")
class Motion(unittest.TestCase):
    def test_constant_speed_is_preserved(self):
        for step in (0.,.333,1.,-2.):
            correction=steady.smooth(np.full((59,2),step))
            self.assertEqual(correction.shape,(60,2))
            self.assertLess(float(abs(correction).max()),1.e-9)
        for invalid in [np.ones((2,2)),np.full((59,2),np.nan)]:
            with self.assertRaises(ValueError):
                steady.smooth(invalid)

    def test_no_cross_cut_motion_or_border(self):
        z=np.zeros((508,928),np.uint8)
        with self.assertRaisesRegex(ValueError,"Cut"):
            steady.estimate(iter([z,255-z]))
        with self.assertRaisesRegex(ValueError,"agreement"):
            steady.estimate(iter([z,z]))
        with self.assertRaisesRegex(ValueError,"border"):
            steady.crop(z,np.array([15.,0.]))

    def test_reduces_additive_shake(self):
        offsets=steady.perturb(.72)
        result=steady.smooth(np.diff(offsets,axis=0))
        self.assertLess(np.linalg.norm(offsets+result),.3*np.linalg.norm(offsets))
