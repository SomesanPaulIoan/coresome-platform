-- Phase 7.1: durable original invoice PDF cache, transactional invoice
-- delivery controls, usage-aware balance notification state and private
-- threshold configuration.

ALTER TABLE invoice_records ADD COLUMN pdf_status TEXT NOT NULL DEFAULT 'PENDING';
ALTER TABLE invoice_records ADD COLUMN pdf_bytes BLOB;
ALTER TABLE invoice_records ADD COLUMN pdf_attempt_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE invoice_records ADD COLUMN pdf_next_attempt_at REAL;
ALTER TABLE invoice_records ADD COLUMN pdf_locked_until REAL;
ALTER TABLE invoice_records ADD COLUMN pdf_last_error TEXT;
ALTER TABLE invoice_records ADD COLUMN pdf_fetched_at REAL;

UPDATE invoice_records
SET pdf_status = 'PENDING',
    pdf_next_attempt_at = COALESCE(issued_at, updated_at),
    pdf_bytes = NULL
WHERE status IN ('ISSUED', 'CREDITED') AND external_number IS NOT NULL;

UPDATE invoice_records
SET pdf_status = 'NOT_APPLICABLE'
WHERE status NOT IN ('ISSUED', 'CREDITED');

CREATE INDEX idx_invoice_records_pdf_retry
ON invoice_records(pdf_status, pdf_next_attempt_at, pdf_locked_until);

CREATE TABLE invoice_delivery_controls (
    invoice_id TEXT PRIMARY KEY REFERENCES invoice_records(id) ON DELETE CASCADE,
    customer_last_requested_at REAL,
    customer_request_count INTEGER NOT NULL DEFAULT 0,
    admin_last_requested_at REAL,
    admin_request_count INTEGER NOT NULL DEFAULT 0,
    updated_at REAL NOT NULL
);

CREATE TABLE invoice_collections (
    id TEXT PRIMARY KEY,
    invoice_id TEXT NOT NULL UNIQUE REFERENCES invoice_records(id) ON DELETE CASCADE,
    provider TEXT NOT NULL DEFAULT 'smartbill',
    status TEXT NOT NULL DEFAULT 'PENDING',
    amount_minor INTEGER NOT NULL,
    currency TEXT NOT NULL,
    provider_reference TEXT,
    evidence_json TEXT NOT NULL DEFAULT '{}',
    attempt_count INTEGER NOT NULL DEFAULT 0,
    next_attempt_at REAL,
    locked_until REAL,
    last_error TEXT,
    recorded_at REAL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_invoice_collections_retry
ON invoice_collections(status, next_attempt_at, locked_until);

CREATE TABLE balance_notification_states (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    episode_id TEXT,
    episode_active INTEGER NOT NULL DEFAULT 0,
    current_level TEXT NOT NULL DEFAULT 'NONE',
    last_notified_level TEXT NOT NULL DEFAULT 'NONE',
    last_available_units INTEGER,
    suppress_above_units INTEGER,
    hourly_rate_units INTEGER NOT NULL DEFAULT 0,
    estimated_remaining_seconds INTEGER,
    active_usage INTEGER NOT NULL DEFAULT 0,
    episode_started_at REAL,
    last_notified_at REAL,
    last_evaluated_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE INDEX idx_balance_notification_states_level
ON balance_notification_states(current_level, updated_at DESC);

CREATE TABLE balance_notification_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    low_balance_threshold_units INTEGER NOT NULL DEFAULT 500000000
        CHECK (low_balance_threshold_units > 0),
    early_warning_seconds INTEGER NOT NULL DEFAULT 10800
        CHECK (early_warning_seconds > 0),
    critical_warning_seconds INTEGER NOT NULL DEFAULT 3600
        CHECK (critical_warning_seconds > 0 AND critical_warning_seconds <= early_warning_seconds),
    updated_by TEXT,
    updated_at REAL NOT NULL
);

INSERT OR IGNORE INTO balance_notification_settings(
    id, low_balance_threshold_units, early_warning_seconds,
    critical_warning_seconds, updated_by, updated_at
) VALUES (1, 500000000, 10800, 3600, NULL, strftime('%s','now'));

-- Invoice emails now use the transactional outbox. Keep existing audit rows
-- but prevent the retired queue from sending a second message.
UPDATE billing_notification_events
SET status = 'CANCELLED',
    last_error = 'superseded_by_transactional_invoice_delivery',
    locked_until = NULL,
    next_attempt_at = NULL,
    updated_at = strftime('%s','now')
WHERE kind = 'INVOICE_ISSUED'
  AND status IN ('PENDING_EMAIL_CREDENTIALS', 'QUEUED', 'FAILED');

-- SQLite cannot alter a CHECK constraint in place. Rebuild the outbox once
-- with the same columns and indexes, preserving every queued or sent row.
ALTER TABLE transactional_email_outbox RENAME TO transactional_email_outbox_phase7_0;
CREATE TABLE transactional_email_outbox (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    recipient_email TEXT NOT NULL,
    identity TEXT NOT NULL DEFAULT 'noreply' CHECK (
        identity IN ('alerts', 'billing', 'noreply', 'support', 'contact')
    ),
    template TEXT NOT NULL CHECK (template IN (
        'welcome', 'email_verification', 'password_reset',
        'password_changed', 'security_notification', 'login_notification',
        'deployment_confirmed', 'deployment_ready', 'deployment_failed',
        'deployment_stopped', 'deployment_started', 'deployment_restarted',
        'deployment_terminated', 'account_suspended', 'account_reactivated',
        'support_auto_reply', 'support_reply', 'contact_acknowledgement',
        'contact_reply', 'conversation', 'invoice_delivery'
    )),
    subject TEXT NOT NULL,
    variables_json TEXT NOT NULL,
    deduplication_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'PENDING_CREDENTIALS'
        CHECK (status IN ('PENDING_CREDENTIALS', 'QUEUED', 'SENDING', 'SENT', 'FAILED', 'DELIVERY_UNCERTAIN', 'CANCELLED')),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    next_attempt_at REAL,
    locked_until REAL,
    last_error TEXT,
    message_id TEXT,
    reply_to TEXT,
    in_reply_to TEXT,
    references_header TEXT,
    headers_json TEXT NOT NULL DEFAULT '{}',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    delivery_kind TEXT NOT NULL DEFAULT 'transactional',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    sent_at REAL
);

INSERT INTO transactional_email_outbox(
    id, user_id, recipient_email, identity, template, subject, variables_json,
    deduplication_key, status, attempt_count, next_attempt_at, locked_until,
    last_error, message_id, reply_to, in_reply_to, references_header,
    headers_json, attachments_json, delivery_kind, created_at, updated_at, sent_at
)
SELECT
    id, user_id, recipient_email, identity, template, subject, variables_json,
    deduplication_key, status, attempt_count, next_attempt_at, locked_until,
    last_error, message_id, reply_to, in_reply_to, references_header,
    headers_json, attachments_json, delivery_kind, created_at, updated_at, sent_at
FROM transactional_email_outbox_phase7_0;

DROP TABLE transactional_email_outbox_phase7_0;

CREATE INDEX idx_transactional_email_outbox_due
ON transactional_email_outbox(status, next_attempt_at, created_at);
CREATE INDEX idx_transactional_email_outbox_user
ON transactional_email_outbox(user_id, created_at DESC);
CREATE INDEX idx_transactional_email_outbox_identity_due
ON transactional_email_outbox(identity, status, next_attempt_at, created_at);
