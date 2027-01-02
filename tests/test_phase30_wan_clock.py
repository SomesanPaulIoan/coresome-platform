"""Verify short MP4 timebase handling without requiring a GPU or a model."""
from fractions import Fraction
from importlib.util import find_spec
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest


@unittest.skipUnless(all(find_spec(k) for k in ("torch", "av", "cv2", "numpy")), "Media tools required")
class WanClock(unittest.TestCase):
    def test_only_the_observed_rounding_is_eligible(self):
        from scripts.phase30profile.wan_clock import rounded
        base = Fraction(1, 15360)
        self.assertTrue(rounded(17403, base, 17, 15))
        for ticks in (None, 16384, 17402, 17404, 17408):
            self.assertFalse(rounded(ticks, base, 17, 15))
        for clock, count, rate in ((base, 16, 15), (base, 17, 30), (base * 2, 17, 15)):
            self.assertFalse(rounded(17403, clock, count, rate))

    def test_display_clock_is_scoped_to_the_short_control(self):
        from scripts.phase30.aperture import crop
        for count, rate in ((16, 15), (77, 15), (17, 30)):
            with self.assertRaisesRegex(ValueError, "short Wan"):
                crop(None, None, None, count, rate, exact_wan_clock=True)

    def test_reject_a_missing_picture(self):
        import av
        from scripts.phase30profile.wan_clock import check
        with TemporaryDirectory() as work:
            path = Path(work) / "short.mp4"
            with av.open(str(path), "w") as out:
                v = out.add_stream("libx264", rate=15, options={"preset": "ultrafast", "threads": "1"})
                v.width, v.height = 1920, 1088
                pic = av.VideoFrame(v.width, v.height, "yuv420p")
                for plane in pic.planes:
                    plane.update(bytes(plane.buffer_size))
                for i in range(16):
                    pic.pts = i
                    out.mux(v.encode(pic))
                out.mux(v.encode())
            with self.assertRaisesRegex(ValueError, "timebase"):
                check(path)

    @unittest.skipUnless(os.environ.get("WAN_CLOCK_FIXTURES"), "Private trial fixtures")
    def test_original_and_display_are_pixel_exact(self):
        from scripts.phase2912.quality import digest
        from scripts.phase30.aperture import crop
        from scripts.phase30.verify import verify_video
        from scripts.phase30profile.wan_clock import check
        with TemporaryDirectory() as work:
            for seed in (31100, 72103):
                path = Path(os.environ["WAN_CLOCK_FIXTURES"]) / f"bf16-{seed}.mp4"
                before = digest(path)
                result = check(path)
                self.assertEqual(result["sha256"], before)
                if seed == 72103:
                    with self.assertRaisesRegex(ValueError, "timebase"):
                        verify_video(path, 17, 15, [1920, 1088])
                    self.assertEqual(result["source_track_ticks"], 17403)
                    self.assertEqual(result["verified_track_ticks"], 17408)
                else:
                    self.assertNotIn("verified_by", result)
                out = Path(work) / path.name
                view = crop(path, out, os.environ["FFMPEG"], 17, 15, exact_wan_clock=True)
                self.assertEqual(len(view["yuv420p_sha256"]), 17)
                self.assertEqual(view["grid"], [1920, 1080])
                self.assertEqual(view["source_sha256"], before)
                self.assertEqual(digest(path), before)
