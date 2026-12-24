# Phase 13 Unrestricted Global Checkout

Date: 2026-12-24

Issuer: ZECE LA GRILE S.R.L., CIF 53193948, SmartBill series `CORE`.

## Administrator decision

The company administrator explicitly directed removal of every internally
imposed geographic or customer-category exception. Checkout no longer
consults `checkout_policy_exceptions`; all seven Phase 12 rows are retired and
the runtime has no denylist path.

## Final commercial rules

| Customer profile | Payment | Invoice | Fiscal processing |
| --- | --- | --- | --- |
| Romania individual or business | RON | RON | Existing verified Romanian non-VAT supplier treatment and BNR USD/RON conversion |
| EU individual or non-VAT business | USD | USD | Shared EU consumer treatment under the monitored threshold |
| EU VAT-registered business | USD | USD | Reverse charge with live VIES verification at quote and order creation |
| Non-EU individual or non-VAT business | USD | USD | Shared global rule; invoice states that Coresome collects no destination tax |
| Non-EU VAT-registered business | USD | USD | Customer accounts for applicable local tax under self-assessment |

These rules apply across the complete ISO country set. No country-specific
policy record is required for checkout eligibility, and no geographic or
customer-category allowlist or denylist is used.

## Registration and compliance accuracy

Activating a transaction does not create or claim a tax registration. The EU
business policy records reverse charge and live VIES verification without
asserting a seller VAT registration identifier. Non-EU policies state only
that Coresome collects no Romanian or destination tax; they do not claim that a
destination exemption or registration has been obtained. Any statutory seller
registration remains an external company compliance obligation and is not
fabricated in application data.

The legacy exception rows remain in the audit table with status `RETIRED` for
history and rollback compatibility. No runtime code reads them.

## Preserved payment workflow

The deployment preserves signed Revolut webhook verification, authoritative
payment status checks, exact currency and minor-unit validation, exactly-once
paid-credit allocation, one SmartBill `CORE` invoice, read-first collection
registration, original invoice PDF retrieval and cache, billing email
attachment, authenticated PDF download, transaction history and promotional
credit separation.
