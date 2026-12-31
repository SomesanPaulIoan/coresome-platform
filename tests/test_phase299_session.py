"""Private qualification only. No account, device, model load or scheduler access."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import types
import json
import hashlib

from scripts.phase299 import trials, reuse
from scripts.phase297 import trials as prior


class Series(unittest.TestCase):
    def test_limit_separate_from_pilot(self):
        rows=[dict(name=trials.PREFIX+"rig2-x",gpu_count=4,billable_seconds=7000,stopped_at=1)]
        with self.assertRaises(ValueError):
            trials.reserve(rows,"rig2",4,4680)
        self.assertEqual(trials.reserve(rows,"rig2",4,4680,session=True),28000)
        with self.assertRaises(ValueError):
            trials.reserve(rows,"rig2",4,4721,session=True)
        with self.assertRaises(ValueError):
            trials.reserve([],"rig1",1,3000,session=True)

    def test_session_layout(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            for host,n in (("rig2",4),("rig4",5)):
                for stage in ("first","long","extend"):
                    base=root/"phase299"/(host+"-"+stage)
                    base.mkdir(parents=True)
                    files={}
                    for file in ("pace.mp4","pool.mp4"):
                        (base/file).write_bytes(file.encode())
                        files[file]=hashlib.sha256(file.encode()).hexdigest()
                    r=dict(artifacts=files,rig=host,storage_released=True,mining_restored=True,
                           closed_intervals=1,guard=False,exact_devices=True)
                    (base/"trial.json").write_text(json.dumps(r))
                args=types.SimpleNamespace(data=root,rig=host,count=n,mode="session")
                def reference(self,args,name):
                    self.files[name]=b"image"
                def inline(self,path,name=None):
                    if path.name=="trio-0.png":
                        self.files[path.name]=b"image"
                    else:
                        prior.Trial.add(self,path,name)
                with (patch.object(trials.Trial,"ref",reference),patch.object(trials.Trial,"add",inline),
                      patch.object(reuse,"TRIO_SHA256",hashlib.sha256(b"image").hexdigest())):
                    trial=trials.Trial(args)
                trial.script(list(map(str,range(n))))
                self.assertEqual(len(trial.batches[0]),n)
                for job in trial.batches[0]:
                    for take,frames in ((job,120),(job["following"],240)):
                        self.assertEqual(take["target"][2]-max(1,take["overlap"]),frames)
                self.assertEqual(trial.files["repeat.py"].count(b'cache = {"counters":install()}'),1)
                self.assertEqual(trial.files["repeat.py"].count(b'load_diffusion_model('),1)
                (base/"pace.mp4").write_bytes(b"changed")
                with self.assertRaises(AssertionError):
                    trials.Trial(args)

    def test_second_job_error_does_not_discard_first(self):
        import sys
        raw=reuse.probe((prior.HERE/"probe.py").read_text())
        data={}
        scope=dict(expected=["dev"],check=lambda:None,artifact=lambda name:data.update({name:"verified"}),
                   report=dict(artifacts=data))
        exec(raw[raw.index("def batch("):raw.index("assert __debug__")],scope)
        jobs=[dict(output="first.mp4",following=dict(output="next.mp4"))]
        for rows in ([dict(warm=False),dict(error=["OutOfMemoryError"],oom=True)],[dict(error=["SourceError"])]):
            group=types.SimpleNamespace(group=lambda *args:[dict(results=rows)])
            with patch.dict(sys.modules,{"supervisor":group}):
                first,second=scope["batch"](jobs)["shots"]
            if len(rows)==2:
                self.assertEqual(first["sha256"],"verified")
                self.assertTrue(second["oom"])
            else:
                self.assertTrue(second["skipped"])
            self.assertNotIn("sha256",second)

    def test_context_is_scored_separately_from_new_pictures(self):
        try:
            from scripts.phase299.joins import join
            import numpy as np
        except ModuleNotFoundError:
            self.skipTest("Private motion fixture requires OpenCV and NumPy")
        rows=[np.full((64,96),i,dtype="uint8") for i in range(60)]
        j=join(rows[:24],rows[15:24],rows[24:48])
        self.assertEqual((j["first_delta"],j["history_error"],j["join_multiple"]),(1,0,1))
        self.assertEqual(j["exact_repeat_pairs"],0)
        j=join(rows[:24],rows[15:24],rows[15:39])
        self.assertEqual(j["exact_repeat_pairs"],9)
        self.assertEqual(j["nearest_prior_offset"],-9)
