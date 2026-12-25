from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.phase15 import deploy_registration_approval as release


def commercial_snapshot() -> dict:
    return {
        "users_fingerprint": "users",
        "pending_users_fingerprint": "pending",
        "campaign_state": [{"id": "founding-beta-001", "enabled": 1}],
        "schema_migrations": "27:hash",
        "counts": {
            "invitations": 3,
            "promotional_credit_grants": 1,
            "promotional_credit_ledger": 34,
            "real_credit_ledger": 29383,
        },
        "paid_credit_purchase_units": 1_000_000_000,
    }


def control_snapshot() -> dict:
    return {
        "hosts_online": 4,
        "gpus": 20,
        "mining": 19,
        "gpu_claims": 1,
        "active_instances": 1,
        "gpu_state_fingerprint": "gpu-state",
        "claim_fingerprint": "claim",
    }


class RegistrationApprovalReleaseTests(unittest.TestCase):
    def test_deployment_applies_only_the_invitation_reissue_migration(self) -> None:
        self.assertEqual(
            release.MIGRATIONS,
            (
                (
                    "postgres:028_invitation_reissue",
                    mock.ANY,
                ),
            ),
        )

    def test_migration_is_applied_as_owner_and_records_schema_version(self) -> None:
        before = commercial_snapshot()
        with tempfile.TemporaryDirectory() as temporary:
            source = Path(temporary)
            migration = source / release.MIGRATIONS[0][1]
            migration.parent.mkdir(parents=True)
            migration.write_text("ALTER TABLE sample DROP CONSTRAINT sample_key;\n")
            with (
                mock.patch.object(release, "migration_applied", return_value=False),
                mock.patch.object(release, "psql") as psql,
                mock.patch.object(release, "commercial_snapshot", return_value=before),
            ):
                result = release.apply_migrations(source, before)
        self.assertEqual(
            result,
            [{"version": "postgres:028_invitation_reissue", "result": "applied"}],
        )
        command = psql.call_args.args[1]
        self.assertIn("SET LOCAL ROLE coresome_commercial_owner", command)
        self.assertIn("schema_migrations", command)

    def test_schema_verification_requires_partial_uniqueness_and_guards(self) -> None:
        valid = {
            "legacy_global_unique_constraints": 0,
            "active_invitation_partial_unique_indexes": 1,
            "grant_delete_trigger": 1,
            "grant_terms_immutable_trigger": 1,
            "redemption_guard_trigger": 1,
        }
        with mock.patch.object(release, "psql", return_value=json.dumps(valid)):
            self.assertEqual(release.verify_invitation_reissue_schema(), valid)
        unsafe = {**valid, "active_invitation_partial_unique_indexes": 0}
        with mock.patch.object(release, "psql", return_value=json.dumps(unsafe)):
            with self.assertRaisesRegex(RuntimeError, "schema is incomplete"):
                release.verify_invitation_reissue_schema()

    def test_verified_backup_gate_does_not_require_an_idle_live_fleet(self) -> None:
        status = {
            "sha256": "a" * 64,
            "integrity": "ok",
            "restore_drill": "ok",
            "second_replica_verified": True,
            "active_claims": 0,
        }
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "backup-status.json"
            path.write_text(json.dumps(status), encoding="utf-8")
            with mock.patch.object(release, "BACKUP_STATUS", path):
                self.assertEqual(release.validate_backup("a" * 64), status)
        broken = {**status, "restore_drill": "failed"}
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "backup-status.json"
            path.write_text(json.dumps(broken), encoding="utf-8")
            with mock.patch.object(release, "BACKUP_STATUS", path):
                with self.assertRaisesRegex(RuntimeError, "deployment gate"):
                    release.validate_backup("a" * 64)

    def test_runtime_invariants_preserve_active_fleet_and_existing_accounts(self) -> None:
        before_commercial = commercial_snapshot()
        before_control = control_snapshot()
        after_commercial = commercial_snapshot()
        after_commercial["counts"] = {
            **after_commercial["counts"],
            "real_credit_ledger": 29384,
        }
        with (
            mock.patch.object(
                release, "commercial_snapshot", return_value=after_commercial
            ),
            mock.patch.object(
                release, "control_snapshot", return_value=before_control
            ),
            mock.patch.object(release, "protected_docker_ids", return_value=["a"] * 4),
            mock.patch.object(release, "protected_origin_status", return_value=200),
        ):
            result = release.verify_runtime_invariants(
                before_commercial,
                before_control,
                ["a"] * 4,
                100.0,
            )
        self.assertTrue(result["protected_docker_ids_unchanged"])
        self.assertEqual(result["protected_origin_status"], 200)

        changed = commercial_snapshot()
        changed["pending_users_fingerprint"] = "changed"
        with (
            mock.patch.object(release, "commercial_snapshot", return_value=changed),
            mock.patch.object(release, "control_snapshot", return_value=before_control),
            mock.patch.object(release, "protected_docker_ids", return_value=["a"] * 4),
            mock.patch.object(release, "protected_origin_status", return_value=200),
        ):
            with self.assertRaisesRegex(RuntimeError, "pending-account"):
                release.verify_runtime_invariants(
                    before_commercial,
                    before_control,
                    ["a"] * 4,
                    100.0,
                )


if __name__ == "__main__":
    unittest.main()
