-- Phase 7.1: durable original invoice PDF cache, transactional invoice
-- delivery controls, usage-aware balance notification state and private
-- threshold configuration.

ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS pdf_status TEXT NOT NULL DEFAULT 'PENDING';
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS pdf_bytes BYTEA;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS pdf_attempt_count BIGINT NOT NULL DEFAULT 0;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS pdf_next_attempt_at DOUBLE PRECISION;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS pdf_locked_until DOUBLE PRECISION;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS pdf_last_error TEXT;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS pdf_fetched_at DOUBLE PRECISION;

UPDATE invoice_records
SET pdf_status = 'PENDING',
    pdf_next_attempt_at = COALESCE(issued_at, updated_at),
    pdf_bytes = NULL
WHERE status IN ('ISSUED', 'CREDITED') AND external_number IS NOT NULL;

UPDATE invoice_records
SET pdf_status = 'NOT_APPLICABLE'
WHERE status NOT IN ('ISSUED', 'CREDITED');

CREATE INDEX IF NOT EXISTS idx_invoice_records_pdf_retry
ON invoice_records(pdf_status, pdf_next_attempt_at, pdf_locked_until);

CREATE TABLE IF NOT EXISTS invoice_delivery_controls (
    invoice_id TEXT PRIMARY KEY REFERENCES invoice_records(id) ON DELETE CASCADE,
    customer_last_requested_at DOUBLE PRECISION,
    customer_request_count BIGINT NOT NULL DEFAULT 0,
    admin_last_requested_at DOUBLE PRECISION,
    admin_request_count BIGINT NOT NULL DEFAULT 0,
    updated_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS invoice_collections (
    id TEXT PRIMARY KEY,
    invoice_id TEXT NOT NULL UNIQUE REFERENCES invoice_records(id) ON DELETE CASCADE,
    provider TEXT NOT NULL DEFAULT 'smartbill',
    status TEXT NOT NULL DEFAULT 'PENDING',
    amount_minor BIGINT NOT NULL,
    currency TEXT NOT NULL,
    provider_reference TEXT,
    evidence_json TEXT NOT NULL DEFAULT '{}',
    attempt_count BIGINT NOT NULL DEFAULT 0,
    next_attempt_at DOUBLE PRECISION,
    locked_until DOUBLE PRECISION,
    last_error TEXT,
    recorded_at DOUBLE PRECISION,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_invoice_collections_retry
ON invoice_collections(status, next_attempt_at, locked_until);

CREATE TABLE IF NOT EXISTS balance_notification_states (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    episode_id TEXT,
    episode_active BIGINT NOT NULL DEFAULT 0,
    current_level TEXT NOT NULL DEFAULT 'NONE',
    last_notified_level TEXT NOT NULL DEFAULT 'NONE',
    last_available_units BIGINT,
    suppress_above_units BIGINT,
    hourly_rate_units BIGINT NOT NULL DEFAULT 0,
    estimated_remaining_seconds BIGINT,
    active_usage BIGINT NOT NULL DEFAULT 0,
    episode_started_at DOUBLE PRECISION,
    last_notified_at DOUBLE PRECISION,
    last_evaluated_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_balance_notification_states_level
ON balance_notification_states(current_level, updated_at DESC);

CREATE TABLE IF NOT EXISTS balance_notification_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    low_balance_threshold_units BIGINT NOT NULL DEFAULT 500000000
        CHECK (low_balance_threshold_units > 0),
    early_warning_seconds BIGINT NOT NULL DEFAULT 10800
        CHECK (early_warning_seconds > 0),
    critical_warning_seconds BIGINT NOT NULL DEFAULT 3600
        CHECK (critical_warning_seconds > 0 AND critical_warning_seconds <= early_warning_seconds),
    updated_by TEXT,
    updated_at DOUBLE PRECISION NOT NULL
);

INSERT INTO balance_notification_settings(
    id, low_balance_threshold_units, early_warning_seconds,
    critical_warning_seconds, updated_by, updated_at
) VALUES (1, 500000000, 10800, 3600, NULL, EXTRACT(EPOCH FROM NOW()))
ON CONFLICT (id) DO NOTHING;

UPDATE billing_notification_events
SET status = 'CANCELLED',
    last_error = 'superseded_by_transactional_invoice_delivery',
    locked_until = NULL,
    next_attempt_at = NULL,
    updated_at = EXTRACT(EPOCH FROM NOW())
WHERE kind = 'INVOICE_ISSUED'
  AND status IN ('PENDING_EMAIL_CREDENTIALS', 'QUEUED', 'FAILED');

-- The transactional outbox gains the invoice delivery template. Existing
-- invoice emails use this template with a cached original PDF resolved only
-- when the durable worker performs SMTP delivery.
ALTER TABLE transactional_email_outbox DROP CONSTRAINT IF EXISTS transactional_email_outbox_template_check;
ALTER TABLE transactional_email_outbox ADD CONSTRAINT transactional_email_outbox_template_check
    CHECK (template IN (
        'welcome', 'email_verification', 'password_reset',
        'password_changed', 'security_notification', 'login_notification',
        'deployment_confirmed', 'deployment_ready', 'deployment_failed',
        'deployment_stopped', 'deployment_started', 'deployment_restarted',
        'deployment_terminated', 'account_suspended', 'account_reactivated',
        'support_auto_reply', 'support_reply', 'contact_acknowledgement',
        'contact_reply', 'conversation', 'invoice_delivery'
    ));

ALTER TABLE transactional_email_outbox DROP CONSTRAINT IF EXISTS "chk_9aa01fd0d2931933";
ALTER TABLE transactional_email_outbox DROP CONSTRAINT IF EXISTS transactional_email_outbox_status_check;
ALTER TABLE transactional_email_outbox ADD CONSTRAINT transactional_email_outbox_status_check
    CHECK (status IN (
        'PENDING_CREDENTIALS', 'QUEUED', 'SENDING', 'SENT', 'FAILED',
        'DELIVERY_UNCERTAIN', 'CANCELLED'
    ));
