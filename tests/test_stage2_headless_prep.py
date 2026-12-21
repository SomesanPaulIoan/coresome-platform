from __future__ import annotations

import gc
import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest
import weakref


ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, relative: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeScalar:
    def __init__(self, value: int) -> None:
        self.value = value

    def item(self) -> int:
        return self.value


class FakeMask:
    def __init__(self, value: int) -> None:
        self.value = value

    def __and__(self, other: "FakeMask") -> "FakeMask":
        return FakeMask(self.value & other.value)

    def sum(self) -> FakeScalar:
        return FakeScalar(self.value)


class FakeColumn:
    def __init__(self, base: "FakePairs") -> None:
        self.base = base

    def __eq__(self, value: int) -> FakeMask:  # type: ignore[override]
        return FakeMask(0)


class FakeChunk:
    def __init__(self, base: "FakePairs") -> None:
        self.base = base

    def __getitem__(self, key):
        return FakeColumn(self.base)


class FakePairs:
    def __init__(self, rows: int) -> None:
        self.shape = (rows, 2)

    def __getitem__(self, key):
        if isinstance(key, slice):
            return FakeChunk(self)
        raise AssertionError(f"unexpected key {key!r}")

    def numel(self) -> int:
        return self.shape[0] * self.shape[1]

    def element_size(self) -> int:
        return 8


class HeadlessStage2PreparationTests(unittest.TestCase):
    def test_multi_round_scanner_releases_previous_allocation(self) -> None:
        fake_torch = types.SimpleNamespace(
            cuda=types.SimpleNamespace(
                device_count=lambda: 1,
                empty_cache=lambda: None,
                synchronize=lambda: None,
            )
        )
        original_torch = sys.modules.get("torch")
        sys.modules["torch"] = fake_torch  # type: ignore[assignment]
        try:
            module = load_module("stage2_memory_probe_test", "scripts/phase5/stage2/memory_isolation_probe.py")
        finally:
            if original_torch is None:
                sys.modules.pop("torch", None)
            else:
                sys.modules["torch"] = original_torch

        outstanding: list[weakref.ReferenceType] = []

        def fake_allocation(rows: int) -> FakePairs:
            alive = [ref for ref in outstanding if ref() is not None]
            if alive:
                raise RuntimeError("previous round allocation is still retained")
            outstanding[:] = alive
            tensor = FakePairs(rows)
            outstanding.append(weakref.ref(tensor))
            return tensor

        module.exact_device = lambda: ["GPU 0: fake"]  # type: ignore[attr-defined]
        module.allocation = fake_allocation  # type: ignore[attr-defined]
        module.cuda_sanity = lambda: True  # type: ignore[attr-defined]
        result = module.scanner(5, 3, 11, 22)
        self.assertTrue(result["ok"])
        self.assertEqual(len(result["rounds"]), 3)
        self.assertEqual(result["sequence_hits"], 0)

    def test_cdi_validator_enforces_headless_vs_full_device_sets(self) -> None:
        module = load_module("stage2_cdi_refresh_test", "scripts/phase5/stage2/headless_cdi_refresh.py")
        uuids = ["GPU-test-0", "GPU-test-1"]
        mapping = {uuids[0]: {"index": 0}, uuids[1]: {"index": 1}}

        def render(blocks: list[tuple[str, list[str]]]) -> str:
            lines = ["cdiVersion: 0.7.0", "kind: nvidia.com/gpu", "devices:"]
            for name, nodes in blocks:
                lines.extend([f'    - name: "{name}"', "      containerEdits:", "        deviceNodes:"])
                for node in nodes:
                    lines.append(f"            - path: {node}")
            return "\n".join(lines) + "\n"

        with tempfile.TemporaryDirectory() as directory:
            headless = Path(directory) / "headless.yaml"
            headless.write_text(render([(uuids[0], ["/dev/nvidia0"]), (uuids[1], ["/dev/nvidia1"])]), encoding="utf-8")
            self.assertTrue(module.validate_cdi(headless, uuids, mapping, mode="headless", check_device_paths=False)["valid"])

            with_dri = Path(directory) / "with-dri.yaml"
            with_dri.write_text(
                render([(uuids[0], ["/dev/nvidia0", "/dev/dri/card0"]), (uuids[1], ["/dev/nvidia1"])]),
                encoding="utf-8",
            )
            self.assertFalse(module.validate_cdi(with_dri, uuids, mapping, mode="headless", check_device_paths=False)["valid"])
            self.assertTrue(module.validate_cdi(with_dri, uuids, mapping, mode="full", check_device_paths=False)["valid"])

    def test_rig1_headless_entry_blocks_only_display_modules(self) -> None:
        module = load_module("stage2_rig1_boot_test", "scripts/phase5/stage2/rig1_headless_one_shot.py")
        args = list(module.HEADLESS_ARGS)
        self.assertIn("module_blacklist=nvidia_modeset,nvidia_drm", args)
        self.assertIn("initcall_blacklist=simpledrm_platform_driver_init", args)
        self.assertIn("console=ttyS0,115200n8", args)
        self.assertFalse(any("nomodeset" in arg for arg in args))
        combined = " ".join(args)
        self.assertNotIn("module_blacklist=nvidia,", combined)
        self.assertNotIn("module_blacklist=nvidia_uvm", combined)

    def test_lifecycle_fleet_profile_covers_twenty_unique_gpus(self) -> None:
        module = load_module("stage2_lifecycle_test", "scripts/phase5/stage2/gpu_lifecycle_canary.py")
        uuids = []
        counts = {}
        for rig_id, rig in module.FLEET.items():
            counts[rig_id] = len(rig["gpus"])
            uuids.extend(rig["gpus"])
        self.assertEqual(len(uuids), 20)
        self.assertEqual(len(set(uuids)), 20)
        rig1 = module.FLEET["paul-ioan-somesan-rig-ai-1"]["gpus"]
        self.assertIn("primary boot-VGA", rig1["GPU-e2a3a153-00dc-ac83-badb-ce72f77e37bd"]["blocked"])
        rig2 = module.FLEET["paul-ioan-somesan-rig-ai-2"]["gpus"]
        self.assertIn("remapped rows", rig2["GPU-4d894d9b-859c-f833-0513-6f42e8c491be"]["blocked"])
        rig3 = module.FLEET["paul-ioan-somesan-rig-ai-3"]["gpus"]
        self.assertIn("IOMMU reset group 32", rig3["GPU-281bcb28-66ac-20fa-7a28-ac0a064b755f"]["blocked"])
        self.assertEqual(counts, {
            "paul-ioan-somesan-rig-ai-1": 4,
            "paul-ioan-somesan-rig-ai-2": 5,
            "paul-ioan-somesan-rig-ai-3": 6,
            "paul-ioan-somesan-rig-ai-4": 5,
        })

    def test_rig4_headless_profile_preserves_aspeed_and_cuda_core(self) -> None:
        module = load_module("stage2_rig4_boot_test", "scripts/phase5/stage2/rig4_headless_one_shot.py")
        self.assertEqual(module.EXPECTED_HOST, "paul-ioan-somesan-rig-ai-4")
        self.assertEqual(module.MODULE_BLACKLIST, "nvidia_modeset,nvidia_drm")
        self.assertEqual(len(module.EXPECTED_GPU_UUIDS), 5)
        self.assertEqual(len(set(module.EXPECTED_GPU_UUIDS)), 5)
        blocked = set(module.MODULE_BLACKLIST.split(","))
        for required in ("nvidia", "nvidia_uvm", "ecc", "ast", "simpledrm"):
            self.assertNotIn(required, blocked)
        self.assertIn("rig4", module.ENTRY_ID)


if __name__ == "__main__":
    unittest.main()
