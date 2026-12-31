"""Private tracked clean-plate controls with no models or user assets."""
import unittest
try:
    import numpy as np
    import cv2
    from scripts.phase299.persistence import objects,primary
    from scripts.phase299.clean_plate import positions,fill
except ModuleNotFoundError:
    np=None


@unittest.skipIf(np is None,"Offline optical analysis unavailable")
class Plate(unittest.TestCase):
    def setUp(self):
        cv2.setNumThreads(1)
        self.trace=[]
        for i in range(20):
            image=np.full((220,420),60,np.uint8)
            image[128:143,139+i:169+i]=218
            image[120:132,240:260]=232
            self.trace.append(objects(image))

    def test_select_and_stop_before_loss(self):
        path=primary(self.trace)
        self.assertEqual(len(path),20)
        self.assertEqual(path[-1][0]-path[0][0],19)
        self.trace[12]=[self.trace[12][0]]
        self.assertEqual(len(primary(self.trace)),12)
        with self.assertRaises(ValueError):
            positions(self.trace,(307,270),13)
        with self.assertRaises(ValueError):
            positions(self.trace,(40,20),12)

    def test_preserves_other_targets_and_detects_obstructed_texture_source(self):
        trace=positions(self.trace,(307,270),20)
        img=np.full((440,840,3),[4,48,70],np.uint8)
        img[253:280,284:339]=235
        img[230:240,90:115]=220
        out,mask=fill(img,trace,0)
        np.testing.assert_array_equal(img[mask==0],out[mask==0])
        np.testing.assert_array_equal(out[272,310],[4,48,70])
        np.testing.assert_array_equal(out[232,92],[220,220,220])
        img[256:275,534:552]=240
        with self.assertRaises(ValueError):
            fill(img,trace,0)
