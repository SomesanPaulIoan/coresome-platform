"""Private join experiments with fixed, reproducible motion windows."""
import unittest
try:
    import av
    import cv2
    from PIL import Image
    import numpy as np
    from scripts.phase299.bridge import assessment,cadence,local_mix,measure
except ModuleNotFoundError:
    np=None


@unittest.skipIf(np is None,"Offline interpolation tools unavailable")
class JoinTests(unittest.TestCase):
    def test_return_to_original_motion(self):
        a=measure([np.float32(i+2*(i>=12)) for i in range(25)])
        self.assertEqual(a["peak_ratio"],3)
        b=dict(a,changes=[1.0]*24)
        self.assertTrue(assessment(a,b)["passed"])
        for i in range(11,21):
            for value in (0,3.1):
                c=dict(b,changes=b["changes"].copy())
                c["changes"][i]=value
                self.assertFalse(assessment(a,c)["passed"])

    def test_source_time_is_monotone(self):
        times=cadence([3,1,1,1,1,1,1,1,1])
        self.assertEqual((times[0],times[-1]),(0,9))
        self.assertLess(times[1],1)
        self.assertTrue((np.diff(times)>0).all())
        for invalid in ([1,1],[0,2,2],[float("inf"),1,2]):
            with self.assertRaises(ValueError):
                cadence(invalid)

    def test_plane_order_and_unchanged_texture(self):
        def picture(y):
            planes=[np.full((h,128),n,np.uint8) for h,n in [(64,y),(16,114),(16,157)]]
            return av.VideoFrame.from_ndarray(np.vstack(planes),format="yuv420p")
        wrong=Image.new("RGB",(128,64),"red")
        result=local_mix(picture(120),picture(124),wrong,.5)
        np.testing.assert_array_equal(result.to_ndarray(),picture(122).to_ndarray())
        with self.assertRaises(ValueError):
            local_mix(picture(120),picture(124),wrong,1.2)
