"""Neural image enlargement geometry, overlap, cancellation and memory recovery."""
import importlib.util
import unittest
from unittest.mock import patch
from PIL import Image, ImageChops
from coresome import image_studio as studio, creator_inference as inference


class Targets(unittest.TestCase):
    def test_exact_aspect_and_limits(self):
        for edge,h in ((1920,1080),(2560,1440),(3840,2160),(7680,4320)):
            self.assertEqual(studio.neural_size((1024,576),edge),(edge,h))
            self.assertEqual(studio.neural_size((576,1024),edge),(h,edge))
        self.assertEqual(studio.neural_size((1024,1024),8192),(8192,8192))
        for size,edge in [((1024,512),8193),((512,512),8192),((2200,20),4096),
                          ((12,512),1024),((1024,1024),512),((1024,512),2048.)]:
            with self.assertRaises(ValueError):
                studio.neural_size(size,edge)


@unittest.skipUnless(importlib.util.find_spec("torch") and importlib.util.find_spec("safetensors"),
                     "Run the neural checks in the inference environment")
class StillTiles(unittest.TestCase):
    def setUp(self):
        self.source=Image.effect_noise((87,69),45).convert("RGBA")
        self.source.putalpha(Image.linear_gradient("L").resize(self.source.size))

    def test_overlap_matches_one_pass_and_progress(self):
        steps=[]
        result,stats=studio.tiled_enhance(self.source,348,True,100,tile=32,device="cpu",
                                        progress=lambda n,d:steps.append(n/d))
        reference,_=studio.enhance(self.source,4,True,device="cpu")
        self.assertLessEqual(max(e[1] for e in ImageChops.difference(result,reference).getextrema()),1)
        self.assertEqual(stats["tiles"],9)
        self.assertEqual(steps,sorted(steps))
        self.assertEqual(steps[-1],1)
        self.assertEqual(reference.getchannel("A").tobytes(),result.getchannel("A").tobytes())

    def test_recover_smaller_tiles(self):
        import torch
        original=inference.Engine.render
        calls=[]
        def limited(runner,patch):
            calls.append(patch.size)
            if len(calls)==1:
                raise torch.cuda.OutOfMemoryError
            return original(runner,patch)
        expected,_=studio.tiled_enhance(self.source,696,True,45,device="cpu",tile=96)
        with patch.object(inference.Engine,"render",limited):
            result,stats=studio.tiled_enhance(self.source,696,True,45,device="cpu",tile=96)
        self.assertEqual(stats["passes"],2)
        self.assertEqual(stats["retries"],1)
        self.assertLessEqual(max(e[1] for e in ImageChops.difference(result,expected).getextrema()),1)
        self.assertEqual(result.size,(696,552))

    def test_strength_and_interruption(self):
        a,_=studio.tiled_enhance(self.source,300,True,45,device="cpu")
        b,_=studio.tiled_enhance(self.source,300,True,100,device="cpu")
        self.assertNotEqual(a.tobytes(),b.tobytes())
        with self.assertRaises(InterruptedError):
            studio.tiled_enhance(self.source,348,device="cpu",check=lambda: (_ for _ in ()).throw(InterruptedError))
