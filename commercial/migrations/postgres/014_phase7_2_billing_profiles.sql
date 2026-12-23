-- Phase 7.2: independent billing profile management. Profiles are archived,
-- never deleted, so payment-order and invoice snapshots remain immutable.

ALTER TABLE billing_profiles ADD COLUMN IF NOT EXISTS profile_label TEXT NOT NULL DEFAULT '';
ALTER TABLE billing_profiles ADD COLUMN IF NOT EXISTS archived_at DOUBLE PRECISION;

CREATE INDEX IF NOT EXISTS idx_billing_profiles_active
ON billing_profiles(user_id, archived_at, is_default DESC, updated_at DESC);
