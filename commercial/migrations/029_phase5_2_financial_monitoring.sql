-- Phase 5.2: bounded duplicate-delivery telemetry for operational monitoring.

ALTER TABLE payment_webhook_events ADD COLUMN duplicate_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE payment_webhook_events ADD COLUMN last_duplicate_at REAL;
