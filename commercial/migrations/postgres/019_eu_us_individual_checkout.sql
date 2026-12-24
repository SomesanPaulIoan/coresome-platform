-- Phase 10.1: final commercial fiscal groups (PostgreSQL).

CREATE TABLE IF NOT EXISTS fiscal_policy_groups (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    region_scope TEXT NOT NULL CHECK (region_scope IN ('RO', 'EU', 'NON_EU')),
    customer_type TEXT NOT NULL CHECK (customer_type IN ('INDIVIDUAL', 'BUSINESS')),
    vat_registered TEXT NOT NULL CHECK (vat_registered IN ('YES', 'NO', 'ANY')),
    checkout_currency TEXT NOT NULL CHECK (checkout_currency IN ('RON', 'USD')),
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'ACTIVE_LIMITED', 'BLOCKED')),
    prerequisite_code TEXT NOT NULL DEFAULT '',
    prerequisite_detail TEXT NOT NULL DEFAULT '',
    evidence_ref TEXT NOT NULL,
    created_at DOUBLE PRECISION NOT NULL,
    updated_at DOUBLE PRECISION NOT NULL
);

ALTER TABLE tax_policies ADD COLUMN IF NOT EXISTS fiscal_group_id TEXT
    REFERENCES fiscal_policy_groups(id);
ALTER TABLE tax_policies ADD COLUMN IF NOT EXISTS country_codes_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE tax_policies ADD COLUMN IF NOT EXISTS region_codes_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE tax_policies ADD COLUMN IF NOT EXISTS turnover_policy_id TEXT;
ALTER TABLE tax_policies ADD COLUMN IF NOT EXISTS seller_declaration_id TEXT;

ALTER TABLE fiscal_threshold_policies ADD COLUMN IF NOT EXISTS current_external_turnover_minor BIGINT
    CHECK (current_external_turnover_minor IS NULL OR current_external_turnover_minor >= 0);
ALTER TABLE fiscal_threshold_policies ADD COLUMN IF NOT EXISTS prior_external_turnover_minor BIGINT
    CHECK (prior_external_turnover_minor IS NULL OR prior_external_turnover_minor >= 0);

CREATE TABLE IF NOT EXISTS seller_fiscal_declarations (
    id TEXT PRIMARY KEY,
    version BIGINT NOT NULL CHECK (version >= 1),
    scope TEXT NOT NULL,
    declaration_json TEXT NOT NULL,
    declared_by TEXT NOT NULL,
    declared_at DOUBLE PRECISION NOT NULL,
    evidence_ref TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'DRAFT', 'RETIRED')),
    created_at DOUBLE PRECISION NOT NULL,
    UNIQUE(id, version)
);

CREATE OR REPLACE FUNCTION seller_fiscal_declarations_append_only()
RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'seller fiscal declarations are append-only';
END;
$$;

DROP TRIGGER IF EXISTS seller_fiscal_declarations_no_update ON seller_fiscal_declarations;
CREATE TRIGGER seller_fiscal_declarations_no_update
BEFORE UPDATE ON seller_fiscal_declarations
FOR EACH ROW EXECUTE FUNCTION seller_fiscal_declarations_append_only();

DROP TRIGGER IF EXISTS seller_fiscal_declarations_no_delete ON seller_fiscal_declarations;
CREATE TRIGGER seller_fiscal_declarations_no_delete
BEFORE DELETE ON seller_fiscal_declarations
FOR EACH ROW EXECUTE FUNCTION seller_fiscal_declarations_append_only();

INSERT INTO fiscal_policy_groups(
    id, name, region_scope, customer_type, vat_registered, checkout_currency,
    status, prerequisite_code, prerequisite_detail, evidence_ref,
    created_at, updated_at
) VALUES
(
    'RO_INDIVIDUAL', 'Romanian Individual', 'RO', 'INDIVIDUAL', 'NO', 'RON',
    'ACTIVE', '', '',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'RO_BUSINESS', 'Romanian Business', 'RO', 'BUSINESS', 'ANY', 'RON',
    'ACTIVE', '', '',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'EU_INDIVIDUAL', 'EU Individual', 'EU', 'INDIVIDUAL', 'NO', 'USD',
    'ACTIVE', '', '',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'EU_BUSINESS', 'EU Business', 'EU', 'BUSINESS', 'ANY', 'USD',
    'ACTIVE_LIMITED',
    'SELLER_INTRA_EU_VAT_ID_FOR_REVERSE_CHARGE',
    'Non-VAT businesses follow the EU B2C below-threshold rule. Customer VAT registered reverse charge requires the seller intra-EU services VAT registration and live VIES confirmation.',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'NON_EU_INDIVIDUAL', 'Non-EU Individual', 'NON_EU', 'INDIVIDUAL', 'NO', 'USD',
    'ACTIVE_LIMITED',
    'DESTINATION_REGISTRATION_EXCEPTIONS',
    'Enabled only in assessed territories where no destination registration applies; Oregon and New Hampshire are currently verified.',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
),
(
    'NON_EU_BUSINESS', 'Non-EU Business', 'NON_EU', 'BUSINESS', 'ANY', 'USD',
    'ACTIVE_LIMITED',
    'DESTINATION_REGISTRATION_EXCEPTIONS',
    'Enabled only in assessed territories where no destination registration applies; Oregon and New Hampshire are currently verified.',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW())
)
ON CONFLICT (id) DO NOTHING;

UPDATE tax_policies
SET fiscal_group_id = 'RO_INDIVIDUAL', updated_at = EXTRACT(EPOCH FROM NOW())
WHERE country_code = 'RO' AND customer_type = 'INDIVIDUAL' AND status = 'APPROVED';

UPDATE tax_policies
SET fiscal_group_id = 'RO_BUSINESS', updated_at = EXTRACT(EPOCH FROM NOW())
WHERE country_code = 'RO' AND customer_type = 'BUSINESS' AND status = 'APPROVED';

INSERT INTO seller_fiscal_declarations(
    id, version, scope, declaration_json, declared_by, declared_at,
    evidence_ref, status, created_at
) VALUES (
    'eu-b2c-below-10k-2026-12-24', 1, 'EU_B2C_TBE',
    '{"company_wide_cross_border_b2c_below_10000_eur":true,"current_year_below_10000_eur":true,"destination_vat_option_enabled":false,"established_exclusively_in_romania":true,"prior_year_below_10000_eur":true,"standard_romanian_vat_registered":false}',
    'owner-administrator-2026-12-24', EXTRACT(EPOCH FROM NOW()),
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'ACTIVE', EXTRACT(EPOCH FROM NOW())
) ON CONFLICT (id) DO NOTHING;

UPDATE fiscal_threshold_policies
SET version = version + 1,
    current_external_turnover_minor = COALESCE(current_external_turnover_minor, 0),
    prior_external_turnover_minor = COALESCE(prior_external_turnover_minor, 0),
    resolution_requirement = 'Checkout stops before the configured EUR 10,000 owner launch ceiling is exceeded. At the statutory boundary, register for the applicable cross-border treatment or stop EU B2C checkout before supply.',
    evidence_ref = 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    updated_at = EXTRACT(EPOCH FROM NOW())
WHERE id = 'eu-tbe-b2c-10000-eur';

UPDATE fiscal_threshold_policies
SET version = version + 1,
    threshold_amount_minor = 39500000,
    threshold_currency = 'RON',
    warning_percentages_json = '[70,85,95,100]',
    enabled = 1,
    legal_basis = 'Romanian small-enterprise VAT exemption; OUG 22/2025 raised the annual turnover ceiling to RON 395,000 effective 2025-09-01.',
    resolution_requirement = 'Keep company-wide qualifying turnover below the configured statutory ceiling. Enter turnover from other company activities in administration when it changes the monitor.',
    evidence_ref = 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    updated_at = EXTRACT(EPOCH FROM NOW())
WHERE id = 'ro-small-business-platform-turnover';

UPDATE tax_policies
SET status = 'RETIRED', updated_at = EXTRACT(EPOCH FROM NOW())
WHERE id = 'ro-draft-accountant-review' AND status = 'DRAFT';

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note,
    status, approved_by, approved_at, evidence_ref, reporting_note,
    smartbill_tax_name, revolut_currency_ready, smartbill_currency_ready,
    created_at, updated_at, vies_required, fiscal_group_id,
    country_codes_json, region_codes_json, turnover_policy_id,
    seller_declaration_id
) VALUES (
    'approved-eu-individual-no-v1', 1, 'EU', 'INDIVIDUAL', 'NO',
    'EU_B2C_RO_SMALL_BUSINESS_BELOW_THRESHOLD', 0, 0, 0,
    'No VAT charged under the Romanian small-business exemption for this initial below-threshold supply.',
    'APPROVED', 'owner-final-commercial-authorization-2026-12-24',
    EXTRACT(EPOCH FROM NOW()), 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Below the aggregated EUR 10,000 current and prior-year cross-border B2C threshold; no destination VAT option; checkout stops at the ceiling.',
    '', 1, 1, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW()), 0,
    'EU_INDIVIDUAL', '[]', '[]', 'eu-tbe-b2c-10000-eur',
    'eu-b2c-below-10k-2026-12-24'
) ON CONFLICT (id) DO NOTHING;

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note,
    status, approved_by, approved_at, evidence_ref, reporting_note,
    smartbill_tax_name, revolut_currency_ready, smartbill_currency_ready,
    created_at, updated_at, vies_required, fiscal_group_id,
    country_codes_json, region_codes_json, turnover_policy_id,
    seller_declaration_id
) VALUES (
    'approved-eu-business-no-v1', 1, 'EU', 'BUSINESS', 'NO',
    'EU_B2C_RO_SMALL_BUSINESS_BELOW_THRESHOLD', 0, 0, 0,
    'No VAT charged under the Romanian small-business exemption for this initial below-threshold supply.',
    'APPROVED', 'owner-final-commercial-authorization-2026-12-24',
    EXTRACT(EPOCH FROM NOW()), 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Non-VAT business treated under the same initial EU B2C threshold rule; no reverse charge is applied without a valid VAT identification number.',
    '', 1, 1, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW()), 0,
    'EU_BUSINESS', '[]', '[]', 'eu-tbe-b2c-10000-eur',
    'eu-b2c-below-10k-2026-12-24'
) ON CONFLICT (id) DO NOTHING;

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note,
    status, approved_by, approved_at, evidence_ref, reporting_note,
    smartbill_tax_name, revolut_currency_ready, smartbill_currency_ready,
    created_at, updated_at, vies_required, fiscal_group_id,
    country_codes_json, region_codes_json, turnover_policy_id,
    seller_declaration_id
) VALUES (
    'draft-eu-business-yes-v1', 1, 'EU', 'BUSINESS', 'YES',
    'EU_B2B_REVERSE_CHARGE', 0, 0, 1,
    'VAT reverse charge applies; the customer accounts for VAT using its validated VAT identification number.',
    'DRAFT', NULL, NULL, 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Requires the seller Romanian intra-EU services VAT registration before activation; customer VAT IDs are verified through VIES.',
    '', 1, 1, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW()), 1,
    'EU_BUSINESS', '[]', '[]', NULL, NULL
) ON CONFLICT (id) DO NOTHING;

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note,
    status, approved_by, approved_at, evidence_ref, reporting_note,
    smartbill_tax_name, revolut_currency_ready, smartbill_currency_ready,
    created_at, updated_at, vies_required, fiscal_group_id,
    country_codes_json, region_codes_json, turnover_policy_id,
    seller_declaration_id
) VALUES (
    'approved-xx-individual-no-v1', 1, 'XX', 'INDIVIDUAL', 'NO',
    'NON_EU_ELIGIBLE_TERRITORY_NO_DESTINATION_TAX', 0, 0, 0,
    'No Romanian VAT or assessed destination general sales tax is charged for this billing address.',
    'APPROVED', 'owner-final-commercial-authorization-2026-12-24',
    EXTRACT(EPOCH FROM NOW()), 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Enabled only for verified no-general-sales-tax territories: Oregon and New Hampshire.',
    '', 1, 1, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW()), 0,
    'NON_EU_INDIVIDUAL', '["US"]', '["OR","NH"]', NULL, NULL
) ON CONFLICT (id) DO NOTHING;

INSERT INTO tax_policies(
    id, version, country_code, customer_type, vat_registered, treatment,
    rate_basis_points, tax_inclusive, reverse_charge, invoice_note,
    status, approved_by, approved_at, evidence_ref, reporting_note,
    smartbill_tax_name, revolut_currency_ready, smartbill_currency_ready,
    created_at, updated_at, vies_required, fiscal_group_id,
    country_codes_json, region_codes_json, turnover_policy_id,
    seller_declaration_id
) VALUES (
    'approved-xx-business-any-v1', 1, 'XX', 'BUSINESS', 'ANY',
    'NON_EU_ELIGIBLE_TERRITORY_NO_DESTINATION_TAX', 0, 0, 0,
    'No Romanian VAT or assessed destination general sales tax is charged for this billing address.',
    'APPROVED', 'owner-final-commercial-authorization-2026-12-24',
    EXTRACT(EPOCH FROM NOW()), 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Enabled only for verified no-general-sales-tax territories: Oregon and New Hampshire.',
    '', 1, 1, EXTRACT(EPOCH FROM NOW()), EXTRACT(EPOCH FROM NOW()), 0,
    'NON_EU_BUSINESS', '["US"]', '["OR","NH"]', NULL, NULL
) ON CONFLICT (id) DO NOTHING;
