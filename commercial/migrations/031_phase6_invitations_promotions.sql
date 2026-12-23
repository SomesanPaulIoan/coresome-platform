-- Phase 6 invitations and promotional credits. Existing simulated balances are
-- untouched. Promotional credits use a separate append-only ledger and never
-- become transferable, withdrawable, or part of the paid USD ledger.

CREATE TABLE promotion_campaigns (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    enabled INTEGER NOT NULL DEFAULT 0 CHECK (enabled IN (0, 1)),
    credit_units BIGINT NOT NULL DEFAULT 1000000000 CHECK (credit_units > 0),
    invitation_expires_days BIGINT NOT NULL DEFAULT 14 CHECK (invitation_expires_days BETWEEN 1 AND 365),
    credit_expires_days BIGINT NOT NULL DEFAULT 60 CHECK (credit_expires_days BETWEEN 1 AND 730),
    created_by TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL,
    enabled_at DOUBLE PRECISION,
    archived_at DOUBLE PRECISION
);

CREATE INDEX idx_promotion_campaigns_created
ON promotion_campaigns(created_at DESC);

ALTER TABLE invitations ADD COLUMN campaign_id TEXT;
ALTER TABLE invitations ADD COLUMN batch_id TEXT;
ALTER TABLE invitations ADD COLUMN promo_credit_units BIGINT NOT NULL DEFAULT 0;
ALTER TABLE invitations ADD COLUMN promo_valid_days BIGINT NOT NULL DEFAULT 0;
ALTER TABLE invitations ADD COLUMN note TEXT NOT NULL DEFAULT '';
ALTER TABLE invitations ADD COLUMN revoked_at DOUBLE PRECISION;
ALTER TABLE invitations ADD COLUMN revoked_by TEXT;

CREATE INDEX idx_invitations_campaign
ON invitations(campaign_id, created_at DESC);
CREATE INDEX idx_invitations_batch
ON invitations(batch_id);

CREATE TABLE invitation_batches (
    id TEXT PRIMARY KEY,
    campaign_id TEXT NOT NULL,
    label TEXT NOT NULL,
    requested_count BIGINT NOT NULL CHECK (requested_count BETWEEN 1 AND 200),
    created_count BIGINT NOT NULL CHECK (created_count BETWEEN 1 AND 200),
    created_by TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}'
);

CREATE INDEX idx_invitation_batches_campaign
ON invitation_batches(campaign_id, created_at DESC);

CREATE TABLE promotional_credit_grants (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL UNIQUE,
    invitation_hash TEXT NOT NULL UNIQUE,
    campaign_id TEXT NOT NULL,
    initial_units BIGINT NOT NULL CHECK (initial_units > 0),
    expires_at DOUBLE PRECISION NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    revoked_at DOUBLE PRECISION,
    revoked_by TEXT,
    revoke_reason TEXT
);

CREATE INDEX idx_promotional_grants_campaign
ON promotional_credit_grants(campaign_id, created_at DESC);
CREATE INDEX idx_promotional_grants_expiry
ON promotional_credit_grants(expires_at, user_id);

CREATE TABLE promotional_credit_ledger (
    id TEXT PRIMARY KEY,
    grant_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    entry_type TEXT NOT NULL CHECK (entry_type IN (
        'GRANT', 'PROMO_USAGE', 'PROMO_USAGE_REVERSAL',
        'PROMO_EXPIRY', 'ADMIN_REVERSAL'
    )),
    amount_units BIGINT NOT NULL CHECK (amount_units != 0),
    balance_after_units BIGINT NOT NULL CHECK (balance_after_units >= 0),
    idempotency_key TEXT NOT NULL UNIQUE,
    reference_type TEXT,
    reference_id TEXT,
    description TEXT NOT NULL,
    metadata_json TEXT NOT NULL DEFAULT '{}',
    created_by TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL
);

CREATE INDEX idx_promotional_ledger_user
ON promotional_credit_ledger(user_id, created_at DESC);
CREATE INDEX idx_promotional_ledger_grant
ON promotional_credit_ledger(grant_id, created_at);
CREATE INDEX idx_promotional_ledger_reference
ON promotional_credit_ledger(reference_type, reference_id);

CREATE TRIGGER promotional_credit_ledger_no_update
BEFORE UPDATE ON promotional_credit_ledger
BEGIN
    SELECT RAISE(ABORT, 'promotional credit ledger is append-only');
END;

CREATE TRIGGER promotional_credit_ledger_no_delete
BEFORE DELETE ON promotional_credit_ledger
BEGIN
    SELECT RAISE(ABORT, 'promotional credit ledger is append-only');
END;

CREATE TRIGGER promotional_credit_grants_no_delete
BEFORE DELETE ON promotional_credit_grants
BEGIN
    SELECT RAISE(ABORT, 'promotional credit grants are retained for audit');
END;

CREATE TRIGGER promotion_campaigns_no_delete
BEFORE DELETE ON promotion_campaigns
BEGIN
    SELECT RAISE(ABORT, 'promotion campaigns are retained for audit');
END;
