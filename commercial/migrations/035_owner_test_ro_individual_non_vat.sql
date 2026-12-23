-- Owner-authorized restricted production payment-test policy. The buyer is a
-- Romanian individual, separate from the non-VAT-registered issuer
-- ZECE LA GRILE S.R.L. This row does not approve business, international,
-- reverse-charge or public commercial tax categories.

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note, status,
    approved_by, approved_at, evidence_ref, created_at, updated_at
) VALUES (
    'ro-individual-owner-test-2026-12-23', 1, 'RO', 'INDIVIDUAL', 'NO',
    'RO_INDIVIDUAL_NON_VAT_OWNER_TEST', 0, 0, 0,
    'Controlled owner test. Supplier is not registered for standard Romanian VAT, as confirmed by the owner on 2026-12-23.',
    'APPROVED', 'owner:paul.somesan02@gmail.com', strftime('%s','now'),
    'docs/PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-23.md',
    strftime('%s','now'), strftime('%s','now')
) ON CONFLICT(id) DO NOTHING;
