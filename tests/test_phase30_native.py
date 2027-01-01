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

    @unittest.skipUnless(all(find_spec(k) for k in ("numpy","av","cv2")),"Media environment required")
    def test_validate_grid_and_clock(self):
        import av
        import numpy as np
        from pathlib import Path
        import tempfile
        from scripts.phase30.verify import verify_video
        with tempfile.TemporaryDirectory() as work:
            p=Path(work)/"test.mp4"
            with av.open(str(p),"w") as out:
                v=out.add_stream("libx264",rate=15)
                v.width,v.height,v.pix_fmt=1920,1088,"yuv420p"
                for i in range(3):
                    image=av.VideoFrame.from_ndarray(np.full((1088,1920,3),64*(1+i),np.uint8),format="rgb24")
                    out.mux(v.encode(image))
                out.mux(v.encode())
            good=verify_video(p,3,15,[1920,1088])
            self.assertEqual(good["repeats"],[])
            self.assertEqual(good["seconds"],.2)
            for args in ((3,15,[1920,1080]),(4,15,[1920,1088]),(3,30,[1920,1088])):
                with self.assertRaises(ValueError):
                    verify_video(p,*args)

    @unittest.skipUnless(all(find_spec(k) for k in ("numpy","av","cv2")),"Media environment required")
    def test_unscaled_latent_and_tail(self):
        from pathlib import Path
        import tempfile
        import numpy as np
        from scripts.phase30.verify import trajectory,sha,digest
        shots=[dict(output=f"latent{i}.npz",seed=31100+i,steps=50) for i in range(6)]
        trial=dict(segments=[],artifacts={})
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            def submit(i,x):
                path=root/shots[i]["output"]
                np.savez_compressed(path,samples=x)
                trial["artifacts"][path.name]=digest(path)
                count=1 if i==0 else 4
                trial["segments"].append(dict(context=count,seed=31100+i,step_s=[2]*50,latent_sha256=sha(x),
                    next_sha256=sha(np.concatenate([origin,x[:,:,-3:]],axis=2)),context_sha256=sha(x[:,:,:count])))
            x=np.zeros((1,16,20,136,240),dtype=np.float32)
            x[:,:,-3:]=1.
            origin=x[:,:,:1]
            trial["anchor_sha256"]=sha(origin)
            submit(0,x)
            self.assertEqual(trajectory(root,trial,dict(shots=shots)).shape,x.shape)
            y=np.zeros((1,16,23,136,240),dtype=np.float32)
            submit(1,y)
            with self.assertRaisesRegex(ValueError,"history"):
                trajectory(root,trial,dict(shots=shots))
            y[:,:,1:4]=x[:,:,-3:]
            trial["segments"].pop()
            submit(1,y)
            self.assertEqual(trajectory(root,trial,dict(shots=shots)).shape[2],39)
            trial["segments"][1]["step_s"].pop()
            with self.assertRaisesRegex(ValueError,"sampling"):
                trajectory(root,trial,dict(shots=shots))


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
