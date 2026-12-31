"""Lossless audio uses the timeline's stereo bus and the same locked edit as MP4."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4
import wave

from coresome.creator_queue import Conflict, CreatorQueue
from coresome import creator_media as media


def uid():
    return str(uuid4())


class Mixdown(unittest.TestCase):
    def setUp(self):
        import numpy as np
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)/"ComfyUI"
        self.queue = CreatorQueue(self.root, None, None, start=False)
        self.addCleanup(lambda: self.queue.close())
        self.inputs = self.root/"input"
        self.wav = self.inputs/"tone.wav"
        with wave.open(str(self.wav), "wb") as w:
            w.setparams((1, 2, 48000, 96000, "NONE", "not compressed"))
            w.writeframes((np.sin(np.arange(96000)*440*2*np.pi/48000)*10000).astype("<i2").tobytes())
        with self.queue.transaction():
            asset = self.queue._enqueue("import", {})
            asset["output"] = dict(filename="original.mp4", frames=48, fps=24, width=320, height=180)
            self.queue._finish(asset, "completed")
        self.picture = uid()
        self.clips = [
            dict(id=self.picture, track="video", at=6, offset=12, duration=48, speed=.5,
                 sourceEnd=36, asset=asset["id"]),
            dict(id=uid(), track="audio", at=6, duration=48, file="tone.wav", speed=.5, offset=12,
                 sourceEnd=36, linkedTo=self.picture, fadeIn=3, fadeOut=3, gain=.8),
            dict(id=uid(), track="voice", at=36, duration=24, file="tone.wav", gain=.1),
            dict(id=uid(), track="effects", at=0, duration=60, file="muted.wav")]
        self.project = self.queue.save_project(dict(title="Mix", request_id=uid(),
            scenes=[dict(id=uid())], canvas={"aspect":"16:9"},
            timeline=dict(schema=1, fps=24, clips=self.clips, tracks={"audio":{"gain":.5},
                                                                   "effects":{"muted":True}})))

    def request(self, **args):
        return {**dict(request_id=uid(), id=self.project["id"], version=self.project["version"],
                       options={"format":"wav"}), **args}

    def run_job(self, job):
        taken = self.queue._take()
        self.assertEqual(taken["id"], job["id"])
        self.queue._execute(taken)
        return self.queue.get_job(job["id"])

    def test_exact_bus_and_standalone_download(self):
        import numpy as np
        body = self.request()
        job = self.queue.export_timeline(body)
        self.assertEqual(self.queue.export_timeline(body)["id"], job["id"])
        mp4 = self.queue.export_timeline(self.request(options={}))
        self.assertEqual(mp4["settings"]["edit"]["audio"], job["settings"]["tracks"])
        self.assertEqual(len(job["settings"]["tracks"]), 2)
        result = self.run_job(job)
        self.assertEqual(result["state"], "completed", result.get("error"))
        path = self.inputs/result["output"]["file"]
        self.assertEqual(path.stat().st_size, 44+120000*4)
        with wave.open(str(path), "rb") as stream:
            self.assertEqual(stream.getparams()[:4], (2,2,48000,120000))
            audio = np.frombuffer(stream.readframes(120000), "<i2").reshape(-1,2)
        self.assertFalse(audio[:12000].any())
        self.assertTrue(audio[-12000:].any())
        self.assertTrue((audio[:,0] == audio[:,1]).all())
        with self.assertRaises(FileNotFoundError):
            self.queue.open_media(job["id"], "video")
        self.assertEqual(self.queue._project(self.project["id"]), self.project)

    def test_linked_selection_retimes_trim_fades_and_pitch(self):
        import numpy as np
        job = self.queue.export_timeline(self.request(clip_ids=[self.picture]))
        track, = job["settings"]["tracks"]
        self.assertEqual((track["volume"],track["start_sample"],track["trim_sample"],
                          track["source_samples"],track["end_sample"]), (.4,0,24000,48000,96000))
        result = self.run_job(job)
        with wave.open(str(self.inputs/result["output"]["file"]), "rb") as stream:
            self.assertEqual(stream.getnframes(), 96000)
            data = np.frombuffer(stream.readframes(96000), "<i2")[::2]
        self.assertEqual(sum(abs(data[[0,-1]])), 0)
        self.assertLessEqual(abs(int(np.argmax(abs(np.fft.rfft(data[24000:72000]))))-440), 1)
        # The mono centre channel is split at constant power between L and R.
        self.assertAlmostEqual(abs(data[-24000:]).max(), 10000*.4/(2**.5), delta=4)

    def test_project_scope_and_solo(self):
        for bad in (dict(clip_ids=[uid()]), dict(include_sound=False), dict(clip_ids=[]),
                    dict(options={"format":"wav","file":"tone.wav"}), dict(options={"format":"wav","mode":"motion"})):
            with self.assertRaises(ValueError):
                self.queue.export_timeline(self.request(**bad))
        with self.assertRaises(Conflict):
            self.queue.export_timeline(self.request(version=0))
        self.project["timeline"]["tracks"]["voice"] = dict(solo=True)
        self.project = self.queue.save_project(dict(self.project,request_id=uid()))
        with self.assertRaisesRegex(ValueError, "unmute"):
            self.queue.export_timeline(self.request(clip_ids=[self.picture]))
        only, = self.queue.export_timeline(self.request())["settings"]["tracks"]
        self.assertEqual(only["kind"], "narration")

    def test_cancel_during_encode_retry_and_disk_pressure(self):
        job = self.queue.export_timeline(self.request())
        real = media.mix_wav
        def interrupt(*args):
            result = real(*args)
            self.queue.cancel(job["id"])
            return result
        with patch.object(media,"mix_wav",interrupt):
            self.assertEqual(self.run_job(job)["state"], "cancelled")
        self.assertFalse(list(self.inputs.glob("Mix-*.wav")))
        again = self.queue.retry(job["id"],dict(request_id=uid()))
        with patch.object(self.queue,"_workspace_space",side_effect=ValueError("No space")):
            self.assertEqual(self.run_job(again)["state"], "failed")
        self.assertFalse(list(self.inputs.glob("Mix-*.wav")))
        last = self.queue.retry(again["id"],dict(request_id=uid()))
        self.assertEqual(self.run_job(last)["state"], "completed")

    def test_no_overwrite_or_input_symlink(self):
        job = self.queue.export_timeline(self.request())
        collision = self.inputs/("Mix-"+job["id"]+".wav")
        collision.write_bytes(b"untouched")
        self.assertEqual(self.run_job(job)["state"], "failed")
        self.assertEqual(collision.read_bytes(), b"untouched")
        self.wav.rename(self.root/"outside.wav")
        self.wav.symlink_to(self.root/"outside.wav")
        self.assertEqual(self.run_job(self.queue.export_timeline(self.request()))["state"], "failed")

    def test_recovery_removes_only_uncommitted_publication(self):
        for replace in (True,False):
            job = self.queue.export_timeline(self.request())
            self.queue._take()
            scratch = self.queue.staging/job["id"]/"mix.wav"
            scratch.parent.mkdir()
            scratch.write_bytes(b"interrupted")
            output = self.inputs/("Mix-"+job["id"]+".wav")
            if replace:
                output.write_bytes(b"independent")
            else:
                os.link(scratch,output)
            self.queue.close()
            self.queue = CreatorQueue(self.root, None, None, start=False)
            self.assertEqual(self.queue.get_job(job["id"])["state"], "failed")
            self.assertFalse(scratch.exists())
            self.assertEqual(output.exists(), replace)
