"""Editorial studies stay on controlled inputs until the visual gates pass."""
import unittest
try:
    import numpy as np
    import cv2
    from scripts.phase299.wardrobe import Selection,tint
except ModuleNotFoundError:
    np=None


@unittest.skipIf(np is None,"Private optical-flow lab requires NumPy and OpenCV")
class ColourStudy(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)

    def test_motion_and_reflected_arm(self):
        track=Selection((65,65))
        for i in range(12):
            frame=np.full((220,280,3),[153,133,117],dtype=np.uint8)
            # Same hue on the left, isolated narrow reflection on the right
            # connected by a two-pixel bridge. Only the garment should change.
            color=[10,161,182]
            frame[35:162,40+i:100+i]=color
            frame[41:120,10:21]=color
            frame[60:150,112+i:115+i]=color
            frame[146:148,97+i:113+i]=color
            mask=track.mask(frame)
            self.assertEqual(int(mask[80,114+i]),0)
            self.assertEqual(int(mask[90,16]),0)
            self.assertGreater(int(mask[95,68+i]),240)
            for name in ("violet","emerald","crimson"):
                out,error=tint(frame,mask,name)
                self.assertLessEqual(error,.51)
                np.testing.assert_array_equal(out[mask==0],frame[mask==0])
                self.assertTrue(np.any(out[95,68+i]!=color))
        with self.assertRaises(ValueError):
            track.mask(np.zeros_like(frame))

    def test_missing_and_ambiguous_region(self):
        frame=np.full((80,160,3),128,dtype=np.uint8)
        for point in ((0,0),(40,40)):
            with self.assertRaises(ValueError):
                Selection(point).mask(frame)
        frame[:]=[10,161,182]
        with self.assertRaises(ValueError):
            Selection((40,40)).mask(frame)
