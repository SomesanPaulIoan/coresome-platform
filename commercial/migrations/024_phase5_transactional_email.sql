-- Phase 5 transactional email outbox. Delivery remains disabled until the
-- owner supplies an official coresome.ai sender and SMTP credentials.

ALTER TABLE billing_notification_events ADD COLUMN attempt_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE billing_notification_events ADD COLUMN last_error TEXT;
ALTER TABLE billing_notification_events ADD COLUMN next_attempt_at REAL;
ALTER TABLE billing_notification_events ADD COLUMN message_id TEXT;
ALTER TABLE billing_notification_events ADD COLUMN updated_at REAL;
ALTER TABLE billing_notification_events ADD COLUMN locked_until REAL;

CREATE TABLE transactional_email_outbox (
    id TEXT PRIMARY KEY,
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    recipient_email TEXT NOT NULL,
    template TEXT NOT NULL CHECK (template IN (
        'welcome', 'email_verification', 'password_reset',
        'password_changed', 'security_notification'
    )),
    subject TEXT NOT NULL,
    variables_json TEXT NOT NULL,
    deduplication_key TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'PENDING_CREDENTIALS'
        CHECK (status IN ('PENDING_CREDENTIALS', 'QUEUED', 'SENDING', 'SENT', 'FAILED', 'CANCELLED')),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    next_attempt_at REAL,
    locked_until REAL,
    last_error TEXT,
    message_id TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    sent_at REAL
);

CREATE INDEX idx_transactional_email_outbox_due
ON transactional_email_outbox(status, next_attempt_at, created_at);
CREATE INDEX idx_transactional_email_outbox_user
ON transactional_email_outbox(user_id, created_at DESC);
