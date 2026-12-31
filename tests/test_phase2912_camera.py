import unittest
from coresome.creator_media import CameraReview, ShotReview
try:
    import av
    import numpy as np
    from PIL import Image
except ModuleNotFoundError:
    np = None


@unittest.skipIf(np is None, "Media extras required")
class Movement(unittest.TestCase):
    def setUp(self):
        self.base = np.random.default_rng(42).integers(35,230,(180,320),dtype=np.uint8)

    def test_slide_controls_and_unknown_depth(self):
        for direction in ("left", "right"):
            c = CameraReview.for_prompt(f"Camera: translate {direction} with a level lens, test",24)
            for i in range(49):
                c.observe(np.roll(self.base,i//8*2,axis=1).astype("float32"))
            self.assertIn("flat slide" if direction=="left" else "opposite", c.result())
        c.uniform = 0
        c.intent = ("Truck left",0,1)
        self.assertIsNone(c.result())

    def test_plain_zoom_needs_visual_review(self):
        c = CameraReview.for_prompt("Camera: move closer to the subject on a straight dolly, test",24)
        for i in range(65):
            scale = 1/(1+.012*(i//8))
            im = Image.fromarray(self.base).transform((320,180), Image.Transform.AFFINE,
                (scale,0,(1-scale)*160,0,scale,(1-scale)*90),resample=Image.Resampling.BICUBIC)
            c.observe(np.asarray(im,dtype="float32"))
        self.assertIn("flat zoom", c.result())

    def test_black_leaders_and_tails(self):
        for internal in (True,False):
            c = ShotReview()
            for i in range(32):
                black = i in (0,1,30,31) or (internal and i==12)
                frame = av.VideoFrame.from_ndarray(self.base*int(not black),format="gray")
                c.observe(frame)
            self.assertEqual(any("black frame" in w and "0.50" in w for w in c.warnings(24)), internal)

    def test_sustained_highlights_exclude_short_flashes(self):
        for fps, count, warn in ((24,11,False),(24,12,True),(60,12,False),(60,30,True)):
            c = ShotReview()
            for i in range(fps+count+4):
                image = self.base.copy()
                if fps <= i < fps+count:
                    image[:120] = 253
                c.observe(av.VideoFrame.from_ndarray(image,format="gray"))
            self.assertEqual(any("bright areas" in w and "1.00" in w for w in c.warnings(fps)),warn)
