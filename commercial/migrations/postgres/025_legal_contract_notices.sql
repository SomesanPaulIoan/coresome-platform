-- PostgreSQL mirror of commercial/migrations/048_legal_contract_notices.sql.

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
        'contact_reply', 'conversation', 'invoice_delivery', 'legal_notice'
    ));
