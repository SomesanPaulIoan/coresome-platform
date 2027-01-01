"""Offline checks for incremental review of the camera turn, exits and empty coast."""
from contextlib import chdir
from importlib.util import find_spec
from pathlib import Path
import tempfile
from types import ModuleType
import unittest


@unittest.skipUnless(find_spec("numpy") and find_spec("torch"),"Requires CPU motion tools")
class CheckpointTests(unittest.TestCase):
    def test_exact_sampling_body_and_one_window(self):
        from scripts.phase30.window import WINDOWS,programs,limit_for,Window
        from scripts.phase30.checkpoint import original
        from scripts.phase30.native import continue_worker
        raw=original("phase29audit/longcat.py")
        previous=continue_worker(raw)
        for name,w in WINDOWS.items():
            code,helper=programs(raw,w)
            self.assertEqual(code[:code.index(b"def volume(")],previous[:previous.index(b"def volume(")])
            def sampling(program):
                return program[program.index(b"    start_index=len(pieces)"):program.index(b"    assert len(pieces)==stop")]
            self.assertEqual(sampling(code),sampling(previous))
            self.assertIn(f"    stop={w.first+1}\n".encode(),code)
            self.assertIn(f"    count={w.frames}\n".encode(),code)
            self.assertEqual(code.count(b'endpoint=frames[451]'),int(name=="scene"))
            self.assertIn(f'!=({w.first},"scene")'.encode(),helper)
            self.assertEqual(w.frames,{3:304,4:380,5:450}[w.first])
            self.assertEqual(w.folders(Path("/tmp"),"rig2")[-1].name,
                {3:"rig2-walk",4:"rig2-turn-scene",5:"rig2-exit-scene"}[w.first])
        with self.assertRaises(ValueError):
            programs(raw,Window("scene",("opening",)))
        self.assertEqual(limit_for("rig2",12000),16740)
        for t in (0,-1,float("nan"),float("inf"),45000):
            with self.assertRaises(ValueError):
                limit_for("rig4",t)

    def test_accumulated_trajectory_includes_each_cell_once(self):
        from scripts.phase30.window import WINDOWS,programs
        from scripts.phase30.history import pack,sha
        from scripts.phase30.checkpoint import original
        import torch
        import numpy as np
        raw=original("phase29audit/longcat.py")
        shots=[dict(seed=31100+i) for i in range(6)]
        a=torch.full((1,16,1,136,240),.25)
        ctx=a
        prior=[]
        with tempfile.TemporaryDirectory() as work,chdir(work):
            for i in range(6):
                x=torch.cat([ctx,torch.full((1,16,18 if i==5 else 19,136,240),float(i+1))],2)
                if i>=3:
                    w=next(w for w in WINDOWS.values() if w.first==i)
                    code,helper=programs(raw,w)
                    core=ModuleType("study")
                    history=ModuleType("history")
                    exec(code,core.__dict__)
                    exec(helper,history.__dict__)
                    params=dict(prior=prior,shots=shots,take="scene")
                    report=dict(segments=[])
                    origin,parts,history_ctx=history.restore(core,params,report,lambda:None)
                    self.assertTrue(torch.equal(origin,a) and torch.equal(history_ctx,ctx))
                    with self.assertRaises(ValueError):
                        history.restore(core,dict(params,prior=prior[:-1]),{},lambda:None)
                    self.assertEqual(len(report["segments"]),i)
                    parts.append((x,4))
                    y=core.volume(origin,parts)
                    self.assertEqual(y.size(2),{3:77,4:96,5:114}[i])
                    for j in range(i+1):
                        self.assertTrue(torch.all(y[:,:,1+19*j:1+19*(j+1)]==j+1))
                    del parts,y,history_ctx
                if i==5:
                    break
                path=Path(f"latent{i}.npz")
                np.savez(path,samples=x.numpy())
                files={}
                record=pack(path,files,i,sha(path.read_bytes()))
                for k,v in files.items():
                    Path(k).write_bytes(v)
                ctx=torch.cat([a,x[:,:,-3:]],2)
                record.update(next_sha256=sha(ctx.numpy().tobytes()),latent_sha256=sha(x.numpy().tobytes()))
                prior.append(record)
