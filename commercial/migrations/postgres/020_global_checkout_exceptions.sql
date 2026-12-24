-- Phase 12: remove the geographic checkout allowlist (PostgreSQL).

CREATE TABLE IF NOT EXISTS checkout_policy_exceptions (
    id TEXT PRIMARY KEY,
    fiscal_group_id TEXT NOT NULL REFERENCES fiscal_policy_groups(id),
    country_code TEXT CHECK (country_code IS NULL OR length(country_code) = 2),
    region_code TEXT NOT NULL DEFAULT '',
    customer_type TEXT NOT NULL CHECK (customer_type IN ('INDIVIDUAL', 'BUSINESS', 'ANY')),
    vat_registered TEXT NOT NULL CHECK (vat_registered IN ('YES', 'NO', 'ANY')),
    reason_code TEXT NOT NULL,
    customer_message TEXT NOT NULL,
    evidence_ref TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'RETIRED')),
    effective_from DOUBLE PRECISION NOT NULL,
    effective_to DOUBLE PRECISION,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_checkout_policy_exceptions_active
ON checkout_policy_exceptions(status, fiscal_group_id, country_code);

UPDATE fiscal_policy_groups
SET status = 'ACTIVE',
    prerequisite_code = 'TARGETED_LEGAL_EXCEPTIONS',
    prerequisite_detail = 'Global USD checkout uses shared non-EU rules. Only explicitly recorded legal or provider exceptions block a transaction.',
    evidence_ref = 'docs/PHASE_12_GLOBAL_CHECKOUT.md',
    updated_at = EXTRACT(EPOCH FROM NOW())
WHERE id IN ('NON_EU_INDIVIDUAL', 'NON_EU_BUSINESS');

UPDATE tax_policies
SET country_codes_json = '[]', region_codes_json = '[]',
    reporting_note = 'Global non-EU shared rule; no country allowlist. Apply only targeted legal exceptions.',
    evidence_ref = 'docs/PHASE_12_GLOBAL_CHECKOUT.md',
    updated_at = EXTRACT(EPOCH FROM NOW())
WHERE id = 'approved-xx-individual-no-v1';

UPDATE tax_policies
SET status = 'RETIRED', updated_at = EXTRACT(EPOCH FROM NOW())
WHERE id = 'approved-xx-business-any-v1' AND status = 'APPROVED';

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note,
    status, approved_by, approved_at, evidence_ref, reporting_note,
    smartbill_tax_name, revolut_currency_ready, smartbill_currency_ready,
    created_at, updated_at, vies_required, fiscal_group_id,
    country_codes_json, region_codes_json, turnover_policy_id,
    seller_declaration_id
) VALUES
(
    'approved-xx-business-no-v1', 1, 'XX', 'BUSINESS', 'NO',
    'NON_EU_GLOBAL_NO_LOCAL_TAX_COLLECTED', 0, 0, 0,
    'No Romanian VAT or destination tax is collected by Coresome for this transaction.',
    'APPROVED', 'owner-global-checkout-authorization-2026-12-24',
    EXTRACT(EPOCH FROM NOW()), 'docs/PHASE_12_GLOBAL_CHECKOUT.md',
    'Global non-EU shared rule for non-VAT businesses; mandatory destination registrations are explicit exceptions.',
    '', 1, 1, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW()), 0,
    'NON_EU_BUSINESS', '[]', '[]', NULL, NULL
),
(
    'approved-xx-business-yes-v1', 1, 'XX', 'BUSINESS', 'YES',
    'NON_EU_BUSINESS_CUSTOMER_SELF_ACCOUNTED', 0, 0, 1,
    'No Romanian VAT is charged; the VAT-registered business customer accounts for applicable local tax.',
    'APPROVED', 'owner-global-checkout-authorization-2026-12-24',
    EXTRACT(EPOCH FROM NOW()), 'docs/PHASE_12_GLOBAL_CHECKOUT.md',
    'Global non-EU B2B self-accounting rule. Mandatory seller registrations are explicit exceptions.',
    '', 1, 1, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW()), 0,
    'NON_EU_BUSINESS', '[]', '[]', NULL, NULL
) ON CONFLICT (id) DO NOTHING;

INSERT INTO checkout_policy_exceptions(
    id, fiscal_group_id, country_code, region_code, customer_type,
    vat_registered, reason_code, customer_message, evidence_ref, status,
    effective_from, effective_to, created_at, updated_at
) VALUES
(
    'eu-business-seller-vat-registration-missing', 'EU_BUSINESS', NULL, '',
    'BUSINESS', 'YES',
    'SELLER_INTRA_EU_VAT_REGISTRATION_REQUIRED',
    'Online checkout is not yet available for VAT-registered EU business purchases until the supplier intra-EU VAT registration is recorded. You can still save it and use it later; no payment will be taken.',
    'docs/PHASE_12_GLOBAL_CHECKOUT.md', 'ACTIVE',
    EXTRACT(EPOCH FROM NOW()), NULL, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'gb-consumer-vat-registration-missing-individual', 'NON_EU_INDIVIDUAL', 'GB', '',
    'INDIVIDUAL', 'NO',
    'GB_NON_ESTABLISHED_SUPPLIER_VAT_REGISTRATION_REQUIRED',
    'Online checkout is not yet available for consumer purchases in this destination until the required local VAT registration is recorded. You can still save it and use it later; no payment will be taken.',
    'docs/PHASE_12_GLOBAL_CHECKOUT.md', 'ACTIVE',
    EXTRACT(EPOCH FROM NOW()), NULL, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'gb-consumer-vat-registration-missing-business', 'NON_EU_BUSINESS', 'GB', '',
    'BUSINESS', 'NO',
    'GB_NON_ESTABLISHED_SUPPLIER_VAT_REGISTRATION_REQUIRED',
    'Online checkout is not yet available for consumer purchases in this destination until the required local VAT registration is recorded. You can still save it and use it later; no payment will be taken.',
    'docs/PHASE_12_GLOBAL_CHECKOUT.md', 'ACTIVE',
    EXTRACT(EPOCH FROM NOW()), NULL, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'ae-consumer-vat-registration-missing-individual', 'NON_EU_INDIVIDUAL', 'AE', '',
    'INDIVIDUAL', 'NO',
    'AE_FOREIGN_SUPPLIER_VAT_REGISTRATION_REQUIRED',
    'Online checkout is not yet available for consumer purchases in this destination until the required local VAT registration is recorded. You can still save it and use it later; no payment will be taken.',
    'docs/PHASE_12_GLOBAL_CHECKOUT.md', 'ACTIVE',
    EXTRACT(EPOCH FROM NOW()), NULL, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'ae-consumer-vat-registration-missing-business', 'NON_EU_BUSINESS', 'AE', '',
    'BUSINESS', 'NO',
    'AE_FOREIGN_SUPPLIER_VAT_REGISTRATION_REQUIRED',
    'Online checkout is not yet available for consumer purchases in this destination until the required local VAT registration is recorded. You can still save it and use it later; no payment will be taken.',
    'docs/PHASE_12_GLOBAL_CHECKOUT.md', 'ACTIVE',
    EXTRACT(EPOCH FROM NOW()), NULL, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'in-oidar-registration-missing-individual', 'NON_EU_INDIVIDUAL', 'IN', '',
    'INDIVIDUAL', 'NO',
    'IN_OIDAR_REGISTRATION_OR_CLASSIFICATION_REQUIRED',
    'Online checkout is not yet available for consumer purchases in this destination until the required local registration or service classification is recorded. You can still save it and use it later; no payment will be taken.',
    'docs/PHASE_12_GLOBAL_CHECKOUT.md', 'ACTIVE',
    EXTRACT(EPOCH FROM NOW()), NULL, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'in-oidar-registration-missing-business', 'NON_EU_BUSINESS', 'IN', '',
    'BUSINESS', 'NO',
    'IN_OIDAR_REGISTRATION_OR_CLASSIFICATION_REQUIRED',
    'Online checkout is not yet available for consumer purchases in this destination until the required local registration or service classification is recorded. You can still save it and use it later; no payment will be taken.',
    'docs/PHASE_12_GLOBAL_CHECKOUT.md', 'ACTIVE',
    EXTRACT(EPOCH FROM NOW()), NULL, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
)
ON CONFLICT (id) DO NOTHING;
