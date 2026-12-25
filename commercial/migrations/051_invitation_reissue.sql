-- Permit a revoked promotional grant to remain in the append-only audit trail
-- while the same invitation can be reissued with one new active grant.

CREATE TABLE promotional_credit_grants_next (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE,
    invitation_hash TEXT NOT NULL,
    campaign_id TEXT NOT NULL,
    initial_units BIGINT NOT NULL CHECK (initial_units > 0),
    expires_at DOUBLE PRECISION NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    revoked_at DOUBLE PRECISION,
    revoked_by TEXT,
    revoke_reason TEXT
);

INSERT INTO promotional_credit_grants_next(
    id, user_id, invitation_hash, campaign_id, initial_units,
    expires_at, created_at, revoked_at, revoked_by, revoke_reason
)
SELECT
    id, user_id, invitation_hash, campaign_id, initial_units,
    expires_at, created_at, revoked_at, revoked_by, revoke_reason
FROM promotional_credit_grants;

DROP TABLE promotional_credit_grants;
ALTER TABLE promotional_credit_grants_next RENAME TO promotional_credit_grants;

CREATE INDEX idx_promotional_grants_campaign
ON promotional_credit_grants(campaign_id, created_at DESC);

CREATE INDEX idx_promotional_grants_expiry
ON promotional_credit_grants(expires_at, user_id);

CREATE UNIQUE INDEX uq_promotional_grant_active_invitation
ON promotional_credit_grants(invitation_hash)
WHERE revoked_at IS NULL;

CREATE TRIGGER promotional_credit_grants_no_delete
BEFORE DELETE ON promotional_credit_grants
BEGIN
    SELECT RAISE(ABORT, 'promotional credit grants are retained for audit');
END;

CREATE TRIGGER promotional_grant_campaign_terms_immutable
BEFORE UPDATE OF campaign_id, invitation_hash, initial_units
ON promotional_credit_grants
FOR EACH ROW
WHEN NEW.campaign_id IS NOT OLD.campaign_id
  OR NEW.invitation_hash IS NOT OLD.invitation_hash
  OR NEW.initial_units <> OLD.initial_units
BEGIN
    SELECT RAISE(ABORT, 'promotional grant terms are immutable');
END;

CREATE TRIGGER promotion_campaign_redemption_guard
BEFORE INSERT ON promotional_credit_grants
FOR EACH ROW
WHEN COALESCE(NEW.campaign_id, '') <> ''
BEGIN
    SELECT CASE
        WHEN NOT EXISTS (
            SELECT 1 FROM promotion_campaigns
            WHERE id = NEW.campaign_id
              AND enabled = 1
              AND archived_at IS NULL
        ) THEN RAISE(ABORT, 'campaign is not active')
    END;
    SELECT CASE
        WHEN COALESCE((
            SELECT redemptions_enabled FROM promotion_access_controls
            WHERE id = 1
        ), 0) <> 1 THEN RAISE(ABORT, 'invitation redemptions are suspended')
    END;
    SELECT CASE
        WHEN NEW.initial_units <> 1000000000
        THEN RAISE(ABORT, 'promotional grants must equal exactly USD 10.00')
    END;
    SELECT CASE
        WHEN (
            SELECT redemption_limit FROM promotion_campaigns
            WHERE id = NEW.campaign_id
        ) IS NOT NULL
        AND (
            SELECT count(*) FROM promotional_credit_grants
            WHERE campaign_id = NEW.campaign_id
        ) >= (
            SELECT redemption_limit FROM promotion_campaigns
            WHERE id = NEW.campaign_id
        ) THEN RAISE(ABORT, 'campaign redemption limit reached')
    END;
    SELECT CASE
        WHEN (
            SELECT face_value_limit_units FROM promotion_campaigns
            WHERE id = NEW.campaign_id
        ) IS NOT NULL
        AND (
            SELECT COALESCE(SUM(initial_units), 0)
            FROM promotional_credit_grants
            WHERE campaign_id = NEW.campaign_id
        ) + NEW.initial_units > (
            SELECT face_value_limit_units FROM promotion_campaigns
            WHERE id = NEW.campaign_id
        ) THEN RAISE(ABORT, 'campaign promotional face-value limit reached')
    END;
END;
