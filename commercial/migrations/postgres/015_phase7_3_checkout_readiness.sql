-- Phase 7.3: explicit business VAT classification for checkout eligibility.
-- Historical profiles are backfilled without changing their stored identifiers.

ALTER TABLE billing_profiles ADD COLUMN IF NOT EXISTS vat_status TEXT NOT NULL DEFAULT 'NOT_APPLICABLE';
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS reporting_currency TEXT NOT NULL DEFAULT 'RON';
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS reporting_exchange_rate TEXT;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS reporting_exchange_rate_date TEXT;
ALTER TABLE invoice_records ADD COLUMN IF NOT EXISTS reporting_exchange_rate_source TEXT;
ALTER TABLE tax_policies ADD COLUMN IF NOT EXISTS reporting_note TEXT NOT NULL DEFAULT '';
ALTER TABLE tax_policies ADD COLUMN IF NOT EXISTS smartbill_tax_name TEXT NOT NULL DEFAULT '';

UPDATE billing_profiles
SET vat_status = 'VAT_REGISTERED'
WHERE account_type = 'BUSINESS'
  AND vat_id IS NOT NULL
  AND trim(vat_id) <> '';

UPDATE billing_profiles
SET vat_status = 'NOT_VAT_REGISTERED'
WHERE account_type = 'BUSINESS'
  AND (vat_id IS NULL OR trim(vat_id) = '');

UPDATE billing_profiles
SET vat_status = 'NOT_APPLICABLE'
WHERE account_type = 'INDIVIDUAL';
