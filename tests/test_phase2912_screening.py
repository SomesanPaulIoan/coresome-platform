import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from coresome import creator_storyboard_cpu as cpu
from scripts.phase2912 import repair, shortform
try:
    import av
    import cv2
    import numpy
except ModuleNotFoundError:
    av = None
else:
    from scripts.phase2912 import review, chains, evidence


class Screening(unittest.TestCase):
    def test_planner_replaces_only_the_conflicting_act(self):
        old = [dict(title="Rock", camera="Push", visual_prompt=idea) for idea in
               ("A lone figure on the rocks.", "Moving ice.", "Reflections.")]
        params = dict(brief=shortform.PROMPT, draft=old)
        draft = [dict(scene, visual_prompt="Fresh ice.") for scene in old]
        plan = shortform.arrange(shortform.PROMPT, old)
        with patch.dict("sys.modules", creator_storyboard_cpu=cpu, shortform=shortform):
            for candidates in ([None, None], [None, draft]):
                report = {}
                shot = dict(prompt="Original", sequence=[dict(prompt="Second")])
                with patch.object(cpu, "propose", side_effect=candidates) as operation:
                    if candidates[-1] is None:
                        with self.assertRaises(ValueError):
                            repair.prepare(params, [[shot]], report, None, lambda: None)
                        self.assertEqual(shot["prompt"], "Original")
                        self.assertNotIn("plan", report)
                    else:
                        repair.prepare(params, [[shot]], report, None, lambda: None)
                        self.assertEqual(report["plan"]["shots"][2:], plan["shots"][2:])
                        self.assertIn("Fresh ice.", shot["prompt"])
                        self.assertIn("Fresh ice.", shot["sequence"][0]["prompt"])
                    self.assertEqual(operation.call_count, 2)

    @unittest.skipIf(av is None, "Media extras required")
    def test_no_context_replay(self):
        c = chains.cuts(Path("rig4-full"), 32)
        self.assertEqual([start for _,start,_ in c],[1,17,17,17,17,17])
        self.assertEqual(sum(n for _,_,n in c),720)
        self.assertFalse(evidence.movement([{"faces": []}]*360)["available"])

    @unittest.skipIf(av is None, "Media extras required")
    def test_package_roundtrip_and_path_rejection(self):
        for name in ("/root/file","..","a/../file","./file","dir//file","A?token=x",r"folder\file"):
            with self.assertRaises(ValueError):
                review.check_name(name)
        with tempfile.TemporaryDirectory() as work:
            folder=Path(work)/"Review"
            folder.mkdir()
            (folder/"index.html").write_text("Playback")
            (folder/"proof.json").write_text(json.dumps({"fps":24}))
            out=Path(work)/"review.zip"
            with patch("builtins.print"):
                review.archive(folder,out)
            with zipfile.ZipFile(out) as z:
                self.assertEqual(z.read("Review/index.html"),b"Playback")
                self.assertIn(review.digest(folder/"proof.json").encode(),z.read("Review/SHA256SUMS.txt"))
            with self.assertRaises(AssertionError):
                review.archive(folder,out)
