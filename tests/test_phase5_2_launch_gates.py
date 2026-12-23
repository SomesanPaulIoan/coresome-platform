from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "phase5_2_launch_gates", ROOT / "scripts" / "phase5" / "check_launch_gates.py"
)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


class LaunchGateTests(unittest.TestCase):
    def test_restricted_real_configuration_passes_with_pending_gates(self) -> None:
        satisfied = {
            "revolut_legal_entity_verified",
            "dedicated_payment_credentials",
            "real_wallet_cutover",
            "invitation_promotions_controls",
            "production_backup_verified",
            "simulated_funding_removed",
        }
        checklist = {
            "gates": [
                {
                    "id": gate_id,
                    "status": "LIVE_VERIFIED" if gate_id in satisfied else "BLOCKED_OWNER_ACTION_REQUIRED",
                    "satisfied": gate_id in satisfied,
                }
                for gate_id in MODULE.REQUIRED_GATES
            ]
        }
        result = MODULE.evaluate(
            checklist,
            {
                "registration_mode": "invite",
                "payments": {"enabled": False, "checkout_enabled": False},
                "invoicing": {"enabled": False},
            },
        )
        self.assertTrue(result["ok"])

    def test_checkout_or_onboarding_cannot_bypass_unsatisfied_gates(self) -> None:
        checklist = {
            "gates": [
                {
                    "id": gate_id,
                    "status": "BLOCKED_OWNER_ACTION_REQUIRED",
                    "satisfied": False,
                }
                for gate_id in MODULE.REQUIRED_GATES
            ]
        }
        result = MODULE.evaluate(
            checklist,
            {
                "funding_mode": "real",
                "registration_mode": "invite",
                "payments": {"enabled": True, "checkout_enabled": True},
                "invoicing": {"enabled": True},
            },
        )
        self.assertFalse(result["ok"])
        text = "\n".join(result["violations"])
        for gate_id in (
            "revolut_legal_entity_verified",
            "dedicated_payment_credentials",
            "controlled_real_payment_completed",
            "fiscal_policy_approved",
            "smartbill_core_invoicing_verified",
        ):
            self.assertIn(gate_id, text)


if __name__ == "__main__":
    unittest.main()
