-- Owner-authorized restricted production payment-test policy. Buyer:
-- Romanian individual. Issuer: non-VAT-registered ZECE LA GRILE S.R.L.

INSERT INTO public.tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note, status,
    approved_by, approved_at, evidence_ref, created_at, updated_at
) VALUES (
    'ro-individual-owner-test-2026-12-23', 1, 'RO', 'INDIVIDUAL', 'NO',
    'RO_INDIVIDUAL_NON_VAT_OWNER_TEST', 0, 0, 0,
    'Controlled owner test. Supplier is not registered for standard Romanian VAT, as confirmed by the owner on 2026-12-23.',
    'APPROVED', 'owner:paul.somesan02@gmail.com', EXTRACT(EPOCH FROM NOW()),
    'docs/PAYMENT_ACTIVATION_OWNER_RECORD_2026-12-23.md',
    EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
) ON CONFLICT (id) DO NOTHING;
