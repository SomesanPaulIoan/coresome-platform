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
    mail = f.service.transactional_email
    mail.config.update(enabled=True, suppress_test_recipient_domains=False)
    mail._transport_override = CaptureTransport()
    mail._identity_smtp_config = lambda *a, **k: smtp()
    return d


def campaign(f):
    campaign = f.service.admin_create_promotion_campaign(
        f.admin_auth, {"name": "Early access qualification"}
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
        self.mail = self.s.transactional_email
        with patch.object(self.s, "_now", return_value=self.s._now() - 4):
            self.body = dict(
                name="Test Applicant",
                email="internal@example.test",
                profile="researcher",
                purpose="training",
                requirements="4 GPUs",
                source="linkedin",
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
        self.transition("review", notes="Qualified for review")
        self.transition("approved")
        return rid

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
            dict(profile="admin"),
            dict(project="http://bad"),
            dict(requirements="x" * 181),
            dict(purpose=[]),
            dict(name="\x00"),
        ]:
            with self.assertRaises(ServiceError):
                self.d.submit(dict(self.body, **bad), "ip")
        self.assertEqual(self.d.overview(self.owner, {})["count"], 0)

    def test_approval_is_not_registration(self):
        rid = self.submit()
        for action in ("approved", "review", "invited"):
            with self.assertRaises(ServiceError):
                self.transition(action)
        with self.assertRaises(ServiceError):
            self.d.review(self.owner, dict(id=rid, action="notes", revision=0))
        self.verify()
        with self.assertRaises(ServiceError):
            self.transition("invited", campaign=campaign(self.f))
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
        self.transition("invited", campaign=campaign(self.f), authorize_campaign=True)
        with self.assertRaises(ServiceError):
            self.transition("invited", authorize_campaign=True)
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
        self.assertTrue(
            self.s.register(dict(payload, email=self.body["email"]))["accepted"]
        )
        with self.assertRaises(ServiceError):
            self.s.register(dict(payload, email=self.body["email"]))
        self.assertEqual(self.d.overview(self.owner, {})["sources"][0]["redeemed"], 1)
        with closing(self.s._connection()) as db:
            self.assertEqual(
                db.execute(
                    "SELECT email_verified FROM users WHERE email=?",
                    (self.body["email"],),
                ).fetchone()[0],
                0,
            )
            self.assertEqual(
                db.execute("SELECT COUNT(*) FROM promotional_credit_grants").fetchone()[
                    0
                ],
                1,
            )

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
        self.transition("invited", campaign=campaign(self.f), authorize_campaign=True)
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
                "invited", campaign=campaign(self.f), authorize_campaign=True
            )
