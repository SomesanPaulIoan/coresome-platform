-- Phase 10.1: final commercial fiscal groups.
--
-- Concrete checkout eligibility is configuration in fiscal_policy_groups and
-- tax_policies. The application does not require an account allowlist or a
-- second manual activation for each country that shares one treatment.

CREATE TABLE fiscal_policy_groups (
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
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

ALTER TABLE tax_policies ADD COLUMN fiscal_group_id TEXT
    REFERENCES fiscal_policy_groups(id);
ALTER TABLE tax_policies ADD COLUMN country_codes_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE tax_policies ADD COLUMN region_codes_json TEXT NOT NULL DEFAULT '[]';
ALTER TABLE tax_policies ADD COLUMN turnover_policy_id TEXT;
ALTER TABLE tax_policies ADD COLUMN seller_declaration_id TEXT;

ALTER TABLE fiscal_threshold_policies ADD COLUMN current_external_turnover_minor INTEGER
    CHECK (current_external_turnover_minor IS NULL OR current_external_turnover_minor >= 0);
ALTER TABLE fiscal_threshold_policies ADD COLUMN prior_external_turnover_minor INTEGER
    CHECK (prior_external_turnover_minor IS NULL OR prior_external_turnover_minor >= 0);

CREATE TABLE seller_fiscal_declarations (
    id TEXT PRIMARY KEY,
    version INTEGER NOT NULL CHECK (version >= 1),
    scope TEXT NOT NULL,
    declaration_json TEXT NOT NULL,
    declared_by TEXT NOT NULL,
    declared_at REAL NOT NULL,
    evidence_ref TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('ACTIVE', 'DRAFT', 'RETIRED')),
    created_at REAL NOT NULL,
    UNIQUE(id, version)
);

CREATE TRIGGER seller_fiscal_declarations_no_update
BEFORE UPDATE ON seller_fiscal_declarations
BEGIN
    SELECT RAISE(ABORT, 'seller fiscal declarations are append-only');
END;

CREATE TRIGGER seller_fiscal_declarations_no_delete
BEFORE DELETE ON seller_fiscal_declarations
BEGIN
    SELECT RAISE(ABORT, 'seller fiscal declarations are retained for audit');
END;

INSERT INTO fiscal_policy_groups(
    id, name, region_scope, customer_type, vat_registered, checkout_currency,
    status, prerequisite_code, prerequisite_detail, evidence_ref,
    created_at, updated_at
) VALUES
(
    'RO_INDIVIDUAL', 'Romanian Individual', 'RO', 'INDIVIDUAL', 'NO', 'RON',
    'ACTIVE', '', '',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    strftime('%s','now'), strftime('%s','now')
),
(
    'RO_BUSINESS', 'Romanian Business', 'RO', 'BUSINESS', 'ANY', 'RON',
    'ACTIVE', '', '',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    strftime('%s','now'), strftime('%s','now')
),
(
    'EU_INDIVIDUAL', 'EU Individual', 'EU', 'INDIVIDUAL', 'NO', 'USD',
    'ACTIVE', '', '',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    strftime('%s','now'), strftime('%s','now')
),
(
    'EU_BUSINESS', 'EU Business', 'EU', 'BUSINESS', 'ANY', 'USD',
    'ACTIVE_LIMITED',
    'SELLER_INTRA_EU_VAT_ID_FOR_REVERSE_CHARGE',
    'Non-VAT businesses follow the EU B2C below-threshold rule. Customer VAT registered reverse charge requires the seller intra-EU services VAT registration and live VIES confirmation.',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    strftime('%s','now'), strftime('%s','now')
),
(
    'NON_EU_INDIVIDUAL', 'Non-EU Individual', 'NON_EU', 'INDIVIDUAL', 'NO', 'USD',
    'ACTIVE_LIMITED',
    'DESTINATION_REGISTRATION_EXCEPTIONS',
    'Enabled only in assessed territories where no destination registration applies; Oregon and New Hampshire are currently verified.',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    strftime('%s','now'), strftime('%s','now')
),
(
    'NON_EU_BUSINESS', 'Non-EU Business', 'NON_EU', 'BUSINESS', 'ANY', 'USD',
    'ACTIVE_LIMITED',
    'DESTINATION_REGISTRATION_EXCEPTIONS',
    'Enabled only in assessed territories where no destination registration applies; Oregon and New Hampshire are currently verified.',
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    strftime('%s','now'), strftime('%s','now')
);

UPDATE tax_policies
SET fiscal_group_id = 'RO_INDIVIDUAL', updated_at = strftime('%s','now')
WHERE country_code = 'RO' AND customer_type = 'INDIVIDUAL' AND status = 'APPROVED';

UPDATE tax_policies
SET fiscal_group_id = 'RO_BUSINESS', updated_at = strftime('%s','now')
WHERE country_code = 'RO' AND customer_type = 'BUSINESS' AND status = 'APPROVED';

INSERT OR IGNORE INTO seller_fiscal_declarations(
    id, version, scope, declaration_json, declared_by, declared_at,
    evidence_ref, status, created_at
) VALUES (
    'eu-b2c-below-10k-2026-12-24', 1, 'EU_B2C_TBE',
    '{"company_wide_cross_border_b2c_below_10000_eur":true,"current_year_below_10000_eur":true,"destination_vat_option_enabled":false,"established_exclusively_in_romania":true,"prior_year_below_10000_eur":true,"standard_romanian_vat_registered":false}',
    'owner-administrator-2026-12-24', strftime('%s','now'),
    'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'ACTIVE', strftime('%s','now')
);

UPDATE fiscal_threshold_policies
SET version = version + 1,
    current_external_turnover_minor = COALESCE(current_external_turnover_minor, 0),
    prior_external_turnover_minor = COALESCE(prior_external_turnover_minor, 0),
    resolution_requirement = 'Checkout stops before the configured EUR 10,000 owner launch ceiling is exceeded. At the statutory boundary, register for the applicable cross-border treatment or stop EU B2C checkout before supply.',
    evidence_ref = 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    updated_at = strftime('%s','now')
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
    updated_at = strftime('%s','now')
WHERE id = 'ro-small-business-platform-turnover';

UPDATE tax_policies
SET status = 'RETIRED', updated_at = strftime('%s','now')
WHERE id = 'ro-draft-accountant-review' AND status = 'DRAFT';

INSERT OR IGNORE INTO tax_policies(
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
    strftime('%s','now'), 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Below the aggregated EUR 10,000 current and prior-year cross-border B2C threshold; no destination VAT option; checkout stops at the ceiling.',
    '', 1, 1, strftime('%s','now'), strftime('%s','now'), 0,
    'EU_INDIVIDUAL', '[]', '[]', 'eu-tbe-b2c-10000-eur',
    'eu-b2c-below-10k-2026-12-24'
);

INSERT OR IGNORE INTO tax_policies(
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
    strftime('%s','now'), 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Non-VAT business treated under the same initial EU B2C threshold rule; no reverse charge is applied without a valid VAT identification number.',
    '', 1, 1, strftime('%s','now'), strftime('%s','now'), 0,
    'EU_BUSINESS', '[]', '[]', 'eu-tbe-b2c-10000-eur',
    'eu-b2c-below-10k-2026-12-24'
);

INSERT OR IGNORE INTO tax_policies(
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
    '', 1, 1, strftime('%s','now'), strftime('%s','now'), 1,
    'EU_BUSINESS', '[]', '[]', NULL, NULL
);

INSERT OR IGNORE INTO tax_policies(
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
    strftime('%s','now'), 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Enabled only for verified no-general-sales-tax territories: Oregon and New Hampshire.',
    '', 1, 1, strftime('%s','now'), strftime('%s','now'), 0,
    'NON_EU_INDIVIDUAL', '["US"]', '["OR","NH"]', NULL, NULL
);

INSERT OR IGNORE INTO tax_policies(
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
    strftime('%s','now'), 'docs/PHASE_11_EU_US_CHECKOUT_RECORD_2026-12-24.md',
    'Enabled only for verified no-general-sales-tax territories: Oregon and New Hampshire.',
    '', 1, 1, strftime('%s','now'), strftime('%s','now'), 0,
    'NON_EU_BUSINESS', '["US"]', '["OR","NH"]', NULL, NULL
);
