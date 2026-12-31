"""Camera advisories on known signed movement independent of model generation."""
from pathlib import Path
import tempfile
import unittest
from coresome.creator_media import CameraReview,encode_mp4

try:
    import av
    import numpy as np
    from PIL import Image
except ModuleNotFoundError:
    np=None


@unittest.skipIf(np is None,"Media extras required")
class Directions(unittest.TestCase):
    def setUp(self):
        self.base=np.random.default_rng(591).uniform(0,255,(180,320)).astype(np.uint8)

    def test_only_defined_instructions(self):
        script=(Path(__file__).resolve().parents[1]/"gateway/static/creator-editor.js").read_text()
        for prefix,intent in CameraReview.presets.items():
            self.assertIn(prefix+",",script)
            case=CameraReview.for_prompt("Single unbroken shot. Camera: "+prefix+", text",24)
            self.assertEqual(case.intent,intent)
        for text in (None,"Tilt up","Camera: arc clockwise around the subject, holding",
                     "Camera: track alongside the subject, text","Someone says Camera: tilt down from a fixed position, text"):
            self.assertIsNone(CameraReview.for_prompt(text,24))

    def test_translation_rejects_moving_subject_and_unknown_areas(self):
        a=self.base.astype(np.float32)
        for image in (a,a.T):
            for axis,delta in ((0,-5),(0,3),(1,-4),(1,5)):
                shifted=np.roll(image,delta,axis=1-axis)
                h,w=image.shape
                shifted[45:h-45,45:w-45]=0
                measured=CameraReview.fit(image,shifted)
                self.assertAlmostEqual(measured[axis],delta/(w,h)[axis],places=4)
        self.assertIsNone(CameraReview.fit(a*0,a*0))
        self.assertIsNone(CameraReview.fit(a,np.flip(a)))
        scene=CameraReview(("Tripod",None,0),24)
        for _ in range(40):
            scene.observe(a*0)
        self.assertIsNone(scene.result())

    def test_expansion(self):
        a=self.base.astype(np.float32)
        for scale in (.98,1.02):
            bx=(1-1/scale)*160
            by=(1-1/scale)*90
            b=Image.fromarray(self.base).transform((320,180),Image.Transform.AFFINE,
                (1/scale,0,bx,0,1/scale,by),resample=Image.Resampling.BICUBIC)
            self.assertAlmostEqual(CameraReview.fit(a,np.asarray(b,dtype=np.float32))[2],scale-1,delta=.003)

    def test_real_encode_and_warning(self):
        def frames():
            for n in range(49):
                x=np.roll(self.base,n//2,axis=1)
                yield av.VideoFrame.from_ndarray(x,format="gray").reformat(format="yuv420p")
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            source=folder/"source.mp4"
            encode_mp4([],source,(320,180),24,lambda:None,composition=(49,frames()))
            for direction,expected in (("left",False),("right",True)):
                result=encode_mp4([(source,(320,180),49,24)],folder/(direction+".mp4"),(320,180),24,lambda:None,
                    opening=folder/"first.png",continuity=folder/"last.png",
                    camera_prompt=f"Camera: pan {direction} from a fixed position, keep the horizon level.")
                self.assertEqual(any("opposite" in w for w in result.get("review",[])),expected)

    def test_tripod_and_static(self):
        for intent,shift,word in [(("Tripod",None,0),3,"tripod"),(("Pan left",0,1),0,"little")]:
            camera=CameraReview(intent,24)
            for n in range(49):
                camera.observe(np.roll(self.base.astype(np.float32),n//8*shift,axis=1))
            self.assertIn(word,camera.result())

    def test_partial_expansion_with_vertical_drift(self):
        test=CameraReview(("Dolly in",2,1),24)
        test.samples=[(.001,.01,.004)]*12
        test.windows=14
        self.assertIn("drifts",test.result())
        test.windows=25
        self.assertIsNone(test.result())
