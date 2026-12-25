-- Narrow relay for founder notifications that must use the alerts@coresome.eu
-- Purelymail identity retained on Rig 2. No credential material is stored.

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

CREATE TRIGGER alert_founder_messages_no_delete
BEFORE DELETE ON alert_founder_messages
BEGIN
    SELECT RAISE(ABORT, 'founder relay messages are retained for audit');
END;
