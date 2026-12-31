"""Frame and audio assertions run against delivered files, including fast-rate source endpoints."""
from fractions import Fraction
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from coresome import creator_media as media, creator_timeline as timeline
from coresome.creator_queue import CreatorQueue, Conflict


class Retiming(unittest.TestCase):
    def setUp(self):
        self.source = dict(id=str(uuid4()), state="completed", kind="import",
                           output=dict(fps=24, frames=240, width=320, height=180, filename="clock.mp4"))
        self.video = dict(id=str(uuid4()), asset=self.source["id"], track="video", at=0, duration=120,
                          offset=0, sourceEnd=240, speed=2)
        self.audio = dict(id=str(uuid4()), track="audio", linkedTo=self.video["id"], at=0, duration=120,
                          offset=0, sourceEnd=240, speed=2, file="marker.wav")

    def validate(self, *clips):
        return timeline.validate(dict(schema=1, fps=24, tracks={}, clips=list(clips)), lambda _: self.source)

    def test_validate_boundaries_link_and_tamper(self):
        self.assertEqual(self.validate(self.video, self.audio)["clips"][1]["linkedTo"], self.video["id"])
        for update in (dict(speed=True), dict(speed=-1), dict(speed=.33), dict(speed=float("nan")),
                       dict(sourceEnd=241), dict(sourceEnd=20), dict(sourceEnd=0), dict(sourceEnd=float("inf"))):
            with self.assertRaises(ValueError):
                self.validate(dict(self.video, **update))
        for update in (dict(duration=121), dict(speed=1), dict(linkedTo=str(uuid4())), dict(loop=True)):
            with self.assertRaises(ValueError):
                self.validate(self.video, dict(self.audio, **update))
        with self.assertRaises(ValueError):
            self.validate(self.video, self.audio, dict(self.audio, id=str(uuid4())))
        with self.assertRaises(ValueError):
            self.validate(dict(self.video, speed=.25, duration=960, at=7000))
        self.assertEqual(self.validate(dict(self.video, speed=0))["clips"][0]["sourceEnd"], 240)

    def test_handoff_matches_fast_trim_and_rejects_stale(self):
        c = dict(self.video, offset=24, sourceEnd=120, duration=48)
        settings = dict(width=320, height=180, output_width=320, output_height=180)
        CreatorQueue._handoff(self.source, settings, dict(point="last", index=119), c, 24)
        self.assertEqual(settings["anchor_edit"]["sourceEnd"], 120)
        with self.assertRaises(Conflict):
            CreatorQueue._handoff(self.source, settings, dict(point="last", index=118), c, 24)

    def test_fractional_trim_keeps_interpolation_in_range(self):
        clip = dict(self.video, offset=11.5, sourceEnd=72, duration=81, speed=.75)
        points = [timeline.position(clip, self.source["output"], Fraction(i*24, 60), 24) for i in range(203)]
        self.assertEqual(points[0], (11, Fraction(1, 2)))
        self.assertTrue(all(11 <= index+part <= 71 for index, part in points))
        self.assertEqual(points[-1], (71, 0))

    def test_encode_decode_rates_and_trimmed_cuts(self):
        from scripts.phase298.retiming import matrix
        with tempfile.TemporaryDirectory() as work:
            result = matrix(Path(work))
        self.assertEqual([x["frames"] for x in result.values()], [960, 480, 320, 240, 160, 120, 60, 240])
        for name, row in result.items():
            if name != "cuts":
                self.assertEqual((row["first"], row["last"]), (0, 239))
                self.assertLess(abs(row["cue_error_ms"]), 50)
                self.assertAlmostEqual(row["pitch_hz"], 440, delta=4.4)

    def test_selection_rebases_audio_and_video_without_modifying_the_saved_cut(self):
        second = dict(self.video, id=str(uuid4()), at=150, speed=.5, duration=480)
        doc = dict(schema=1, fps=24, tracks={}, clips=[self.video, self.audio, second])
        project = dict(timeline=doc)
        def select(ids, sound=True):
            return timeline.selection(project, lambda _: self.source, ids, sound)["timeline"]["clips"]
        first, last = self.video["id"], second["id"]
        self.assertEqual([(c["at"],c["track"]) for c in select([last,first])],
                         [(0,"video"), (0,"audio"), (120,"video")])
        self.assertEqual([(c["at"],c["speed"]) for c in select([last])], [(0,.5)])
        self.assertEqual(len(select([first],False)),1)
        self.assertEqual(len(select(None,False)),2)
        self.assertEqual(second["at"],150)
        for invalid in ([],[last,last],[self.audio["id"]],[str(uuid4())],True):
            with self.assertRaises(ValueError):
                select(invalid)
        with self.assertRaises(ValueError):
            select([first],1)

    def test_cancel_during_tempo(self):
        import numpy as np
        stop = RuntimeError("cancel")
        with self.assertRaisesRegex(RuntimeError, "cancel"):
            media._tempo(np.zeros((2, 4096), np.float32), .5, 8192, lambda: (_ for _ in ()).throw(stop))

    def test_import_restart_portable_restore_and_export(self):
        import os
        import shutil
        import time
        from coresome import creator_portability as transfer
        from gateway.server import project_receipt
        from scripts.phase298.retiming import fixture, readback

        def wait(q, job):
            for _ in range(600):
                j = q.get_job(job["id"])
                if j["state"] in ("failed", "completed"):
                    self.assertEqual(j["state"], "completed", j.get("error"))
                    return j
                time.sleep(.1)
            self.fail("Local render timed out")
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            fixture(root/"fixture")
            source = root/"a"/"ComfyUI"
            source.parent.mkdir()
            q = CreatorQueue(source,None,None)
            try:
                project = q.save_project(dict(title="Original", request_id=str(uuid4()), scenes=[dict(id=str(uuid4()))],
                                              canvas={"aspect":"16:9"}))
                shutil.copyfile(root/"fixture/clock.mp4",q.base/"input/clock.mp4")
                job = wait(q,q.import_video(dict(id=project["id"],version=project["version"],
                                                 request_id=str(uuid4()),file="clock.mp4")))
                v = dict(self.video,asset=job["id"],speed=.5,duration=480,framing="contain")
                a = dict(self.audio,file=job["output"]["audio_file"],speed=.5,duration=480)
                project["timeline"] = dict(schema=1,fps=24,clips=[v,a],tracks={})
                saved = q.save_project(dict(project,request_id=str(uuid4())))
            finally:
                q.close()
            q = CreatorQueue(source,None,None,start=False)
            try:
                reopened = q.project(saved["id"])
                self.assertEqual(reopened["timeline"],saved["timeline"])
                request = dict(id=saved["id"],version=saved["version"])
                digest = transfer.export(q,request,prepare=True)["digest"]
                proof = dict(digest=digest,seal=project_receipt(os.urandom(32),"fixture",digest))
                name = transfer.export(q,dict(request,**proof))["filename"]
            finally:
                q.close()
            (root/"b").mkdir()
            q = CreatorQueue(root/"b"/"ComfyUI",None,None)
            try:
                shutil.copyfile(source/"output"/name,q.base/"input"/name)
                restored = q.project(transfer.restore(q,dict(proof,file=name,confirm=True))["id"])
                video,audio = restored["timeline"]["clips"]
                self.assertNotEqual(video["asset"],v["asset"])
                self.assertEqual(audio["linkedTo"],video["id"])
                self.assertEqual((video["speed"],video["sourceEnd"],audio["duration"]),(.5,240,480))
                job = wait(q,q.export_timeline(dict(id=restored["id"],version=restored["version"],
                    request_id=str(uuid4()),options=dict(fps=24,preset="landscape",resolution=0))))
                frames, row = readback(q.outputs/job["output"]["filename"])
                self.assertEqual(frames,[i//2 for i in range(480)])
                self.assertLess(abs(row["cue_s"]-10),.05)
            finally:
                q.close()
