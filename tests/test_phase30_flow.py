"""Golden numerical trajectories with a fixed, exogenous velocity field."""
import hashlib
from importlib.util import find_spec
import json
from pathlib import Path
import unittest


@unittest.skipUnless(find_spec("torch") and find_spec("numpy"),"CPU tensor environment")
class WanFlow(unittest.TestCase):
    def test_reference_trajectory(self):
        import torch
        from scripts.phase30profile.flow import UniPC
        corpus=Path(__file__).resolve().parents[1]/"docs/evidence/phase30/wan-unipc.json"
        records=json.loads(corpus.read_bytes())
        self.assertEqual(len(records),6)
        for record in records:
            case=UniPC(record["mode"],record["steps"])
            high=record["high"]
            self.assertEqual([r["expert"] for r in case.route],
                             ["high"]*high+["low"]*(record["steps"]-high))
            self.assertEqual([r["cfg"] for r in case.route],
                             [3.5]*record["steps"] if record["mode"]=="i2v"
                             else [4.]*high+[3.]*(record["steps"]-high))
            rng=torch.Generator().manual_seed(31100)
            x=torch.randn(1,16,5,8,7,generator=rng)
            for step in case.route:
                v=torch.randn(x.shape,generator=rng)
                x=case.step(x,v,step["expert"])
            self.assertEqual(hashlib.sha256(x.numpy().tobytes()).hexdigest(),record["sha256"])
            self.assertEqual(record["max_error"],0)
            with self.assertRaises(ValueError):
                case.step(x,v,"low")

    def test_reject_wrong_expert_and_nonfinite_update(self):
        import torch
        from scripts.phase30profile.flow import UniPC
        p=UniPC("t2v",40)
        x=torch.ones(5)
        for v,expert in ((x,"low"),(x*float("nan"),"high"),(x.to(torch.float16),"high")):
            with self.assertRaises(ValueError):
                p.step(x,v,expert)
        self.assertEqual(p.i,0)
