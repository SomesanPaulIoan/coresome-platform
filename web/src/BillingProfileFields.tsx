import React from "react";
import { Field } from "./components";
import type { BillingProfile, CountryAddressRule, User } from "./types";


export type BillingFormData = {
  id: string;
  account_type: "INDIVIDUAL" | "BUSINESS";
  full_name: string;
  legal_company_name: string;
  billing_email: string;
  country_code: string;
  region: string;
  city: string;
  postal_code: string;
  address_line1: string;
  address_line2: string;
  tax_id: string;
  vat_id: string;
  trade_registry_number: string;
  profile_label: string;
  vat_status: "NOT_APPLICABLE" | "VAT_REGISTERED" | "NOT_VAT_REGISTERED";
  is_default: boolean;
};

export function emptyBillingForm(user: User): BillingFormData {
  return {
    id: "",
    account_type: "INDIVIDUAL",
    full_name: user.display_name,
    legal_company_name: "",
    billing_email: user.email,
    country_code: "",
    region: "",
    city: "",
    postal_code: "",
    address_line1: "",
    address_line2: "",
    tax_id: "",
    vat_id: "",
    trade_registry_number: "",
    profile_label: "",
    vat_status: "NOT_APPLICABLE",
    is_default: false,
  };
}

export function formFromProfile(profile: BillingProfile): BillingFormData {
  return {
    id: profile.id,
    account_type: profile.account_type,
    full_name: profile.full_name,
    legal_company_name: profile.legal_company_name,
    billing_email: profile.billing_email,
    country_code: profile.country_code,
    region: profile.region,
    city: profile.city,
    postal_code: profile.postal_code,
    address_line1: profile.address_line1,
    address_line2: profile.address_line2,
    tax_id: profile.tax_id,
    vat_id: profile.vat_id,
    trade_registry_number: profile.trade_registry_number,
    profile_label: profile.profile_label ?? "",
    vat_status: profile.vat_status ?? "NOT_APPLICABLE",
    is_default: profile.is_default,
  };
}

export function billingProfilePayload(form: BillingFormData): Record<string, unknown> {
  return {
    id: form.id || undefined,
    account_type: form.account_type,
    full_name: form.full_name,
    legal_company_name:
      form.account_type === "BUSINESS" ? form.legal_company_name : "",
    billing_email: form.billing_email,
    country_code: form.country_code,
    region: form.region,
    city: form.city,
    postal_code: form.postal_code,
    address_line1: form.address_line1,
    address_line2: form.address_line2,
    tax_id: form.account_type === "BUSINESS" ? form.tax_id : "",
    vat_id: form.account_type === "BUSINESS" ? form.vat_id : "",
    trade_registry_number:
      form.account_type === "BUSINESS" ? form.trade_registry_number : "",
    profile_label: form.profile_label,
    vat_status:
      form.account_type === "BUSINESS"
        ? form.vat_status === "VAT_REGISTERED"
          ? "VAT_REGISTERED"
          : "NOT_VAT_REGISTERED"
        : "NOT_APPLICABLE",
    is_default: form.is_default,
  };
}

export function BillingProfileFields({
  value,
  onChange,
  countries,
  rules,
  idPrefix = "billing",
  showProfileOptions = false,
  disabled = false,
}: {
  value: BillingFormData;
  onChange: (next: BillingFormData) => void;
  countries: Array<{ code: string; name: string }>;
  rules: {
    default: CountryAddressRule;
    by_country: Record<string, CountryAddressRule>;
    eu_countries: string[];
  };
  idPrefix?: string;
  showProfileOptions?: boolean;
  disabled?: boolean;
}) {
  const rule = rules.by_country[value.country_code] ?? rules.default;
  const business = value.account_type === "BUSINESS";
  const vatRegistered =
    business && value.vat_status === "VAT_REGISTERED";
  const vatIdRequired =
    vatRegistered && value.country_code !== "AE";
  const taxIdRequired =
    business &&
    (value.country_code === "RO" ||
      (value.country_code === "AE" && vatRegistered));
  const regionListId = idPrefix + "-region-options";

  function setField<K extends keyof BillingFormData>(
    key: K,
    fieldValue: BillingFormData[K],
  ) {
    onChange({ ...value, [key]: fieldValue });
  }

  function setAccountType(accountType: "INDIVIDUAL" | "BUSINESS") {
    onChange({
      ...value,
      account_type: accountType,
      legal_company_name:
        accountType === "BUSINESS" ? value.legal_company_name : "",
      tax_id: accountType === "BUSINESS" ? value.tax_id : "",
      vat_id: accountType === "BUSINESS" ? value.vat_id : "",
      trade_registry_number:
        accountType === "BUSINESS" ? value.trade_registry_number : "",
      vat_status:
        accountType === "BUSINESS"
          ? value.vat_status === "VAT_REGISTERED"
            ? "VAT_REGISTERED"
            : "NOT_VAT_REGISTERED"
          : "NOT_APPLICABLE",
    });
  }

  return (
    <>
      <div
        className="billing5-account-type"
        role="radiogroup"
        aria-label="Account type"
      >
        <label>
          <input
            type="radio"
            name={idPrefix + "-account-type"}
            checked={value.account_type === "INDIVIDUAL"}
            disabled={disabled}
            onChange={() => setAccountType("INDIVIDUAL")}
          />
          <span>
            <strong>Individual</strong>
            <small>Personal billing details</small>
          </span>
        </label>
        <label>
          <input
            type="radio"
            name={idPrefix + "-account-type"}
            checked={value.account_type === "BUSINESS"}
            disabled={disabled}
            onChange={() => setAccountType("BUSINESS")}
          />
          <span>
            <strong>Business</strong>
            <small>Company invoice details</small>
          </span>
        </label>
      </div>

      <div className="billing5-form-grid">
        <Field
          label={business ? "Contact name" : "Customer name"}
          htmlFor={idPrefix + "-full-name"}
        >
          <input
            id={idPrefix + "-full-name"}
            value={value.full_name}
            disabled={disabled}
            onChange={(event) => setField("full_name", event.target.value)}
            autoComplete="name"
            required
          />
        </Field>
        {business && (
          <Field label="Legal company name" htmlFor={idPrefix + "-company-name"}>
            <input
              id={idPrefix + "-company-name"}
              value={value.legal_company_name}
              disabled={disabled}
              onChange={(event) =>
                setField("legal_company_name", event.target.value)
              }
              autoComplete="organization"
              required
            />
          </Field>
        )}
        <Field label="Billing email" htmlFor={idPrefix + "-email"}>
          <input
            id={idPrefix + "-email"}
            type="email"
            value={value.billing_email}
            disabled={disabled}
            onChange={(event) => setField("billing_email", event.target.value)}
            autoComplete="email"
            required
          />
        </Field>
        <Field
          label="Country"
          hint="Select the billing country explicitly."
          htmlFor={idPrefix + "-country"}
        >
          <select
            id={idPrefix + "-country"}
            value={value.country_code}
            disabled={disabled}
            onChange={(event) =>
              onChange({
                ...value,
                country_code: event.target.value,
                region: "",
                postal_code: "",
              })
            }
            required
          >
            <option value="">Select country</option>
            {countries.map((country) => (
              <option key={country.code} value={country.code}>
                {country.name} ({country.code})
              </option>
            ))}
          </select>
        </Field>
        <Field
          label={
            rule.region_options.length
              ? rule.region_label
              : "County / State / Province / Region"
          }
          hint={
            value.country_code === "RO"
              ? "Start typing to search the Romanian county list."
              : value.country_code === "AE"
                ? "Select the emirate for the billing address."
                : rule.region_required
                  ? "Required for this billing country."
                  : "Optional where this country does not use a region."
          }
          htmlFor={idPrefix + "-region"}
        >
          {rule.region_options.length ? (
            <>
              <input
                id={idPrefix + "-region"}
                list={regionListId}
                value={value.region}
                disabled={disabled}
                onChange={(event) => setField("region", event.target.value)}
                placeholder={rule.region_label}
                autoComplete="address-level1"
                required={rule.region_required}
              />
              <datalist id={regionListId}>
                {rule.region_options.map((option) => (
                  <option key={option} value={option} />
                ))}
              </datalist>
            </>
          ) : (
            <input
              id={idPrefix + "-region"}
              value={value.region}
              disabled={disabled}
              onChange={(event) => setField("region", event.target.value)}
              autoComplete="address-level1"
              required={rule.region_required}
            />
          )}
        </Field>
        <Field label="City" htmlFor={idPrefix + "-city"}>
          <input
            id={idPrefix + "-city"}
            value={value.city}
            disabled={disabled}
            onChange={(event) => setField("city", event.target.value)}
            autoComplete="address-level2"
            required
          />
        </Field>
        <Field
          label={rule.postal_required ? "Postal code" : "Postal code / P.O. Box"}
          hint={
            rule.postal_required
              ? undefined
              : "This country does not use a general postal-code system; you may leave this blank."
          }
          htmlFor={idPrefix + "-postal"}
        >
          <input
            id={idPrefix + "-postal"}
            value={value.postal_code}
            disabled={disabled}
            onChange={(event) => setField("postal_code", event.target.value)}
            autoComplete="postal-code"
            required={rule.postal_required}
          />
        </Field>
        <Field label="Address line 1" htmlFor={idPrefix + "-address1"}>
          <input
            id={idPrefix + "-address1"}
            value={value.address_line1}
            disabled={disabled}
            onChange={(event) =>
              setField("address_line1", event.target.value)
            }
            autoComplete="address-line1"
            required
          />
        </Field>
        <Field
          label="Address line 2 (optional)"
          htmlFor={idPrefix + "-address2"}
        >
          <input
            id={idPrefix + "-address2"}
            value={value.address_line2}
            disabled={disabled}
            onChange={(event) =>
              setField("address_line2", event.target.value)
            }
            autoComplete="address-line2"
          />
        </Field>
        {business && (
          <>
            <Field
              label="VAT registration status"
              hint="Select the customer business's actual VAT status."
              htmlFor={idPrefix + "-vat-status"}
            >
              <select
                id={idPrefix + "-vat-status"}
                value={
                  value.vat_status === "VAT_REGISTERED"
                    ? "VAT_REGISTERED"
                    : "NOT_VAT_REGISTERED"
                }
                disabled={disabled}
                onChange={(event) =>
                  onChange({
                    ...value,
                    vat_status: event.target.value as
                      | "VAT_REGISTERED"
                      | "NOT_VAT_REGISTERED",
                    vat_id:
                      event.target.value === "VAT_REGISTERED"
                        ? value.vat_id
                        : "",
                  })
                }
              >
                <option value="NOT_VAT_REGISTERED">Not VAT registered</option>
                <option value="VAT_REGISTERED">VAT registered</option>
              </select>
            </Field>
            <Field
              label={
                value.country_code === "AE"
                  ? "Tax Registration Number (TRN)"
                  : value.country_code === "RO"
                    ? "Company tax identification number"
                    : "Tax identification number"
              }
              htmlFor={idPrefix + "-tax-id"}
            >
              <input
                id={idPrefix + "-tax-id"}
                value={value.tax_id}
                disabled={disabled}
                onChange={(event) => setField("tax_id", event.target.value)}
                required={taxIdRequired}
              />
            </Field>
            {vatRegistered && value.country_code !== "AE" && (
              <Field
                label="VAT identification number"
                hint="Include the country prefix, for example DE123456789."
                htmlFor={idPrefix + "-vat-id"}
              >
                <input
                  id={idPrefix + "-vat-id"}
                  value={value.vat_id}
                  disabled={disabled}
                  onChange={(event) => setField("vat_id", event.target.value)}
                  required={vatIdRequired}
                />
              </Field>
            )}
            <Field
              label="Company registration number (where applicable)"
              htmlFor={idPrefix + "-reg-com"}
            >
              <input
                id={idPrefix + "-reg-com"}
                value={value.trade_registry_number}
                disabled={disabled}
                onChange={(event) =>
                  setField("trade_registry_number", event.target.value)
                }
              />
            </Field>
          </>
        )}
        {showProfileOptions && (
          <>
            <Field
              label="Profile label (optional)"
              hint="For example: Personal, Company invoices or UAE billing."
              htmlFor={idPrefix + "-profile-label"}
            >
              <input
                id={idPrefix + "-profile-label"}
                value={value.profile_label}
                disabled={disabled}
                onChange={(event) =>
                  setField("profile_label", event.target.value)
                }
                maxLength={120}
              />
            </Field>
            <label className="billing5-save-check">
              <input
                type="checkbox"
                checked={value.is_default}
                disabled={disabled}
                onChange={(event) =>
                  setField("is_default", event.target.checked)
                }
              />
              <span>Set as default billing profile</span>
            </label>
          </>
        )}
      </div>
    </>
  );
}
