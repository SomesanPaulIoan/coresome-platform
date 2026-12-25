# Payment and Billing Architecture

## Current state

Coresome uses verified paid USD credits and separate expiring promotional credits. Checkout and invoicing are deployed for approved accounts under the global billing policy. Public registration remains invitation-only; payment availability does not grant compute access by itself.

The seller and invoice issuer is ZECE LA GRILE S.R.L., CIF 53193948, using SmartBill series `CORE`. Revolut Hosted Checkout collects payment. Wallet prices, usage and balances are denominated in USD. Romanian profiles pay and invoice in RON using an official BNR snapshot; profiles outside Romania pay and invoice directly in USD.

There is no alternate simulated funding path. Legacy pre-production balances are isolated in an immutable, non-spendable archive with no commercial-application access.

## Trust boundaries

The browser submits a requested credit amount, billing profile and accepted legal versions. It never supplies a trusted:

- price, currency, tax rate or exchange rate;
- account identity or approval status;
- provider order ID or merchant reference;
- verified payment state;
- invoice number or credit ledger amount.

Coresome derives those values from authenticated identity, immutable configuration and authoritative provider state. Card, bank and payment-authentication details remain on Revolut's infrastructure.

## Data model

The commercial database owns:

- versioned legal documents and accepted customer versions;
- individual or business billing profiles;
- versioned and approved tax policies;
- verified BNR USD/RON snapshots;
- immutable checkout quotes;
- payment orders and provider lifecycle state;
- append-only provider event records with unique fingerprints;
- paid service-credit ledger in exact integer units;
- separate promotional-credit grants and ledger;
- usage snapshots and idempotent meters;
- invoice records, original PDF cache and delivery events;
- provider-confirmed collections;
- refunds and disputes;
- billing notifications and audit events.

Financial tables use constraints and append-only triggers. Corrections are new audited entries. Accepted deployment quotes store the exact pricing and standard-package versions for the lifetime of the rental.

## Checkout flow

1. An approved customer selects a USD credit amount within configured limits.
2. The customer selects or creates an individual/business billing profile with explicit country and tax classification.
3. Coresome selects the active tax policy for that exact context. EU VAT-registered business profiles require live VIES validation when the policy requires it. Unsupported or unavailable treatment fails closed without creating an order.
4. The backend calculates an immutable quote:
   - USD service credit;
   - exact tax treatment;
   - payment and invoice currency;
   - BNR publication and exchange snapshot for RON;
   - total payable amount;
   - quote expiry;
   - accepted terms and privacy versions.
5. The browser submits the quote with an idempotency key. A database claim prevents concurrent provider-order creation.
6. Coresome persists the order and merchant reference, creates or recovers the Revolut Hosted Checkout order and returns its hosted URL.
7. Payment and card authentication occur only on Revolut.
8. A browser return requests server reconciliation only. It cannot prove payment or alter the ledger.

## Payment verification and webhooks

The provider webhook is a server-to-server route outside browser-session, origin and CSRF checks. That exemption is allowed only after verification.

The handler requires:

- a valid raw-body signature;
- a bounded provider timestamp;
- a unique SHA-256 fingerprint stored under a uniqueness constraint;
- an order and merchant reference that match a durable Coresome order.

The webhook is a hint to reconcile, not the financial authority. Coresome retrieves the provider order directly with its server-side credential and verifies provider/account ownership, exact amount in minor units, currency, merchant reference, completed state and, for refunds or disputes, provider ID and cumulative amounts.

A completed order is posted once. Out-of-order cancellation, failure or expiry events cannot regress it. A completed event for an order previously observed as expired may settle it when authoritative provider state proves captured funds.

## Ledger and usage

Paid and promotional balances remain separate.

- Paid credit is posted by one `CREDIT_PURCHASE` ledger entry with a unique payment-derived idempotency key.
- Promotional grants are created only by a valid single-use invitation redemption under database locks and triggers.
- Promotional credit expires, is consumed before paid credit according to the active policy and cannot become paid or withdrawable credit.
- Usage is calculated from authoritative lifecycle intervals and immutable pricing snapshots.
- Reconciliation appends only the positive difference between recorded and newly calculated usage. A downward correction creates a separate append-only correction.
- Running compute, additional SSD and stopped retained storage are distinct components.
- Provisioning before READY is not charged.

The ledger monitor validates the complete balance-edge chain. It detects real drift without treating tied or timestamp-inverted rows as corruption.

## Invoices and collections

One eligible payment order can create one SmartBill `CORE` invoice. The queue uses exact Decimal JSON, preserves the immutable billing snapshot and records errors without submitting a blind replacement after an ambiguous response.

Invoice issuance, original PDF availability, customer email delivery, provider-confirmed collection and any separate tax-authority submission are independent states.

- Ambiguous responses stop for manual reconciliation.
- Retrying PDF retrieval references the existing invoice.
- Billing email attaches the original PDF.
- Authenticated download verifies account ownership.
- A missing email can resend the same document under rate limits.
- Refunds and disputes are reconciled with the provider and require the applicable accounting correction.

No PDF, email or payment collection is represented as proof of e-Factura or other tax-authority acceptance.

## Currency and tax policy

The application stores reusable policies rather than code-per-country tax logic.

| Profile | Payment and invoice | Processing |
| --- | --- | --- |
| Romania | RON / RON | Supplier's recorded Romanian status; official BNR USD/RON conversion |
| EU individual or non-VAT business | USD / USD | Shared EU treatment with active threshold monitoring |
| EU VAT-registered business | USD / USD | Reverse charge with live VIES verification at quote and order creation |
| Non-EU individual or business | USD / USD | Shared global invoice treatment stating that Coresome collects no destination tax |
| Non-EU VAT-registered business | USD / USD | Customer accounts for applicable local tax under self-assessment |

Checkout no longer consults geographic or customer-category allowlists. Activating a billing rule is not a claim that a statutory registration has been obtained; seller registrations and filings remain owner/accountant obligations.

## Refunds, disputes and low balance

Refund and dispute provider identifiers are unique and reconciled before a ledger correction. A refund does not rewrite the original order history or issue a duplicate credit. Chargebacks can block new deployments and surface to financial administration.

The balance worker accepts the provider-confirmed completion and checks reserve/available-credit rules before deployment or Start. At exhaustion, compute can be stopped while storage remains under the retention policy. Low-balance notification activates only for real retained or running charges; an idle small balance is not a warning.

## Administration

Financial administration requires an administrator role with enrolled TOTP MFA. Refund initiation, manual adjustment, policy activation, threshold changes, invoice reconciliation and CSV export require explicit confirmation and audit events.

Administrators can inspect provider/order reconciliation, balances, usage, invoice state, refunds, disputes, webhook health, BNR history, tax-policy status and threshold alerts. Secrets, card data and provider credentials are never displayed.

## Evidence and remaining limitations

- [Phase 11 commercial deployment](PHASE_11_FINAL_COMMERCIAL_LAUNCH_REPORT.md)
- [Phase 13 global checkout](PHASE_13_UNRESTRICTED_GLOBAL_CHECKOUT.md)
- [Phase 14 financial reconciliation](evidence/phase14/billing-reconciliation.json)
- [Revolut production runbook](REVOLUT_PRODUCTION_RUNBOOK.md)
- [SmartBill production runbook](SMARTBILL_PRODUCTION_RUNBOOK.md)
- [Financial ledger](FINANCIAL_LEDGER.md)
- [BNR exchange-rate policy](BNR_EXCHANGE_RATE_POLICY.md)

Material limits remain: SmartBill has no general search by Coresome reference for an ambiguous submission; separate e-Factura status must not be inferred from PDF or email; tax registration and filing obligations are external company responsibilities; and no high-availability claim is made for the single PostgreSQL service.
