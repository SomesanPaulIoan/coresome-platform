import copy
import unittest
from types import SimpleNamespace
from scripts.phase2912 import trials, shortform, lanes,programme


class Trials(unittest.TestCase):
    def test_host_ceiling_and_scope(self):
        item=dict(name="video2912-rig4-sample",stopped_at=3,billable_seconds=9000.01,gpu_count=5)
        self.assertEqual(trials.reserve([item],"rig4",5,2819),45005)
        for override in (dict(stopped_at=None),dict(gpu_count=4),dict(billable_seconds=float("nan"))):
            with self.assertRaises(ValueError):
                trials.reserve([dict(item,**override)],"rig4",5,1)
        for host,n,time in (("rig4",5,2820),("rig2",5,10),("rig3",4,10),("rig1",1,-1)):
            with self.assertRaises(ValueError):
                trials.reserve([item],host,n,time)
        self.assertEqual(trials.reserve([dict(item,name="another",stopped_at=None)],"rig2",4,300),0)

    def test_single_worker_bounded_plan(self):
        t=trials.Trial(SimpleNamespace(mode="short",rig="rig1",count=1))
        self.assertEqual(t.params["max_retries"],1)
        self.assertEqual(len(t.batches[0][0]["sequence"]),5)
        self.assertIn('if retries and deadline-time.monotonic()>300:',t.script(["test"]))
        beats=[dict(title="dawn",camera="overhead",visual_prompt="blue") for _ in range(3)]
        shots=shortform.arrange(shortform.PROMPT,beats)["shots"]
        self.assertEqual([s["act"] for s in shots],[0,0,1,1,2,2])
        for bad in (beats[:-1],[{},*beats[1:]], [dict(beats[0],file="other"),*beats[1:]],
                    [dict(beats[0],visual_prompt=" "),*beats[1:]]):
            with self.assertRaises(ValueError):
                shortform.arrange(shortform.PROMPT,bad)

    def test_reject_cross_device_history_and_bad_carry(self):
        def make(jobs):
            stub=SimpleNamespace(files={"wan.py":(trials.q.HERE/"wan.py").read_bytes()},add=lambda *args:None,
                                 probe=(trials.base.HERE/"probe.py").read_text())
            lanes.schedule(stub,jobs)
        a=programme.take("a","sky",None,0)
        b=programme.take("b","sand","a.mp4",1,overlap=17,carry=True)
        make([[a,b]])
        for jobs in ([[a],[b]],[[a,a]],[[a,dict(b,overlap=1)]],[[a,dict(b,destination="a.mp4")]]):
            with self.assertRaises(ValueError):
                make(copy.deepcopy(jobs))

    def test_mask_misses_hold(self):
        try:
            from scripts.phase2912.edits import masks, np
        except ModuleNotFoundError:
            self.skipTest("Analysis extras required")
        with self.assertRaises(ValueError):
            next(masks([np.zeros((320,544,3),np.uint8)],"vessel"))
