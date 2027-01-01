"""Private HD admission and exact dense attention controls, without GPU access."""
from importlib.util import find_spec
import unittest
from unittest.mock import patch

from scripts.phase30.trial import reserve,OPEN,PRO,PREFIX,RESERVE


class HDTests(unittest.TestCase):
    def test_exact_scopes_and_no_duplicate_spend(self):
        for rig,n in PRO.items():
            end=OPEN[rig]-RESERVE
            row=dict(name=PREFIX+rig+"-test",gpu_count=n)
            self.assertEqual(reserve([],rig,n,end),0)
            for args in (([row],rig,n,end),([],rig,n-1,end),([],rig,n,end+1),
                         ([],rig,n,end-1),([],"rig3",5,end),([dict(row,gpu_count=8)],rig,n,end)):
                with self.assertRaises(ValueError):
                    reserve(*args)
        self.assertLess((OPEN["rig2"]*1.40+OPEN["rig4"]*1.35)/3600,16)

    def test_locked_worker(self):
        from scripts.phase30.native import worker
        with self.assertRaises(ValueError):
            worker(b"changed")


@unittest.skipUnless(find_spec("torch"),"Requires CPU torch")
class AttentionTests(unittest.TestCase):
    def test_recomputed_queries_preserve_full_keyset(self):
        import torch
        import scripts.phase29audit.longcat as lc
        from scripts.phase30.dense import attend_in_place
        g=torch.Generator().manual_seed(3072)
        def normal(*shape):
            return torch.randn(*shape,generator=g)*.06
        dim=256
        bias,scale,gate=[normal(4,dim) for _ in range(3)]
        p={"attn.qkv.weight":normal(3*dim,dim),"attn.qkv.bias":normal(3*dim),
           "attn.proj.weight":normal(dim,dim),"attn.proj.bias":normal(dim),
           "attn.q_norm.weight":normal(128),"attn.k_norm.weight":normal(128)}
        rope=lc.rotary((4,2,3),"cpu")
        x=normal(24,dim)
        pos=torch.arange(24)//6
        z=lc.modified(x,bias,scale,pos)
        q,k,v=lc.linear(z,p,"attn.qkv").reshape(24,3,2,128).unbind(1)
        q=lc.rotation(lc.rms(q,p["attn.q_norm.weight"]),rope)
        k=lc.rotation(lc.rms(k,p["attn.k_norm.weight"]),rope)
        for stop in (6,12,18):
            expected=torch.cat((lc.attend(q[:stop],k[:stop],v[:stop]),lc.attend(q[stop:],k,v)))
            expected=x+gate[pos]*lc.linear(expected.flatten(1),p,"attn.proj")
            for batch in (4,6,7,24,31):
                result=x.clone()
                with patch.object(lc,"BATCH",batch):
                    attend_in_place(lc,result,rope,stop,6,p,bias,scale,gate)
                torch.testing.assert_close(result,expected,rtol=1.e-5,atol=1.e-6)
            changed=x.clone()
            changed[stop:]*=-1
            attend_in_place(lc,changed,rope,stop,6,p,bias,scale,gate)
            torch.testing.assert_close(changed[:stop],expected[:stop])
        for stop in (0,5,24):
            with self.assertRaises(ValueError):
                attend_in_place(lc,x,rope,stop,6,p,bias,scale,gate)
