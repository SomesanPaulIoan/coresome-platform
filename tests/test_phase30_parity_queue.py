"""Private per-device checks on the actual editor queue with simulated device counters."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from coresome import creator_capabilities as caps
from coresome.creator_queue import CreatorQueue, Cancelled


class EditorHandoff(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)/"ComfyUI"
        self.a, self.b = "GPU-"+str(uuid4()), "GPU-"+str(uuid4())
        self.base = {self.a:270,self.b:19}
        self.q = CreatorQueue(self.root,None,None,start=False,idle_gpu_mib=self.base)
        self.addCleanup(self.q.close)
        self.job = self.q.submit(dict(request_id=str(uuid4()),prompt="Studio verification"))["id"]
        self.fixture = f"{self.b}, 19\n{self.a}, 270\n"

    def test_return_and_repeat(self):
        self.base.clear()
        with patch.object(self.q,"_wait_until_idle"),patch.object(self.q,"_call") as release, \
                patch("subprocess.check_output",return_value=self.fixture) as probe:
            for engine in ("masterpiece",caps.WAN,caps.WAN,"masterpiece","masterpiece"):
                self.q._switch(self.job,engine)
            release.assert_called_once_with("/free",{"unload_models":True,"free_memory":True})
            self.assertEqual(probe.call_count,4)
            self.assertEqual(self.q.previous_renderer,"masterpiece")

    def test_leak_follows_uuid(self):
        self.q.previous_renderer = "masterpiece"
        with patch.object(self.q,"_wait_until_idle"),patch.object(self.q,"_call") as release, \
                patch.object(self.q.closed,"wait") as wait,patch("subprocess.check_output",
                    side_effect=[f"{self.b}, 200\n{self.a}, 6",self.fixture]):
            self.q._switch(self.job,caps.WAN)
            wait.assert_called_once_with(.5)
            release.assert_not_called()

    def test_telemetry_refusal_preserves_engine(self):
        self.q.previous_renderer = "masterpiece"
        with patch.object(self.q,"_wait_until_idle"):
            for value in ("",f"{self.a}, 5",self.fixture+self.fixture,f"{self.a}, 5\n{self.b}, N/A",
                          f"{self.a}, 5\nGPU-{uuid4()}, 9"):
                with patch("subprocess.check_output",return_value=value):
                    with self.assertRaises(RuntimeError):
                        self.q._switch(self.job,caps.WAN)
                self.assertEqual(self.q.previous_renderer,"masterpiece")

    def test_cancellation_during_handoff(self):
        self.q.previous_renderer = "masterpiece"
        with patch.object(self.q,"_wait_until_idle"),patch.object(self.q,"_check",side_effect=[None,Cancelled]), \
                patch.object(self.q.closed,"wait"),patch("subprocess.check_output",
                return_value=f"{self.a}, 5\n{self.b}, 8000"):
            with self.assertRaises(Cancelled):
                self.q._switch(self.job,caps.WAN)
        self.assertEqual(self.q.previous_renderer,"masterpiece")

    def test_invalid_floors(self):
        for bad in ({}, {self.a:True}, {self.a:840}, {self.b:-1}, {"0":10}, [0,0]):
            with self.assertRaises(ValueError):
                CreatorQueue(self.root,None,None,start=False,idle_gpu_mib=bad)
