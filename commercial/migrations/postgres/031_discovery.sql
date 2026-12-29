-- Additive, nullable publication is intentionally separate from the editing copy.
CREATE TABLE discovery_owner (
    singleton INTEGER PRIMARY KEY CHECK (singleton=1),
    user_id TEXT NOT NULL UNIQUE REFERENCES users(id)
);
-- Pin only the existing, unambiguous owner at rollout. Never elect a later admin.
INSERT INTO discovery_owner(singleton,user_id)
SELECT 1, MIN(id) FROM users WHERE role='admin' AND status='APPROVED'
    AND email_verified=1 AND mfa_enrolled_at IS NOT NULL HAVING COUNT(*)=1;

CREATE TABLE early_requests (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE,
    name TEXT NOT NULL,
    company TEXT NOT NULL,
    purpose TEXT NOT NULL,
    profile TEXT NOT NULL,
    requirements TEXT NOT NULL,
    project TEXT NOT NULL,
    source TEXT NOT NULL,
    state TEXT NOT NULL CHECK(state IN ('new','verified','review','approved','invited','declined','withdrawn')),
    notes TEXT NOT NULL DEFAULT '',
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL,
    expires_at DOUBLE PRECISION NOT NULL,
    verified_at DOUBLE PRECISION,
    invite_hash TEXT UNIQUE REFERENCES invitations(code_hash),
    revision INTEGER NOT NULL DEFAULT 1,
    duplicate_count INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX early_expiry ON early_requests(expires_at);
CREATE TABLE discovery_limits (
    bucket TEXT PRIMARY KEY,
    attempts INTEGER NOT NULL,
    expires_at DOUBLE PRECISION NOT NULL
);
CREATE TABLE showcase_projects (
    slug TEXT PRIMARY KEY,
    draft TEXT NOT NULL,
    published TEXT,
    revision INTEGER NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL
);
CREATE TABLE public_event_totals (
    day TEXT NOT NULL,
    event TEXT NOT NULL,
    channel TEXT NOT NULL,
    hits INTEGER NOT NULL,
    PRIMARY KEY (day,event,channel)
);

-- Preserve all existing mail and allow the four early access templates.
ALTER TABLE transactional_email_outbox
    DROP CONSTRAINT IF EXISTS transactional_email_outbox_template_check;
ALTER TABLE transactional_email_outbox
    DROP CONSTRAINT IF EXISTS "chk_02530c7089fc00f3";
ALTER TABLE transactional_email_outbox
    ADD CONSTRAINT transactional_email_outbox_template_check
    CHECK (template IN (
        'welcome', 'email_verification', 'password_reset',
        'password_changed', 'security_notification', 'login_notification',
        'deployment_confirmed', 'deployment_ready', 'deployment_failed',
        'deployment_stopped', 'deployment_started', 'deployment_restarted',
        'deployment_terminated', 'account_suspended', 'account_reactivated',
        'support_auto_reply', 'support_reply', 'contact_acknowledgement',
        'contact_reply', 'conversation', 'invoice_delivery', 'legal_notice',
        'early_verify', 'early_confirmed', 'early_approved', 'early_issued'
    ));
