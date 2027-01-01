"""Private queue integration. No scheduler or payment credentials are present."""
import io
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from uuid import uuid4

from PIL import Image

from coresome import creator_capabilities as caps
from coresome.creator_queue import CreatorQueue, Conflict, Cancelled


def stub_worker():
    return SimpleNamespace(scope=caps.video_scope(caps.A14B,"RTX 4090"),internal_only=True,profiles={
        "masterpiece":dict(steps=50,estimated_seconds=36100,revision="a"*64),
        "swift":dict(steps=12,estimated_seconds=3820,revision="b"*64)})


def uid():
    return str(uuid4())


class HDModes(unittest.TestCase):
    def make_queue(self,worker,renderer=caps.A14B,device="RTX 4090"):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        def upstream(path,**kwargs):
            self.assertEqual(path,"/queue")
            return 200,dict(queue_running=[],queue_pending=[])
        q=CreatorQueue(Path(tmp.name)/"ComfyUI",upstream,None,model=renderer,device=device,
                       models=tuple(dict.fromkeys((renderer,caps.WAN))),start=False,clip_worker=worker)
        self.addCleanup(q.close)
        return q

    def setUp(self):
        self.worker=stub_worker()
        self.q=self.make_queue(self.worker)
        buffer=io.BytesIO()
        Image.new("RGB",(640,360),"#448866").save(buffer,"PNG")
        self.ref=self.q.import_reference(data=buffer.getvalue())["id"]
        self.body=dict(prompt="Walk",reference=self.ref,request_id=uid(),clip_mode="masterpiece",
                       revision="a"*64,estimated_seconds=36100)

    def test_scoped_off_by_default(self):
        for q in (self.make_queue(None),self.make_queue(self.worker,caps.WAN),
                  self.make_queue(self.worker,caps.A14B_BLACKWELL[5],"RTX 5080")):
            self.assertNotIn("clip_profiles",q.snapshot()["video_tools"])
            with self.assertRaises(ValueError):
                q.submit(self.body)
        self.worker.internal_only=False
        self.assertNotIn("clip_profiles",self.q.snapshot()["video_tools"])
        self.worker.internal_only=True
        self.worker.profiles["masterpiece"]["steps"]=8
        self.assertEqual(list(self.q.snapshot()["video_tools"]["clip_profiles"]),["swift"])

    def test_profile_and_ownership(self):
        for extra in (dict(steps=8),dict(renderer=caps.WAN),dict(variants=2),dict(continue_from=uid()),
                      dict(width=720),dict(seed=True),dict(clip_mode="unsupported"),dict(estimated_seconds=1),
                      dict(revision="f"*64),dict(reference=uid()),dict(project_id=uid(),version=1)):
            with self.assertRaises((ValueError,FileNotFoundError)):
                self.q.submit(dict(self.body,**extra))
        self.assertFalse(self.q.snapshot()["jobs"])
        job=self.q.submit(self.body)
        self.assertEqual(job["id"],self.q.submit(self.body)["id"])
        self.assertEqual(job["settings"]["steps"],50)
        self.assertEqual(job["settings"]["clip_profile"]["native_fps"],15)
        other=self.q.submit(dict(self.body,request_id=uid(),clip_mode="swift",revision="b"*64,estimated_seconds=3820))
        self.assertEqual(other["settings"]["clip_profile"]["native_fps"],24)
        self.assertEqual(other["settings"]["length"],450)
        self.assertEqual(self.q.snapshot()["jobs"][0]["native_canvas"],[1920,1088])

    def test_revalidate_before_running(self):
        self.q.submit(self.body)
        self.worker.profiles["masterpiece"]["revision"]="c"*64
        with self.assertRaises(Conflict):
            self.q._process(self.q._take())

    def test_reference_change(self):
        self.q.submit(self.body)
        (self.q.references/(self.ref+".png")).write_bytes(b"changed")
        with self.assertRaises(Conflict):
            self.q._process(self.q._take())

    def test_worker_cancellation(self):
        job=self.q.submit(self.body)
        def backend(profile,request,reference,sink,check):
            self.assertEqual(profile["steps"],50)
            self.assertEqual(request["prompt"],"Walk")
            self.assertTrue(reference.startswith(b"\x89PNG"))
            self.q.cancel(job["id"])
            check()
            self.fail("continued after cancel")
        self.worker.render=backend
        with self.assertRaises(Cancelled):
            self.q._process(self.q._take())

    def test_missing_receipt_fails_closed(self):
        self.worker.render=lambda *args: {}
        self.q.submit(self.body)
        with self.assertRaisesRegex(ValueError,"generation record"):
            self.q._process(self.q._take())
        self.assertFalse(list(self.q.outputs.glob("*.mp4")))
