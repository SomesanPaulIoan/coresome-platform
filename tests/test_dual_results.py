"""Small receipts exercise rejection paths. No hardware claims follow from these fixtures."""
from importlib.util import find_spec
from unittest import TestCase, skipUnless


@skipUnless(all(find_spec(k) for k in ("torch", "av", "numpy")), "Needs the offline video environment")
class Analysis(TestCase):
    def stream(self, slot):
        from scripts.dual.arena import LAYER_BYTES
        return dict(start=0, end=1, span_ms=1000, device=slot, h2d_bytes=24*LAYER_BYTES,
                    copy_engine_ms=200, copy_wait_ms=5)

    def test_removes_cold_pass_and_checks_branch_outputs(self):
        from scripts.dual.results import controls
        rows = [dict(streams=[self.stream(0), self.stream(1)], seconds=t, blocks=[[48, 0], [0, 48]],
                     parallel=p, frames=f, hashes=["positive", "negative"], noise="noise",
                     velocity="velocity", updated_sha256=str(f)) for p, f, t in
                [(False, 17, 103), (True, 17, 3), (True, 17, 5), (False, 17, 6), (True, 77, 9)]]
        report = controls(rows, 24)
        self.assertEqual(report["same_towers_step_ratio"], 1.5)
        self.assertEqual(report["diagnostic_77_step_s"], 9)
        rows[1]["hashes"].reverse()
        with self.assertRaisesRegex(ValueError, "Non-equivalent"):
            controls(rows, 24)
        rows[1]["hashes"].reverse()
        rows[-1]["streams"][0]["h2d_bytes"] -= 1
        with self.assertRaisesRegex(ValueError, "Invalid stream"):
            controls(rows, 24)

    def test_copy_time_does_not_count_as_wall_time(self):
        from scripts.dual.results import dense_run
        r = dict(steps=[dict(parallel=True, seconds=1, wall_s=1.1,
                             streams=[self.stream(0), self.stream(1)]) for _ in range(50)],
                 measure=dict(complete=True, wall_s=56, boards=[{}, {}]),
                 post=[dict(peak_allocated=1, peak_reserved=2)]*2)
        case = dense_run(r, 24)
        self.assertEqual(case["denoise_s"], 56)
        self.assertEqual(case["boards"][1]["exposed_copy_wait_s"], .25)
        self.assertEqual(case["boards"][1]["copy_engine_s"], 10)
        r["steps"].pop()
        with self.assertRaisesRegex(ValueError, "Incomplete guided"):
            dense_run(r, 24)

    def test_independent_seeds_do_not_halve_latency(self):
        from scripts.dual.results import independent, schedule
        steps = [dict(self.stream(0), wall_s=1, sigma=s) for s in schedule(16, 12)[:-1]]
        d = dict(measure=dict(done=[True, True], wall_s=20, boards=[{}, {}]),
                 runs=[dict(steps=steps, blocks=b, slot=i, elapsed_s=18+i)
                       for i, b in enumerate([[768, 0], [0, 768]])])
        group = independent(d, 24)
        self.assertEqual(group["individual_denoise_s"], [18, 19])
        self.assertEqual(group["samples_per_hour"], 360)
        d["measure"]["done"][1] = False
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            independent(d, 24)

    def test_keep_mismatches_and_refuse_changed_seed(self):
        from scripts.dual.results import matched
        ref = dict(rig="rig2", family="longcat", model=["checkpoint"], anchor="same",
                   receipt_sha256="receipt", runs=[])
        result = dict(rig="rig2", model=["checkpoint"], anchor="same", diagnostic_77_initial="a",
                      comparisons=dict(diagnostic_77_updated="77"), runs=[])
        for seed in (31100, 72103):
            ref["runs"].append(dict(precision="bf16", initial="same", latent="base", seed=seed,
                                    video={"sha256":"one"}, diagnostic=False, denoising={"wall_s":12}))
            result["runs"].append(dict(name=f"dual-{seed}", initial="same", latent="changed",
                                       video={"sha256":"two"}, denoise_s=10))
        ref["runs"].append(dict(seed=31100, initial="a", precision="bf16", diagnostic=True, latent="77"))
        rows = matched(result, ref)["pairs"]
        self.assertFalse(rows[0]["identical_latent"])
        self.assertTrue(rows[-1]["same_update"])
        self.assertEqual(rows[1]["ratio"], 1.2)
        result["runs"][1]["initial"] = "different"
        with self.assertRaisesRegex(ValueError, "Different random field"):
            matched(result, ref)
