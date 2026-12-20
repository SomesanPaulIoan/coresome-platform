-- Phase 5.1 PostgreSQL migration for Purelymail identity routing,
-- threaded support/contact inboxes, attachments and delivery health.

ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'web';
ALTER TABLE support_tickets ADD COLUMN IF NOT EXISTS requester_email TEXT;

ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS source TEXT NOT NULL DEFAULT 'web';
ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS message_id TEXT;
ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS in_reply_to TEXT;
ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS references_header TEXT;
ALTER TABLE support_messages ADD COLUMN IF NOT EXISTS attachments_json TEXT NOT NULL DEFAULT '[]';

ALTER TABLE billing_notification_events ADD COLUMN IF NOT EXISTS identity TEXT NOT NULL DEFAULT 'billing';
UPDATE billing_notification_events
SET identity = 'noreply'
WHERE kind IN ('LOW_BALANCE', 'BALANCE_EXHAUSTED') AND identity = 'billing';
ALTER TABLE billing_notification_events DROP CONSTRAINT IF EXISTS "chk_09fbea8c107c59bb";
ALTER TABLE billing_notification_events ADD CONSTRAINT billing_notification_events_identity_check
    CHECK (identity IN ('alerts', 'billing', 'noreply', 'support', 'contact'));
ALTER TABLE billing_notification_events ADD CONSTRAINT billing_notification_events_kind_check
    CHECK (kind IN (
        'LOW_BALANCE', 'BALANCE_EXHAUSTED', 'PAYMENT_CONFIRMED',
        'INVOICE_ISSUED', 'STORAGE_RETENTION_WARNING', 'REFUND_CONFIRMED',
        'PAYMENT_FAILED', 'CHARGEBACK_OPENED', 'CHARGEBACK_RESOLVED',
        'CREDIT_ADJUSTMENT'
    ));

ALTER TABLE transactional_email_outbox ADD COLUMN IF NOT EXISTS identity TEXT NOT NULL DEFAULT 'noreply';
ALTER TABLE transactional_email_outbox ADD COLUMN IF NOT EXISTS reply_to TEXT;
ALTER TABLE transactional_email_outbox ADD COLUMN IF NOT EXISTS in_reply_to TEXT;
ALTER TABLE transactional_email_outbox ADD COLUMN IF NOT EXISTS references_header TEXT;
ALTER TABLE transactional_email_outbox ADD COLUMN IF NOT EXISTS headers_json TEXT NOT NULL DEFAULT '{}';
ALTER TABLE transactional_email_outbox ADD COLUMN IF NOT EXISTS attachments_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE transactional_email_outbox ADD COLUMN IF NOT EXISTS delivery_kind TEXT NOT NULL DEFAULT 'transactional';
ALTER TABLE transactional_email_outbox DROP CONSTRAINT IF EXISTS "chk_02530c7089fc00f3";
ALTER TABLE transactional_email_outbox ADD CONSTRAINT transactional_email_outbox_identity_check
    CHECK (identity IN ('alerts', 'billing', 'noreply', 'support', 'contact'));
ALTER TABLE transactional_email_outbox ADD CONSTRAINT transactional_email_outbox_template_check
    CHECK (template IN (
        'welcome', 'email_verification', 'password_reset',
        'password_changed', 'security_notification', 'login_notification',
        'deployment_confirmed', 'deployment_ready', 'deployment_failed',
        'deployment_stopped', 'deployment_started', 'deployment_restarted',
        'deployment_terminated', 'account_suspended', 'account_reactivated',
        'support_auto_reply', 'support_reply', 'contact_acknowledgement',
        'contact_reply', 'conversation'
    ));

CREATE INDEX IF NOT EXISTS idx_transactional_email_outbox_identity_due
ON transactional_email_outbox(identity, status, next_attempt_at, created_at);

CREATE TABLE IF NOT EXISTS email_identity_health (
    identity TEXT PRIMARY KEY CHECK (
        identity IN ('alerts', 'billing', 'noreply', 'support', 'contact')
    ),
    address TEXT NOT NULL,
    provider TEXT NOT NULL DEFAULT 'purelymail',
    smtp_status TEXT NOT NULL DEFAULT 'PENDING_CREDENTIALS',
    imap_status TEXT NOT NULL DEFAULT 'NOT_APPLICABLE',
    smtp_last_checked_at DOUBLE PRECISION,
    smtp_last_success_at DOUBLE PRECISION,
    smtp_last_error TEXT,
    imap_last_checked_at DOUBLE PRECISION,
    imap_last_success_at DOUBLE PRECISION,
    imap_last_error TEXT,
    last_test_at DOUBLE PRECISION,
    last_test_status TEXT,
    last_test_error TEXT,
    updated_at DOUBLE PRECISION NOT NULL
);

INSERT INTO email_identity_health(
    identity, address, provider, smtp_status, imap_status, updated_at
) VALUES
    ('alerts', 'alerts@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'NOT_APPLICABLE', 0),
    ('billing', 'billing@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'NOT_APPLICABLE', 0),
    ('noreply', 'noreply@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'NOT_APPLICABLE', 0),
    ('support', 'support@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'PENDING_CREDENTIALS', 0),
    ('contact', 'contact@coresome.eu', 'purelymail', 'PENDING_CREDENTIALS', 'PENDING_CREDENTIALS', 0)
ON CONFLICT (identity) DO NOTHING;

CREATE TABLE IF NOT EXISTS email_delivery_events (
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
    created_at DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_email_delivery_events_created
ON email_delivery_events(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_email_delivery_events_identity
ON email_delivery_events(identity, created_at DESC);

CREATE TABLE IF NOT EXISTS email_mailbox_state (
    identity TEXT PRIMARY KEY CHECK (identity IN ('support', 'contact')),
    uidvalidity TEXT,
    last_uid BIGINT NOT NULL DEFAULT 0,
    last_success_at DOUBLE PRECISION,
    last_error TEXT,
    updated_at DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS contact_enquiries (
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
    admin_unread BIGINT NOT NULL DEFAULT 1 CHECK (admin_unread >= 0),
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL,
    last_customer_message_at DOUBLE PRECISION,
    last_support_message_at DOUBLE PRECISION,
    closed_at DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS idx_contact_enquiries_status
ON contact_enquiries(identity, status, updated_at DESC);

CREATE TABLE IF NOT EXISTS email_threads (
    id TEXT PRIMARY KEY,
    identity TEXT NOT NULL CHECK (identity IN ('support', 'contact')),
    external_email TEXT NOT NULL,
    normalized_subject TEXT NOT NULL,
    ticket_id TEXT REFERENCES support_tickets(id) ON DELETE SET NULL,
    enquiry_id TEXT UNIQUE REFERENCES contact_enquiries(id) ON DELETE SET NULL,
    status TEXT NOT NULL DEFAULT 'OPEN',
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL,
    last_message_at DOUBLE PRECISION
);
CREATE INDEX IF NOT EXISTS idx_email_threads_lookup
ON email_threads(identity, external_email, normalized_subject, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_email_threads_ticket
ON email_threads(ticket_id);

CREATE TABLE IF NOT EXISTS email_messages (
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
    sanitized_html BIGINT NOT NULL DEFAULT 0,
    attachments_json TEXT NOT NULL DEFAULT '[]',
    content_sha256 TEXT NOT NULL,
    imap_uidvalidity TEXT,
    imap_uid BIGINT,
    received_at DOUBLE PRECISION,
    created_at DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_email_messages_thread
ON email_messages(thread_id, created_at, id);
CREATE INDEX IF NOT EXISTS idx_email_messages_message_id
ON email_messages(identity, message_id);
CREATE INDEX IF NOT EXISTS idx_email_messages_imap
ON email_messages(identity, imap_uidvalidity, imap_uid);

CREATE TABLE IF NOT EXISTS email_attachments (
    id TEXT PRIMARY KEY,
    identity TEXT NOT NULL CHECK (identity IN ('support', 'contact')),
    thread_id TEXT NOT NULL REFERENCES email_threads(id) ON DELETE CASCADE,
    email_message_id TEXT REFERENCES email_messages(id) ON DELETE CASCADE,
    filename TEXT NOT NULL,
    content_type TEXT NOT NULL,
    size_bytes BIGINT NOT NULL CHECK (size_bytes >= 0),
    sha256 TEXT NOT NULL,
    storage_path TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_email_attachments_message
ON email_attachments(email_message_id);

CREATE TABLE IF NOT EXISTS contact_messages (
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
    created_at DOUBLE PRECISION NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_contact_messages_enquiry
ON contact_messages(enquiry_id, created_at, id);
