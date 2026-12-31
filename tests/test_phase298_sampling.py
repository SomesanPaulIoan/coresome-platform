"""Acceptance of private sampling requests and local audio settings."""
import unittest

from coresome import creator_music
from scripts.phase298.trials import budget


class Sampling(unittest.TestCase):
    def test_sampler_bracket_keeps_reference_seed_and_grid(self):
        from pathlib import Path
        import hashlib
        import json
        import tempfile
        from types import SimpleNamespace
        from scripts.phase298.trials import Trial, ORIGINAL
        with tempfile.TemporaryDirectory() as work:
            data = Path(work)
            source = data/"phase298/rig1-campaign/turn.mp4"
            original = data/"phase298/rig1-coverage/pan.mp4"
            for f in source,original:
                f.parent.mkdir(parents=True)
                f.write_bytes(f.name.encode())
            def sha(f):
                return hashlib.sha256(f.read_bytes()).hexdigest()
            first = dict(output=original.name,sampler="uni_pc",scheduler="simple",guidance=5,
                         seed=29843,steps=20,shift=5,target=[1024,576,129],context_frames=9,source="turn.mp4",
                         prompt="Continue walking in the same direction")
            prior = dict(mining_restored=True,storage_released=True,guard=False,
                input_sha256={"turn.mp4":sha(source),"wan.py":ORIGINAL},
                artifacts={"pan.mp4":sha(original)},batches=[dict(shots=[first])])
            (original.parent/"trial.json").write_text(json.dumps(prior))
            args = SimpleNamespace(data=data,rig="rig1",count=1,mode="study")
            trial = Trial(args)
            compile(trial.script(["one"]),"fixture","exec")
            self.assertEqual(len(trial.batches),3)
            for batch in trial.batches:
                shot, = batch
                self.assertEqual([shot[k] for k in ("seed","target","overlap","prompt","steps")],
                                 [29843,[1024,576,129],9,first["prompt"],20])
                self.assertEqual(shot["sampling"][1:],["simple",3.5])
            source.write_bytes(b"changed")
            with self.assertRaises(AssertionError):
                Trial(args)

    def test_tempo(self):
        params = dict(prompt="instrumental", seed=5, seconds=30)
        self.assertNotIn("bpm", creator_music.settings(params))
        self.assertEqual(creator_music.settings(dict(params, bpm=88))["bpm"], 88)
        self.assertEqual(creator_music.settings(dict(params, bpm=120))["bpm"], 120)
        for bpm in (True, 20, "120", 242, 120.5):
            with self.assertRaises(ValueError):
                creator_music.settings(dict(params, bpm=bpm))

    def test_no_spend_if_uncertain_or_over_cap(self):
        row = dict(name="video298-rig2-abc", stopped_at=None, gpu_count=4, billable_seconds=900)
        with self.assertRaises(ValueError):
            budget([row], "rig1", 1, 40)
        row["stopped_at"] = 1
        self.assertEqual(budget([row], "rig1", 1, 40), 350000)
        with self.assertRaises(ValueError):
            budget([row], "rig4", 5, 40)
