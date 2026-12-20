-- Phase 5.2 payment and invoice reconciliation hardening.
--
-- quote_token_hash prevents one immutable quote from producing multiple
-- provider orders. The provider creation lock serializes order creation per
-- local order without holding a database transaction across a network call.

ALTER TABLE payment_orders ADD COLUMN quote_token_hash TEXT;
ALTER TABLE payment_orders ADD COLUMN provider_create_lock_until REAL;
ALTER TABLE payment_orders ADD COLUMN provider_create_lock_token TEXT;

CREATE UNIQUE INDEX idx_payment_orders_quote_token_hash
ON payment_orders(quote_token_hash)
WHERE quote_token_hash IS NOT NULL;

ALTER TABLE invoice_records ADD COLUMN resolution_evidence TEXT;
ALTER TABLE invoice_records ADD COLUMN resolved_by TEXT;
ALTER TABLE invoice_records ADD COLUMN resolved_at REAL;

DROP TRIGGER payment_orders_quote_immutable;
CREATE TRIGGER payment_orders_quote_immutable
BEFORE UPDATE OF user_id, billing_profile_id, merchant_reference,
    requested_credit_minor, credit_amount_units, checkout_currency,
    checkout_subtotal_minor, checkout_tax_minor, checkout_total_minor,
    tax_policy_id, tax_treatment, tax_rate_basis_points, tax_inclusive,
    reverse_charge, fx_rate_units, fx_rate_decimal, fx_publication_date,
    fx_retrieved_at, fx_source_url, quote_expires_at, billing_snapshot_json,
    terms_version, terms_accepted_at, privacy_version,
    privacy_acknowledged_at, quote_token_hash
ON payment_orders
BEGIN
    SELECT RAISE(ABORT, 'payment order quote is immutable');
END;
