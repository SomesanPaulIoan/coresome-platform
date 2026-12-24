-- Phase 10: international reverse-charge policies can require live VIES
-- corroboration of the customer's VAT identification number.

ALTER TABLE tax_policies ADD COLUMN vies_required INTEGER NOT NULL DEFAULT 0
    CHECK (vies_required IN (0, 1));

-- The owner's final authorization replaces the one-account Romanian trial
-- with the verified general domestic treatment for approved consumer and
-- business accounts. Currency conversion remains RON via the official BNR
-- publication; no other destination is enabled by these rows.
INSERT OR IGNORE INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note,
    status, approved_by, approved_at, evidence_ref, reporting_note,
    smartbill_tax_name, revolut_currency_ready, smartbill_currency_ready,
    created_at, updated_at, vies_required
) VALUES
(
    'approved-ro-individual-no-v2', 2, 'RO', 'INDIVIDUAL', 'NO',
    'RO_SMALL_BUSINESS_NON_VAT_INDIVIDUAL', 0, 0, 0,
    'Supplier is not registered for standard Romanian VAT; no VAT charged.',
    'APPROVED', 'owner-final-authorization-2026-12-24', strftime('%s','now'),
    'docs/PHASE_10_OWNER_AUTHORIZATION.md',
    'Romanian domestic sale; monitor small-business turnover and retain ordinary accounting records.',
    '', 1, 1, strftime('%s','now'), strftime('%s','now'), 0
),
(
    'approved-ro-business-no-v1', 1, 'RO', 'BUSINESS', 'NO',
    'RO_SMALL_BUSINESS_NON_VAT_BUSINESS', 0, 0, 0,
    'Supplier is not registered for standard Romanian VAT; no VAT charged.',
    'APPROVED', 'owner-final-authorization-2026-12-24', strftime('%s','now'),
    'docs/PHASE_10_OWNER_AUTHORIZATION.md',
    'Romanian domestic sale; monitor small-business turnover and retain ordinary accounting records.',
    '', 1, 1, strftime('%s','now'), strftime('%s','now'), 0
),
(
    'approved-ro-business-yes-v1', 1, 'RO', 'BUSINESS', 'YES',
    'RO_SMALL_BUSINESS_NON_VAT_BUSINESS', 0, 0, 0,
    'Supplier is not registered for standard Romanian VAT; no VAT charged.',
    'APPROVED', 'owner-final-authorization-2026-12-24', strftime('%s','now'),
    'docs/PHASE_10_OWNER_AUTHORIZATION.md',
    'Romanian domestic sale; customer VAT registration does not create a domestic reverse-charge rule for this service.',
    '', 1, 1, strftime('%s','now'), strftime('%s','now'), 0
);

UPDATE tax_policies
SET status = 'RETIRED', updated_at = strftime('%s','now')
WHERE id = 'ro-individual-owner-test-2026-12-23' AND status = 'APPROVED';

