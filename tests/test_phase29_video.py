import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from coresome.creator_queue import CreatorQueue, Conflict
from coresome.creator_media import ShotReview
from coresome.creator_capabilities import AUDIO_IMAGES, video_edition
from scripts.phase29.film import programme
from scripts.phase29.qualify import jobs, reserve_cost


def uid():
    return str(uuid4())


class VideoStudio(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.queue = CreatorQueue(Path(work.name)/"ComfyUI",None,None,start=False)
        self.addCleanup(self.queue.close)

    def plan(self):
        p = self.queue.save_project(dict(title="Light", request_id=uid(), canvas=dict(aspect="16:9"),
            scenes=[dict(id=uid(),visual_prompt="Amber light",title=str(i),
                         reference_strategy="previous_frame" if i==1 else "none") for i in range(3)]))
        return dict(id=p["id"],version=p["version"],request_id=uid(),auto_assemble=True)

    def finish(self, job):
        with self.queue.transaction():
            self.queue._finish(job,"completed")

    def test_dependent_shots_wait_and_independent_shots_are_eligible(self):
        q = self.queue
        body = self.plan()
        result = q.generate_project(body)
        self.assertEqual(result,q.generate_project(body))
        first, second, independent = result["jobs"]
        a, c = q._take(), q._take()
        self.assertEqual((a["id"],c["id"]),(first,independent))
        self.assertIsNone(q._take())
        self.finish(a)
        b = q._take()
        self.assertEqual(b["id"],second)
        self.assertEqual(b["settings"]["continue_from"],first)
        self.finish(b)
        self.assertIsNone(q._take())
        self.finish(c)
        movie = q._take()
        self.assertEqual(movie["id"],result["assembly_id"])
        self.assertEqual(movie["settings"]["clips"],result["jobs"])
        self.assertIsNone(q._take())

    def test_cancelled_parent_fails_assembly_preserving_other_scenes(self):
        result = self.queue.generate_project(self.plan())
        self.queue.cancel(result["jobs"][0])
        last = self.queue._take()
        self.assertEqual(last["id"],result["jobs"][2])
        self.finish(last)
        self.assertIsNone(self.queue._take())
        self.assertEqual(self.queue.get_job(result["assembly_id"])["state"],"failed")
        self.assertEqual(self.queue.get_job(last["id"])["state"],"completed")

    def test_storage_and_capacity_atomicity(self):
        with patch("coresome.creator_queue.MAX_PENDING",3),self.assertRaises(Conflict):
            self.queue.generate_project(self.plan())
        self.assertFalse(self.queue.snapshot()["jobs"])
        with patch("coresome.creator_queue.MAX_PENDING",3),self.assertRaises(Conflict):
            self.queue.submit(dict(request_id=uid(),prompt="Sky",variants=4))
        self.assertFalse(self.queue.snapshot()["jobs"])
        for n in (False,0,1.2,5,"2"):
            with self.assertRaises(ValueError):
                self.queue.submit(dict(request_id=uid(),prompt="Sky",variants=n))

    def test_variants_keep_one_insertion_and_distinct_seeds(self):
        project = self.plan()
        body = dict(request_id=uid(),prompt="Sky",seed=2**32-1,variants=3,project_id=project["id"],
                    version=project["version"],place="insert")
        first = self.queue.submit(body)
        self.assertEqual(first,self.queue.submit(body))
        takes = [self.queue.get_job(k)["settings"] for k in first["variant_ids"]]
        self.assertEqual([t["seed"] for t in takes],[2**32-1,0,1])
        self.assertEqual([t["place"] for t in takes],["insert","library","library"])

    def test_selection_export_keeps_film_and_story_order(self):
        q = self.queue
        body = self.plan()
        result = q.generate_project(body)
        for _ in range(4):
            self.finish(q._take())
        project = q.project(body["id"])
        first, _, third = project["scenes"]
        request = dict(id=body["id"], version=project["version"], request_id=uid(),
                       scene_ids=[third["id"], first["id"]])
        export = q.assemble(request)
        self.assertEqual(export, q.assemble(request))
        self.assertEqual(export["settings"]["clips"], result["jobs"][::2])
        self.assertEqual(export["settings"]["edit"]["audio"], [])
        self.assertEqual(q.project(body["id"])["assembly_id"], result["assembly_id"])
        with self.assertRaises(FileNotFoundError):
            q.assemble(dict(request, request_id=uid(), scene_ids=[uid()]))
        with self.assertRaises(ValueError):
            q.assemble(dict(request, request_id=uid(), scene_ids=[]))

    def test_only_two_commercial_shapes_and_no_research_offers(self):
        for gpu in ("RTX 4080", "RTX 4080 SUPER", "RTX 5080", "RTX 4090"):
            self.assertEqual(video_edition(gpu,1), "Essential")
            for n in (2,3,4,5,6):
                expected = "Pro" if (gpu,n) in (("RTX 4090",4),("RTX 5080",5)) else None
                self.assertEqual(video_edition(gpu,n),expected)
        self.assertIsNone(video_edition("RTX 5090",1))
        self.assertIsNone(video_edition("RTX 4090",True))
        self.assertNotIn(("RTX 4080",1), {(s.gpu,s.count) for s in AUDIO_IMAGES})

    @unittest.skipUnless(importlib.util.find_spec("av") and importlib.util.find_spec("numpy"), "Media environment required")
    def test_review_distinguishes_frozen_flat_and_hard_cuts(self):
        import av
        import numpy as np
        def review(levels, flat=False):
            probe = ShotReview()
            for level in levels:
                value = np.full((54,96), level, np.uint8)
                if not flat:
                    value[:, :48] += 12
                probe.observe(av.VideoFrame.from_ndarray(value, format="gray"))
            return " ".join(probe.warnings(24))
        self.assertIn("contrast", review([10]*30, flat=True))
        self.assertIn("frozen", review([10]*30))
        self.assertIn("abrupt", review([5,7,9,180]))
        self.assertFalse(review(range(25)))

    def test_comparison_and_allowance(self):
        for case in (lambda n: jobs(n,"comparison"), programme):
            self.assertEqual(sum(case(4),[]),sum(case(5),[]))
        for count in (4,5):
            seen = set()
            for group in programme(count):
                self.assertLessEqual(len(group),count)
                for job in group:
                    if job["source"].endswith(".mp4.png"):
                        self.assertIn(job["source"][:-4],seen)
                seen.update(j["output"] for j in group)
            self.assertEqual(len(seen),12)
        with self.assertRaises(AssertionError):
            reserve_cost([dict(name="video29-rig2-old",gpu_count=5,billable_seconds=2500,stopped_at=1)],"rig2",4,240)
