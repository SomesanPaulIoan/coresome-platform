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

## Production deployment

Release `phase13-3ba4106-20261224` deployed migration
`postgres:021_unrestricted_global_checkout` on 2026-12-24. Production has zero
active static exceptions, seven retired historical exception rows, one active
EU business reverse-charge policy with live VIES, and 747 computed checkout
contexts from the shared global groups.

Live production quotes accepted Romanian, EU consumer, EU business,
non-EU individual, non-EU non-VAT business and non-EU VAT-registered business
profiles, including UAE, UK, India, Canada, Japan, California and Australia.
The controlled positive VIES path produced the EU reverse-charge quote; the
real production VIES path rejected an invalid VAT number before order
creation.

Revolut remains registered once with all 13 production events and SmartBill
continues to report `CORE-0001` paid. The financial snapshot is unchanged: one
payment order, $5.00 purchased credit, one invoice, one collection, seven
webhook events and zero promotional ledger entries. Protected container IDs
and the 4-host/20-GPU control-plane state were unchanged.

Evidence: [`deployment.json`](evidence/phase13/deployment.json),
[`production-state.json`](evidence/phase13/production-state.json) and
[`backup-verification.json`](evidence/phase13/backup-verification.json).
