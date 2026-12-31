"""Private offline video controls. No model or cluster access."""
import unittest
try:
    import numpy as np
    import cv2
    from scripts.phase299.midpoint import mix
    from scripts.phase299.restore import aligned,reconstruct,support
except ModuleNotFoundError:
    np=None


@unittest.skipIf(np is None,"Private optical-flow lab not installed")
class MotionControls(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)
        self.flat=np.full((128,256,3),64,np.uint8)

    def test_no_invented_motion_in_a_uniform_area(self):
        a,b=self.flat,self.flat+2
        wrong=self.flat+60
        np.testing.assert_array_equal(mix(a,b,wrong,.5),a+1)
        self.assertIs(mix(a,b,wrong,0),a)
        self.assertIs(mix(a,b,wrong,1),b)
        with self.assertRaises(ValueError):
            mix(a,b,wrong[1:],.5)
        with self.assertRaises(ValueError):
            mix(a,b,wrong,1.1)

    def test_retains_motion_on_a_moving_edge(self):
        a,b=self.flat.copy(),self.flat.copy()
        a[25:100,100:160]=235
        b[25:100,110:170]=235
        actual=self.flat.copy()
        actual[25:100,105:165]=235
        guess=mix(a,b,actual,.5)
        self.assertGreater(int(guess[50,107,0]),220)
        self.assertLess(int(guess[50,103,0]),80)

    def test_identity_chroma_and_cut(self):
        raw=self.flat
        y,d=aligned(raw,[raw.copy(),raw+150])
        self.assertFalse(d.any())
        self.assertFalse(support(y).any())
        coefs=np.zeros((2,2,4,5,5),np.float32)
        out=reconstruct(raw,y,d,support(y),coefs)
        self.assertEqual(out.shape,(256,512,3))
        self.assertTrue((out==64).all())
