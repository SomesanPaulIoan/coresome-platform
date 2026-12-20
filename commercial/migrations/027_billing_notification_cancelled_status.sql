-- Phase 5.1: allow undeliverable internal test-domain billing notices to be
-- cancelled explicitly instead of remaining permanently failed.

DROP INDEX IF EXISTS idx_billing_notification_user;
ALTER TABLE billing_notification_events
RENAME TO billing_notification_events_phase5_1_cancel;

CREATE TABLE billing_notification_events (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id),
    identity TEXT NOT NULL DEFAULT 'billing' CHECK (
        identity IN ('alerts', 'billing', 'noreply', 'support', 'contact')
    ),
    kind TEXT NOT NULL CHECK (kind IN (
        'LOW_BALANCE', 'BALANCE_EXHAUSTED', 'PAYMENT_CONFIRMED',
        'INVOICE_ISSUED', 'STORAGE_RETENTION_WARNING', 'REFUND_CONFIRMED',
        'PAYMENT_FAILED', 'CHARGEBACK_OPENED', 'CHARGEBACK_RESOLVED',
        'CREDIT_ADJUSTMENT'
    )),
    deduplication_key TEXT NOT NULL UNIQUE,
    payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'PENDING_EMAIL_CREDENTIALS'
        CHECK (status IN (
            'PENDING_EMAIL_CREDENTIALS', 'QUEUED', 'SENT', 'FAILED',
            'CANCELLED'
        )),
    attempt_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    next_attempt_at REAL,
    message_id TEXT,
    updated_at REAL,
    locked_until REAL,
    created_at REAL NOT NULL,
    sent_at REAL
);

INSERT INTO billing_notification_events(
    id, user_id, identity, kind, deduplication_key, payload_json, status,
    attempt_count, last_error, next_attempt_at, message_id, updated_at,
    locked_until, created_at, sent_at
)
SELECT
    id, user_id, identity, kind, deduplication_key, payload_json, status,
    attempt_count, last_error, next_attempt_at, message_id, updated_at,
    locked_until, created_at, sent_at
FROM billing_notification_events_phase5_1_cancel;

DROP TABLE billing_notification_events_phase5_1_cancel;

CREATE INDEX idx_billing_notification_user
ON billing_notification_events(user_id, created_at DESC);
