-- PostgreSQL mirror of migrations/021_founder_notification_relay.sql.

CREATE TABLE alert_founder_messages (
    id TEXT PRIMARY KEY,
    event_id TEXT NOT NULL UNIQUE,
    recipient_email TEXT NOT NULL,
    subject TEXT NOT NULL,
    text_body TEXT NOT NULL,
    html_body TEXT NOT NULL,
    message_id TEXT NOT NULL UNIQUE,
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN (
            'pending', 'queued', 'delivered', 'failed', 'failed_permanent'
        )),
    attempts INTEGER NOT NULL DEFAULT 0,
    last_error TEXT,
    next_attempt_at DOUBLE PRECISION,
    locked_until DOUBLE PRECISION,
    delivered_at DOUBLE PRECISION,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL
);

CREATE INDEX idx_alert_founder_messages_due
ON alert_founder_messages(status, next_attempt_at, created_at);

CREATE OR REPLACE FUNCTION coresome_alert_founder_messages_no_delete()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'founder relay messages are retained for audit'
        USING ERRCODE = '55000';
END;
$$;

CREATE TRIGGER alert_founder_messages_no_delete
BEFORE DELETE ON alert_founder_messages
FOR EACH ROW EXECUTE FUNCTION coresome_alert_founder_messages_no_delete();
