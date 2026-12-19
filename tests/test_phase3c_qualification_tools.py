from __future__ import annotations

import copy
import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "phase3c" / "clear_gpu_quarantine.py"


def load_script():
    spec = importlib.util.spec_from_file_location(
        "clear_gpu_quarantine", SCRIPT
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class GpuQualificationEvidenceTests(unittest.TestCase):
    def evidence(self) -> dict:
        return {
            "gpu_uuid": "GPU-test",
            "passed": True,
            "duration_seconds": 600,
            "stress": {
                "ok": True,
                "device_count": 1,
                "first_vram_round_trip_bytes": 18 * 1024**3,
            },
            "baseline": {
                "remapped_rows": {"Uncorrectable Error": 2, "Pending": "No"},
                "all_xid_events": 0,
                "gpu_xid_events": 0,
            },
            "after": {
                "remapped_rows": {"Uncorrectable Error": 2, "Pending": "No"},
                "all_xid_events": 0,
                "gpu_xid_events": 0,
                "power_limits_unchanged": True,
                "unaffected_mining_containers_unchanged": True,
                "target_miner_running": True,
            },
        }

    def test_accepts_complete_non_growing_gpu_evidence(self) -> None:
        load_script().validate_evidence(self.evidence(), "GPU-test")

    def test_rejects_new_memory_or_xid_counter(self) -> None:
        changed_memory = copy.deepcopy(self.evidence())
        changed_memory["after"]["remapped_rows"]["Uncorrectable Error"] = 3
        with self.assertRaisesRegex(ValueError, "Remapped Rows changed"):
            load_script().validate_evidence(changed_memory, "GPU-test")
        changed_xid = copy.deepcopy(self.evidence())
        changed_xid["after"]["all_xid_events"] = 1
        with self.assertRaisesRegex(ValueError, "new Xid"):
            load_script().validate_evidence(changed_xid, "GPU-test")


if __name__ == "__main__":
    unittest.main()
