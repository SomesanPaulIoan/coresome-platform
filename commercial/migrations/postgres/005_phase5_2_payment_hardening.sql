-- Phase 5.2 payment and invoice reconciliation hardening.

ALTER TABLE payment_orders ADD COLUMN IF NOT EXISTS quote_token_hash TEXT;
ALTER TABLE payment_orders ADD COLUMN IF NOT EXISTS provider_create_lock_until DOUBLE PRECISION;
ALTER TABLE payment_orders ADD COLUMN IF NOT EXISTS provider_create_lock_token TEXT;

CREATE UNIQUE INDEX IF NOT EXISTS idx_payment_orders_quote_token_hash
ON payment_orders(quote_token_hash)
WHERE quote_token_hash IS NOT NULL;

ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS resolution_evidence TEXT;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS resolved_by TEXT;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS resolved_at DOUBLE PRECISION;

CREATE OR REPLACE FUNCTION coresome_payment_quote_immutable()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  IF NEW.user_id IS DISTINCT FROM OLD.user_id
     OR NEW.billing_profile_id IS DISTINCT FROM OLD.billing_profile_id
     OR NEW.merchant_reference IS DISTINCT FROM OLD.merchant_reference
     OR NEW.requested_credit_minor IS DISTINCT FROM OLD.requested_credit_minor
     OR NEW.credit_amount_units IS DISTINCT FROM OLD.credit_amount_units
     OR NEW.checkout_currency IS DISTINCT FROM OLD.checkout_currency
     OR NEW.checkout_subtotal_minor IS DISTINCT FROM OLD.checkout_subtotal_minor
     OR NEW.checkout_tax_minor IS DISTINCT FROM OLD.checkout_tax_minor
     OR NEW.checkout_total_minor IS DISTINCT FROM OLD.checkout_total_minor
     OR NEW.tax_policy_id IS DISTINCT FROM OLD.tax_policy_id
     OR NEW.tax_treatment IS DISTINCT FROM OLD.tax_treatment
     OR NEW.tax_rate_basis_points IS DISTINCT FROM OLD.tax_rate_basis_points
     OR NEW.tax_inclusive IS DISTINCT FROM OLD.tax_inclusive
     OR NEW.reverse_charge IS DISTINCT FROM OLD.reverse_charge
     OR NEW.fx_rate_units IS DISTINCT FROM OLD.fx_rate_units
     OR NEW.fx_rate_decimal IS DISTINCT FROM OLD.fx_rate_decimal
     OR NEW.fx_publication_date IS DISTINCT FROM OLD.fx_publication_date
     OR NEW.fx_retrieved_at IS DISTINCT FROM OLD.fx_retrieved_at
     OR NEW.fx_source_url IS DISTINCT FROM OLD.fx_source_url
     OR NEW.quote_expires_at IS DISTINCT FROM OLD.quote_expires_at
     OR NEW.billing_snapshot_json IS DISTINCT FROM OLD.billing_snapshot_json
     OR NEW.terms_version IS DISTINCT FROM OLD.terms_version
     OR NEW.terms_accepted_at IS DISTINCT FROM OLD.terms_accepted_at
     OR NEW.privacy_version IS DISTINCT FROM OLD.privacy_version
     OR NEW.privacy_acknowledged_at IS DISTINCT FROM OLD.privacy_acknowledged_at
     OR NEW.quote_token_hash IS DISTINCT FROM OLD.quote_token_hash
  THEN
    RAISE EXCEPTION 'payment order quote is immutable' USING ERRCODE = '55000';
  END IF;
  RETURN NEW;
END;
$$;
