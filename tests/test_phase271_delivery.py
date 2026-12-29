"""Regression cases for actual video files, not browser-supplied metadata."""

from dataclasses import replace
from fractions import Fraction
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import wave

from coresome import creator_capabilities as caps, creator_enhancement as enhancement
from coresome import creator_inference as inference, creator_media as media, creator_timeline as timeline
from coresome.creator_queue import CreatorQueue, Cancelled


def uid():
    return str(uuid.uuid4())


def upload(path, sound="aac", length=72):
    import av
    import numpy as np

    with av.open(str(path), "w") as container:
        v = container.add_stream("libvpx-vp9" if path.suffix == ".webm" else "libx264", rate=24)
        v.width, v.height = 192, 108
        v.pix_fmt = "yuv420p"
        v.codec_context.thread_count = 1
        a = container.add_stream(sound, rate=48000)
        a.layout = "stereo"
        for i in range(length):
            pic = np.zeros((108, 192, 3), np.uint8)
            pic[:, i : i + 11] = 250
            f = av.VideoFrame.from_ndarray(pic, format="rgb24")
            f.pts = i
            f.time_base = Fraction(1, 24)
            for packet in v.encode(f):
                container.mux(packet)
            samples = np.zeros((2, 2000), np.float32)
            if i % 24 == 4:
                samples[:, :1000] = np.random.default_rng(i).uniform(-0.3, 0.3, (2, 1000))
            fr = av.AudioFrame.from_ndarray(samples, format="fltp", layout="stereo")
            fr.pts = i * 2000
            fr.sample_rate = 48000
            fr.time_base = Fraction(1, 48000)
            for packet in a.encode(fr):
                container.mux(packet)
        for stream in (v, a):
            for packet in stream.encode():
                container.mux(packet)


class Delivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.q = CreatorQueue(self.root / "ComfyUI", None, None, start=False)
        self.addCleanup(self.q.close)
        self.p = self.q.save_project(dict(title="Recorded", request_id=uid(), scenes=[dict(id=uid())]))
        self.profile = replace(
            enhancement.candidates(caps.AUDIO_IMAGES)[0],
            modes=("restore", "motion", "combined"),
            restoration=("combined",),
        )

    def load(self, ext="mov", codec="aac"):
        name = "take." + ext
        source = self.q.base / "input" / name
        upload(source, codec)
        digest = hashlib.sha256(source.read_bytes()).digest()
        job = self.q.import_video(
            dict(id=self.p["id"], version=self.p["version"], request_id=uid(), file=name)
        )
        self.q._execute(self.q._take())
        result = self.q.get_job(job["id"])
        self.assertEqual(result["state"], "completed", result.get("error"))
        self.assertEqual(hashlib.sha256(source.read_bytes()).digest(), digest)
        self.assertFalse((self.q.staging / job["id"] / "input").exists())
        return result

    def plan(self, job, **kw):
        raw = dict(
            profile=self.profile.key,
            mode="restore",
            quality="balanced",
            preset="project",
            resolution=0,
            fps=0,
            asset=job["id"],
        )
        return enhancement.plan(
            self.p, self.q.get_job, "New", {**raw, **kw}, self.profile, self.q._native_canvas
        )

    def test_import_audio_formats_and_sample_placement(self):
        import av
        import numpy as np

        for ext, codec in (("webm", "libopus"), ("mov", "aac"), ("mp4", "aac")):
            with self.subTest(ext=ext):
                out = self.load(ext, codec)["output"]
                with av.open(str(self.q.outputs / out["filename"])) as c:
                    v, a = c.streams.video[0], c.streams.audio[0]
                    self.assertEqual(v.duration * v.time_base, a.duration * a.time_base)
                    self.assertEqual(v.frames, 72)
                    self.assertGreater(sum(f.samples for f in c.decode(audio=0)), 143999)
                with wave.open(str(self.q.base / "input" / out["audio_file"])) as wav:
                    self.assertEqual(wav.getframerate(), 48000)
                    samples = np.abs(
                        np.frombuffer(wav.readframes(wav.getnframes()), dtype=np.int16).reshape(-1, 2)
                    )
                    self.assertLess(abs(int(np.argmax(samples[:, 0] > 800)) - 8000), 96)
                self.assertEqual(out["source_info"]["container"], ext)

    def test_sample_range_rebases_sound_and_picture(self):
        job = self.load()
        s = self.plan(job, preview=True, preview_start=24)
        self.assertEqual(s["layers"][0]["offset"], 24)
        self.assertEqual(s["length"], 48)
        self.assertEqual(s["edit"]["audio"][0]["trim_ms"], 1000)
        self.assertEqual(s["edit"]["audio"][0]["length_ms"], 2000)
        self.assertEqual(s["enhancement"]["models"][0]["sha256"], inference.NOISE[-1])
        enhancement.check_dispatch(s, self.q.get_job, self.profile)
        s["request"]["preview_start"] = 0
        with self.assertRaises(ValueError):
            enhancement.check_dispatch(s, self.q.get_job, self.profile)
        for opts in (
            dict(preview=True, preview_start=72),
            dict(preview_start=1),
            dict(preview=True, preview_start=-1),
            dict(mode="motion", fps=60, restore=True),
            dict(mode="motion", fps=60, restore="no"),
        ):
            with self.assertRaises(ValueError):
                self.plan(job, **opts)

    def test_combination_and_crop_qualification(self):
        s = self.plan(
            self.load(),
            mode="combined",
            resolution=720,
            fps=60,
            restore=True,
            preset="vertical",
            framing="cover",
        )
        self.assertEqual((s["output_width"], s["output_height"]), (720, 1280))
        self.assertEqual(s["layers"][0]["framing"], "cover")
        self.assertEqual(
            [x["sha256"] for x in s["enhancement"]["models"]],
            [p[4] for p in (inference.NOISE, inference.RIFE, inference.DETAIL)],
        )
        self.assertEqual(set(enhancement.weights_for("motion", False)), {inference.RIFE})
        self.assertEqual(set(enhancement.weights_for("spatial", False)), {inference.DETAIL})
        self.assertFalse(replace(self.profile, modes=("restore",), restoration=()).caches)
        with self.assertRaises(ValueError):
            replace(self.profile, modes=("motion",))

    def test_invalid_upload_and_cancel_cleanup(self):
        source = self.q.base / "input" / "bad.mov"
        source.write_bytes(b"malformed")

        def enqueue():
            return self.q.import_video(
                dict(id=self.p["id"], version=self.p["version"], request_id=uid(), file=source.name)
            )

        for name in ("../bad.mov", "bad;rm.webm", "/tmp/bad.mov", "bad.m3u8"):
            with self.assertRaises(ValueError):
                timeline.filename(name, tuple(timeline.IMPORT_FORMATS))
        item = enqueue()
        self.q._execute(self.q._take())
        self.assertEqual(self.q.get_job(item["id"])["state"], "failed")
        upload(source)
        item = enqueue()
        with patch.object(media, "encode_mp4", side_effect=Cancelled):
            self.q._execute(self.q._take())
        self.assertEqual(self.q.get_job(item["id"])["state"], "cancelled")
        self.assertFalse((self.q.staging / item["id"] / "input").exists())
        self.assertEqual(list((self.q.base / "input").glob("Imported-*.wav")), [])

    def test_duplicate_and_endpoint_accounting(self):
        from PIL import Image

        class Guard:
            metrics = {}
            motion = True
            spatial = False

            def frame(self, index, check):
                return Image.new("RGB", (64, 64), "#444")

            def render(self, *args):
                raise AssertionError("Duplicate or boundary sent to inference.")

        engine = Guard()
        for moment in (0, Fraction(1, 2), Fraction(3, 2)):
            timeline.enhanced_layer(
                engine,
                dict(offset=0, speed=1, duration=2),
                dict(frames=2, fps=16),
                moment,
                16,
                engine,
                lambda: None,
            )
        self.assertEqual(engine.metrics, dict(source_samples=1, duplicate_holds=1, endpoint_holds=1))

    def test_bundled_artifacts_and_runtime_loader(self):
        import base64
        from coresome import creator_coefficients

        for raw, pin in (
            (creator_coefficients.DETAIL, inference.DETAIL),
            (creator_coefficients.NOISE, inference.NOISE),
        ):
            self.assertEqual(hashlib.sha256(base64.b64decode(raw, validate=True)).hexdigest(), pin[-1])
        self.assertEqual(len(inference.RIFE_STORAGE), 158)
        self.assertEqual(len({name for name, shape in inference.RIFE_STORAGE.values()}), 158)

    def test_interrupted_publication_preserves_unrelated_files(self):
        import os

        source = self.q.base / "input" / "sound.mov"
        upload(source)
        item = self.q.import_video(
            dict(id=self.p["id"], version=self.p["version"], request_id=uid(), file=source.name)
        )
        link = os.link

        def fail_video(src, dest, **kw):
            if Path(src).name == "encoding.mp4":
                raise OSError("no space while publishing")
            return link(src, dest, **kw)

        unrelated = self.q.base / "input" / "Imported-unrelated.wav"
        unrelated.write_bytes(b"keep")
        with patch.object(os, "link", side_effect=fail_video):
            self.q._execute(self.q._take())
        self.assertEqual(self.q.get_job(item["id"])["state"], "failed")
        self.assertEqual(list(unrelated.parent.glob("Imported-*.wav")), [unrelated])
        self.assertEqual(unrelated.read_bytes(), b"keep")
        self.assertFalse(any((self.q.staging / item["id"]).iterdir()))
        self.assertTrue(source.is_file())

    def test_reuse_rechecks_external_audio(self):
        job = self.load()
        settings = self.plan(job)
        stem = self.q.base / "input" / job["output"]["audio_file"]
        initial = self.q._clip_sound_digest(settings, lambda: None)
        self.assertEqual(initial, hashlib.sha256(stem.read_bytes()).hexdigest())
        with stem.open("ab") as file:
            file.write(b"changed")
        self.assertNotEqual(self.q._clip_sound_digest(settings, lambda: None), initial)
        stem.unlink()
        stem.symlink_to(self.root / "elsewhere")
        with self.assertRaises(OSError):
            self.q._clip_sound_digest(settings, lambda: None)

    def test_imported_audio_and_properties_survive_project_transfer(self):
        import shutil
        from coresome import creator_portability as transfer
        from gateway.server import project_receipt

        job = self.load()
        old = job["output"]
        edit = dict(
            schema=1,
            fps=24,
            tracks={},
            clips=[
                dict(id=uid(), track="video", at=0, duration=72, asset=job["id"]),
                dict(id=uid(), track="music", at=0, duration=72, file=old["audio_file"], gain=1),
            ],
        )
        project = self.q.save_project(dict(self.p, timeline=edit, request_id=uid()))
        body = dict(id=project["id"], version=project["version"])
        digest = transfer.export(self.q, body, prepare=True)["digest"]
        seal = dict(digest=digest, seal=project_receipt(b"A" * 32, "one", digest))
        name = transfer.export(self.q, dict(body, **seal))["filename"]
        (self.root / "other").mkdir()
        dest = CreatorQueue(self.root / "other" / "ComfyUI", None, None, start=False)
        self.addCleanup(dest.close)
        shutil.copyfile(self.q.base / "output" / name, dest.base / "input" / name)
        restored = transfer.restore(dest, dict(seal, file=name, confirm=True))
        clips = dest.project(restored["id"])["timeline"]["clips"]
        result = dest.get_job(next(c["asset"] for c in clips if "asset" in c))["output"]
        self.assertEqual(result["source_info"], old["source_info"])
        self.assertEqual(result["audio_file"], next(c["file"] for c in clips if "file" in c))
        self.assertEqual(
            (self.q.base / "input" / old["audio_file"]).read_bytes(),
            (dest.base / "input" / result["audio_file"]).read_bytes(),
        )

    def test_revalidate_motion_and_restoration_recipe(self):
        import copy

        job = self.load()
        original = self.plan(job, mode="combined", resolution=720, fps=60, restore=True)
        enhancement.check_dispatch(original, self.q.get_job, self.profile)
        for key, value in (("resolution", 1080), ("fps", 30), ("framing", "cover")):
            saved = copy.deepcopy(original)
            saved["request"][key] = value
            with self.assertRaises(ValueError):
                enhancement.check_dispatch(saved, self.q.get_job, self.profile)
        for key in ("sha256", "revision"):
            saved = copy.deepcopy(original)
            saved["enhancement"]["models"][0][key] = "unverified"
            with self.assertRaises(ValueError):
                enhancement.check_dispatch(saved, self.q.get_job, self.profile)

    def test_remaining_frame_estimate_is_bounded_to_rendering(self):
        settings = self.plan(self.load(), mode="motion", fps=60)
        with self.q.transaction():
            job = self.q._enqueue("timeline", settings)
        self.q._take()
        key = job["id"]
        self.q._state(key, "encoding")
        self.q._operation(key, "Rendering")
        started = self.q.get_job(key)["operation_at"]
        with patch("coresome.creator_queue.time.time", return_value=started + 10):
            self.q._encoded(key, 5, 180)
            self.assertNotIn("frames_remaining_s", self.q.get_job(key)["progress"])
            self.q._encoded(key, 60, 180)
            progress = self.q.get_job(key)["progress"]
            self.assertEqual(progress["throughput"], 6)
            self.assertEqual(progress["frames_remaining_s"], 20)
            self.q._encoded(key, 180, 180)
            self.assertNotIn("frames_remaining_s", self.q.get_job(key)["progress"])
            self.q._operation(key, "Validating output")
            self.assertNotIn("progress", self.q.get_job(key))
