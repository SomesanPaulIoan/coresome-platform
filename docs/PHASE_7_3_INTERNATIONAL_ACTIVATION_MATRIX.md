# Phase 7.3 International Checkout Activation Matrix

Date: 2026-12-24
Seller: ZECE LA GRILE S.R.L., CIF 53193948
Series: CORE

## Verified position

The owner confirmed that ZECE LA GRILE S.R.L. is not registered for standard
Romanian VAT. No evidence in the repository shows Romanian VAT/Union OSS,
VIES reporting, UAE VAT registration or another foreign VAT/GST registration.
The platform therefore cannot charge or report a tax that has not been
registered and approved.

The owner has finalized the currency policy:

| Billing region | Credits | Payment | Invoice |
|---|---|---|---|
| Romania | USD | RON | RON |
| Everywhere outside Romania | USD | USD | USD |

Only Romanian checkout uses BNR USD/RON conversion. International checkout
does not convert the amount charged to the customer. SmartBill's foreign
currency API requires a RON reporting equivalent for a USD invoice; the
platform stores an immutable official BNR snapshot for that provider field
without changing the USD payment or invoice amount. The accountant must
accept this legally required reporting presentation.

## Six-category production matrix

| Category | Proposed fiscal treatment | Rate / exemption | Legal basis and required evidence | Payment / invoice | SmartBill configuration | Reporting | Exact approval |
|---|---|---|---|---|---|---|---|
| Romania Individual | Supplier not VAT registered; no VAT charged | No VAT charge; do not call it a generic exemption | Romanian VAT registration status confirmed by owner; accountant approves wording | RON / RON via BNR | 0%, no reverse charge, customer-readable non-VAT wording | Confirm current Romanian threshold and any obligation during approval | Convert owner-test row into a general RO INDIVIDUAL/NO policy only with accountant sign-off |
| Romania Business | Supplier not VAT registered; no VAT charged | 0% no-charge, separate from VAT-registered customer status | Romanian tax ID/CUI; explicit VAT status; accountant confirms supplier non-registration wording | RON / RON via BNR | 0%, no reverse charge | Confirm registration threshold and any reporting | Approve RO BUSINESS/NO; approve RO BUSINESS/YES separately if needed |
| EU Individual | Customer-location VAT under Article 58 when TBE rules apply; otherwise confirmed Romanian threshold treatment | No blanket rate. Destination rate if OSS applies | VAT Directive Article 58, European Commission OSS guide, ANAF EUR 10,000 threshold guidance | USD / USD | Approved destination percentage and exact SmartBill tax name | Romanian VAT or Union OSS; customer-location evidence | Approve VAT/OSS registration, current threshold position, each destination and rate, wording and returns |
| EU Business, VAT registered | Article 44 customer place of supply; reverse charge | 0% supplier VAT; customer accounts | Valid country-prefixed VAT ID, VIES evidence, Article 44 and reverse-charge wording | USD / USD | 0%, reverse charge, approved wording, exact customer VAT ID | Confirm VIES retention, Romanian registration requirement, EC Sales List/recapitulative statement | Approve country policy plus VIES and reporting procedure |
| EU Business, non-VAT registered | Do not apply B2B reverse charge by default; use approved consumer/destination treatment or keep blocked | Determined by approved category | Explicit NOT_VAT_REGISTERED classification; legal company and address | USD / USD | Only after destination policy approval | Destination/OSS reporting if approved | Confirm correct legal classification and applicable treatment |
| Non-EU Individual | Outside EU VAT under Article 59 where applicable, but destination digital-service tax still applies | Country-specific. UAE proposal is 5% only if in scope and registered | VAT Directive Article 59; UAE FTA use-and-enjoyment and foreign-business registration guidance | USD / USD | Approved local rate/name or confirmed no local registration with evidence | Destination VAT/GST registration and return owner | For UAE confirm scope, registration, 5% rate, invoice wording and return owner; approve other countries individually |
| Non-EU Business, VAT registered | Customer local reverse charge where approved | 0% supplier VAT; customer accounts | Explicit VAT status, local VAT/TRN evidence, country-specific legal basis | USD / USD | 0%, reverse charge only when approved, exact ID | Customer-country reverse charge reporting | Approve each country and local evidence/reporting |
| Non-EU Business, non-VAT registered | Do not assume reverse charge; destination consumer rules may apply | Country-specific | Explicit NOT_VAT_REGISTERED classification; no TRN invented | USD / USD | Only after country policy approval | Destination registration/return if required | Approve country-specific consumer treatment or confirm no registration |

## UAE individual decision

The UAE Federal Tax Authority publishes use-and-enjoyment sourcing for
electronic services and states that the AED 375,000 mandatory threshold is
not applicable to foreign businesses. ZECE LA GRILE S.R.L. has not supplied
UAE VAT registration evidence. Therefore the accountant must confirm:

1. whether Coresome GPU cloud credits are an electronic service used and
   enjoyed in the UAE for VAT purposes;
2. whether ZECE LA GRILE S.R.L. must register with the UAE FTA;
3. whether the rate is 5%;
4. the required Arabic/English invoice fields and currency presentation;
5. the UAE return and payment owner.

Until those are approved and recorded, UAE checkout remains blocked before
order creation. The profile is saveable and the selector marks it unavailable.

## Official sources

- VAT Directive Articles 44, 58 and 59:
  https://eur-lex.europa.eu/legal-content/EN/TXT/PDF/?uri=CELEX:02006L0112-20250101
- European Commission VAT e-commerce explanatory notes:
  https://taxation-customs.ec.europa.eu/system/files/2020-12/vatecommerceexplanatory_28102020_en.pdf
- ANAF EUR 10,000 TBE threshold form and guidance:
  https://static.anaf.ro/static/10/Anaf/formulare/085_OPANAF_1254_2021.pdf
- UAE Federal Tax Authority VAT registration:
  https://tax.gov.ae/en/taxes/Vat/vat.topics/registration.for.vat.aspx
- UAE Federal Tax Authority VAT Education Guide, June 2026:
  https://tax.gov.ae//Datafolder/Files/Pdf/2026/Guide/VAT%20Education%20Guide%20-%2029%2006%202026-rep.pdf
- SmartBill foreign-currency invoice requirements:
  https://api.smartbill.ro/

## Actionable activation method

After the accountant records a concrete country decision, an MFA-authenticated
administrator uses:

Administration -> Financial -> International checkout policies -> Activate
approved policy

The administrator enters the exact approved rate, VAT status, reverse-charge
mode, tax-inclusive mode, SmartBill tax name, customer invoice wording,
reporting obligation and signed evidence reference. The change is audited,
idempotent for an identical approval and immediately affects eligible
profiles and quotes without a code deployment.

The non-secret preparation worksheet is
config/tax-policy-proposals.phase7_3.json.
