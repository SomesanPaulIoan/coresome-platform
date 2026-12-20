from __future__ import annotations

import hashlib
import unittest

from coresome.core import CoreError
from coresome.scheduler import NoCapacityError
from tests.test_phase1_core import CoreFixture, SSH_KEY


def passed_evidence() -> dict:
    marker = hashlib.sha256(b"synthetic phase5 marker only").hexdigest()
    return {
        "procedure": "isolated-canary-vendor-reset-v1",
        "procedure_version": "phase5-v1",
        "scope": "ISOLATED_CANARY",
        "outcome": "PASSED",
        "synthetic_marker_hash": marker,
        "captured_at": 1_800_000_000,
        "evidence": {
            "exact_gpu_uuid_verified": True,
            "previous_workload_stopped": True,
            "processes_terminated": True,
            "sessions_and_grants_revoked": True,
            "contexts_released": True,
            "adjacent_devices_idle": True,
            "synthetic_marker_written": True,
            "marker_recovery_blocked": True,
            "post_cleanup_cuda_ok": True,
            "siblings_preserved": True,
            "no_hardware_error_increment": True,
            "gpu_model": "Synthetic RTX 4090",
            "driver_version": "580.178.04",
            "kernel_version": "6.8.0-test",
            "reset_mechanism": "isolated canary vendor-supported reset",
            "pre_state": "synthetic pre-reset topology and counters",
            "post_state": "synthetic post-reset topology and counters",
            "limitations": "Synthetic automated test evidence only; no production GPU was reset.",
        },
    }


class GpuSanitizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.fixture = CoreFixture()
        self.uuids = self.fixture.add_host("rig-san", "33333333", 2)

    def tearDown(self) -> None:
        self.fixture.close()

    def test_incomplete_evidence_cannot_promote(self) -> None:
        evidence = passed_evidence()
        evidence["evidence"]["marker_recovery_blocked"] = False
        with self.assertRaisesRegex(CoreError, "incomplete"):
            self.fixture.core.record_gpu_sanitization(
                self.uuids[0],
                evidence,
                actor="canary-operator",
                approved_by="owner-test",
            )
        gpu = next(
            item
            for item in self.fixture.core.overview()["gpus"]
            if item["uuid"] == self.uuids[0]
        )
        self.assertEqual(gpu["sanitization_status"], "qualified_unsanitized")

    def test_failure_quarantines_exact_gpu_and_scheduler_sanitization_gate_fails_closed(self) -> None:
        failed = {
            "procedure": "isolated-canary-vendor-reset-v1",
            "procedure_version": "phase5-v1",
            "scope": "ISOLATED_CANARY",
            "outcome": "FAILED",
            "captured_at": 1_800_000_000,
            "evidence": {
                "failure_reason": "synthetic Xid appeared after reset attempt"
            },
        }
        result = self.fixture.core.record_gpu_sanitization(
            self.uuids[0],
            failed,
            actor="canary-operator",
            approved_by="owner-test",
        )
        self.assertEqual(result["sanitization_status"], "quarantined")
        self.assertTrue(result["operator_quarantine"])
        self.fixture.core.config["require_gpu_sanitization"] = True
        with self.assertRaises(NoCapacityError):
            self.fixture.core.scheduler.create_instance(
                {
                    "name": "needs-sanitized-gpu",
                    "image": "coresome/cuda:test",
                    "gpu_count": 1,
                    "vcpus": 4,
                    "memory_mb": 8192,
                    "disk_gb": 20,
                    "ssh_public_key": SSH_KEY,
                    "owner": "customer:strict",
                }
            )
        connection = self.fixture.database.connect()
        try:
            evidence_count = connection.execute(
                "SELECT count(*) FROM gpu_sanitization_evidence WHERE gpu_uuid = ?",
                (self.uuids[0],),
            ).fetchone()[0]
            self.assertEqual(evidence_count, 1)
            with self.assertRaises(Exception):
                connection.execute("DELETE FROM gpu_sanitization_evidence")
        finally:
            connection.close()

    def test_complete_isolated_canary_evidence_promotes_only_that_uuid(self) -> None:
        result = self.fixture.core.record_gpu_sanitization(
            self.uuids[0],
            passed_evidence(),
            actor="canary-operator",
            approved_by="owner-test",
        )
        self.assertEqual(result["sanitization_status"], "sanitization_verified")
        self.assertFalse(result["operator_quarantine"])
        gpus = {
            item["uuid"]: item
            for item in self.fixture.core.overview()["gpus"]
        }
        self.assertEqual(gpus[self.uuids[0]]["sanitization_status"], "sanitization_verified")
        self.assertEqual(gpus[self.uuids[1]]["sanitization_status"], "qualified_unsanitized")

    def test_manual_hardware_quarantine_is_preserved_after_sanitization(self) -> None:
        self.fixture.core.set_gpu_operator_state(
            self.uuids[0],
            "quarantine",
            "manual hardware fault investigation",
            actor="owner-test",
        )
        result = self.fixture.core.record_gpu_sanitization(
            self.uuids[0],
            passed_evidence(),
            actor="canary-operator",
            approved_by="owner-test",
        )
        self.assertTrue(result["operator_quarantine"])
        gpu = next(
            item
            for item in self.fixture.core.overview()["gpus"]
            if item["uuid"] == self.uuids[0]
        )
        self.assertFalse(gpu["commercial_qualified"])
        self.assertEqual(gpu["sanitization_status"], "sanitization_verified")

    def test_secret_material_is_rejected_from_evidence(self) -> None:
        evidence = passed_evidence()
        evidence["evidence"]["api_key"] = "must-never-be-recorded"
        with self.assertRaisesRegex(CoreError, "credential field"):
            self.fixture.core.record_gpu_sanitization(
                self.uuids[0],
                evidence,
                actor="canary-operator",
                approved_by="owner-test",
            )


if __name__ == "__main__":
    unittest.main()
