"""The transfer must move with the selected surface and stop on lost evidence."""
import unittest
try:
    import av
    import cv2
    import numpy as np
except ImportError:
    cv2 = None


@unittest.skipUnless(cv2 is not None, "requires the private finishing environment")
class Packshot(unittest.TestCase):
    def test_motion_and_print_edge(self):
        from scripts.phase299.packshot import locate, print_ink, mark, smooth
        cv2.setNumThreads(1)
        tracks=[]
        art=mark()
        for i in range(10):
            x,y=350+i*2,120-i*4
            rgb=np.zeros((800,800,3),np.uint8)
            rgb[y:y+445,x-210:x+210]=[250,142,17]
            # Narrow isolated shoulder reflection.
            rgb[y-31:y-26,x-208:x+208]=[250,142,17]
            anchor=locate(rgb,(x,y+200))
            out,n=print_ink(rgb,art,anchor)
            self.assertGreater(n,2000)
            self.assertLess(n,13000)
            self.assertTrue((out[:y+60]==rgb[:y+60]).all())
            self.assertTrue((out[:,x+185:]==rgb[:,x+185:]).all())
            tracks.append(anchor)
        result=smooth(tracks)
        np.testing.assert_allclose(np.diff(result,axis=0),np.tile([2,-4,0],(9,1)),atol=.001)

    def test_jump_occlusion_and_loss(self):
        from scripts.phase299.packshot import locate, smooth
        rgb=np.zeros((800,800,3),np.uint8)
        rgb[50:495,140:560]=[250,142,17]
        rgb[250:290]=0
        for p in ((30,50),(160,210),(-1,15)):
            with self.assertRaises(ValueError):
                locate(rgb,p)
        with self.assertRaises(ValueError):
            smooth([[100,300,440]]*12+[[200,305,440]]*6)
