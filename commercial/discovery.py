"""Public enquiries live only in the commercial database. No compute or billing calls."""

from contextlib import closing, contextmanager
import hmac
import re
import secrets
from datetime import datetime, timezone

from .security import normalize_email, ValidationError, token_hash
from .promotions import PromotionError
from .service import ServiceError

DAY = 86400
SOURCES = ("linkedin", "search", "referral", "other", "")
EVENTS = ("home", "studio", "cloud", "project", "video", "pricing")
TRANSITIONS = {
    "verified": ("review", "declined"),
    "review": ("approved", "declined"),
    "approved": ("invited", "declined"),
}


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

    def deliver(self, db, rid, email, kind):
        queued = self.app.transactional_email.queue_account_email(
            db,
            user_id=None,
            recipient_email=email,
            template="early_" + kind,
            variables={"request": rid},
            deduplication_key=f"early:{rid}:{kind}",
            now=self.app._now(),
        )
        if not queued:
            raise ServiceError(
                503,
                "MAIL_UNAVAILABLE",
                "Email is unavailable. Try again later or contact support.",
            )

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

    def links(self, kind, rid, *, recipient=None):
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
            if kind == "early_issued":
                invite = db.execute(
                    """SELECT promo_valid_days FROM invitations WHERE code_hash=? AND email=?
                        AND revoked_at IS NULL AND used_at IS NULL AND expires_at>?""",
                    (row["invite_hash"], row["email"], self.app._now()),
                ).fetchone()
                if not invite or row["invite_hash"] != token_hash(self.invitation(rid)):
                    return None
        return {
            "verify": rid + "." + self.code("verify", rid),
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
            or not hmac.compare_digest(sig, self.code(action, rid))
        ):
            raise invalid
        with self.transaction() as db:
            row = db.execute(
                "SELECT * FROM early_requests WHERE id=?" + self.lock, (rid,)
            ).fetchone()
            if not row or now >= row["expires_at"] or row["state"] == "withdrawn":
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
                WHERE deduplication_key=? AND user_id IS NULL""",
                (f"early:{rid}:{kind}",),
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

    def welcome_campaigns(self, db):
        campaigns = []
        for campaign in db.execute(
            "SELECT * FROM promotion_campaigns WHERE enabled=1 AND archived_at IS NULL ORDER BY name"
        ).fetchall():
            slots = self.app.promotions.welcome_slots(db, campaign, self.app._now())
            if slots:
                campaigns.append(dict(id=campaign["id"], name=campaign["name"], slots=slots))
        return campaigns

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
            if row["revision"] != body.get("revision") or row["expires_at"] <= now:
                raise ServiceError(
                    409, "STALE", "Refresh before reviewing this request."
                )
            if action in ("withdrawn", "delete") and (
                action == "delete" or row["state"] != "withdrawn"
            ):
                self.purge(db, row, action, actor)
                return {"success": True}
            state = row["state"]
            notes = text(body, "notes", 1000) if "notes" in body else row["notes"]
            if (
                action != "notes" and action not in TRANSITIONS.get(state, ())
            ) or state == "withdrawn":
                raise ServiceError(
                    409, "INVALID_TRANSITION", "This review action is unavailable."
                )
            expiry = row["expires_at"]
            invite = row["invite_hash"]
            if action in ("approved", "invited"):
                if not row["verified_at"] or db.execute(
                    "SELECT 1 FROM users WHERE email=?", (row["email"],)
                ).fetchone():
                    raise ServiceError(
                        409, "INELIGIBLE", "A verified request from a new customer is required."
                    )
            if action == "approved":
                if not self.welcome_campaigns(db):
                    raise ServiceError(
                        409, "WELCOME_UNAVAILABLE", "Configure an active, funded campaign before approval."
                    )
                self.deliver(db, rid, row["email"], "approved")
            if action == "declined":
                expiry = min(expiry, now + 14 * DAY)
            if action == "invited":
                if expiry < now + 7 * DAY:
                    raise ServiceError(
                        409,
                        "TOO_LATE",
                        "The review window ends before the invitation would expire.",
                    )
                campaign = text(body, "campaign", 100, True)
                if body.get("authorize_campaign") is not True:
                    raise ServiceError(
                        409, "CONFIRM_TERMS", "Authorize the campaign terms separately."
                    )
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
        state = choice(
            query,
            "state",
            (
                "",
                "new",
                "verified",
                "review",
                "approved",
                "invited",
                "declined",
                "withdrawn",
            ),
        )
        offset = query.get("offset", "0")
        if not re.fullmatch("[0-9]{1,6}", offset):
            raise ServiceError(400, "INVALID_OFFSET", "Invalid page.")
        with closing(self.app._connection()) as db:
            params = ["%" + term + "%"] * 3 + [state, state]
            where = """WHERE (lower(r.name) LIKE ? OR lower(r.company) LIKE ? OR r.email LIKE ?)
                    AND (?='' OR r.state=?)"""
            rows = db.execute(
                """SELECT r.id,r.name,r.email,r.company,r.purpose,r.profile,r.requirements,
              r.project,r.source,r.state,r.notes,r.created_at,r.updated_at,r.verified_at,r.revision,r.duplicate_count,
              i.used_at,i.revoked_at,i.expires_at AS invitation_expires,
              (SELECT status FROM transactional_email_outbox WHERE deduplication_key=
                 'early:' || r.id || ':' || CASE r.state WHEN 'invited' THEN 'issued' WHEN 'approved'
                 THEN 'approved' WHEN 'new' THEN 'verify' ELSE 'confirmed' END) AS mail_status
              FROM early_requests r LEFT JOIN invitations i ON i.code_hash=r.invite_hash """
                + where
                + " ORDER BY r.created_at DESC,r.id LIMIT 50 OFFSET ?",
                (*params, int(offset)),
            ).fetchall()
            return dict(
                requests=[dict(r) for r in rows],
                count=db.execute(
                    "SELECT COUNT(*) FROM early_requests r " + where, params
                ).fetchone()[0],
                campaigns=self.welcome_campaigns(db),
                totals={
                    r[0]: r[1]
                    for r in db.execute(
                        "SELECT state,COUNT(*) FROM early_requests GROUP BY state"
                    ).fetchall()
                },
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
