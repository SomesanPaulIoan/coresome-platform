"""Numerical and admission checks before the two-card I2V replay."""
from importlib.util import find_spec
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from scripts.phase30profile.wan_replay import control, pack_arriving, totals


class Replay(unittest.TestCase):
    def test_pinned_two_seed_control(self):
        base = control()
        self.assertEqual((base["rig"], base["count"], base["seeds"]), ("rig3", 3, [31100, 72103]))
        self.assertEqual(base["shot"]["target"], [1920, 1088, 17])
        self.assertEqual(totals([{"fp8": 12}, {"bf16": 7, "fp8": 5}]), {"fp8": 17, "bf16": 7})

    @unittest.skipUnless(find_spec("torch"), "Private worker test")
    def test_same_fp8_rows_when_packed_on_arrival(self):
        import torch
        source = str(Path(__file__).resolve().parents[1] / "scripts/phase30profile")
        with patch.object(sys, "path", [source, *sys.path]), patch.dict(sys.modules):
            import precision
            tests = [f"{attn}.{sub}.weight" for attn in ("self_attn", "cross_attn") for sub in "qkvo"]
            tests.extend(("ffn.0.weight", "ffn.2.weight"))
            gen = torch.Generator().manual_seed(72103)
            for i in (0, 19, 20, 39):
                layer = {key: torch.randn((48, 96), generator=gen).bfloat16() for key in tests}
                layer["ffn.0.bias"] = torch.zeros(4, dtype=torch.bfloat16)
                layer["norm3.weight"] = torch.ones(4)
                layer["self_attn.norm_q.weight"] = torch.ones(4)
                expert = SimpleNamespace(layers=[{} for _ in range(40)])
                expert.layers[i] = layer
                for key in layer:
                    raw = layer[key]
                    pack_arriving(f"blocks.{i}.{key}", expert)
                    if key in tests:
                        packed, scale = precision.pack(raw)
                        self.assertTrue(torch.equal(packed.view(torch.uint8), layer[key][0].view(torch.uint8)))
                        self.assertTrue(torch.equal(scale, layer[key][1]))
                    else:
                        self.assertIs(raw, layer[key])
                pack_arriving("head.head.weight", expert)

    @unittest.skipUnless(Path("/mnt/data/phase30/Baseline/trial.json").is_file(), "Private frozen files")
    def test_isolated_program_and_allocation_scope(self):
        from scripts.phase30profile.launch import Profile
        old = Profile("rig3", 3, "i2v-pair")
        pair = Profile("rig3", 2, "i2v-replay")
        for key in ("shot", "task", "seeds", "checkpoint"):
            self.assertEqual(pair.params[key], old.params[key])
        self.assertEqual(pair.params["precisions"], ["fp8"])
        self.assertEqual({k for k in old.files if old.files[k] != pair.files[k]}, {"setup_case.py"})
        self.assertEqual(pair.files["setup_case.py"].count(b"pack_arriving(k,expert)"), 1)
        self.assertIn("sampling_order=permutation(", pair.script(["a", "b"]))
        self.assertIn("or trip.is_set()", pair.probe)
        self.assertIn("for x in values.values()) < 80", pair.probe)
        for node, n in (("rig2", 2), ("rig3", 3), ("rig4", 2)):
            with self.assertRaises(ValueError):
                Profile(node, n, "i2v-replay")
