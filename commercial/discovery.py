"""Public enquiries live only in the commercial database. No compute or billing calls."""

from contextlib import closing, contextmanager
import hmac
import re
import secrets
from datetime import datetime, timezone

from .security import normalize_email, ValidationError, token_hash
from .promotions import FOUNDING_BETA_CAMPAIGN_ID, PromotionError
from .service import ServiceError

DAY = 86400
SOURCES = ("linkedin", "search", "referral", "other", "")
EVENTS = ("home", "studio", "cloud", "project", "video", "pricing")
REVIEWABLE = ("verified", "review", "approved")


def text(data, field, limit, required=False):
    value = data.get(field, "")
    if (
        not isinstance(value, str)
        or len(value) > limit
        or (required and not value.strip())
        or re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f\ud800-\udfff]", value)
    ):
        raise ServiceError(
            400, "INVALID_FIELD", f"Check {field} and use at most {limit} characters."
        )
    return value.strip()


def choice(data, field, options):
    value = data.get(field, "")
    if value not in options:
        raise ServiceError(400, "INVALID_OPTION", f"Choose a valid {field}.")
    return value


class Discovery:
    def __init__(self, service, material):
        self.app = service
        self.key = hmac.digest(
            material or secrets.token_bytes(32), b"coresome/early-access/v1", "sha256"
        )
        self.next_cleanup = 0

    @contextmanager
    def transaction(self):
        with closing(self.app._connection()) as db, self.app.database.transaction(db):
            yield db

    @property
    def lock(self):
        return " FOR UPDATE" if self.app.database.backend == "postgresql" else ""

    def owner(self, auth):
        actor = self.app._require_financial_admin(auth)
        with closing(self.app._connection()) as db:
            if not db.execute(
                """SELECT 1 FROM discovery_owner o JOIN users u ON u.id=o.user_id
                 WHERE u.id=? AND u.status='APPROVED' AND u.email_verified=1""",
                (actor["id"],),
            ).fetchone():
                raise ServiceError(
                    403,
                    "OWNER_REQUIRED",
                    "Only the approved owner can access this section.",
                )
        return actor["id"]

    def audit(self, db, action, rid, actor=None):
        self.app._audit(
            db,
            "early_access." + action,
            actor_user_id=actor,
            actor_role="admin" if actor else None,
            target_type="early_request",
            target_id=rid,
        )

    def limit(self, db, subject, maximum, seconds=900):
        now = self.app._now()
        bucket = token_hash(f"{int(now // seconds)}:{subject}")
        count = db.execute(
            """INSERT INTO discovery_limits(bucket,attempts,expires_at) VALUES (?,1,?)
            ON CONFLICT(bucket) DO UPDATE SET attempts=discovery_limits.attempts+1 RETURNING attempts""",
            (bucket, now + seconds),
        ).fetchone()[0]
        if count > maximum:
            raise ServiceError(
                429, "RATE_LIMITED", "Too many attempts. Please try again later."
            )

    def code(self, purpose, rid):
        return hmac.digest(self.key, (purpose + "/" + rid).encode(), "sha256").hex()

    def challenge(self, ip):
        stamp = str(int(self.app._now()))
        return {"challenge": stamp + "." + self.code("form", stamp + "/" + ip)}

    def deliver(self, db, rid, email, kind, *, retry=False):
        queued = self.app.transactional_email.queue_account_email(
            db,
            user_id=None,
            recipient_email=email,
            template="early_" + kind,
            variables={"request": rid},
            deduplication_key=f"early:{rid}:{kind}" + (":" + secrets.token_hex(16) if retry else ""),
            now=self.app._now(),
        )
        if not queued:
            raise ServiceError(
                503,
                "MAIL_UNAVAILABLE",
                "Email is unavailable. Try again later or contact support.",
            )

    @staticmethod
    def latest_mail(db, rid, kind, *, lock=""):
        return db.execute(
            """SELECT status,created_at,deduplication_key FROM transactional_email_outbox
               WHERE deduplication_key LIKE ? AND user_id IS NULL
               ORDER BY created_at DESC, deduplication_key DESC LIMIT 1""" + lock,
            (f"early:{rid}:{kind}%",),
        ).fetchone()

    def verification_signature(self, db, rid):
        mail = self.latest_mail(db, rid, "verify")
        key = mail["deduplication_key"] if mail else ""
        # Preserve outstanding original links. Each resend has a fresh random generation.
        return self.code("verify", key if key.startswith(f"early:{rid}:verify:") else rid)

    @staticmethod
    def cancel_mail(db, rid, kind):
        db.execute(
            """UPDATE transactional_email_outbox SET status='CANCELLED',variables_json='{}',
               next_attempt_at=NULL,locked_until=NULL WHERE user_id IS NULL
               AND deduplication_key LIKE ? AND status NOT IN ('SENT','CANCELLED')""",
            (f"early:{rid}:{kind}%",),
        )

    def resend_verification(self, body, ip):
        accepted = {"accepted": True}
        with self.transaction() as db:
            self.limit(db, "resend/" + ip, 6)
            self.limit(db, "all-resends", 120)
        try:
            email = normalize_email(body.get("email"))
        except ValidationError:
            return accepted
        # A transport outage must not reveal that the address is on the list
        # or invalidate the applicant's previous working link.
        try:
            self._replace_verification(email)
        except ServiceError as error:
            if error.code != "MAIL_UNAVAILABLE":
                raise
        return accepted

    def _replace_verification(self, email):
        now = self.app._now()
        with self.transaction() as db:
            row = db.execute(
                "SELECT * FROM early_requests WHERE email=? AND state='new' AND expires_at>?" + self.lock,
                (email, now),
            ).fetchone()
            if not row:
                return
            rid = row["id"]
            latest = self.latest_mail(db, rid, "verify", lock=self.lock)
            count = db.execute(
                "SELECT COUNT(*) FROM transactional_email_outbox WHERE deduplication_key LIKE ?",
                (f"early:{rid}:verify:%",),
            ).fetchone()[0]
            if count >= 3 or (latest and now - latest["created_at"] < 60):
                return
            self.cancel_mail(db, rid, "verify")
            self.deliver(db, rid, email, "verify", retry=True)
            db.execute("UPDATE early_requests SET expires_at=?,updated_at=?,revision=revision+1 WHERE id=?",
                       (now + DAY, now, rid))
            self.audit(db, "verification_resent", rid)

    def invitation_details(self, body, ip):
        # Possession of an unexpired, signed, email-bound invitation is required.
        with self.transaction() as db:
            self.limit(db, "invitation/" + ip, 30)
            code = text(body, "invite", 100)
            row = db.execute(
                """SELECT r.id,r.email,r.name FROM early_requests r
                   JOIN invitations i ON i.code_hash=r.invite_hash AND i.email=r.email
                   WHERE i.code_hash=? AND i.used_at IS NULL AND i.revoked_at IS NULL
                   AND r.state='invited' AND r.verified_at IS NOT NULL AND i.expires_at>?
                   AND r.expires_at>?""", (token_hash(code), self.app._now(), self.app._now()),
            ).fetchone()
            if not row or not hmac.compare_digest(self.invitation(row["id"]), code):
                return {"bound": False}
            return {"bound": True, "email": row["email"], "name": row["name"]}

    def activation_token(self, user_id):
        return self.code("welcome-account", user_id)

    def activation_link(self, user_id, recipient):
        token = self.activation_token(user_id)
        with closing(self.app._connection()) as db:
            valid = db.execute(
                """SELECT 1 FROM account_tokens t JOIN users u ON u.id=t.user_id
                   WHERE t.user_id=? AND u.email=? AND u.status='APPROVED' AND u.email_verified=0
                   AND t.purpose='verify_email' AND t.token_hash=? AND t.used_at IS NULL
                   AND t.expires_at>?""",
                (user_id, recipient, token_hash(token), self.app._now()),
            ).fetchone()
        return token if valid else None

    @staticmethod
    def notification_owner(db):
        # A configurable notification inbox alone cannot authorize lead access.
        return db.execute(
            """SELECT u.email FROM discovery_owner o JOIN users u ON u.id=o.user_id
               JOIN founder_notification_settings f ON f.id=1 AND lower(f.recipient_email)=lower(u.email)
               WHERE u.role='admin' AND u.status='APPROVED' AND u.email_verified=1
               AND u.mfa_enrolled_at IS NOT NULL AND f.enabled=1"""
        ).fetchone()

    def notify_owner(self, db, rid):
        owner = self.notification_owner(db)
        if owner and self.app.transactional_email.queue_account_email(
            db, user_id=None, recipient_email=owner["email"], identity="contact",
            template="conversation", variables={"early_owner_request": rid},
            deduplication_key=f"early:{rid}:owner", now=self.app._now(),
        ):
            self.audit(db, "owner_notification_queued", rid)

    def links(self, kind, rid, *, recipient=None, mail_key=None):
        # Resolve one-time fragments only at send time. No raw bearer in the durable outbox.
        with closing(self.app._connection()) as db:
            row = db.execute(
                "SELECT * FROM early_requests WHERE id=?", (rid,)
            ).fetchone()
            if (
                not row
                or row["expires_at"] <= self.app._now()
                or row["state"] in ("withdrawn", "declined")
            ):
                return None
            if kind == "early_verify" and row["verified_at"]:
                return None
            if kind == "early_owner":
                owner = self.notification_owner(db)
                if not owner or owner["email"] != recipient or not row["verified_at"]:
                    return None
                # Resolve contact details only in memory. Never include a bearer link
                # or project notes in mail the owner may quote in a personal reply.
                return {"display_name": " ".join(row["name"].split()),
                        "applicant_email": normalize_email(row["email"])}
            if mail_key and kind in ("early_verify", "early_issued"):
                latest = self.latest_mail(db, rid, kind.removeprefix("early_"))
                if not latest or latest["deduplication_key"] != mail_key:
                    return None
            signature = self.verification_signature(db, rid) if kind == "early_verify" else None
            if kind == "early_issued":
                invite = db.execute(
                    """SELECT promo_valid_days,expires_at FROM invitations WHERE code_hash=? AND email=?
                        AND revoked_at IS NULL AND used_at IS NULL AND expires_at>?""",
                    (row["invite_hash"], row["email"], self.app._now()),
                ).fetchone()
                if not invite or row["invite_hash"] != token_hash(self.invitation(rid)):
                    return None
        return {
            "verify": rid + "." + signature if signature else "",
            "first_name": row["name"].split()[0] if row["name"] else "",
            "invitation_expires": invite["expires_at"] if kind == "early_issued" else None,
            "withdraw": rid + "." + self.code("withdraw", rid),
            "invite": self.invitation(rid),
            "valid_days": int(invite[0]) if kind == "early_issued" else None,
        }

    def invitation(self, rid):
        return "cor_" + self.code("campaign", rid)

    def submit(self, body, ip):
        now = self.app._now()
        with self.transaction() as db:
            self.limit(db, "submit/" + ip, 8)
            self.limit(db, "all-requests", 180)
        accepted = {"accepted": True}
        if body.get("website"):
            return accepted
        challenge = text(body, "challenge", 100)
        stamp, _, sig = challenge.partition(".")
        if (
            not re.fullmatch("[0-9]{10}", stamp)
            or not re.fullmatch("[0-9a-f]{64}", sig)
            or not hmac.compare_digest(sig, self.code("form", stamp + "/" + ip))
            or not 1 <= now - int(stamp) <= 3600
        ):
            raise ServiceError(400, "FORM_EXPIRED", "Refresh the form and try again.")
        try:
            email = normalize_email(text(body, "email", 254, True))
        except ValidationError as error:
            raise ServiceError(
                400, "INVALID_EMAIL", "Enter a valid email address."
            ) from error
        name = text(body, "name", 80, True)
        project = text(body, "project", 600)
        if len(name) < 2 or re.search(r"https?://|www\.", name + " " + project, re.I):
            raise ServiceError(
                400, "INVALID_REQUEST",
                "Use at least two characters for your name and leave out links.",
            )
        rid = secrets.token_hex(16)
        with self.transaction() as db:
            # One immutable original per address. Never overwrite another person's request.
            created = db.execute(
                """INSERT INTO early_requests(id,email,name,company,purpose,profile,
                requirements,project,source,state,created_at,updated_at,expires_at)
                VALUES (?,?,?,'','','','',?,'','new',?,?,?) ON CONFLICT(email) DO NOTHING""",
                (
                    rid,
                    email,
                    name,
                    project,
                    now,
                    now,
                    now + DAY,
                ),
            )
            if not created.rowcount:
                db.execute(
                    "UPDATE early_requests SET duplicate_count=duplicate_count+1 WHERE email=?",
                    (email,),
                )
                return accepted
            self.deliver(db, rid, email, "verify")
            self.audit(db, "submitted", rid)
        return accepted

    def process_link(self, body, ip):
        with self.transaction() as db:
            self.limit(db, "link/" + ip, 20)
        action = choice(body, "action", ("verify", "withdraw"))
        rid, _, sig = text(body, "code", 100).partition(".")
        now = self.app._now()
        invalid = ServiceError(
            410, "INVALID_LINK", "This link has expired or was already used."
        )
        if (
            not re.fullmatch("[a-f0-9]{32}", rid)
            or not re.fullmatch("[a-f0-9]{64}", sig)
        ):
            raise invalid
        with self.transaction() as db:
            row = db.execute(
                "SELECT * FROM early_requests WHERE id=?" + self.lock, (rid,)
            ).fetchone()
            if not row or now >= row["expires_at"] or row["state"] == "withdrawn":
                raise invalid
            expected = self.verification_signature(db, rid) if action == "verify" else self.code(action, rid)
            if not hmac.compare_digest(sig, expected):
                raise invalid
            if action == "verify":
                if row["state"] != "new":
                    raise invalid
                db.execute(
                    """UPDATE early_requests SET state='verified',verified_at=?,updated_at=?,
                        revision=revision+1,expires_at=? WHERE id=?""",
                    (now, now, now + 90 * DAY, rid),
                )
                self.deliver(db, rid, row["email"], "confirmed")
                self.notify_owner(db, rid)
                self.audit(db, "verified", rid)
            else:
                self.purge(db, row, "withdrawn")
        return {"success": True}

    def purge(self, db, row, action, actor=None):
        rid = row["id"]
        now = self.app._now()
        if row["invite_hash"]:
            db.execute(
                """UPDATE invitations SET revoked_at=? WHERE code_hash=? AND
                revoked_at IS NULL AND used_at IS NULL""",
                (now, row["invite_hash"]),
            )
        # Redact our correspondence only. Independent account, finance and campaign records remain intact.
        for kind in ("verify", "confirmed", "approved", "issued", "owner"):
            db.execute(
                """UPDATE transactional_email_outbox SET recipient_email='removed@invalid.invalid',
                variables_json='{}',last_error=NULL,next_attempt_at=NULL,
                status=CASE WHEN status='SENT' THEN status ELSE 'CANCELLED' END
                WHERE deduplication_key LIKE ? AND user_id IS NULL""",
                (f"early:{rid}:{kind}%",),
            )
        if action == "withdrawn":
            db.execute(
                """UPDATE early_requests SET state='withdrawn',revision=revision+1,email=NULL,
                name='',company='',project='',notes='',requirements='',source='',profile='',purpose='',
                invite_hash=NULL,updated_at=?,expires_at=? WHERE id=?""",
                (now, now + 7 * DAY, rid),
            )
        else:
            db.execute("DELETE FROM early_requests WHERE id=?", (rid,))
        self.audit(db, action, rid, actor)

    def cleanup(self):
        now = self.app._now()
        if now < self.next_cleanup:
            return
        with self.transaction() as db:
            for row in db.execute(
                "SELECT * FROM early_requests WHERE expires_at<=? ORDER BY expires_at LIMIT 50"
                + self.lock,
                (now,),
            ).fetchall():
                self.purge(db, row, "expired")
            db.execute("DELETE FROM discovery_limits WHERE expires_at<=?", (now,))
            db.execute(
                "DELETE FROM public_event_totals WHERE day<?",
                (self.day(now - 30 * DAY),),
            )
        self.next_cleanup = now + 300

    def budget(self, db):
        campaign = db.execute("SELECT * FROM promotion_campaigns WHERE id=?",
                              (FOUNDING_BETA_CAMPAIGN_ID,)).fetchone()
        return self.app.promotions.welcome_budget(db, campaign, self.app._now())

    def invitation_action(self, db, row, action, actor, now):
        from .transactional_email import render_template
        rid = row["id"]
        invite = db.execute("SELECT * FROM invitations WHERE code_hash=?" + self.lock,
                            (row["invite_hash"],)).fetchone()
        if action == "preview":
            rendered = render_template("early_issued", {
                "preview": True, "first_name": row["name"].split()[0],
                "invitation_expires": invite["expires_at"] if invite else None,
                "valid_days": invite["promo_valid_days"] if invite else None,
            }, base_url=self.app.promotions.public_origin)
            return {"subject": rendered.subject, "html": rendered.html}
        if (row["state"] != "invited" or not invite or invite["email"] != row["email"]
                or invite["used_at"] or invite["revoked_at"] or invite["expires_at"] <= now
                or token_hash(self.invitation(rid)) != row["invite_hash"]):
            raise ServiceError(409, "INACTIVE", "This invitation is no longer available.")
        if action == "revoke":
            self.app.promotions.revoke_invitation(db, actor, row["invite_hash"], now=now)
            self.cancel_mail(db, rid, "issued")
        else:
            if db.execute("SELECT 1 FROM users WHERE email=?", (row["email"],)).fetchone():
                raise ServiceError(409, "INELIGIBLE", "An account already uses this address.")
            if not db.execute("""SELECT 1 FROM promotion_campaigns c, promotion_access_controls a
                    WHERE c.id=? AND c.enabled=1 AND c.archived_at IS NULL AND a.id=1
                    AND a.redemptions_enabled=1""", (invite["campaign_id"],)).fetchone():
                raise ServiceError(409, "SUSPENDED", "Invitation redemptions are paused.")
            if action == "copy":
                self.audit(db, "invitation_link_accessed", rid, actor)
                return {"link": self.app.promotions._share_url(self.invitation(rid))}
            last = self.latest_mail(db, rid, "issued", lock=self.lock)
            if last and (last["status"] in ("QUEUED", "SENDING", "PENDING_CREDENTIALS")
                         or (last["status"] == "SENT" and now - last["created_at"] < 60)):
                raise ServiceError(409, "IN_PROGRESS", "Already queued or recently sent. Refresh in a minute.")
            self.limit(db, "resend-invitation/" + rid, 5, 3600)
            self.cancel_mail(db, rid, "issued")
            self.deliver(db, rid, row["email"], "issued", retry=True)
        db.execute("UPDATE early_requests SET revision=revision+1,updated_at=? WHERE id=?", (now, rid))
        self.audit(db, "invitation_" + action, rid, actor)
        return {"success": True}

    def review(self, auth, body):
        actor = self.owner(auth)
        rid, action = text(body, "id", 32, True), text(body, "action", 16, True)
        now = self.app._now()
        with self.transaction() as db:
            row = db.execute(
                "SELECT * FROM early_requests WHERE id=?" + self.lock, (rid,)
            ).fetchone()
            if not row:
                raise ServiceError(404, "NOT_FOUND", "Request not found.")
            if action == "approve" and row["state"] == "invited" and row["invite_hash"]:
                return {"success": True, "already_processed": True}
            if row["revision"] != body.get("revision") or (row["expires_at"] <= now and action != "delete"):
                raise ServiceError(
                    409, "STALE", "Refresh before reviewing this request."
                )
            if action in ("withdrawn", "delete") and (
                action == "delete" or row["state"] != "withdrawn"
            ):
                self.purge(db, row, action, actor)
                return {"success": True}
            state = row["state"]
            if action in ("preview", "copy", "revoke", "resend") and state != "withdrawn":
                return self.invitation_action(db, row, action, actor, now)
            if state == "withdrawn" or not (
                action == "notes" or (state in REVIEWABLE and action in ("approve", "declined"))
            ):
                raise ServiceError(409, "INVALID_TRANSITION", "This review action is unavailable.")
            notes = text(body, "notes", 1000) if action == "notes" else row["notes"]
            expiry = row["expires_at"]
            invite = row["invite_hash"]
            if action == "declined":
                expiry = min(expiry, now + 14 * DAY)
            elif action == "approve":
                if not row["verified_at"] or db.execute(
                    "SELECT 1 FROM users WHERE email=?", (row["email"],)
                ).fetchone():
                    raise ServiceError(
                        409, "INELIGIBLE", "A verified request from a new customer is required."
                    )
                if expiry < now + 7 * DAY:
                    raise ServiceError(
                        409,
                        "TOO_LATE",
                        "The review window ends before the invitation would expire.",
                    )
                campaign = FOUNDING_BETA_CAMPAIGN_ID
                self.audit(db, "approved", rid, actor)
                action = "invited"
                if db.execute(
                    """SELECT 1 FROM invitations WHERE email=? AND expires_at>?
                        AND used_at IS NULL AND revoked_at IS NULL""",
                    (row["email"], now),
                ).fetchone():
                    raise ServiceError(
                        409, "INVITE_EXISTS", "An invitation is already pending."
                    )
                if not db.execute(
                    "SELECT 1 FROM promotion_access_controls WHERE id=1 AND redemptions_enabled=1"
                ).fetchone():
                    raise ServiceError(409, "SUSPENDED", "Redemptions are suspended.")
                try:
                    batch = self.app.promotions.issue_batch(
                        db,
                        actor,
                        {
                            "campaign_id": campaign,
                            "emails": [row["email"]],
                            "label": "Early access review",
                            "invitation_expires_days": 7,
                        },
                        now=now,
                        delivery_code=self.invitation(rid),
                    )
                except PromotionError as error:
                    self.app._raise_promotion(error)
                invite = batch["invitations"][0]["invitation_id"]
                self.cancel_mail(db, rid, "approved")
                self.deliver(db, rid, row["email"], "issued")
                self.app._audit(
                    db,
                    "admin.promotion_batch_created",
                    actor_user_id=actor,
                    actor_role="admin",
                    target_type="invitation_batch",
                    target_id=batch["batch_id"],
                    detail={
                        "campaign_id": campaign,
                        "count": 1,
                        "source": "early_access",
                    },
                )
            db.execute(
                """UPDATE early_requests SET state=?,notes=?,updated_at=?,revision=revision+1,
                invite_hash=?,expires_at=? WHERE id=?""",
                (
                    state if action == "notes" else action,
                    notes,
                    now,
                    invite,
                    expiry,
                    rid,
                ),
            )
            self.audit(db, action, rid, actor)
        return {"success": True}

    @staticmethod
    def day(now):
        return datetime.fromtimestamp(now, timezone.utc).date().isoformat()

    def event(self, body, ip):
        if (
            self.app.config.get("public_measurement") is not True
            or body.get("consent") is not True
            or set(body) != {"event", "channel", "consent"}
        ):
            raise ServiceError(404, "NOT_FOUND", "Measurement is disabled.")
        event, channel = choice(body, "event", EVENTS), choice(body, "channel", SOURCES)
        with self.transaction() as db:
            self.limit(db, "count/" + ip, 120)
            db.execute(
                """INSERT INTO public_event_totals(day,event,channel,hits) VALUES (?,?,?,1)
                ON CONFLICT(day,event,channel) DO UPDATE SET hits=public_event_totals.hits+1""",
                (self.day(self.app._now()), event, channel),
            )
        return {"counted": True}

    def overview(self, auth, query):
        self.owner(auth)
        term = text(query, "q", 100).lower()
        state = choice(query, "state", (
            "", "new", "ready", "queued", "sent", "failed", "registered", "activated",
            "redeemed", "existing", "declined", "withdrawn", "expired", "revoked",
        ))
        offset = query.get("offset", "0")
        if not re.fullmatch("[0-9]{1,6}", offset):
            raise ServiceError(400, "INVALID_OFFSET", "Invalid page.")
        # Classify before paging so counts, filters and new-request priority agree.
        view = """WITH applications AS (
           SELECT r.id,r.name,r.email,r.company,r.purpose,r.profile,r.requirements,
              r.project,r.source,r.state,r.notes,r.created_at,r.updated_at,r.verified_at,r.revision,
              r.duplicate_count,r.expires_at,i.used_at,i.revoked_at,i.expires_at AS invitation_expires,
              u.id AS account_id,u.role AS account_role,u.status AS account_status,
              u.email_verified AS account_verified,g.created_at AS granted_at,g.revoked_at AS grant_revoked,
              (SELECT status FROM transactional_email_outbox WHERE deduplication_key LIKE
                 'early:' || r.id || ':' || CASE r.state WHEN 'invited' THEN 'issued' WHEN 'approved'
                 THEN 'approved' WHEN 'new' THEN 'verify' ELSE 'confirmed' END || ?
                 ORDER BY created_at DESC,deduplication_key DESC LIMIT 1) AS mail_status,
              EXISTS(SELECT 1 FROM invitations other WHERE other.email=r.email
                     AND other.used_at IS NULL AND other.revoked_at IS NULL AND other.expires_at>?
                     AND r.invite_hash IS NULL) AS has_other_invite
           FROM early_requests r LEFT JOIN invitations i ON i.code_hash=r.invite_hash
           LEFT JOIN users u ON u.email=r.email
           LEFT JOIN promotional_credit_grants g ON g.user_id=u.id AND g.invitation_hash=i.code_hash
           AND i.used_by=u.id
        ), classified AS (
           SELECT *,CASE
             WHEN state IN ('declined','withdrawn') THEN state
             WHEN used_at IS NOT NULL AND granted_at IS NOT NULL AND grant_revoked IS NULL THEN 'redeemed'
             WHEN used_at IS NOT NULL AND account_verified=1 THEN 'activated'
             WHEN used_at IS NOT NULL THEN 'registered'
             WHEN revoked_at IS NOT NULL THEN 'revoked'
             WHEN expires_at<=? OR invitation_expires<=? THEN 'expired'
             WHEN account_id IS NOT NULL OR has_other_invite THEN 'existing'
             WHEN state='new' THEN 'new'
             WHEN state!='invited' THEN 'ready'
             WHEN mail_status='SENT' THEN 'sent'
             WHEN mail_status IN ('FAILED','DELIVERY_UNCERTAIN','CANCELLED','PENDING_CREDENTIALS') THEN 'failed'
             ELSE 'queued' END AS stage
           FROM applications
        ) """
        now = self.app._now()
        with closing(self.app._connection()) as db:
            scope = ['%', now, now, now]
            params = scope + ["%" + term + "%"] * 3 + [state, state]
            where = """WHERE (lower(name) LIKE ? OR lower(company) LIKE ? OR email LIKE ?)
                    AND (?='' OR stage=?)"""
            rows = db.execute(
                view + "SELECT * FROM classified " + where
                + " ORDER BY CASE stage WHEN 'ready' THEN 0 WHEN 'failed' THEN 1 ELSE 2 END,"
                  " created_at DESC,id LIMIT 50 OFFSET ?",
                (*params, int(offset)),
            ).fetchall()
            return dict(
                requests=[dict(r) for r in rows],
                count=db.execute(view + "SELECT COUNT(*) FROM classified " + where, params).fetchone()[0],
                budget=self.budget(db),
                totals={r[0]:r[1] for r in db.execute(
                    view+"SELECT stage,COUNT(*) FROM classified GROUP BY stage",scope
                ).fetchall()},
                sources=[
                    dict(r)
                    for r in db.execute("""SELECT r.source,COUNT(*) AS requests,COUNT(r.verified_at)
                     AS verified,COUNT(r.invite_hash) AS invitations,COUNT(i.used_at) AS redeemed
                     FROM early_requests r LEFT JOIN invitations i ON r.invite_hash=i.code_hash
                     WHERE r.state!='withdrawn' GROUP BY r.source ORDER BY r.source""").fetchall()
                ],
                measurement=self.app.config.get("public_measurement") is True,
                events=[
                    dict(r)
                    for r in db.execute("""SELECT channel,event,SUM(hits) AS hits
                    FROM public_event_totals GROUP BY channel,event ORDER BY event,channel""").fetchall()
                ],
            )
