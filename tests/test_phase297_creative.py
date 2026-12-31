import io
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import uuid4

from coresome.creator_queue import CreatorQueue
from coresome.creator_reference import choose
from scripts.phase297.supervisor import group
from scripts.phase297.trials import Trial,CEILINGS


class VisualSelection(unittest.TestCase):
    def test_limit_diversity_and_repeat_subject(self):
        sim=[[1.,.98,0.],[.98,1.,0.],[0.,0.,1.]]
        self.assertEqual(choose([[9,7,0],[8,8,7.99],[2,2,9]],sim),[0,1,2])
        self.assertEqual(choose([[10,0,0],[10,0,0]],sim),[0,0])
        for table in ([[0,float("nan"),2]],[[0]],[]):
            with self.assertRaises(ValueError):
                choose(table,sim)

    def test_matte_preserves_unselected_pixels(self):
        import numpy as np
        from coresome.creator_matte import composite,temporal_mattes
        y=np.zeros((5,5,3),np.uint8)
        x=np.full_like(y,240)
        mask=np.zeros(y.shape[:2],np.uint8)
        mask[1:4,1:4]=255
        masks=temporal_mattes([x,y,x],lambda f:mask,lambda:None)
        for alpha in masks:
            z=composite(x,y,alpha)
            np.testing.assert_array_equal(z[mask==0],x[mask==0])
            self.assertEqual(z[mask>0].sum(),0)
        with self.assertRaises(ValueError):
            composite(x,y,np.full((5,5),float("nan")))

    def test_plan_accepts_only_owned_references_and_server_injected_matcher(self):
        from PIL import Image
        from coresome import creator_storyboard_cpu
        with tempfile.TemporaryDirectory() as work:
            queue=CreatorQueue(Path(work)/"ComfyUI",None,None,start=False)
            try:
                images=[]
                for shade in ("red","blue"):
                    buf=io.BytesIO()
                    Image.new("RGB",(640,640),shade).save(buf,"PNG")
                    images.append(queue.import_reference(data=buf.getvalue())["id"])
                body=dict(prompt="two scenes",canvas={"aspect":"16:9"},lengths=[49,49],request_id=str(uuid4()),reference_ids=images)
                proposals=[dict(title="Sky",visual_prompt="Blue",camera="Wide"),dict(title="Fire",visual_prompt="Red",camera="Still")]
                with patch.object(creator_storyboard_cpu,"available",return_value=True),patch.object(
                        creator_storyboard_cpu,"propose",return_value=proposals):
                    with self.assertRaises(ValueError):
                        queue.plan_storyboard(body)
                    def matcher(pixels,scenes):
                        self.assertEqual(pixels[1].size,(512,512))
                        self.assertEqual(pixels[1].getpixel((0,0)),(0,0,255))
                        return dict(selected=[1,0])
                    queue.reference_matcher=matcher
                    with self.assertRaises(FileNotFoundError):
                        queue.plan_storyboard(dict(body,reference_ids=[str(uuid4())]))
                    with self.assertRaises(ValueError):
                        queue.plan_storyboard(dict(body,reference_ids=[images[0]]*2))
                    result=queue.plan_storyboard(body)
                    self.assertEqual(result["matches"],images[::-1])
                    queue.reference_matcher=lambda *_:dict(selected=[-1,0])
                    self.assertEqual(result,queue.plan_storyboard(body))
                    with self.assertRaises(ValueError):
                        queue.plan_storyboard(dict(body,request_id=str(uuid4())))
            finally:
                queue.close()


class LaneIsolation(unittest.TestCase):
    def test_billable_seconds_include_interrupted_and_idle_time(self):
        from scripts.phase297.measure import charged
        receipt=dict(count=5, models=["NVIDIA GeForce RTX 5080"], closed_intervals=2,
                     mining_restored=True, storage_released=True, ready_seconds=120.,
                     intervals=[dict(started_at=42.,stopped_at=50.,count=5,seconds=8.),
                                dict(started_at=100.,stopped_at=212.,count=5,seconds=112.)])
        self.assertAlmostEqual(charged(receipt),1.35/30)
        for field in [dict(ready_seconds=112.),dict(mining_restored=False),
                      dict(storage_released=False),dict(count=4),dict(closed_intervals=1)]:
            with self.assertRaises(ValueError):
                charged(dict(receipt,**field))

    def test_budget_and_shapes(self):
        upper=sum(CEILINGS[rig]*rate for rig,rate in zip(("rig1","rig2","rig3","rig4"),(.2,.35,.27,.27)))/3600
        self.assertLess(upper+.78789,3.49676915)
        runner=object.__new__(Trial)
        for n in (2,3,5):
            with self.assertRaises(AssertionError):
                runner.reserve([],"rig2",n,10)
        with self.assertRaises(AssertionError):
            runner.reserve([dict(name="video297-rig3-x",stopped_at=None)],"rig3",5,40)
        with self.assertRaises(AssertionError):
            runner.reserve([],"rig3",5,4000)

    def test_cancel_reaps_and_sibling_failure_does_not_destroy_success(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            worker=path/"worker.py"
            worker.write_text("""import json,os,sys,time,pathlib
job=json.load(sys.stdin)
target=pathlib.Path(job["output"])
if job.get("fail"):
    raise ValueError("isolated")
if job.get("wait"):
    target.write_text(str(os.getpid()))
    time.sleep(60)
pathlib.Path(str(target)+".json").write_text(json.dumps({"lane":os.environ["CUDA_VISIBLE_DEVICES"]}))
""")
            jobs=[dict(worker=str(worker),output=str(path/str(i)),fail=not i) for i in range(2)]
            result=group(jobs,["a","b"],lambda:None)
            self.assertEqual(result[0]["error"],["ValueError"])
            self.assertEqual(result[1]["lane"],"b")
            marker=path/"waiting"
            end=time.monotonic()+3
            def check():
                if marker.exists() or time.monotonic()>end:
                    raise InterruptedError()
            with self.assertRaises(InterruptedError):
                group([dict(worker=str(worker),output=str(marker),wait=True)],["x"],check)
            with self.assertRaises(ProcessLookupError):
                os.kill(int(marker.read_text()),0)
            with self.assertRaises(ValueError):
                group(jobs,["x","x"],lambda:None)
