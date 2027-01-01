from importlib.util import find_spec
from pathlib import Path
import threading
import time
import unittest

from scripts.phase30profile.overlap import Pair,stages,placement


class Pipeline(unittest.TestCase):
    def test_exact_wave_and_failure_exit(self):
        for width in (6,12,24):
            plan=list(stages(placement(width)))
            self.assertEqual([j for a,b,i in plan for j in range(a,b)],list(range(48)))
            self.assertEqual([i for a,b,i in plan],[0,1]*(24//width))
            slots=[threading.Lock(),threading.Lock()]
            pair=Pair()
            def invoke(branch,fail=False):
                work=[]
                for a,b,i in plan:
                    pair.start_stage()
                    if fail and branch and a==width:
                        raise ValueError("simulated thermal trip")
                    self.assertTrue(slots[i].acquire(blocking=False))
                    try:
                        time.sleep(.002)
                        work.extend(range(a,b))
                    finally:
                        slots[i].release()
                return work
            try:
                self.assertEqual(pair.run(invoke),[list(range(48))]*2)
                with self.assertRaisesRegex(ValueError,"simulated thermal trip"):
                    pair.run(lambda role:invoke(role,True))
                self.assertEqual(pair.run(invoke),[list(range(48))]*2)
            finally:
                pair.close()
        with self.assertRaises(ValueError):
            placement(16)

    @unittest.skipUnless(find_spec("torch"),"Requires torch")
    def test_distilled_indices_and_split_channels(self):
        import torch
        from scripts.phase30profile.adapter import apply,schedule
        grid=schedule(16,12)
        self.assertEqual(len(grid),17)
        self.assertEqual(grid[-1],0)
        self.assertEqual([round(s/(12-11*s)*1000) for s in grid[:-1]],
                         [1000,940,880,820,760,700,640,580,500,440,380,320,260,200,140,80])
        x=torch.tensor([[2.,3.,5.]])
        for pieces in (1,2,3):
            first=torch.eye(3)[:pieces]
            second=[torch.tensor([[2.],[3.]]) for _ in range(pieces)]
            z=apply(x,(first,second,torch.tensor(.5)))
            self.assertTrue(torch.equal(z,torch.tensor([[2.,3.,3.,4.5,5.,7.5]])[:,:pieces*2]))

    @unittest.skipUnless(Path("/mnt/data/phase30/Baseline/trial.json").is_file(),"Private source")
    def test_immutable_reference_and_challenger(self):
        from scripts.phase30profile.launch import Profile
        old=Profile("rig2",2,"cat-pair")
        speed=Profile("rig2",2,"cat-speed")
        self.assertEqual(old.params["shots"],speed.params["shots"])
        self.assertEqual(old.digest,speed.digest)
        self.assertEqual(old.files["cast0.png"],speed.files["cast0.png"])
        self.assertNotIn("adapter",old.params)
        self.assertNotIn(b"start_stage()",old.files["core.py"])
        self.assertIn(b"start_stage()",speed.files["core.py"])
        self.assertIn(b"if end==len(self.order)",speed.files["core.py"])
        self.assertNotIn(b"if slot==self.order[-1]",speed.files["core.py"])
        self.assertIn("or trip.is_set()",speed.script(["a","b"]))
        with self.assertRaises(ValueError):
            Profile("rig3",3,"cat-speed")
