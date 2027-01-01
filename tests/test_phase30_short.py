"""Private comparisons only. No rental, network or activation."""
from importlib.util import find_spec
from pathlib import Path
import tempfile
import unittest


class ShortTests(unittest.TestCase):
    def test_matched_input_and_shape(self):
        from scripts.phase30.rapid import plan,SEEDS
        request=dict(seed=31100,source="cast0.png",prompt="motion",negative_prompt="still",
                     target=[1920,1088,77],steps=50,fps=15)
        runs={host:plan(host,request) for host in ("rig2","rig4")}
        self.assertEqual(runs["rig2"],runs["rig4"][:4])
        self.assertEqual(len(runs["rig4"]),5)
        for lane in runs["rig4"]:
            first=lane.copy()
            second=first.pop("following")
            self.assertEqual(first["target"],[1920,1088,73])
            self.assertEqual(first["source"],request["source"])
            self.assertEqual(first["prompt"],request["prompt"])
            self.assertEqual(first["negative_prompt"],request["negative_prompt"])
            self.assertEqual((first.pop("seed"),second.pop("seed")),SEEDS)
            self.assertNotEqual(first.pop("output"),second.pop("output"))
            self.assertEqual(first,second)
        with self.assertRaises(ValueError):
            plan("rig2",dict(request,target=[832,480,77]))

    def test_short_budget(self):
        from scripts.phase30.rapid import reserve,PREFIX,LIMIT
        closed=dict(name=PREFIX+"rig2-run",gpu_count=4,stopped_at=3)
        self.assertEqual(reserve([],"rig2",4,LIMIT),0)
        self.assertEqual(reserve([closed],"rig4",5,LIMIT),0)
        for r in (([closed],"rig2",4,LIMIT),([],"rig2",5,LIMIT),([],"rig4",5,LIMIT+1),
                  ([dict(closed,stopped_at=None)],"rig4",5,LIMIT)):
            with self.assertRaises(ValueError):
                reserve(*r)

    @unittest.skipUnless(find_spec("av") and find_spec("numpy"),"Media environment required")
    def test_prefix_rejects_reordered_endpoint(self):
        import av
        import os
        import numpy as np
        from shutil import which
        from scripts.phase30.fifteen import copy_prefix
        ffmpeg=os.environ.get("FFMPEG") or which("ffmpeg")
        if not ffmpeg:
            self.skipTest("ffmpeg required")
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)
            source=folder/"control.mp4"
            with av.open(str(source),"w") as out:
                v=out.add_stream("libx264",rate=15)
                v.width,v.height,v.pix_fmt=64,64,"yuv420p"
                v.options={"x264-params":"bframes=3:b-adapt=0:scenecut=0"}
                for i in range(13):
                    f=av.VideoFrame.from_ndarray(np.full((64,64,3),i*12,np.uint8),format="rgb24")
                    out.mux(v.encode(f))
                out.mux(v.encode())
            trimmed=folder/"trim.mp4"
            result=copy_prefix(source,trimmed,ffmpeg,9)
            self.assertEqual(result["seconds"],.6)
            self.assertEqual(len(set(result["yuv420p_sha256"])),9)
            with self.assertRaises(ValueError):
                copy_prefix(source,trimmed,ffmpeg,9)
            with self.assertRaisesRegex(ValueError,"order"):
                copy_prefix(source,folder/"reordered.mp4",ffmpeg,8)
            safe=copy_prefix(source,folder/"safe.mp4",ffmpeg,8,lossless_fallback=True)
            self.assertEqual(safe["yuv420p_sha256"],result["yuv420p_sha256"][:8])
            self.assertEqual(safe["encoded_by"],"H.264 lossless QP 0")
            self.assertEqual(result["encoded_by"],"H.264 packet copy")
