import ast
from contextlib import nullcontext
import hashlib
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
import time
import unittest
from unittest.mock import patch


@unittest.skipUnless(find_spec("torch") and find_spec("av")
                     and Path("/mnt/data/phase30/Baseline/trial.json").is_file(), "Private frozen source")
class TerminalControl(unittest.TestCase):
    def test_exact_replay_precedes_extra_steps(self):
        import torch
        from scripts.dual.launch import Dual
        from scripts.phase30profile.adapter import schedule

        trial = Dual(SimpleNamespace(mode="terminal", rig="rig3"))
        with self.assertRaises(ValueError):
            Dual(SimpleNamespace(mode="terminal", rig="rig2"))
        control = Dual(SimpleNamespace(mode="guided"))
        self.assertEqual(trial.params["shots"], control.params["shots"])
        self.assertEqual(trial.params["adapter"], control.params["adapter"])
        self.assertEqual(trial.digest, control.digest)
        trial.script(["test", "test"])

        class Tower:
            def __init__(self):
                self.layers = SimpleNamespace(flush=lambda: {})
                self.calls = [0, 0]

            def predict(self, latent, *args):
                self.calls[0] += 48
                return latent*0.1

        def sha(x):
            return hashlib.sha256(x.contiguous().numpy().tobytes()).hexdigest()

        # Execute the generated worker's actual schedule and candidate on a small CPU field.
        src = ast.parse(trial.files["distill.py"])
        code = [n for n in ast.walk(src) if
                (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                 and n.targets[0].id == "grid") or
                (isinstance(n, ast.FunctionDef) and n.name == "candidate")]
        code.sort(key=lambda stmt: stmt.lineno)
        self.assertEqual(len(code), 3)
        x = torch.arange(20).float().view(1, 1, 5, 2, 2)
        ref = x.clone()
        original = schedule(16, 12)
        for start, end in zip(original, original[1:]):
            ref[:, :, 1:] += (start-end)*(ref*0.1)[:, :, 1:]
        for valid in (True, False):
            ns = dict(job={"shift": 12}, schedule=schedule, time=time, torch=torch, emb=[None],
                      inputs=[x.clone()], trials=[dict(steps=[])], towers=[Tower()],
                      report={"anchor_sha256": sha(x[:, :, :1])}, check=lambda: None,
                      core=SimpleNamespace(latent_hash=sha), deadline=time.monotonic()+800,
                      replay=dict(initial=[sha(x)], latent=[sha(ref) if valid else "changed"]))
            exec(compile(ast.Module(code, type_ignores=[]), "worker", "exec"), ns)
            self.assertEqual(ns["grid"], original[:-1]+[36/83, 24/72, 12/61, 0.])
            with patch.object(torch.cuda, "device", return_value=nullcontext()):
                if valid:
                    self.assertTrue(ns["candidate"](0))
                    self.assertEqual(ns["trials"][0]["replayed"], sha(ref))
                    self.assertNotEqual(ns["trials"][0]["latent_sha256"], sha(ref))
                else:
                    with self.assertRaisesRegex(ValueError, "did not reproduce"):
                        ns["candidate"](0)
                    self.assertEqual(ns["towers"][0].calls, [16*48, 0])
