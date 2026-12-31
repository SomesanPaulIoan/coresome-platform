"""Private editing decisions must retain the brief and exact selected duration."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    import numpy as np
    from scripts.phase299 import automatic as edit
except ModuleNotFoundError:
    np=None


@unittest.skipIf(np is None,"Offline production tools unavailable")
class Automatic(unittest.TestCase):
    def setUp(self):
        self.plan=[dict(title=s,camera="Slow",visual_prompt=s) for s in ("island","swimming pool","dusk")]

    def test_brief_and_duration(self):
        seq,_=edit.order(edit.BRIEF,self.plan)
        self.assertEqual(seq,["headland","terrace","waterline","linen","atrium","blue"])
        with self.assertRaises(ValueError):
            edit.order(edit.BRIEF,self.plan[:1])
        seq,_=edit.order(edit.BRIEF,self.plan[::-1])
        self.assertEqual((seq[0],seq[-1]),("headland","blue"))
        self.assertLess(seq.index("waterline"),seq.index("linen"))
        ordered,_=edit.order(edit.BRIEF,self.plan[::-1],respect_sequence=True)
        self.assertEqual(ordered[1:4],["terrace","waterline","linen"])

    def test_extreme_cut_shifts_stay_inside_source(self):
        with tempfile.TemporaryDirectory() as work:
            root=Path(work)
            (root/"rig1-coverage").mkdir()
            receipt=dict(brief=edit.BRIEF,plan=self.plan,planning_attempts=1,coverage=edit.arrange(edit.BRIEF,self.plan))
            file=root/"rig1-coverage/trial.json"
            file.write_text(json.dumps(receipt))
            def window(root,take,length):
                limit=240 if "-long/" in take else 120
                self.assertGreater(length,0)
                self.assertLessEqual(length,limit)
                return dict(take=take,start=0,cost=int(take.startswith("rig2")))
            for sign in (-1,1):
                def align(music,length,bpm,targets):
                    return dict(nearby_frames=[round(n*24)+sign*3*(-1)**i for i,n in enumerate(targets)])
                with patch.object(edit,"find_window",window),patch.object(edit,"measure",align),patch.object(
                        edit,"mono",return_value=np.ones(12000*30)),patch.object(edit,"render") as result:
                    edit.edit(root)
                args,kwargs=result.call_args
                self.assertEqual(sum(r[2]-r[3] for r in args[2]),720)
                self.assertEqual(kwargs["decision"]["extra_renders"],0)
                self.assertTrue(all(not r[0].startswith("rig2") for r in args[2]))
            file.write_text(json.dumps(dict(receipt,planning_attempts=3)))
            with self.assertRaises(ValueError):
                edit.edit(root)
