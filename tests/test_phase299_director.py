"""Private project coverage, including bounded planning and exact prompt-to-job handoff."""
import argparse
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import types
from PIL import Image
from scripts.phase299 import director


class Coverage(unittest.TestCase):
    def setUp(self):
        self.plan=[dict(title=s,camera="Slow",visual_prompt=s) for s in ("island","swimming pool","dusk")]

    def test_controlled_request(self):
        result=director.arrange(director.BRIEF,self.plan)
        self.assertEqual(result["beat"],1)
        self.assertIn("swimming pool",result["prompt"])
        self.assertIn("felt piano",result["score"])
        for request in (None,[],self.plan[:2],self.plan+[{}]):
            with self.assertRaises(ValueError):
                director.arrange(director.BRIEF,request)

    def test_real_preparation_without_weights(self):
        from scripts.phase299.trials import Trial
        from scripts.phase298.production import digest
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/"coresome-phase28-2/Villa"
            folder.mkdir(parents=True)
            source=folder/"drone.png"
            Image.new("RGB",(512,512)).save(source)
            attempts=[]
            def propose(prompt,n,retry):
                attempts.append(retry)
                return self.plan if retry else None
            def prepare(params,*args):
                self.assertEqual(params["cues"][0][3],34)
                Path("casa.wav").touch()
            prior=os.getcwd()
            try:
                os.chdir(folder)
                with patch.object(director,"PIN",digest(source)),patch.dict("sys.modules",{
                        "creator_storyboard_cpu":types.SimpleNamespace(propose=propose),
                        "score":types.SimpleNamespace(prepare=prepare)}):
                    trial=Trial(argparse.Namespace(data=Path(work),rig="rig1",count=1,mode="coverage"))
                    trial.script(["test"])
                    r={}
                    director.prepare(trial.params,trial.batches,r,lambda name:None,lambda:None)
                    self.assertEqual(attempts,[False,True])
                    self.assertEqual(r["conditioning"]["crop"],[0,222,512,512])
                    self.assertEqual(trial.batches[0][0]["source"],"waterline.png")
                    self.assertIn("swimming pool",trial.batches[0][0]["prompt"])
                    self.assertEqual(trial.batches[0][0]["target"],[1920,1088,121])
            finally:
                os.chdir(prior)
