from importlib.util import find_spec
from pathlib import Path
import unittest


@unittest.skipUnless(all(find_spec(k) for k in ("torch", "av", "numpy")), "Private profile tools")
class TimeAxisControl(unittest.TestCase):
    def test_seed_alone_does_not_match_a_shorter_field(self):
        import torch
        from scripts.phase30profile.prefix import compare, field
        anchor = torch.ones(1, 16, 1, 8, 8)
        short, full = [field(anchor, 31100, length) for length in (5, 20)]
        result = compare(short, full)
        self.assertEqual(result["matched_channels"], [0])
        self.assertNotEqual(result["short"], result["prefix"])
        sliced = full[:, :, :5].contiguous()
        check = compare(sliced, full)
        self.assertEqual(check["matched_channels"], list(range(16)))
        self.assertEqual(check["short"], result["prefix"])
        self.assertAlmostEqual(check["correlation"], 1.)
        sliced[0, 0, 0, 0, 0] = 0
        with self.assertRaisesRegex(ValueError, "conditioning"):
            compare(sliced, full)
        with self.assertRaises(ValueError):
            compare(short, full[:, :, :19])

    @unittest.skipUnless(Path("/mnt/data/phase30/Profile/rig2-2-cat-pair/Review/verified.json").is_file(),
                         "Requires the complete private trial")
    def test_real_worker_initial_state_and_guard(self):
        import hashlib
        import numpy as np
        import torch
        from scripts.phase30profile.launch import Profile, ROOT
        from scripts.phase30profile.prefix import fingerprint

        trial = Profile("rig2", 2, "cat-prefix")
        base = Profile("rig2", 2, "cat-pair")
        self.assertEqual(trial.digest, base.digest)
        self.assertEqual(trial.params["seeds"], [31100])
        self.assertEqual(trial.params["shots"], base.params["shots"])
        self.assertEqual([k for k in trial.files if trial.files[k] != base.files[k]], ["setup_case.py"])
        code = trial.files["setup_case.py"].decode()
        start = code.index("    rng=torch.Generator(")
        end = code.index("    entry.update(initial_sha256", start)
        ns = dict(torch=torch, core=type("Core", (), {"latent_hash": staticmethod(fingerprint)}))
        exec("def init(anchor,job,frames=17,w=1920,h=1088):\n"+code[start:end]+"    return x", ns)
        with np.load(ROOT / "rig2-opening/latent0.npz", allow_pickle=False) as archive:
            anchor = torch.from_numpy(archive["samples"][:, :, :1].copy())
        job = trial.params["shots"][0]
        x = ns["init"](anchor, job)
        self.assertEqual(tuple(x.shape), (1, 16, 5, 136, 240))
        self.assertEqual(hashlib.sha256(x.numpy().tobytes()).hexdigest(),
                         "ac80023e61bae05af5a48752a2444ef250eb83c8b76d57399a3bf5ec270ceaa0")
        with self.assertRaises(AssertionError):
            ns["init"](anchor + 1, job)
        with self.assertRaises(ValueError):
            Profile("rig3", 3, "cat-prefix")
