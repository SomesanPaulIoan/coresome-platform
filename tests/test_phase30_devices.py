"""Driver order cannot be inferred from temperatures, utilization or allocator peaks."""
from types import SimpleNamespace
import unittest

from scripts.phase30profile.device_order import align, permutation, validate_order


class Ordering(unittest.TestCase):
    def test_require_exact_visible_set(self):
        self.assertEqual(permutation(["c", "a", "b"], ["a", "b", "c"]), [1, 2, 0])
        for bad in ([], ["a"], ["a", "a"], ["a", "x"], ["a", "b", "c"]):
            with self.assertRaises(ValueError):
                permutation(["a", "b"], bad)
        with self.assertRaises(ValueError):
            permutation(["a", "a"], ["a", "a"])
        for bad in (None, {}, [1], [1, 1], [0, False], [0, True], [0, 1.0], [1, -1]):
            with self.assertRaises(ValueError):
                validate_order(bad, 2)

    def test_sample_by_cuda_ordinal_and_preserve_reservation(self):
        program = """def sample():
    return [values[k]+[links[k](k) if k in links else None,stamp] for k in expected]
assert __debug__ and torch.cuda.device_count()==len(expected)
report=dict(exact_devices=True,files={})
"""
        worker = align(SimpleNamespace(probe=program))
        self.assertNotEqual(worker.probe, program)
        from unittest.mock import patch
        context = dict(expected=["a", "b"], values={"a": [1], "b": [2]}, links={"a": lambda _: 10},
                       stamp=123, torch=SimpleNamespace(cuda=SimpleNamespace(device_count=lambda: 2)))
        code = worker.probe.replace("sampling_uuids=device_uuids()", "sampling_uuids=physical()")
        with patch.dict(context, physical=lambda: ["b", "a"]):
            exec(code, context)
            self.assertEqual(context["report"]["cuda_to_selection"], [1, 0])
            self.assertEqual(context["sample"](), [[2, None, 123], [1, 10, 123]])
            self.assertEqual(context["expected"], ["a", "b"])
        with self.assertRaises(ValueError):
            exec(code, dict(context, physical=lambda: ["a", "x"]))
