-- PostgreSQL mirror of commercial/migrations/050_founder_notifications.sql.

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

CREATE OR REPLACE FUNCTION coresome_founder_notification_no_delete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'founder notification events are retained for audit'
        USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER founder_notification_events_no_delete
BEFORE DELETE ON founder_notification_events
FOR EACH ROW EXECUTE FUNCTION coresome_founder_notification_no_delete();

CREATE OR REPLACE FUNCTION coresome_founder_notification_identity_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.event_key IS DISTINCT FROM OLD.event_key
       OR NEW.event_type IS DISTINCT FROM OLD.event_type
       OR NEW.category IS DISTINCT FROM OLD.category
       OR NEW.customer_user_id IS DISTINCT FROM OLD.customer_user_id
       OR NEW.occurred_at IS DISTINCT FROM OLD.occurred_at
       OR NEW.payload_json IS DISTINCT FROM OLD.payload_json THEN
        RAISE EXCEPTION 'founder notification event identity is immutable'
            USING ERRCODE = '23514';
    END IF;
    RETURN NEW;
END;
$$;

CREATE TRIGGER founder_notification_events_identity_immutable
BEFORE UPDATE ON founder_notification_events
FOR EACH ROW EXECUTE FUNCTION coresome_founder_notification_identity_immutable();

CREATE TRIGGER founder_notification_settings_no_delete
BEFORE DELETE ON founder_notification_settings
FOR EACH ROW EXECUTE FUNCTION coresome_founder_notification_no_delete();
