import math
from pathlib import Path
import tempfile
import unittest

import numpy as np
from PIL import Image, ImageDraw

from coresome import creator_region as region
from coresome.creator_queue import CreatorQueue
from scripts.phase2912 import trials, brief, lanes
from scripts.phase2912.programme import walk


def frame(i):
    image = Image.new("RGB", (192,108), "#305783")
    truth = Image.new("L", image.size)
    x = 26+2*i
    for target, ink in ((image,"#eb3538"), (truth,255)):
        draw = ImageDraw.Draw(target)
        draw.rectangle((x,29,x+25,68), fill=ink)
        if i in (8,9,10):
            draw.rectangle((x+14,0,x+40,95), fill=0)
        if i in (16,17):
            draw.rectangle((x-2,0,x+40,96), fill=0)
    return image, np.asarray(truth)>0


class LocalEditTests(unittest.TestCase):
    def setUp(self):
        self.spec = dict(action="colour", colour="violet", box=[21/192,23/108,36/192,52/108], feather=2, tolerance=38)

    def test_motion_and_occlusion(self):
        tracker = region.Tracker(self.spec)
        overlaps = []
        for i in range(32):
            src, truth = frame(i)
            result, matte = tracker.apply(src, i)
            hits = np.asarray(matte)>0
            self.assertTrue(np.array_equal(np.asarray(result)[~hits], np.asarray(src)[~hits]))
            self.assertFalse((hits & ~truth).any(), i)
            if truth.any():
                overlaps.append((hits & truth).sum()/float((hits | truth).sum()))
            else:
                self.assertFalse(hits.any())
        self.assertEqual(tracker.lost,[16,17])
        self.assertGreaterEqual(float(np.median(overlaps)), .85)

    def test_grammar(self):
        self.assertEqual(region.instruction("Make the dress violet."), {"action":"colour","colour":"violet"})
        for value in ("Make this blue and green",None,"turn on the lights","erase", "a"*161):
            with self.assertRaises(ValueError):
                region.instruction(value)
        self.assertEqual(region.instruction("Remove the spot")["action"],"remove")
        self.assertEqual(region.instruction("Make it night")["action"],"night")

    def test_scope_and_bounds(self):
        source = dict(id="owned",kind="import",state="completed",output=dict(width=192,height=108))
        doc = dict(id="p",timeline=dict(fps=24,clips=[dict(id="clip",track="video",asset="owned",duration=1200)]))
        body = dict(clip="clip", instruction="Make it red", box=self.spec["box"], start=0, stop=120)
        lookup = {"owned":source}.__getitem__
        edit = region.settings(doc,dict(body,source_id="other",file="/secret"),lookup)
        self.assertEqual(edit["source_id"],"owned")
        self.assertNotIn("file",edit)
        for change in (dict(clip="other"),dict(box=[0,0,1,1]),dict(box=[0,0,.2,math.nan]),
                       dict(start=True),dict(stop=721),dict(stop=0),dict(feather=19),
                       dict(outline=[[1,1]]*3),dict(outline=[[.2,.3]]*33)):
            with self.assertRaises(ValueError):
                region.settings(doc,dict(body,**change),lookup)

    def test_off_by_default(self):
        with tempfile.TemporaryDirectory() as work:
            q = CreatorQueue(Path(work)/"base",None,None,start=False)
            try:
                self.assertFalse(q.snapshot()["local_edits"])
                with self.assertRaises(ValueError):
                    q.local_edit({})
            finally:
                q.close()

    def test_local_edit_release_switch_is_server_owned(self):
        from unittest.mock import patch, Mock
        from coresome import application_server as app
        for setting, advertised in (({},False),({"creator_local_edits":1},False),
                                    ({"creator_local_edits":"true"},False),({"creator_local_edits":True},True)):
            factory=Mock()
            with patch.multiple(app, CREATOR=None, CreatorQueue=factory, _creator_selected=lambda:True,
                                _application_config=lambda:setting, _creator_model=lambda:"test",
                                _music_enabled=lambda _:False, _effects_enabled=lambda _:False,
                                _upstream_port=lambda:0), patch.object(app.creator_capabilities,"workspace_models",return_value=[]):
                self.assertIs(app._creator(),factory.return_value)
                self.assertIs(factory.call_args.kwargs["local_edits"],advertised)

    def test_drawn_mask(self):
        src, _ = frame(0)
        tracker = region.Tracker(dict(self.spec,outline=[[26/192,29/108],[51/192,29/108],[40/192,68/108]]))
        output,mask = tracker.apply(src,0)
        self.assertEqual(output.getpixel((26,67)),src.getpixel((26,67)))
        self.assertNotEqual(output.getpixel((39,43)),src.getpixel((39,43)))

    def test_holds(self):
        for count in (2,3,5):
            with self.assertRaises(ValueError):
                trials.reserve([], "rig2",count,100)
        row = dict(name=trials.PREFIX+"rig2-x",gpu_count=4,billable_seconds=1.1,stopped_at=3)
        self.assertEqual(trials.reserve([row],"rig2",1,100),8)
        for change in (dict(stopped_at=None),dict(billable_seconds=math.nan),dict(billable_seconds=11999)):
            with self.assertRaises(ValueError):
                trials.reserve([dict(row,**change)],"rig2",4,100)

    def test_story_and_chain(self):
        beats = [dict(title="Scene",visual_prompt=f"Work {i}",camera="Track") for i in range(3)]
        plan = brief.storyboard(brief.BRIEF,beats)
        self.assertEqual(len(plan["shots"])*plan["frames_per_cut"],60*24)
        with self.assertRaises(ValueError):
            brief.storyboard(brief.BRIEF,beats[:2])
        jobs = walk("cast.png")
        self.assertEqual(sum(j["target"][2]-max(1,j["overlap"]) for j in jobs),600)
        self.assertTrue(all(j["carry"] and j["source"]==p["output"] for p,j in zip(jobs,jobs[1:])))
        raw = (trials.q.HERE/"wan.py").read_bytes()
        compile(lanes.worker(raw),"study","exec")
        with self.assertRaises(ValueError):
            lanes.worker(raw+b" ")
