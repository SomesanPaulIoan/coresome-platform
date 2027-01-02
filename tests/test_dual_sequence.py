"""Exercise both sides of the actual dense block with small weights on CPU."""
from concurrent.futures import ThreadPoolExecutor
from importlib.util import find_spec
from pathlib import Path
import sys
import threading
from types import ModuleType
from unittest import TestCase, skipUnless
from unittest.mock import patch


@skipUnless(find_spec("torch"), "Needs torch")
class Sequence(TestCase):
    def test_exact_grid_splits(self):
        from scripts.dual.sequence import boundary
        self.assertEqual(boundary(40800, 8160, 3072), 8*3072)
        self.assertEqual(boundary(163200, 8160, 3072), 28*3072)
        for args in [(200, 0, 10), (200, 200, 10), (20, 1, 21)]:
            with self.assertRaises(ValueError):
                boundary(*args)

    def test_repeated_full_attention_and_cross_chunk_overlap(self):
        import torch
        from scripts.dual.sequence import Relay
        from scripts.dual.split_source import split_sources
        from scripts.phase29audit import longcat
        from scripts.phase30 import dense
        text = Path(longcat.__file__).read_text()
        core = text[:text.index("    q,k,v=[torch.empty")] + (
            "    from dense import attend_in_place\n"
            "    attend_in_place(sys.modules[__name__],x,rope,context_tokens,area,p,bias,scale,gate)\n"
        ) + text[text.index("    a,b=linear(y,p,"):text.index("def unpatch")]
        dense_text = Path(dense.__file__).read_text()
        changed, attention = split_sources(core, dense_text)
        baseline, worker, module = map(ModuleType, ("Serial", "Worker", "dense"))
        exec(core, baseline.__dict__)
        exec(changed, worker.__dict__)
        exec(attention, module.__dict__)
        dim, area, frames = 128, 6, 5
        gen = torch.Generator().manual_seed(74)
        def rand(*shape):
            return torch.randn(*shape, generator=gen)*.04
        def weights():
            matrices = {"adaLN_modulation.1": (6, 1), "attn.qkv": (3, 1), "attn.proj": (1, 1),
                        "cross_attn.kv_linear": (2, 1), "cross_attn.q_linear": (1, 1),
                        "cross_attn.proj": (1, 1), "ffn.w1": (2, 1), "ffn.w3": (2, 1), "ffn.w2": (1, 2)}
            p = {n+".weight":rand(a*dim, b*dim) for n,(a,b) in matrices.items()}
            for n in ("attn.q_norm", "attn.k_norm", "cross_attn.q_norm", "cross_attn.k_norm", "pre_crs_attn_norm"):
                p[n+".weight"] = rand(dim)+1
            p["pre_crs_attn_norm.bias"] = rand(dim)
            return p
        for batch, clean in ((4, 6), (7, 12), (5, 6)):
            baseline.BATCH = worker.BATCH = batch
            x = rand(frames*area, dim)
            args = rand(9, dim), rand(frames, dim), worker.rotary((frames, 2, 3), "cpu"), clean, area
            layers = [weights() for _ in range(3)]
            expected = x.clone()
            with patch.dict(sys.modules, {"Serial":baseline, "dense":dense}):
                for p in layers:
                    baseline.block(expected, *args, p)
            relay = Relay(len(x), clean, dim, x.dtype, batch, cuda=False)
            def branch(slot):
                y = x.clone()
                for p in layers:
                    relay.run(slot, worker.block, y, *args, p)
                return y
            with patch.dict(sys.modules, {"Worker": worker, "dense": module}), ThreadPoolExecutor(2) as pool:
                for output in pool.map(branch, [0, 1]):
                    self.assertTrue(torch.equal(output, expected))
            self.assertEqual(relay.summary(3)["bytes_each_direction"], 3*x.nbytes)

    def test_failure_wakes_peer(self):
        import torch
        from scripts.dual.sequence import Relay
        relay = Relay(24, 6, 2, torch.float32, 4, cuda=False, timeout=5)
        def work(slot):
            def block(x, *args, window):
                if slot:
                    raise ValueError("simulated failure")
            relay.run(slot, block, torch.zeros((24, 2)), None, None, None, 6)
        with ThreadPoolExecutor(2) as pool:
            a, b = [pool.submit(work, i) for i in range(2)]
            self.assertIsInstance(b.exception(2), ValueError)
            self.assertIsInstance(a.exception(2), threading.BrokenBarrierError)
        with self.assertRaises(ValueError):
            relay.summary(1)

    def test_isolated_program_and_no_extra_budget(self):
        from types import SimpleNamespace
        from scripts.dual.launch import Dual
        from scripts.dual.split_source import reference
        from scripts.phase30profile.launch import ROOT
        if not (ROOT/"Baseline/settings.json").is_file():
            self.skipTest("Requires the immutable internal baseline")
        prior = Dual(SimpleNamespace(mode="guided"))
        job = Dual(SimpleNamespace(mode="cooperative"))
        self.assertEqual(job.params, prior.params)
        self.assertEqual(job.prefix, prior.prefix)
        self.assertEqual(job.files["cast0.png"], prior.files["cast0.png"])
        self.assertEqual(job.files["adapter.py"], prior.files["adapter.py"])
        self.assertEqual(job.files["resident.py"], prior.files["resident.py"])
        self.assertNotIn(b"window=own",prior.files["core.py"])
        self.assertNotIn("sequence.py",prior.files)
        self.assertIn(b"from cooperate import test",job.files["distill.py"])
        self.assertIn(b"window=None",job.files["dense.py"])
        self.assertIn(b"core.block=block",job.files["setup_case.py"])
        self.assertEqual(job.digest,prior.digest)
        self.assertEqual(job.limit,4400)
        self.assertTrue(job.script(["test","test"]))
        with self.assertRaises(ValueError):
            reference(None,"rig2")
        row = dict(name=job.prefix+"rig2-pilot",gpu_count=2,stopped_at=3,billable_seconds=8000)
        with self.assertRaises(AssertionError):
            job.reserve([row],"rig2",2,job.limit)
