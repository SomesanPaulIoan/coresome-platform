from __future__ import annotations

import time
import unittest

from commercial.security import totp_code, verify_totp
from commercial.service import ServiceError
from tests.test_commercial_platform import CommercialFixture


class Phase4AdministratorMfaTests(unittest.TestCase):
    def setUp(self) -> None:
        self.f = CommercialFixture()

    def tearDown(self) -> None:
        self.f.close()

    def test_totp_matches_rfc_6238_sha1_vector(self) -> None:
        secret = "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ"
        self.assertEqual(totp_code(secret, 59), "287082")
        self.assertEqual(verify_totp(secret, "287082", timestamp=59), 1)
        self.assertIsNone(verify_totp(secret, "000000", timestamp=59))

    def test_two_phase_enrollment_preserves_access_until_confirmed(self) -> None:
        email = "owner@coresome.test"
        password = "Owner-Test-Password-42!"
        before = self.f.service.login({"email": email, "password": password})
        token = before["session_token"]
        setup = self.f.service.admin_mfa_begin(email)

        # Beginning or failing setup must not lock out the existing owner.
        with self.assertRaises(ServiceError) as failed:
            self.f.service.admin_mfa_confirm(email, "not-a-code")
        self.assertEqual(failed.exception.code, "INVALID_MFA_CODE")
        self.assertIsNotNone(self.f.service.authenticate(token))
        self.assertIsNotNone(
            self.f.service.login({"email": email, "password": password})
        )

        confirmed = self.f.service.admin_mfa_confirm(
            email, totp_code(setup["secret"], time.time())
        )
        self.assertTrue(confirmed["enabled"])
        self.assertEqual(len(confirmed["recovery_codes"]), 10)
        self.assertGreaterEqual(confirmed["sessions_revoked"], 2)
        self.assertIsNone(self.f.service.authenticate(token))

        with self.assertRaises(ServiceError) as required:
            self.f.service.login({"email": email, "password": password})
        self.assertEqual(required.exception.code, "MFA_REQUIRED")

        connection = self.f.service._connection()
        try:
            rows = connection.execute(
                "SELECT code_hash FROM mfa_recovery_codes ORDER BY id"
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual(len(rows), 10)
        self.assertTrue(all(len(row["code_hash"]) == 64 for row in rows))
        for recovery_code in confirmed["recovery_codes"]:
            self.assertNotIn(recovery_code, {row["code_hash"] for row in rows})

    def test_totp_replay_and_recovery_codes_are_single_use(self) -> None:
        email = "owner@coresome.test"
        password = "Owner-Test-Password-42!"
        setup = self.f.service.admin_mfa_begin(email)
        now = time.time()
        confirmed = self.f.service.admin_mfa_confirm(
            email, totp_code(setup["secret"], now)
        )
        next_code = totp_code(setup["secret"], now + 30)
        login = self.f.service.login(
            {"email": email, "password": password, "mfa_code": next_code}
        )
        self.assertEqual(login["user"]["email"], email)

        with self.assertRaises(ServiceError) as replay:
            self.f.service.login(
                {"email": email, "password": password, "mfa_code": next_code}
            )
        self.assertEqual(replay.exception.code, "INVALID_MFA_CODE")

        recovery = confirmed["recovery_codes"][0]
        recovered = self.f.service.login(
            {"email": email, "password": password, "mfa_code": recovery}
        )
        self.assertEqual(recovered["user"]["email"], email)
        with self.assertRaises(ServiceError) as reused:
            self.f.service.login(
                {"email": email, "password": password, "mfa_code": recovery}
            )
        self.assertEqual(reused.exception.code, "INVALID_MFA_CODE")

    def test_break_glass_reset_restores_password_login_and_audits(self) -> None:
        email = "owner@coresome.test"
        password = "Owner-Test-Password-42!"
        setup = self.f.service.admin_mfa_begin(email)
        now = time.time()
        self.f.service.admin_mfa_confirm(
            email, totp_code(setup["secret"], now)
        )
        self.f.service.login(
            {
                "email": email,
                "password": password,
                "mfa_code": totp_code(setup["secret"], now + 30),
            }
        )
        reset = self.f.service.admin_mfa_reset(email, "owner lost authenticator")
        self.assertFalse(reset["enabled"])
        self.assertGreaterEqual(reset["sessions_revoked"], 1)
        login = self.f.service.login({"email": email, "password": password})
        self.assertFalse(login["user"]["mfa_enabled"])
        connection = self.f.service._connection()
        try:
            event = connection.execute(
                "SELECT * FROM audit_events WHERE action = 'admin.mfa_reset'"
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNotNone(event)

    def test_invalid_mfa_attempts_are_rate_limited(self) -> None:
        email = "owner@coresome.test"
        password = "Owner-Test-Password-42!"
        setup = self.f.service.admin_mfa_begin(email)
        self.f.service.admin_mfa_confirm(
            email, totp_code(setup["secret"], time.time())
        )
        for _ in range(5):
            with self.assertRaises(ServiceError) as failed:
                self.f.service.login(
                    {
                        "email": email,
                        "password": password,
                        "mfa_code": "invalid-code",
                    }
                )
            self.assertEqual(failed.exception.code, "INVALID_MFA_CODE")
        with self.assertRaises(ServiceError) as limited:
            self.f.service.login(
                {
                    "email": email,
                    "password": password,
                    "mfa_code": "invalid-code",
                }
            )
        self.assertEqual(limited.exception.code, "RATE_LIMITED")


if __name__ == "__main__":
    unittest.main()
