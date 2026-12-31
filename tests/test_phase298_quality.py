import unittest

from coresome.creator_media import ShotReview


class Quality(unittest.TestCase):
    def test_texture_reversals_require_a_sustained_run(self):
        import av
        import numpy as np
        rows, cols = np.indices((180, 320))
        # Isolated alternation of thin regions with near-constant global mean.
        base = ((rows + cols) % 2).astype(np.int16)*24 + 112
        pattern = (cols % 8 == 3)*90
        def review(count):
            probe = ShotReview()
            for i in range(24):
                y = base + (pattern * (1 if i % 2 else -1) if i < count else i)
                probe.observe(av.VideoFrame.from_ndarray(y.astype(np.uint8), format="gray"))
            return " ".join(probe.warnings(24))
        self.assertIn("unstable detail", review(24))
        self.assertNotIn("unstable detail", review(6))
        self.assertNotIn("unstable detail", review(0))

    def test_retake_is_bounded_and_selected_context_flows_to_next_shot(self):
        from scripts.phase298.direct import select
        calls = []
        def attempt(job):
            calls.append(job)
            return dict(file=job["output"], warnings=[] if "retake" in job["output"] else ["Check shot"])
        jobs = [dict(output=str(i)+".mp4", source="image.png") for i in range(6)]
        film = select(jobs, attempt, lambda: 1300, 2)
        self.assertEqual(len(film["attempts"]), 8)
        self.assertEqual(len(film["cuts"]), 6)
        self.assertEqual(calls[2]["source"], "0-retake.mp4")
        self.assertEqual([x["start"] for x in film["cuts"]], [1, 9]*3)
        self.assertEqual(select(jobs, attempt, lambda: 100, 2)["retries"], 0)
        with self.assertRaises(RuntimeError):
            select(jobs, lambda _: dict(error="memory"), lambda: 100, 2)
        with self.assertRaises(ValueError):
            select(jobs, attempt, lambda: 2000, 3)
