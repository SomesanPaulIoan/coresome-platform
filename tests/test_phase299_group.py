"""Private motion fit has to correct true translations and stop at hard cuts."""
import unittest
try:
    import av
    import cv2
    import numpy as np
except ImportError:
    cv2 = None


@unittest.skipUnless(cv2 is not None, "requires the private finishing environment")
class FrameGroup(unittest.TestCase):
    def test_motion_and_lens_bound(self):
        from scripts.phase299.group import fit, grade, SEEDS
        a=np.array([[[x,y,60,1.] for x,y in SEEDS]]*240)
        step=np.linspace(0,1,len(a))
        scale=(1-.19*step[:,None])
        a[:,:,0]=320+(a[:,:,0]-320)*scale-19*step[:,None]
        a[:,:,1]=180+(a[:,:,1]-180)*scale
        a[:,:,2]*=scale
        path=fit(a)
        self.assertTrue(np.all(path[:,2]>=.8-1e-8))
        self.assertTrue(np.all(path[:,:2]>=-1e-6))
        self.assertTrue(np.all(path[:,:2]+path[:,2:]*[640,360]<=[640.000001,360.000001]))
        b=a.copy()
        b[:,:,:2]=(a[:,:,:2]-path[:,None,:2])/path[:,None,2:3]
        for k in ("center_px","span_fraction"):
            self.assertLess(grade(b)[k],.5*grade(a)[k])

    def test_mismatch_and_boundary(self):
        from scripts.phase299.group import apply, match, fit
        ref=np.random.default_rng(42).integers(0,255,(60,60),dtype=np.uint8)
        scene=np.full((300,300),50,np.uint8)
        with self.assertRaises(ValueError):
            match(ref,scene,(150,150,60))
        scene[118:178,122:182]=ref
        score,point=match(ref,scene,(150,150,60))
        self.assertGreater(score,.99)
        np.testing.assert_allclose(point,[152,148,60],atol=.1)
        with self.assertRaises(ValueError):
            apply(scene,(20,20,.995))
        with self.assertRaises(ValueError):
            fit(np.ones((120,3,4))*np.nan)
