"""Private A14B numeric and source checks, no live reservation."""
from contextlib import contextmanager
import hashlib
from importlib.util import find_spec
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from scripts.phase30profile.wan_inputs import model


@contextmanager
def worker():
    source=str(Path(__file__).resolve().parents[1]/"scripts/phase30profile")
    import torch
    with patch.object(sys,"path",[source,*sys.path]),patch.dict(sys.modules):
        import transformer,umt5,meters
        yield transformer,umt5,meters


class A14B(unittest.TestCase):
    def test_artifacts(self):
        i,t=[model(k) for k in ("i2v","t2v")]
        self.assertNotEqual(i[1],t[1])
        for name in ("encoder.pth","vocab.model","vae.pth"):
            self.assertEqual(i[2][name],t[2][name])
        for checkpoint in (i,t):
            self.assertEqual(len(checkpoint[2]),15)
            self.assertEqual(len({entry[2] for entry in checkpoint[2].values()}),15)
        with self.assertRaises((ValueError,KeyError)):
            model("other")

    @unittest.skipUnless(Path("/mnt/data/phase30/Baseline/trial.json").is_file(),"Frozen input is private")
    def test_private_recipe(self):
        from scripts.phase30profile.launch import Profile
        for rig,n in (("rig2",2),("rig3",3)):
            i,t=[Profile(rig,n,k+"-pair") for k in ("i2v","t2v")]
            for group in (i,t):
                self.assertIn("or trip.is_set()",group.script(["slot"]*n))
                self.assertEqual(group.params["shot"]["steps"],40)
                self.assertEqual(group.params["precisions"],["bf16","mixed","fp8"])
                self.assertEqual(group.params["shot"]["target"],[1920,1088,17])
            self.assertEqual(i.params["shot"]["prompt"],t.params["shot"]["prompt"])
            self.assertNotIn("cast0.png",t.files)
            self.assertIsNone(t.params["shot"]["source"])
            self.assertEqual(i.files["cast0.png"],Profile(rig,n,"cat-pair").files["cast0.png"])

    @unittest.skipUnless(find_spec("torch"),"Requires torch CPU")
    def test_attention_residual_and_tiling(self):
        import torch
        with worker() as (a,u,m):
            for n in range(2,6):
                slots=a.assignment(n)
                self.assertEqual(len(slots),40)
                self.assertEqual(sorted(set(slots)),list(range(n)))
                self.assertEqual(slots,sorted(slots))
            with self.assertRaises(ValueError):
                a.assignment(1)
            rng=torch.Generator().manual_seed(31100)
            def rand(*shape):
                return torch.randn(*shape,generator=rng)*.02
            d=128
            z=dict(modulation=rand(1,6,d))
            z.update({"norm3.weight":torch.ones(d),"norm3.bias":rand(d)})
            for group in ("self_attn","cross_attn"):
                for letter in "qkvo":
                    z[group+"."+letter+".weight"]=rand(d,d).bfloat16()
                    z[group+"."+letter+".bias"]=rand(d).bfloat16()
                for letter in "qk":
                    z[group+".norm_"+letter+".weight"]=torch.ones(d)
            for name in ("ffn.0","ffn.2"):
                z[name+".weight"]=rand(d,d).bfloat16()
                z[name+".bias"]=rand(d).bfloat16()
            x=rand(64,d)
            phase=a.frequencies((2,4,8),"cpu")
            clock=rand(1,6,d)
            text=rand(32,d).bfloat16()
            def go(tile):
                return a.layer(x.clone(),z,clock,text,phase,m.Meter(),False,tile)
            full=go(64)
            self.assertFalse(torch.equal(x,full))
            self.assertTrue(torch.equal(go(16),full))
            self.assertEqual(a.unpatch(rand(64,64),(2,4,8)).shape,(1,16,2,8,16))
            self.assertTrue(torch.equal(phase.abs().float(),torch.ones_like(phase.real).float()))
            self.assertEqual(u.positions(512,"cpu")[0,[0,1,7,8,128,511]].tolist(),[0,17,23,24,31,31])

    @unittest.skipUnless(find_spec("torch"),"Requires torch CPU")
    def test_conditioning_and_solver_state(self):
        import torch
        with worker() as (a,u,m):
            import wan_case
            job=dict(steps=40,source=None)
            report=dict(runs=[])
            x=torch.ones(1,16,1,2,2)
            scene=wan_case.Scene("i2v",job,"bf16",31100,report,x)
            net=a.Expert(2,"i2v",m.Meter())
            def predict(x,t,text,image,check):
                net.calls[0]+=20
                net.calls[1]+=20
                return torch.ones_like(x)*text
            net.predict=predict
            with patch.object(wan_case,"memory",return_value=[]),patch.object(wan_case,"memory_host",return_value=0):
                for part in ("high","low"):
                    self.assertTrue(scene.advance(net,[.4,.1],None,part,lambda f:f(),lambda:None,float("inf")))
            hi,lo=scene.info["stages"]
            self.assertEqual(hi["latent_sha256"],lo["initial_sha256"])
            self.assertEqual([len(s["steps"]) for s in (hi,lo)],[15,25])
            self.assertEqual(net.calls,[1600,1600])
            self.assertNotEqual(wan_case.digest(x),wan_case.digest(scene.x))
