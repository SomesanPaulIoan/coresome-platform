from importlib.util import find_spec
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts.phase30profile.launch import Profile,SHAPES,LIMITS,PREFIX,budget


class PrecisionStudy(unittest.TestCase):
    def test_synthetic_matrix_and_protected_budget(self):
        for rig in SHAPES:
            for n in SHAPES[rig]:
                self.assertEqual(budget([],rig,n,LIMITS["kernels"]),0)
                for seconds in (0,-1,float("inf"),float("nan"),9999999):
                    rows=[dict(name=PREFIX+rig+"-example",gpu_count=n,stopped_at=3,billable_seconds=seconds)]
                    with self.assertRaises(ValueError):
                        budget(rows,rig,n,LIMITS["kernels"])
                rows[0].update(stopped_at=None,billable_seconds=1)
                with self.assertRaises(ValueError):
                    budget(rows,rig,n,LIMITS["kernels"])
        with self.assertRaises(ValueError):
            budget([],"rig2",5,LIMITS["kernels"])

    def test_experts_share_a_single_bounded_allowance(self):
        from scripts.phase30profile.launch import CEILING
        self.assertEqual(CEILING,36)
        first=dict(name=PREFIX+"rig4-a",gpu_count=3,stopped_at=20,billable_seconds=22180)
        self.assertEqual(budget([first],"rig4",3,LIMITS["t2v-pair"]),3*22180)
        with self.assertRaises(ValueError):
            budget([first,dict(first,name=PREFIX+"rig4-b")],"rig4",3,LIMITS["t2v-pair"])

    def test_isolated_host_allowances(self):
        record=dict(name=PREFIX+"rig2-test",gpu_count=2,stopped_at=None,billable_seconds=30)
        with self.assertRaises(ValueError):
            budget([record],"rig2",2,LIMITS["kernels"])
        self.assertEqual(budget([record],"rig3",3,LIMITS["kernels"]),0)
        record["stopped_at"]=45
        self.assertEqual(budget([record],"rig2",2,LIMITS["kernels"]),60)
        record["gpu_count"]=7
        with self.assertRaises(ValueError):
            budget([record],"rig3",3,LIMITS["kernels"])

    @unittest.skipUnless(find_spec("torch"),"Requires torch CPU")
    def test_scope_and_rounding(self):
        import torch
        from scripts.phase30profile.precision import pack,multiply,selected
        for model,depth,mlp,attn in (("longcat",48,"ffn.w1","attn.qkv"),("wan",40,"ffn.0","self_attn.q")):
            for i in range(depth):
                for kind in ("bf16","mixed","fp8"):
                    self.assertFalse(selected(kind,model,i,"norm"))
                    self.assertEqual(selected(kind,model,i,attn),kind=="fp8")
                    self.assertEqual(selected(kind,model,i,mlp),kind=="fp8" or (kind=="mixed" and 3<=i<depth-3))
        x=torch.tensor([[0,0],[1,-1],[2,2]],dtype=torch.bfloat16)
        y=torch.tensor([[2,-2],[1,1]],dtype=torch.bfloat16)
        w,s=pack(y)
        self.assertEqual(w.dtype,torch.float8_e4m3fn)
        self.assertTrue(torch.equal(w.float()*s,y.float()))
        def mock(a,b,**kw):
            self.assertFalse(kw["use_fast_accum"])
            self.assertEqual(a.dtype,b.dtype)
            return a.float()@b.float()
        with patch.object(torch,"_scaled_mm",mock):
            self.assertTrue(torch.equal(multiply(x,(w,s)),x@y.t()))

    @unittest.skipUnless(Path("/mnt/data/phase30/Baseline/trial.json").is_file(),"Requires the private frozen source")
    def test_private_artifact_parity(self):
        for rig,n in (("rig2",2),("rig3",3),("rig4",3)):
            case=Profile(rig,n,"cat-pair")
            self.assertIn("or trip.is_set()",case.probe)
            self.assertIn("for x in values.values()) < 80",case.probe)
            self.assertIn("from setup_case import prepare",case.script(["slot"]*n))
            self.assertEqual(case.params["shots"][0]["target"],[1920,1088,77])
            self.assertEqual(case.params["seeds"][0],case.params["shots"][0]["seed"])
        with self.assertRaises(ValueError):
            Profile("rig4",2,"cat-pair")
