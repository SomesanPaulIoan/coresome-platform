import unittest
from scripts.phase299.trials import reserve, SHAPES, PREFIX, shot


class Billing(unittest.TestCase):
    def test_independent_serial_ledgers(self):
        def row(rig,count,seconds,closed=True):
            return dict(name=PREFIX+rig+"-abc",gpu_count=count,billable_seconds=seconds,stopped_at=closed)
        ledger=[row("rig2",4,321.001),row("rig4",5,102,False)]
        self.assertEqual(reserve(ledger,"rig2",4,1200),4*322)
        for args in (("rig2",5,10),("rig3",5,1),("rig4",5,1200),("rig2",4,9399)):
            with self.assertRaises(ValueError):
                reserve(ledger,*args)
        for value in (float("inf"),-1,float('nan')):
            with self.assertRaises(ValueError):
                reserve([row("rig2",4,value)],"rig2",4,1)
        self.assertEqual(sum(price*9900/3600 for _,price in SHAPES.values()),7.5625)

    def test_full_frame(self):
        settings=shot("test","Light on the water",None,12)
        self.assertEqual(settings["target"],[1920,1088,121])
        self.assertTrue(settings["stream_decode"])
        self.assertNotIn("refine",settings)
