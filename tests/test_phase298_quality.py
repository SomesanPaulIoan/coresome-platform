import unittest

from coresome.creator_media import ShotReview


class Quality(unittest.TestCase):
    def test_bounded_camera_window_and_continuous_split(self):
        from coresome import creator_timeline as timeline
        import numpy as np
        from PIL import Image
        path = dict(move="right", amount=20, ease="decelerate")
        for update in (dict(move="orbit"), dict(start=.8,end=.2), dict(end=float("nan")), dict(amount=26),
                       dict(amount=True), dict(ease="bounce"), dict(url="video")):
            with self.assertRaises(ValueError):
                timeline.reframe(dict(path, **update))
        picture = Image.fromarray(np.tile(np.arange(200,dtype=np.uint8), (120,1)))
        for move in ("right","left","up","down","in","out"):
            p = timeline.reframe(dict(path,move=move))
            for i in range(161):
                window = timeline.crop_window(p,i/160)
                part = dict(p,end=79/160) if i<80 else dict(p,start=.5)
                progress = i/79 if i<80 else (i-80)/80
                self.assertTrue(np.allclose(window, timeline.crop_window(part,progress)))
                x,y,w = window
                self.assertTrue(0 <= x <= 1-w+1e-8 and 0 <= y <= 1-w+1e-8 and w >= .8)
        p = timeline.reframe(path)
        for fit, dims in (("contain",(100,60)),("cover",(100,100))):
            def sample(t):
                frame=timeline.move_layer(picture,(100,100),dict(framing=fit,reframe=p),t)
                self.assertEqual(frame.size,dims)
                return np.asarray(frame).mean()
            a,b,c = (sample(t) for t in (0,.5,1))
            self.assertTrue(a<b<c and b-a>c-b)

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
