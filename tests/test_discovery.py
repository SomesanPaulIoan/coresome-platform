"""Public marketing boundaries, isolated mailbox and normal campaign redemption."""

import json
import secrets
import unittest
from contextlib import closing
from unittest.mock import patch

from commercial import gallery
from commercial.service import ServiceError
from test_commercial_platform import CommercialFixture
from test_phase5_transactional_email import CaptureTransport, smtp


def owner_fixture(f):
    d = f.service.discovery
    with d.transaction() as db:
        db.execute(
            "UPDATE users SET mfa_enrolled_at=? WHERE id=?",
            (f.service._now(), f.admin["id"]),
        )
        db.execute("INSERT INTO discovery_owner VALUES(1,?)", (f.admin["id"],))
        db.execute(
            "UPDATE founder_notification_settings SET recipient_email=(SELECT email FROM users WHERE id=?) WHERE id=1",
            (f.admin["id"],),
        )
    mail = f.service.transactional_email
    mail.config.update(enabled=True, suppress_test_recipient_domains=False)
    mail._transport_override = CaptureTransport()
    mail._identity_smtp_config = lambda *a, **k: smtp()
    return d


def campaign(f):
    campaign = f.service.admin_create_promotion_campaign(
        f.admin_auth, {"identifier": "founding-beta-001", "name": "Coresome Founding Beta", "face_value_limit_usd": "10"}
    )
    return f.service.admin_update_promotion_campaign(
        f.admin_auth,
        campaign["id"],
        {
            "enabled": True,
            "activation_scope": "RESTRICTED_BETA",
            "confirm_activation": True,
            "acknowledge_beta_limitations": True,
            "confirm_credential_hygiene": True,
        },
    )["id"]


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.f = CommercialFixture()
        self.s = self.f.service
        self.d = owner_fixture(self.f)
        self.owner = self.f.admin_auth
        self.campaign = campaign(self.f)
        self.mail = self.s.transactional_email
        with patch.object(self.s, "_now", return_value=self.s._now() - 4):
            self.body = dict(
                name="Test Applicant",
                email="internal@example.test",
                **self.d.challenge("ip"),
            )

    def tearDown(self):
        self.f.close()

    def row(self):
        return self.d.overview(self.owner, {})["requests"][0]

    def submit(self):
        self.assertEqual(self.d.submit(self.body, "ip"), {"accepted": True})
        return self.row()["id"]

    def transition(self, action, **kwargs):
        row = self.row()
        return self.d.review(
            self.owner,
            dict(id=row["id"], action=action, revision=row["revision"], **kwargs),
        )

    def verify(self):
        rid = self.submit()
        link = self.d.links("early_verify", rid)["verify"]
        self.d.process_link(dict(action="verify", code=link), "ip")
        with self.assertRaises(ServiceError):
            self.d.process_link(dict(action="verify", code=link), "ip")
        self.assertEqual(self.row()["state"], "verified")
        return rid

    def test_only_three_public_fields_are_retained(self):
        self.body.update(project="GPU training", profile="unused", company="unused",
                         requirements="unused", purpose="unused", source="unused")
        self.submit()
        row = self.row()
        self.assertEqual(row["project"], "GPU training")
        for field in ("company", "requirements", "purpose", "source", "profile"):
            self.assertEqual(row[field], "")

    def test_owner_requires_eligible_recipient_and_budget(self):
        self.body["email"] = self.f.customer["email"]
        self.verify()
        with self.assertRaises(ServiceError) as err:
            self.transition("approve")
        self.assertEqual(err.exception.code, "INELIGIBLE")
        self.transition("delete")
        self.body["email"] = "new@example.test"
        self.s.admin_update_promotion_campaign(self.owner, self.campaign, {"face_value_limit_usd": None})
        self.assertFalse(self.d.overview(self.owner, {})["budget"]["slots"])
        self.verify()
        with self.assertRaises(ServiceError) as err:
            self.transition("approve")
        self.assertEqual(err.exception.code, "WELCOME_UNAVAILABLE")
        self.s.admin_update_promotion_campaign(self.owner, self.campaign, {"face_value_limit_usd": "10"})
        self.s.admin_issue_promotion_batch(self.owner, {"campaign_id": self.campaign, "count": 1})
        with self.assertRaises(ServiceError) as err:
            self.transition("approve")
        self.assertEqual(err.exception.code, "WELCOME_UNAVAILABLE")

    def test_live_invitation_reserves_only_its_funded_slot(self):
        self.verify()
        self.transition("approve")
        for limit in (None, "9.99"):
            with self.assertRaises(ServiceError):
                self.s.admin_update_promotion_campaign(
                    self.owner, self.campaign, {"face_value_limit_usd": limit}
                )
        other = self.s.admin_issue_promotion_batch(
            self.owner, {"campaign_id": self.campaign, "count": 1}
        )["invitations"][0]
        password = secrets.token_urlsafe(27) + "aA1!"
        data = dict(
            email="another@example.test", display_name="Isolated check",
            password=password, confirm_password=password, invite_code=other["invite_code"],
            **self.f.legal_registration_fields(),
        )
        with self.assertRaises(ServiceError) as err:
            self.s.register(data)
        self.assertEqual(err.exception.code, "CAMPAIGN_FACE_VALUE_LIMIT")
        self.transition("withdrawn")
        self.assertTrue(self.s.register(data)["accepted"])
        self.assertFalse(self.d.overview(self.owner, {})["budget"]["slots"])

    def test_duplicates_and_spam(self):
        self.assertTrue(self.d.submit(dict(self.body, website="bot"), "ip")["accepted"])
        self.assertEqual(self.d.overview(self.owner, {})["count"], 0)
        self.submit()
        self.d.submit(
            dict(self.body, email="INTERNAL@example.test", name="Replacement"), "ip"
        )
        row = self.row()
        self.assertEqual((row["duplicate_count"], row["name"]), (1, "Test Applicant"))
        self.assertEqual(
            self.d.overview(self.owner, {"q": "applicant", "state": "new"})["count"], 1
        )
        for i in range(5):
            self.d.submit(self.body, "ip")
        with self.assertRaises(ServiceError) as e:
            self.submit()
        self.assertEqual(e.exception.status, 429)

    def test_validation(self):
        for bad in [
            dict(challenge="bad"),
            dict(email="bad"),
            dict(name=" "),
            dict(email=""),
            dict(project="http://bad"),
            dict(project="x" * 601),
            dict(project=[]),
            dict(name="\x00"),
        ]:
            with self.assertRaises(ServiceError):
                self.d.submit(dict(self.body, **bad), "ip")
        self.assertEqual(self.d.overview(self.owner, {})["count"], 0)

    def test_approval_is_not_registration(self):
        rid = self.submit()
        for action in ("approved", "review", "invited", "approve"):
            with self.assertRaises(ServiceError):
                self.transition(action)
        with self.assertRaises(ServiceError):
            self.d.review(self.owner, dict(id=rid, action="notes", revision=0))
        self.verify()
        with self.assertRaises(ServiceError):
            self.transition("invited", campaign=self.campaign)
        with closing(self.s._connection()) as db:
            for table in ("promotional_credit_grants", "invitations", "deployments"):
                self.assertEqual(
                    db.execute("SELECT COUNT(*) FROM " + table).fetchone()[0], 0
                )
            self.assertFalse(
                db.execute(
                    "SELECT 1 FROM users WHERE email=?", (self.body["email"],)
                ).fetchone()
            )

    def test_mail_and_owner_selected_campaign(self):
        rid = self.submit()
        self.assertEqual(self.mail.process_due()["account_sent"], 1)
        self.verify()
        self.transition("approve")
        self.assertTrue(self.transition("approve")["already_processed"])
        self.assertEqual(self.mail.process_due()["account_sent"], 3)
        link = self.d.invitation(rid)
        with closing(self.s._connection()) as db:
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM promotional_credit_grants").fetchone()[
                    0
                ],
                0,
            )
            self.assertNotIn(
                link,
                str(
                    [
                        dict(r)
                        for r in db.execute("SELECT * FROM transactional_email_outbox")
                    ]
                ),
            )
        credentials = secrets.token_urlsafe(27) + "aA1!"
        payload = dict(
            display_name="Isolated fixture",
            password=credentials,
            confirm_password=credentials,
            invite_code=link,
            **self.f.legal_registration_fields(),
        )
        with self.assertRaises(ServiceError):
            self.s.register(dict(payload, email="wrong@example.test"))
        email = self.body["email"]
        with closing(self.s._connection()) as db:
            prior = [tuple(r) for r in db.execute("SELECT user_id,amount_units FROM real_credit_ledger ORDER BY id")]
        self.assertTrue(self.s.register(dict(payload, email=email))["pending_verification"])
        with self.assertRaises(ServiceError):
            self.s.register(dict(payload, email=email))
        self.assertEqual(self.d.overview(self.owner, {})["sources"][0]["redeemed"], 1)
        self.assertFalse(self.d.overview(self.owner, {})["budget"]["slots"])
        with closing(self.s._connection()) as db:
            user = db.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
            self.assertEqual(user["email_verified"], 0)
            token = self.d.activation_token(user["id"])
            queued = db.execute("SELECT variables_json FROM transactional_email_outbox WHERE user_id=? AND template='email_verification'", (user["id"],)).fetchone()
            self.assertFalse(token in queued[0])
            self.assertEqual(db.execute("SELECT COUNT(*) FROM promotional_credit_grants").fetchone()[0], 0)
            campaign_row = self.s.promotions.campaign_overview(db)["campaigns"][0]
            self.assertEqual(campaign_row["outstanding_promotional_exposure_usd"], 10)
            self.assertEqual(campaign_row["pending_activations"], 1)
        self.mail.process_due()
        messages = [m.get_body(preferencelist=("plain",)).get_content()
                    for m in self.mail._transport_override.messages if m["To"] == email]
        self.assertEqual(len(messages), 4)
        self.assertTrue(all("$10" in m for m in messages))
        self.assertTrue(any("30 days after activation" in m for m in messages))
        self.assertIn("#token=", messages[-1])
        self.transition("withdrawn")
        self.transition("delete")
        with self.d.transaction() as db:
            db.execute("UPDATE promotion_access_controls SET redemptions_enabled=0")
        with self.assertRaises(ServiceError):
            self.s.verify_email(dict(token=token))
        with self.d.transaction() as db:
            self.assertEqual(db.execute("SELECT email_verified FROM users WHERE id=?", (user["id"],)).fetchone()[0], 0)
            db.execute("UPDATE promotion_access_controls SET redemptions_enabled=1")
        self.assertEqual(self.s.verify_email(dict(token=token))["welcome_credit_usd"], 10)
        with self.assertRaises(ServiceError):
            self.s.verify_email(dict(token=token))
        with self.d.transaction() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM promotional_credit_grants").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM audit_events WHERE action='promotion.granted'").fetchone()[0], 1)
            self.assertEqual([tuple(r) for r in db.execute("SELECT entry_type, amount_units FROM promotional_credit_ledger")],
                             [("GRANT", 1_000_000_000)])
            self.assertEqual(self.s.promotions.consume_usage(
                db, user_id=user["id"], amount_units=100_000_000, snapshot_id="test",
                operation_key="test", now=self.s._now(), charge_kind="GPU_USAGE",
            ), 100_000_000)
            self.assertEqual(self.s.promotions.active_balance_units(db, user["id"]), 900_000_000)
            self.assertEqual([tuple(r) for r in db.execute("SELECT user_id,amount_units FROM real_credit_ledger ORDER BY id")], prior)
        self.assertFalse(self.d.overview(self.owner, {})["budget"]["slots"])

    def test_verified_request_notifies_only_the_owner_once_with_reply_to(self):
        self.body.update(name="Alex <Beta>", project="Keep these notes private")
        rid = self.submit()
        self.assertEqual(self.mail.process_due()["account_sent"], 1)
        self.assertEqual(self.mail._transport_override.messages[0]["To"], self.body["email"])
        self.submit()
        verify = self.d.links("early_verify", rid)["verify"]
        self.d.process_link({"action": "verify", "code": verify}, "ip")
        with self.assertRaises(ServiceError):
            self.d.process_link({"action": "verify", "code": verify}, "ip")
        with self.d.transaction() as db:
            owner = self.d.notification_owner(db)["email"]
            rows = db.execute("SELECT * FROM transactional_email_outbox WHERE deduplication_key LIKE 'early:%:owner'").fetchall()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["identity"], "contact")
            self.assertEqual(json.loads(rows[0]["variables_json"]), {"early_owner_request": rid})
            self.assertNotIn(self.body["email"], str(dict(rows[0])))
            self.assertEqual(db.execute("SELECT COUNT(*) FROM invitations").fetchone()[0], 0)
        self.assertEqual(self.mail.process_due()["account_sent"], 2)
        self.assertEqual(self.mail.process_due()["account_sent"], 0)
        alerts = [m for m in self.mail._transport_override.messages if m["To"] == owner]
        self.assertEqual(len(alerts), 1)
        msg = alerts[0]
        self.assertEqual(msg["Reply-To"], self.body["email"])
        self.assertFalse(msg["Cc"] or msg["Bcc"])
        plain = msg.get_body(preferencelist=("plain",)).get_content()
        self.assertIn(self.body["name"], plain)
        self.assertIn(self.body["email"], plain)
        self.assertIn("/admin?tab=early-access", plain)
        self.assertIn("Alex &lt;Beta&gt;", msg.get_body(preferencelist=("html",)).get_content())
        for value in (self.body["project"], verify, "#withdraw", "#invite", "#token"):
            self.assertNotIn(value, plain)

    def test_owner_delivery_rechecks_authorization_and_withdrawal(self):
        rid = self.submit()
        links = self.d.links("early_verify", rid)
        self.d.process_link({"action": "verify", "code": links["verify"]}, "ip")
        with self.d.transaction() as db:
            owner = self.d.notification_owner(db)["email"]
            db.execute("UPDATE founder_notification_settings SET enabled=0 WHERE id=1")
        self.assertIsNone(self.d.links("early_owner", rid, recipient=owner))
        with self.d.transaction() as db:
            db.execute("UPDATE founder_notification_settings SET enabled=1,recipient_email='other@example.test' WHERE id=1")
        self.assertIsNone(self.d.links("early_owner", rid, recipient=owner))
        self.assertIsNone(self.d.links("early_owner", rid, recipient="other@example.test"))
        with self.d.transaction() as db:
            db.execute("UPDATE founder_notification_settings SET recipient_email=? WHERE id=1", (owner,))
        self.assertIsNotNone(self.d.links("early_owner", rid, recipient=owner))
        self.d.process_link({"action": "withdraw", "code": links["withdraw"]}, "ip")
        self.assertIsNone(self.d.links("early_owner", rid, recipient=owner))
        self.assertEqual(self.mail.process_due()["account_sent"], 0)
        with self.d.transaction() as db:
            row = db.execute("SELECT * FROM transactional_email_outbox WHERE deduplication_key LIKE 'early:%:owner'").fetchone()
            self.assertEqual(row["status"], "CANCELLED")
            self.assertEqual(row["variables_json"], "{}")

    def test_owner_is_ineligible_and_never_approved(self):
        self.body["email"] = self.f.admin["email"]
        self.verify()
        self.assertEqual(self.row()["stage"], "existing")
        self.assertEqual(self.row()["account_role"], "admin")
        with self.assertRaises(ServiceError) as err:
            self.transition("approve")
        self.assertEqual(err.exception.code, "INELIGIBLE")
        self.assertEqual(self.d.overview(self.owner, {})["budget"]["slots"], 1)

    def test_retry_uses_the_same_secure_invitation_and_reservation(self):
        rid = self.verify()
        self.assertEqual(self.row()["stage"], "ready")
        self.mail.process_due()
        self.transition("approve")
        self.assertEqual(self.row()["stage"], "queued")
        self.assertEqual(self.d.overview(self.owner, {})["budget"]["remaining_usd"], 0)
        preview = self.transition("preview")
        self.assertNotIn("#invite=", preview["html"])
        self.assertNotIn("#withdraw=", preview["html"])
        self.assertEqual(preview["subject"], "Welcome to Coresome — Your first $10 are on us!")
        self.mail._transport_override.fail = True
        self.mail.process_due()
        self.assertEqual(self.row()["stage"], "failed")
        invite = self.d.invitation(rid)
        self.assertTrue(self.transition("copy")["link"].endswith("#invite=" + invite))
        self.assertTrue(self.d.invitation_details({"invite": invite}, "ip")["bound"])
        self.mail._transport_override.fail = False
        self.transition("resend")
        with self.assertRaises(ServiceError):
            self.transition("resend")
        self.assertEqual(self.mail.process_due()["account_sent"], 1)
        self.assertEqual(self.row()["stage"], "sent")
        message = self.mail._transport_override.messages[-1]
        self.assertEqual(message["Reply-To"], "support@coresome.eu")
        self.assertEqual(message["Subject"], preview["subject"])
        plain = message.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("Hi Test,", plain)
        self.assertIn("expires on", plain)
        self.assertIn("Paul Someșan", plain)
        self.assertTrue("#invite=" + invite in plain)
        with self.d.transaction() as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM invitations").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM promotional_credit_grants").fetchone()[0], 0)
            self.assertEqual(db.execute("SELECT COUNT(*) FROM audit_events WHERE action='early_access.approved'").fetchone()[0], 1)
        self.transition("revoke")
        self.assertEqual(self.row()["stage"], "revoked")
        self.assertEqual(self.d.overview(self.owner, {})["budget"]["slots"], 1)
        self.assertFalse(self.d.invitation_details({"invite": invite}, "ip")["bound"])
        for action in ("copy", "resend"):
            with self.assertRaises(ServiceError):
                self.transition(action)

    def test_expired_invitation_cannot_send_or_register(self):
        rid = self.verify()
        self.transition("approve")
        with patch.object(self.s, "_now", return_value=self.s._now() + 8 * 86400):
            self.assertEqual(self.row()["stage"], "expired")
            self.assertEqual(self.d.overview(self.owner, {})["budget"]["slots"], 1)
            self.assertFalse(self.d.invitation_details({"invite": self.d.invitation(rid)}, "ip")["bound"])
            self.assertIsNone(self.d.links("early_issued", rid))
            with self.assertRaises(ServiceError):
                self.transition("resend")
            with self.d.transaction() as db:
                from commercial.security import token_hash
                self.assertIsNone(self.s.promotions.invitation_for_redemption(
                    db, token_hash(self.d.invitation(rid)), email=self.body["email"], now=self.s._now()
                ))

    def test_resend_rotates_verification_without_enumeration(self):
        # The simulated 65-second cooldown must stay within one real
        # 15-minute quota bucket regardless of the test runner's clock.
        start = int(self.s._now() // 900) * 900 + 120
        self.enterContext(patch.object(self.s, "_now", return_value=start))
        with patch.object(self.s, "_now", return_value=start - 4):
            self.body.update(self.d.challenge("ip"))
        rid = self.submit()
        link = lambda: self.d.links("early_verify", rid)["verify"]
        first = link()
        resend = lambda address: self.d.resend_verification({"email": address}, "ip")
        self.assertEqual(resend(self.body["email"]), resend("unknown@example.test"))
        self.assertTrue(first == link())
        renewed = self.s._now() + 65
        with patch.object(self.s, "_now", return_value=renewed):
            self.assertEqual(resend(self.body["email"]), {"accepted": True})
            second = link()
            self.assertFalse(first == second)
            self.assertEqual(self.row()["expires_at"], renewed + 86400)
            with self.assertRaises(ServiceError):
                self.d.process_link({"action":"verify","code":first}, "ip")
        with patch.object(self.s, "_now", return_value=renewed + 86401):
            with self.assertRaises(ServiceError):
                self.d.process_link({"action":"verify","code":second}, "ip")
        with patch.object(self.s, "_now", return_value=renewed + 86399):
            self.d.process_link({"action":"verify","code":second}, "ip")
            self.assertEqual(self.row()["stage"], "ready")
        for _ in range(3):
            resend("unknown@example.test")
        with self.assertRaises(ServiceError) as limited:
            resend("unknown@example.test")
        self.assertEqual(limited.exception.status, 429)

    def test_resend_quota_rolls_over_at_bucket_boundary(self):
        boundary = (int(self.s._now() // 900) + 1) * 900
        for now in (boundary - 1, boundary):
            with patch.object(self.s, "_now", return_value=now):
                for _ in range(6):
                    self.assertEqual(self.d.resend_verification({"email": "absent@example.test"}, "ip"),
                                     {"accepted": True})
                with self.assertRaises(ServiceError) as limited:
                    self.d.resend_verification({"email": "absent@example.test"}, "ip")
                self.assertEqual(limited.exception.status, 429)

    def test_resend_outage_keeps_the_old_link_private_and_usable(self):
        rid = self.submit()
        link = self.d.links("early_verify", rid)["verify"]
        with patch.object(self.s, "_now", return_value=self.s._now() + 61), patch.dict(self.mail.config, enabled=False):
            for address in (self.body["email"], "absent@example.test"):
                self.assertEqual(self.d.resend_verification({"email": address}, "ip"), {"accepted": True})
        self.assertTrue(link == self.d.links("early_verify", rid)["verify"])
        self.assertEqual(self.row()["mail_status"], "QUEUED")
        self.d.process_link({"action": "verify", "code": link}, "ip")
        self.assertEqual(self.row()["stage"], "ready")

    def test_outage_and_expiry(self):
        self.submit()
        self.mail._transport_override.fail = True
        self.assertEqual(self.mail.process_due()["account_sent"], 0)
        self.assertEqual(self.row()["state"], "new")
        with patch.object(self.s, "_now", return_value=self.s._now() + 86410):
            self.d.cleanup()
        self.assertEqual(self.d.overview(self.owner, {})["count"], 0)

    def test_withdraw_revoke_and_delete(self):
        rid = self.verify()
        self.transition("approve")
        link = self.d.links("early_issued", rid)["withdraw"]
        self.d.process_link(dict(action="withdraw", code=link), "ip")
        self.assertIsNone(self.row()["email"])
        self.assertEqual(self.row()["notes"], "")
        self.assertIsNone(self.d.links("early_issued", rid))
        with self.assertRaises(ServiceError):
            self.transition("review")
        with closing(self.s._connection()) as db:
            self.assertTrue(
                db.execute("SELECT revoked_at FROM invitations").fetchone()[0]
            )
        self.transition("delete")
        self.assertEqual(self.d.overview(self.owner, {})["count"], 0)

    def test_boundaries(self):
        self.submit()
        with self.assertRaises(ServiceError):
            self.d.overview(self.f.customer_auth, {})
        with self.assertRaises(ServiceError):
            self.d.review(self.f.customer_auth, dict(action="delete"))
        with self.assertRaises(ServiceError):
            gallery.manage(self.d, self.f.customer_auth, dict(action="publish"))
        with self.assertRaises(ServiceError):
            self.d.event(dict(event="studio", consent=True), "ip")
        with self.d.transaction() as db:
            db.execute("DELETE FROM discovery_owner")
        with self.assertRaises(ServiceError):
            gallery.manage(self.d, self.owner)

    def test_editor_visibility_and_closed_media(self):
        draft = dict(gallery.FEATURES[0], slug="review-test", title="Unpublished study")

        def change(action, revision, **kw):
            return gallery.manage(
                self.d,
                self.owner,
                dict(slug=draft["slug"], action=action, revision=revision, **kw),
            )

        for bad in [
            dict(media="/workspace/test.mp4"),
            dict(src="private"),
            dict(product="https://invalid.test"),
            dict(title="<script>"),
            dict(prompt="recipient@example.test"),
        ]:
            with self.assertRaises(ServiceError):
                change("save", 0, project=dict(draft, **bad))
        change("save", 0, project=draft)
        with self.assertRaises(ServiceError):
            change("publish", 1)
        self.assertNotIn("review-test", json.dumps(gallery.public(self.d)))
        self.assertEqual(gallery.document(self.d, "/showcase/review-test", b"")[0], 404)
        change("publish", 1, rights_confirmed=True)
        change("save", 2, project=dict(draft, title="Private update"))
        self.assertEqual(gallery.public(self.d, "review-test")["title"], draft["title"])
        with self.assertRaises(ServiceError):
            change("publish", 2, rights_confirmed=True)
        self.assertIn(
            b"review-test", gallery.document(self.d, "/sitemap.xml", b"</urlset>")[1]
        )
        change("unpublish", 3)
        with self.assertRaises(ServiceError):
            gallery.public(self.d, "review-test")
        self.assertNotIn(
            b"review-test", gallery.document(self.d, "/sitemap.xml", b"</urlset>")[1]
        )

    def test_measurement_default_off_and_strict_opt_in(self):
        data = dict(event="cloud", channel="linkedin", consent=True)
        self.s.config["public_measurement"] = True
        for rejected in [
            dict(consent=False),
            dict(channel="person@example.test"),
            dict(url="private"),
        ]:
            with self.assertRaises(ServiceError):
                self.d.event(dict(data, **rejected), "ip")
        self.d.event(data, "ip")
        self.assertEqual(
            self.d.overview(self.owner, {})["events"],
            [{"event": "cloud", "channel": "linkedin", "hits": 1}],
        )

    def test_declined_and_unavailable_delivery(self):
        self.mail.config["enabled"] = False
        with self.assertRaises(ServiceError) as err:
            self.submit()
        self.assertEqual(err.exception.status, 503)
        self.assertEqual(self.d.overview(self.owner, {})["count"], 0)
        self.mail.config["enabled"] = True
        self.verify()
        self.transition("declined")
        with self.assertRaises(ServiceError):
            self.transition(
                "invited", campaign=self.campaign, authorize_campaign=True
            )
