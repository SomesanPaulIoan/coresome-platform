from contextlib import nullcontext
from importlib.util import find_spec
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch


@unittest.skipUnless(find_spec("torch"), "Requires torch")
class Controls(unittest.TestCase):
    def test_budget_and_pressure(self):
        from scripts.dual.arena import budget, LAYER_BYTES, SHARED_BYTES
        g = 2**30
        for layers, upper in [(12, 21*g), (24, 29*g//2)]:
            required = (48 - layers)*LAYER_BYTES + SHARED_BYTES
            cap = budget(layers, 32*g, dict(anon=3*g, kernel=g))
            self.assertGreaterEqual(cap, required)
            self.assertEqual(cap, upper)
            with self.assertRaises(MemoryError):
                budget(layers, 32*g, dict(anon=14*g, kernel=g))
        with self.assertRaises(ValueError):
            budget(8, 32*g, dict(anon=0, kernel=0))
        self.assertEqual(48*LAYER_BYTES + SHARED_BYTES, 28382966016)

    def test_staged_order_read_fences_and_tail(self):
        import torch
        from scripts.dual import arena
        from importlib.util import module_from_spec, spec_from_file_location
        path = Path(__file__).resolve().parents[1]/"scripts/dual/resident.py"
        spec = spec_from_file_location("test_pages",path)
        module = module_from_spec(spec)
        with patch.dict(sys.modules, {"arena":arena}):
            spec.loader.exec_module(module)
        stamps = []
        class Event:
            def __init__(self, *a, **k):
                self.ok = False
            def record(self):
                self.ok = True
            def query(self):
                return self.ok
            def elapsed_time(self, other):
                assert self.ok and other.ok
                return 1.
        class Stream:
            def record_event(self):
                e = Event()
                e.record()
                stamps.append(("read",e))
                return e
            def wait_event(self,e):
                assert e.query()
                stamps.append(("wait",e))
        current = Stream()
        gpu = SimpleNamespace(current_device=lambda:0,current_stream=lambda:current,Event=Event,
                              stream=lambda s:nullcontext())
        for prefix in (12,24):
            pages = module.Pages.__new__(module.Pages)
            pages.number = pages.h2d = pages.device = 0
            pages.prefix = prefix
            pages.events = []
            pages.copy = Stream()
            pages.used, pages.ready = [None]*2, [None]*2
            pages.additions = None
            pages.layers = [dict(w=torch.tensor([i])) for i in range(48)]
            pages.resident = pages.layers[:prefix]
            pages.pages = [dict(w=torch.tensor([-1])) for _ in range(2)]
            stamps.clear()
            with (patch.object(module.torch,"cuda",gpu), patch.object(module,"LAYER_BYTES",8),
                  patch.object(torch.Tensor,"is_pinned",return_value=True)):
                with self.assertRaises(RuntimeError):
                    pages[1]
                for n in range(2):
                    for i in range(48):
                        row=pages[i]
                        self.assertEqual(row["w"].item(),i)
                        self.assertEqual(row.get("_adapter"),i if n else None)
                    stats = pages.flush()
                    self.assertEqual(stats["h2d_bytes"],(48-prefix)*8)
                    self.assertEqual(stats["copy_engine_ms"],48-prefix)
                    pages.additions=list(range(48))
            reads={e for k,e in stamps if k=="read"}
            waits={e for k,e in stamps if k=="wait"}
            self.assertGreaterEqual(len(reads & waits),2*(48-prefix-2))

    @unittest.skipUnless(Path("/mnt/data/phase30/Baseline/trial.json").is_file(),"Frozen input")
    def test_original_algorithm_and_launch(self):
        from scripts.dual.launch import Dual
        from scripts.phase30profile.launch import Profile
        from scripts.phase30.native import archived,worker
        from scripts.phase30.trial import ROOT
        d=Dual(SimpleNamespace(mode="guided"))
        original=Profile("rig2",2,"cat-pair")
        self.assertEqual(d.params["shots"],original.params["shots"])
        self.assertEqual(d.params["seeds"],original.params["seeds"])
        self.assertEqual(d.params["checkpoint"],original.params["checkpoint"])
        self.assertEqual(d.files["core.py"],worker(archived(ROOT,"inputs/setup_case.py")))
        for key in ("cast0.png","dense.py","weights.py","upstream.py","meters.py"):
            self.assertEqual(d.files[key],original.files[key])
        self.assertIn(b"run_paired",d.files["setup_case.py"])
        self.assertNotIn(b"convert(tower.layers",d.files["setup_case.py"])
        program=d.script(["first","second"])
        self.assertIn("or trip.is_set()",program)
        self.assertIn("for x in values.values()) < 80",program)
        self.assertEqual(d.reserve([],"rig2",2,d.limit),0)
        with self.assertRaises(AssertionError):
            d.reserve([dict(name="longcat-dual-rig2-test",stopped_at=None)],"rig2",2,d.limit)

    def test_single_vs_paired_equation(self):
        import torch
        from concurrent.futures import ThreadPoolExecutor
        from scripts.phase30.trial import ROOT
        from scripts.phase30.native import archived,worker
        if not (ROOT/"Baseline/trial.json").exists():
            self.skipTest("Frozen input")
        scope={}
        exec(compile(worker(archived(ROOT,"inputs/setup_case.py")),"core.py","exec"),scope)
        g=torch.Generator().manual_seed(31100)
        x=torch.randn(1,16,5,8,8,generator=g)
        y=[torch.randn_like(x),torch.randn_like(x)]
        def single(i):
            return (x+y[i]).bfloat16()
        serial=[single(i) for i in range(2)]
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs=[pool.submit(single,i) for i in range(2)]
            concurrent=[f.result() for f in jobs]
        positive,negative=[t.float() for t in serial]
        projected=negative*((negative*positive).sum()/(negative.square().sum()+1.e-8))
        expected=projected+4*(positive-projected)
        update=scope["guidance"](*concurrent,4)
        self.assertTrue(torch.equal(update,expected))
        before=x.clone()
        a,b=scope["step_schedule"](50,12)[:2]
        x[:,:,1:]+=(a-b)*update[:,:,1:]
        self.assertTrue(torch.equal(x[:,:,:1],before[:,:,:1]))
        self.assertFalse(torch.equal(x,before))
