-- Phase 13: remove all static geographic and customer-category checkout
-- exceptions (PostgreSQL).

UPDATE fiscal_policy_groups
SET status = 'ACTIVE',
    prerequisite_code = '',
    prerequisite_detail = 'Shared EU business reverse-charge treatment with live VIES. No static geographic or customer-category block applies.',
    evidence_ref = 'docs/PHASE_13_UNRESTRICTED_GLOBAL_CHECKOUT.md',
    updated_at = EXTRACT(EPOCH FROM NOW())
WHERE id = 'EU_BUSINESS';

UPDATE tax_policies
SET status = 'RETIRED', updated_at = EXTRACT(EPOCH FROM NOW())
WHERE id = 'draft-eu-business-yes-v1' AND status = 'DRAFT';

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note,
    status, approved_by, approved_at, evidence_ref, reporting_note,
    smartbill_tax_name, revolut_currency_ready, smartbill_currency_ready,
    created_at, updated_at, vies_required, fiscal_group_id,
    country_codes_json, region_codes_json, turnover_policy_id,
    seller_declaration_id
) VALUES (
    'approved-eu-business-yes-v2', 2, 'EU', 'BUSINESS', 'YES',
    'EU_B2B_REVERSE_CHARGE', 0, 0, 1,
    'Reverse charge applies; the customer accounts for VAT using its validated VAT identification number.',
    'APPROVED', 'owner-direct-instruction-2026-12-24',
    EXTRACT(EPOCH FROM NOW()), 'docs/PHASE_13_UNRESTRICTED_GLOBAL_CHECKOUT.md',
    'Live VIES validation is required at quote and order creation. No seller VAT registration claim is represented by this policy.',
    '', 1, 1, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW()), 1,
    'EU_BUSINESS', '[]', '[]', NULL, NULL
) ON CONFLICT (id) DO NOTHING;

UPDATE tax_policies
SET reporting_note = 'Global non-EU commercial rule with no geographic or customer-category denylist. The invoice states only whether Coresome collects destination tax.',
    evidence_ref = 'docs/PHASE_13_UNRESTRICTED_GLOBAL_CHECKOUT.md',
    updated_at = EXTRACT(EPOCH FROM NOW())
WHERE country_code = 'XX' AND status = 'APPROVED';

UPDATE checkout_policy_exceptions
SET status = 'RETIRED', updated_at = EXTRACT(EPOCH FROM NOW())
WHERE status = 'ACTIVE';
