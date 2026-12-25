-- Allow contractual change notices in the transactional email outbox.
-- Preserve all queued, sent and failed rows while extending the template set.

ALTER TABLE transactional_email_outbox RENAME TO transactional_email_outbox_legal_v1;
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
        'contact_reply', 'conversation', 'invoice_delivery', 'legal_notice'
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
FROM transactional_email_outbox_legal_v1;

DROP TABLE transactional_email_outbox_legal_v1;

CREATE INDEX idx_transactional_email_outbox_due
ON transactional_email_outbox(status, next_attempt_at, created_at);
CREATE INDEX idx_transactional_email_outbox_user
ON transactional_email_outbox(user_id, created_at DESC);
CREATE INDEX idx_transactional_email_outbox_identity_due
ON transactional_email_outbox(identity, status, next_attempt_at, created_at);
