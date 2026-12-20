-- Phase 5.1: allow explicit cancellation of undeliverable internal test-domain
-- billing notices.

DO $drop_status_constraints$
DECLARE
    constraint_name text;
BEGIN
    FOR constraint_name IN
        SELECT c.conname
        FROM pg_constraint c
        WHERE c.conrelid = 'billing_notification_events'::regclass
          AND c.contype = 'c'
          AND pg_get_constraintdef(c.oid) LIKE '%status%'
    LOOP
        EXECUTE format(
            'ALTER TABLE billing_notification_events DROP CONSTRAINT %I',
            constraint_name
        );
    END LOOP;
END
$drop_status_constraints$;

ALTER TABLE billing_notification_events
ADD CONSTRAINT billing_notification_events_status_check CHECK (
    status IN (
        'PENDING_EMAIL_CREDENTIALS', 'QUEUED', 'SENT', 'FAILED', 'CANCELLED'
    )
);
