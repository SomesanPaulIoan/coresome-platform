"""CPU checks for the single-output Wan guidance wave, no hardware or scheduling writes."""
from contextlib import nullcontext
from importlib.util import find_spec
from pathlib import Path
import os
import sys
import threading
import time
import unittest
from unittest.mock import patch


class WaveChecks(unittest.TestCase):
    @unittest.skipUnless(Path("/mnt/data/phase30/Baseline/trial.json").is_file(), "Private frozen recipe")
    def test_isolated_variant(self):
        from scripts.phase30profile.launch import Profile
        old = Profile("rig4", 3, "t2v-pair")
        wave = Profile("rig4", 3, "t2v-wave")
        self.assertEqual(wave.params["seeds"], [31100])
        self.assertEqual(wave.params["precisions"], ["bf16"])
        for key in ("shot", "checkpoint", "task", "boards"):
            self.assertEqual(old.params[key], wave.params[key])
        self.assertEqual(old.digest, wave.digest)
        self.assertEqual({k for k in old.files if old.files[k] != wave.files[k]}, {"setup_case.py", "transformer.py"})
        self.assertNotIn(b"start_stage()", old.files["transformer.py"])
        self.assertEqual(wave.files["transformer.py"].count(b"self.start_stage()"), 2)
        self.assertIn(b"Changed expert endpoint", wave.files["setup_case.py"])
        self.assertIn("or trip.is_set()", wave.script(["x"]*3))
        for rig, n in (("rig2", 2), ("rig3", 3), ("rig4", 2)):
            with self.assertRaises(ValueError):
                Profile(rig, n, "t2v-wave")

    @unittest.skipUnless(find_spec("torch"), "Torch required")
    def test_single_trajectory_with_distinct_guidance_and_guard_exit(self):
        import torch
        root = str(Path(__file__).resolve().parents[1] / "scripts/phase30profile")
        with patch.object(sys, "path", [root, *sys.path]), patch.dict(sys.modules):
            import wan_wave
        locks = [threading.Lock() for _ in range(3)]
        parallel = threading.Event()
        comparator = self

        class Tower:
            order = [0]*13 + [1]*13 + [2]*14
            calls = [0]*3
            meter = wan_wave.Meter()
            phase = {1: "read only"}

            def predict(self, x, t, emb, image, check):
                comparator.assertTrue(torch.is_inference_mode_enabled())
                for slot in range(3):
                    self.start_stage()
                    if emb == -10 and slot == 1:
                        raise ValueError("simulated thermal stop")
                    comparator.assertTrue(locks[slot].acquire(blocking=False))
                    try:
                        if sum(lock.locked() for lock in locks) > 1:
                            parallel.set()
                        time.sleep(.005)
                        self.phase[slot] = emb
                        self.calls[slot] += self.order.count(slot)
                        self.meter.edges.append((emb, slot))
                        x = x + (emb + t) * (slot+1)
                    finally:
                        locks[slot].release()
                return x

        tower = Tower()
        wave = wan_wave.Wave()
        with patch.object(torch.cuda, "device", lambda _: nullcontext()):
            try:
                x = torch.tensor([3.])
                a, b = wave.predict(tower, x, dict(t=1), [2, -1], None, lambda: None)
                self.assertEqual((float(a), float(b), float(x)), (21, 3, 3))
                self.assertEqual(tower.phase, {1: "read only"})
                self.assertTrue(parallel.is_set())
                self.assertEqual(tower.calls, [26, 26, 28])
                self.assertEqual(tower.meter.edges, [(s, i) for s in (2, -1) for i in range(3)])
                with self.assertRaisesRegex(ValueError, "thermal stop"):
                    wave.predict(tower, x, dict(t=1), [2, -10], None, lambda: None)
                self.assertEqual(tower.calls, [26, 26, 28])
            finally:
                wave.close()

    @unittest.skipUnless(os.environ.get("WAN_CLOCK_FIXTURES"), "Private serial source")
    def test_wave_receipt_checker_on_serial_fixture(self):
        import json
        from scripts.phase30profile.launch import Profile
        from scripts.phase30profile.wave_case import audit
        from scripts.phase30profile.receipts import trace
        # The same control stands in for both sides solely to test custody and
        # count checks. No serial timing is recorded as a hardware wave.
        folder = Path(os.environ["WAN_CLOCK_FIXTURES"])
        job = Profile("rig4", 3, "t2v-wave")
        prior = trace(folder)
        t = json.loads((folder / "trial.json").read_bytes())
        t.update(match=job.params["match"])
        t["setup"]["complete_samples"] = 1
        t["artifacts"] = {k: v for k, v in t["artifacts"].items() if k.startswith("bf16-31100.")}
        t["conversions"] = [c for c in t["conversions"] if c["precision"] == "bf16"]
        t["runs"] = [r for r in t["runs"] if r["seed"] == 31100 and r["precision"] == "bf16"]
        for stage in t["runs"][0]["stages"]:
            stage["predictions"] = ["first", "second"]
            stage["control"] = dict(initial=stage["initial_sha256"], predictions=["first", "second"],
                                    seconds=42.0, hops=stage["steps"][0]["hops"])
        responses = [(t, job, "fixture only"), prior]
        with patch("scripts.phase30profile.receipts.trace", side_effect=responses):
            result = audit(folder)
            self.assertEqual(result["ratio"], 1.)
            self.assertEqual(result["exact_decoded_pictures"], 17)
        t["runs"][0]["stages"][1]["predictions"].reverse()
        with patch("scripts.phase30profile.receipts.trace", side_effect=responses):
            with self.assertRaisesRegex(ValueError, "Unverified branch"):
                audit(folder)
