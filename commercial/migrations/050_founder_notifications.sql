-- Founder business-activity notifications. Events are retained separately from
-- customer billing notifications and SMTP delivery uses the existing durable
-- transactional_email_outbox with identity alerts@coresome.eu.

CREATE TABLE founder_notification_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
    recipient_email TEXT NOT NULL DEFAULT 'paul.somesan02@gmail.com',
    categories_json TEXT NOT NULL DEFAULT '{}',
    digest_enabled INTEGER NOT NULL DEFAULT 1 CHECK (digest_enabled IN (0, 1)),
    digest_time TEXT NOT NULL DEFAULT '09:00',
    digest_timezone TEXT NOT NULL DEFAULT 'Europe/Bucharest',
    updated_by TEXT,
    updated_at DOUBLE PRECISION,
    version BIGINT NOT NULL DEFAULT 1
);

INSERT INTO founder_notification_settings(
    id, enabled, recipient_email, categories_json,
    digest_enabled, digest_time, digest_timezone,
    updated_by, updated_at, version
) VALUES (
    1, 1, 'paul.somesan02@gmail.com', '{}',
    1, '09:00', 'Europe/Bucharest', NULL, NULL, 1
);

CREATE TABLE founder_notification_events (
    id TEXT PRIMARY KEY,
    event_key TEXT NOT NULL UNIQUE,
    event_type TEXT NOT NULL,
    category TEXT NOT NULL,
    customer_user_id TEXT,
    recipient_email TEXT NOT NULL,
    occurred_at DOUBLE PRECISION NOT NULL,
    subject TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    delivery_mode TEXT NOT NULL
        CHECK (delivery_mode IN ('IMMEDIATE', 'DIGEST', 'NONE')),
    status TEXT NOT NULL
        CHECK (status IN (
            'PENDING', 'DIGEST_PENDING', 'DIGESTED', 'QUEUED',
            'PENDING_CREDENTIALS', 'SENT', 'FAILED', 'FAILED_PERMANENT',
            'FAILED_UNCERTAIN', 'CANCELLED', 'SUPPRESSED'
        )),
    failure_class TEXT NOT NULL DEFAULT 'NONE'
        CHECK (failure_class IN ('NONE', 'TRANSIENT', 'PERMANENT', 'UNCERTAIN')),
    outbox_id TEXT,
    digest_event_id TEXT,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    next_attempt_at DOUBLE PRECISION,
    message_id TEXT,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL,
    sent_at DOUBLE PRECISION
);

CREATE INDEX idx_founder_events_category_time
ON founder_notification_events(category, occurred_at DESC);
CREATE INDEX idx_founder_events_due
ON founder_notification_events(status, next_attempt_at, created_at);
CREATE INDEX idx_founder_events_customer
ON founder_notification_events(customer_user_id, event_type, occurred_at DESC);
CREATE INDEX idx_founder_events_outbox
ON founder_notification_events(outbox_id);
CREATE INDEX idx_founder_events_digest
ON founder_notification_events(digest_event_id);

CREATE TRIGGER founder_notification_events_no_delete
BEFORE DELETE ON founder_notification_events
BEGIN
    SELECT RAISE(ABORT, 'founder notification events are retained for audit');
END;

CREATE TRIGGER founder_notification_events_identity_immutable
BEFORE UPDATE OF event_key, event_type, category, customer_user_id,
    occurred_at, payload_json
ON founder_notification_events
BEGIN
    SELECT RAISE(ABORT, 'founder notification event identity is immutable');
END;

CREATE TRIGGER founder_notification_settings_no_delete
BEFORE DELETE ON founder_notification_settings
BEGIN
    SELECT RAISE(ABORT, 'founder notification settings are retained for audit');
END;
