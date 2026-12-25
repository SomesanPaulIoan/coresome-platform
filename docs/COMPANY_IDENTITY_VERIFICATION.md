# Company and Billing Identity Verification

Verified: 2026-12-20 UTC; provider status updated through the 2026-12-25 production acceptance.

## Operating company

| Field | Verified value |
| --- | --- |
| Legal name | ZECE LA GRILE S.R.L. |
| Tax identifier | 53193948 |
| Trade registry number | J2025100876005 |
| Registered office | Str. Împăratul Traian nr. 27, Mun. Bistrița, Județul Bistrița-Năsăud, România |
| VAT status recorded for billing policy | Not registered for standard Romanian VAT |
| SmartBill invoice series | `CORE` |

Identity was checked against the official Romanian ANAF taxpayer service. Public registry and VAT status must be rechecked before material billing-policy changes and must not be hardcoded into broad tax decisions.

## Provider isolation

Coresome uses dedicated Revolut and SmartBill credentials and the `CORE` invoice series. It does not share payment credentials or invoice series with unrelated business activities.

Credentials:

- live outside Git in protected server-owned files;
- are installed through no-echo workflows;
- are never shown in logs, browser bundles, reports or tickets;
- are rotated verify-before-revoke;
- do not authorize transfers between business activities.

Any provider account that must be shared at the merchant level uses separate namespaced orders, webhooks, credentials where supported and reconciliation reports.

## Current commercial state

Revolut Hosted Checkout and SmartBill `CORE` invoicing are active for approved accounts under the global checkout policy. The current seller treatment, currency, tax context and invoice rules are implemented through versioned tax policies rather than a country allowlist.

The 2026-12-25 backup and acceptance verified the financial records without initiating another payment. Live payment evidence spans approved-account checkout, provider webhook verification, paid-credit ledger entries, SmartBill invoice/PDF retrieval, email delivery, collection reconciliation and exact ledger reconciliation.

## Compliance boundaries

- The application records tax treatment; it does not create a statutory tax registration.
- A Romania small-business declaration and EU threshold state need current owner/accountant facts and monitoring.
- EU VAT-registered business reverse charge uses live VIES validation.
- Non-EU treatment states what Coresome collects and does not assert a destination exemption.
- RO e-Factura is tracked only with separate evidence. SmartBill PDF, email and collection are not proof of tax-authority submission.
- Bank details or fiscal wording required on invoices must be confirmed in SmartBill by the owner and accountant.

See [PAYMENT_ARCHITECTURE.md](PAYMENT_ARCHITECTURE.md), [BILLING_AND_INVOICING.md](BILLING_AND_INVOICING.md), [PRODUCTION_ACCEPTANCE.md](PRODUCTION_ACCEPTANCE.md) and [PRODUCTION_READINESS.md](PRODUCTION_READINESS.md).
