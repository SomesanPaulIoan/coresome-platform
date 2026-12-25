from __future__ import annotations

import json
import unittest
from unittest import mock

from scripts.phase15 import deploy_founding_beta as release


class FoundingBetaReleaseTests(unittest.TestCase):
    def test_deployment_applies_only_the_founding_beta_migration(self) -> None:
        self.assertEqual(
            release.MIGRATIONS,
            (
                (
                    "postgres:026_founding_beta_invitations",
                    mock.ANY,
                ),
            ),
        )

    def test_schema_verification_requires_removed_caps_and_disabled_campaign(self) -> None:
        valid = {
            "new_columns": 4,
            "legacy_triggers": 0,
            "new_triggers": 4,
            "tables": 3,
            "new_table_privileges": 12,
            "campaigns": 1,
            "matching_founding_campaigns": 1,
            "founding_invitations": 0,
            "founding_grants": 0,
            "controls": 1,
        }
        with mock.patch.object(release, "psql", return_value=json.dumps(valid)):
            self.assertEqual(release.verify_founding_beta_schema(), valid)
        unsafe = {**valid, "legacy_triggers": 1}
        with mock.patch.object(release, "psql", return_value=json.dumps(unsafe)):
            with self.assertRaisesRegex(RuntimeError, "legacy_triggers"):
                release.verify_founding_beta_schema()
        enabled = {**valid, "matching_founding_campaigns": 0}
        with mock.patch.object(release, "psql", return_value=json.dumps(enabled)):
            with self.assertRaisesRegex(RuntimeError, "campaign state"):
                release.verify_founding_beta_schema()


if __name__ == "__main__":
    unittest.main()
