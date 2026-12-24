# Phase 7.2 International Tax-Policy Readiness Matrix

Date: 2026-12-23  
Issuer: ZECE LA GRILE S.R.L., CIF 53193948  
Series: CORE

This matrix prepares the checkout decisions required for international sales.
It is not an accountant approval and does not create production tax-policy
rows. A checkout remains unavailable until an accountant-approved
tax_policies row exists for the exact country, customer type and VAT status.

Phase 7.3 supersedes the currency-policy uncertainty: the owner approved
USD payment and USD invoices everywhere outside Romania. The fiscal decisions
in this document remain subject to accountant approval. See
PHASE_7_3_INTERNATIONAL_ACTIVATION_MATRIX.md for the current production
worksheet.

## Exact UAE root cause

An AE individual profile resolves as:

- country_code = AE
- customer_type = INDIVIDUAL
- vat_registered = NO

The quote engine queried approved tax_policies for those values and found no
row. It failed before currency, BNR, order creation or Revolut. The old
response exposed internal wording about an unapproved tax policy.

Phase 7.2 keeps the fail-closed decision but changes the customer message:

> Online checkout is not yet available for this billing profile. You can
> still save it and use it later; no payment will be taken.

The profile now saves successfully. UAE regional validation requires an
emirate and allows the postal/P.O. box field to remain blank because the UAE
does not operate a general postal-code system. A UAE business must provide a
valid 15-digit Tax Registration Number. None of this approves UAE VAT
treatment.

## Payment and invoice currency

- Credits are always denominated in USD.
- Romanian profiles pay in RON using the immutable official BNR snapshot.
- Approved international profiles pay in USD.
- The current runtime keeps invoice currency equal to the approved checkout
  currency. Before approving a category that requires local-currency VAT or
  invoicing, the accountant must approve that explicit invoice-currency model.
- Country or currency never selects tax treatment by itself.

## Complete category matrix

| Category | Payment | Minimum profile evidence | Tax analysis requiring approval | Current checkout |
|---|---|---|---|---|
| Romania Individual | RON via BNR | Name, country, county, 6-digit postal code, city, address | General RO individual treatment and invoice wording; current policy is restricted to the owner test account | Owner-test allowlist only |
| Romania Business | RON via BNR | Company/contact, CUI/tax ID, optional VAT/registration IDs, county, postal code, address | Separate RO business VAT-registered/non-registered treatment and non-VAT supplier wording | Unavailable |
| EU Individual | USD | Name, address, city/region, postal code where required | Article 58 B2C sourcing, EUR 10,000 TBE threshold, Romanian VAT/Union OSS registration, destination rate and evidence | Unavailable |
| EU Business | USD | Company, tax ID and country-prefixed VAT ID, address | Article 44 customer place of supply, VIES evidence, reverse charge, cross-border reporting | Unavailable |
| Non-EU Individual | USD | Name, address, city/region, postal code where applicable | Article 59 outside-EU analysis plus destination-country digital-service VAT/GST and registration | Unavailable |
| Non-EU Business | USD | Company, tax ID, local VAT/TRN where applicable, address | Customer-country reverse charge, withholding, registration and invoice identifiers | Unavailable |

## Official sources reviewed

- VAT Directive Articles 44, 58 and 59:
  https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:02006L0112-20250101
- European Commission VAT e-commerce explanatory notes:
  https://taxation-customs.ec.europa.eu/system/files/2020-12/vatecommerceexplanatory_28102020_en.pdf
- ANAF guidance on the EUR 10,000 TBE threshold:
  https://static.anaf.ro/static/10/Anaf/formulare/085_OPANAF_1254_2021.pdf
- UAE Federal Tax Authority VAT registration:
  https://tax.gov.ae/en/taxes/Vat/vat.topics/registration.for.vat.aspx
- UAE Federal Tax Authority VAT Education Guide, June 2026:
  https://tax.gov.ae//Datafolder/Files/Pdf/2026/Guide/VAT%20Education%20Guide%20-%2029%2006%202026-rep.pdf

The UAE FTA currently states that the AED 375,000 mandatory threshold is not
applicable to foreign businesses and that a foreign business may need to
register when making UAE supplies and no other person accounts for the VAT.
The UAE guide places electronic services according to use and enjoyment.
Whether Coresome's GPU service is an electronic service for UAE VAT and
whether the company must register must be confirmed by the accountant rather
than inferred from the USD price or company's Romanian VAT status.

## Exact accountant decisions before activation

1. **Romania general:** confirm whether the restricted RO individual policy
   can become the standard category and approve a separate RO business policy
   for VAT and non-VAT customer states.
2. **EU individual:** confirm EUR 10,000/Union OSS position, VAT registration
   in Romania, destination rates, invoice currency and customer-location
   evidence.
3. **EU business:** confirm VIES evidence, reverse-charge wording, invoice
   currency and whether a VAT-unregistered Romanian supplier may issue and
   report these supplies as required.
4. **UAE individual:** confirm whether Coresome's service is within UAE
   electronic-service rules, whether the company must register in the UAE,
   the applicable rate, invoice requirements and Romanian reporting.
5. **UAE business:** confirm reverse-charge/self-accounting, 15-digit TRN
   evidence, invoice wording and local reporting.
6. **Other non-EU countries:** approve a country-specific row before exposing
   that country; never apply a blanket zero VAT rate.

The machine-readable preparation is
config/tax-policy-matrix.phase7_2.json.
