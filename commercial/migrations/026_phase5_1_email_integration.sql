-- Phase 5.1: Purelymail identities, routed transactional delivery, threaded
-- support/contact inboxes, and sanitized email health evidence.

ALTER TABLE support_tickets ADD COLUMN source TEXT NOT NULL DEFAULT 'web';
ALTER TABLE support_tickets ADD COLUMN requester_email TEXT;

ALTER TABLE support_messages ADD COLUMN source TEXT NOT NULL DEFAULT 'web';
ALTER TABLE support_messages ADD COLUMN message_id TEXT;
ALTER TABLE support_messages ADD COLUMN in_reply_to TEXT;
ALTER TABLE support_messages ADD COLUMN references_header TEXT;
ALTER TABLE support_messages ADD COLUMN attachments_json TEXT NOT NULL DEFAULT '[]';

DROP INDEX IF EXISTS idx_billing_notification_user;
ALTER TABLE billing_notification_events RENAME TO billing_notification_events_phase5_0;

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
        CHECK (status IN ('PENDING_EMAIL_CREDENTIALS', 'QUEUED', 'SENT', 'FAILED')),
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
    id, user_id,
    CASE WHEN kind IN ('LOW_BALANCE', 'BALANCE_EXHAUSTED') THEN 'noreply' ELSE 'billing' END,
    kind, deduplication_key, payload_json, status,
    attempt_count, last_error, next_attempt_at, message_id, updated_at,
    locked_until, created_at, sent_at
FROM billing_notification_events_phase5_0;

DROP TABLE billing_notification_events_phase5_0;

CREATE INDEX idx_billing_notification_user
ON billing_notification_events(user_id, created_at DESC);

DROP INDEX IF EXISTS idx_transactional_email_outbox_due;
DROP INDEX IF EXISTS idx_transactional_email_outbox_user;
ALTER TABLE transactional_email_outbox RENAME TO transactional_email_outbox_phase5_0;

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
        'contact_reply', 'conversation'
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
    last_error, message_id, created_at, updated_at, sent_at
)
SELECT
    id, user_id, recipient_email, 'noreply', template, subject, variables_json,
    deduplication_key, status, attempt_count, next_attempt_at, locked_until,
    last_error, message_id, created_at, updated_at, sent_at
FROM transactional_email_outbox_phase5_0;

DROP TABLE transactional_email_outbox_phase5_0;

CREATE INDEX idx_transactional_email_outbox_due
ON transactional_email_outbox(status, next_attempt_at, created_at);
CREATE INDEX idx_transactional_email_outbox_user
ON transactional_email_outbox(user_id, created_at DESC);
CREATE INDEX idx_transactional_email_outbox_identity_due
ON transactional_email_outbox(identity, status, next_attempt_at, created_at);

CREATE TABLE email_identity_health (
    identity TEXT PRIMARY KEY CHECK (
        identity IN ('alerts', 'billing', 'noreply', 'support', 'contact')
    ),
    address TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT 'purelymail',
    smtp_status TEXT NOT NULL DEFAULT 'PENDING_CREDENTIALS',
    imap_status TEXT NOT NULL DEFAULT 'NOT_APPLICABLE',
    smtp_last_checked_at REAL,
    smtp_last_success_at REAL,
    smtp_last_error TEXT,
    imap_last_checked_at REAL,
    imap_last_success_at REAL,
    imap_last_error TEXT,
    last_test_at REAL,
    last_test_status TEXT,
    last_test_error TEXT,
    updated_at REAL NOT NULL
);

INSERT OR IGNORE INTO email_identity_health(
    identity, address, provider, smtp_status, imap_status, updated_at
) VALUES
    ('alerts', 'alerts@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'NOT_APPLICABLE', 0),
    ('billing', 'billing@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'NOT_APPLICABLE', 0),
    ('noreply', 'noreply@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'NOT_APPLICABLE', 0),
    ('support', 'support@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'PENDING_CREDENTIALS', 0),
    ('contact', 'contact@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'PENDING_CREDENTIALS', 0);

CREATE TABLE email_delivery_events (
    id TEXT PRIMARY KEY,
    identity TEXT NOT NULL CHECK (
        identity IN ('alerts', 'billing', 'noreply', 'support', 'contact')
    ),
    direction TEXT NOT NULL CHECK (direction IN ('INBOUND', 'OUTBOUND')),
    event_type TEXT NOT NULL,
    status TEXT NOT NULL,
    correlation_id TEXT,
    message_id TEXT,
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);

CREATE INDEX idx_email_delivery_events_created
ON email_delivery_events(created_at DESC);
CREATE INDEX idx_email_delivery_events_identity
ON email_delivery_events(identity, created_at DESC);

CREATE TABLE email_mailbox_state (
    identity TEXT PRIMARY KEY CHECK (identity IN ('support', 'contact')),
    uidvalidity TEXT,
    last_uid INTEGER NOT NULL DEFAULT 0,
    last_success_at REAL,
    last_error TEXT,
    updated_at REAL NOT NULL
);

CREATE TABLE contact_enquiries (
    id TEXT PRIMARY KEY,
    identity TEXT NOT NULL CHECK (identity IN ('support', 'contact')),
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    company TEXT NOT NULL DEFAULT '',
    subject TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'OPEN' CHECK (
        status IN ('OPEN', 'WAITING_FOR_CUSTOMER', 'WAITING_FOR_ADMIN', 'CLOSED')
    ),
    assigned_to_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    admin_unread INTEGER NOT NULL DEFAULT 1 CHECK (admin_unread >= 0),
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    last_customer_message_at REAL,
    last_support_message_at REAL,
    closed_at REAL
);

CREATE INDEX idx_contact_enquiries_status
ON contact_enquiries(identity, status, updated_at DESC);

CREATE TABLE email_threads (
    id TEXT PRIMARY KEY,
    identity TEXT NOT NULL CHECK (identity IN ('support', 'contact')),
    external_email TEXT NOT NULL,
    normalized_subject TEXT NOT NULL,
    ticket_id TEXT REFERENCES support_tickets(id) ON DELETE SET NULL,
    enquiry_id TEXT UNIQUE REFERENCES contact_enquiries(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'OPEN',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    last_message_at REAL
);

CREATE INDEX idx_email_threads_lookup
ON email_threads(identity, external_email, normalized_subject, updated_at DESC);
CREATE INDEX idx_email_threads_ticket
ON email_threads(ticket_id);

CREATE TABLE email_messages (
    id TEXT PRIMARY KEY,
    thread_id TEXT NOT NULL REFERENCES email_threads(id) ON DELETE CASCADE,
    identity TEXT NOT NULL CHECK (identity IN ('support', 'contact')),
    direction TEXT NOT NULL CHECK (direction IN ('INBOUND', 'OUTBOUND')),
    dedupe_key TEXT NOT NULL UNIQUE,
    message_id TEXT,
    in_reply_to TEXT,
    references_header TEXT,
    from_address TEXT NOT NULL,
    to_json TEXT NOT NULL DEFAULT '[]',
    cc_json TEXT NOT NULL DEFAULT '[]',
    subject TEXT NOT NULL,
    body_text TEXT NOT NULL,
    sanitized_html INTEGER NOT NULL DEFAULT 0,
    attachments_json TEXT NOT NULL DEFAULT '[]',
    content_sha256 TEXT NOT NULL,
    imap_uidvalidity TEXT,
    imap_uid INTEGER,
    received_at REAL,
    created_at REAL NOT NULL
);

CREATE INDEX idx_email_messages_thread
ON email_messages(thread_id, created_at, id);
CREATE INDEX idx_email_messages_message_id
ON email_messages(identity, message_id);
CREATE INDEX idx_email_messages_imap
ON email_messages(identity, imap_uidvalidity, imap_uid);

CREATE TABLE email_attachments (
    id TEXT PRIMARY KEY,
    identity TEXT NOT NULL CHECK (identity IN ('support', 'contact')),
    thread_id TEXT NOT NULL REFERENCES email_threads(id) ON DELETE CASCADE,
    email_message_id TEXT REFERENCES email_messages(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL CHECK (size_bytes >= 0),
    sha256 TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX idx_email_attachments_message
ON email_attachments(email_message_id);

CREATE TABLE contact_messages (
    id TEXT PRIMARY KEY,
    enquiry_id TEXT NOT NULL REFERENCES contact_enquiries(id) ON DELETE CASCADE,
    author_role TEXT NOT NULL CHECK (author_role IN ('customer', 'admin', 'system')),
    author_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    author_name TEXT NOT NULL,
    author_email TEXT NOT NULL,
    body TEXT NOT NULL,
    attachments_json TEXT NOT NULL DEFAULT '[]',
    message_id TEXT,
    in_reply_to TEXT,
    references_header TEXT,
    created_at REAL NOT NULL
);

CREATE INDEX idx_contact_messages_enquiry
ON contact_messages(enquiry_id, created_at, id);
