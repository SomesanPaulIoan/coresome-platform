from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch


@unittest.skipUnless(find_spec("torch"), "Requires CPU torch")
class RetainedQueries(unittest.TestCase):
    def test_only_one_projection_and_same_attention(self):
        import math
        import torch
        from scripts.dual.queries import retained
        from scripts.phase29audit import longcat as core
        from scripts.phase30.dense import attend_in_place
        g = torch.Generator().manual_seed(31100)
        width = 256

        def rand(*shape):
            return torch.randn(*shape, generator=g) * .1

        bias, scale, gate = [rand(4, width) for _ in range(3)]
        rope = core.rotary((4, 2, 3), "cpu")
        for dtype in (torch.float32, torch.bfloat16):
            x = rand(24, width).to(dtype)
            weights = {
                "attn.qkv.weight": rand(3*width, width).to(dtype),
                "attn.qkv.bias": rand(3*width).to(dtype),
                "attn.q_norm.weight": rand(128).to(dtype),
                "attn.k_norm.weight": rand(128).to(dtype),
                "attn.proj.weight": rand(width, width).to(dtype),
                "attn.proj.bias": rand(width).to(dtype),
            }
            for size in (5, 6, 9, 24, 35):
                for clean in (6, 12, 18):
                    args = (rope, clean, 6, weights, bias, scale, gate)
                    expected = x.clone()
                    candidate = x.clone()
                    names = []
                    linear = core.linear

                    def count(z, p, name):
                        names.append(name)
                        return linear(z, p, name)

                    with patch.object(core, "BATCH", size), patch.object(core, "linear", count):
                        attend_in_place(core, expected, *args)
                        self.assertEqual(names.count("attn.qkv"), 2*math.ceil(24/size))
                        names.clear()
                        retained(core, candidate, *args)
                        self.assertEqual(names.count("attn.qkv"), math.ceil(24/size))
                    self.assertTrue(torch.equal(candidate, expected))
        for bad in (0, 5, 24):
            with self.assertRaises(ValueError):
                retained(core, x.clone(), rope, bad, 6, weights, bias, scale, gate)

    @unittest.skipUnless(Path("/mnt/data/phase30/rig2-opening/trial.json").is_file(), "Local benchmark")
    def test_queries_canary_is_separate_and_bounded(self):
        from scripts.dual.launch import Dual
        task = Dual(SimpleNamespace(mode="queries"))
        self.assertEqual(task.params, {"boards": 2})
        self.assertEqual(set(task.files), {"core.py", "dense.py", "setup_case.py", "traffic.py"})
        self.assertEqual(task.batches, [])
        self.assertEqual(task.limit, 390)
        task.script(["a", "b"])
        self.assertIn(b"retained(", task.files["setup_case.py"])
        self.assertNotIn(b"retained(", task.files["dense.py"])
