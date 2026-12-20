-- Phase 5.2: bounded duplicate-delivery telemetry for operational monitoring.

ALTER TABLE payment_webhook_events ADD COLUMN IF NOT EXISTS duplicate_count INTEGER NOT NULL DEFAULT 0;
ALTER TABLE payment_webhook_events ADD COLUMN IF NOT EXISTS last_duplicate_at DOUBLE PRECISION;
