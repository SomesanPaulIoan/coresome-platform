import unittest
from scripts.phase2912.isolation import witness


class NeighborTest(unittest.TestCase):
    def setUp(self):
        self.busy=dict(host_id="rig1",uuid="other",state="RENTED",instance_id="external")
        self.free=dict(host_id="rig1",uuid="target",state="MINING")
        self.instance=dict(host_id="rig1",id="external",name="separate",status="READY",ready_at=2,
                           gpus=[dict(gpu_uuid="other")],gpu_count=1,compute_generation=3)
        self.row=dict(instance_id="external",gpu_count=1,started_at=2,stopped_at=None)

    def test_exact_neighbor(self):
        before=witness("rig1",[self.busy,self.free],[self.instance],[self.row])
        mine=dict(self.free,state="RENTED",instance_id="test")
        self.assertEqual(before,witness("rig1",[self.busy,mine],[self.instance],[self.row],["target"]))
        for change in (dict(compute_generation=4),dict(ready_at=6)):
            self.assertNotEqual(before,witness("rig1",[self.busy,self.free],[dict(self.instance,**change)],[self.row]))

    def test_no_uncertain_admission(self):
        for gpu,job,usage in ((dict(state="CLEANING"),{},{}),(dict(orphaned_local_claim=True),{},{}),
                              ({},dict(status="INTERRUPTED"),{}),({},dict(gpu_count=2),{}),
                              ({},dict(gpus=[dict(gpu_uuid="target")]),{}),({},{},dict(stopped_at=3))):
            with self.assertRaises((ValueError,AssertionError)):
                witness("rig1",[dict(self.busy,**gpu),self.free],[dict(self.instance,**job)],[dict(self.row,**usage)])
