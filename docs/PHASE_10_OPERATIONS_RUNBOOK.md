# Phase 10 Commercial Checkout Operations Runbook

This runbook supersedes the checkout-allowlist section of the historical
Phase 9 runbook. Read it with [REVOLUT_PRODUCTION_RUNBOOK.md](REVOLUT_PRODUCTION_RUNBOOK.md),
[SMARTBILL_PRODUCTION_RUNBOOK.md](SMARTBILL_PRODUCTION_RUNBOOK.md) and
[PHASE_7_1_OPERATIONS_RUNBOOK.md](PHASE_7_1_OPERATIONS_RUNBOOK.md).

## Current operating boundary

- Public website and documentation remain available without an account.
- Account creation remains invitation-only and customer infrastructure access
  still requires administrator approval.
- The one-account checkout allowlist is retired. No runtime branch grants or
  denies checkout from a customer user ID.
- An authenticated approved account must still select an active billing
  category for its exact country, customer type and VAT classification.
- Romania uses RON checkout/invoice and official BNR USD/RON conversion.
  Every other country uses direct USD checkout/invoice.
- Simulated funding and the archived simulated balance remain inaccessible to
  the commercial application.

## Active production category set

The owner's final authorization and verified domestic registration facts
activate:

| Category | Customer classification | Payment / invoice | Treatment |
| --- | --- | --- | --- |
| Romania Individual | Individual | RON / RON | Supplier not VAT registered; no VAT |
| Romania Business | Business, not VAT registered | RON / RON | Supplier not VAT registered; no VAT |
| Romania Business | Business, VAT registered | RON / RON | Supplier not VAT registered; no domestic reverse charge |

An international group is active only for a verified rule and the company's
actual registration facts. USD provider support alone does not activate a tax
category, and an exception in one destination does not shut down unrelated
eligible groups.

Phase 10.1 adds:

| Reusable category | Customer classification | Payment / invoice | Treatment |
| --- | --- | --- | --- |
| Romanian groups | Individual and Business | RON / RON | Romanian non-VAT supplier treatment under the company's confirmed status |
| EU consumer group (26 member states outside Romania) | Individual and non-VAT Business | USD / USD | Romanian small-business treatment below EUR 10,000; no destination VAT option |
| EU reverse-charge group | VAT-registered Business | USD / USD | Targeted exception until the seller's intra-EU VAT registration is recorded; live VIES is required after activation |
| Global non-EU group | Individual and Business | USD / USD | Shared USD rule for every non-EU country; VAT-registered businesses self-account; only explicit legal exceptions block checkout |

The EU rule is stored once as an `EU` policy group and expanded only for
customer matching. The EU threshold guard counts current open/completed orders,
the prior-year platform total and any other company turnover entered in
private administration. It fails closed at EUR 10,000. The non-EU rule expands
to every country outside the EU from one shared policy group; it does not use a
manual country or U.S.-state allowlist. `checkout_policy_exceptions` records
only genuine legal or provider blocks, with the exact reason and evidence.

## International activation procedure

1. Identify the exact destination country, customer type and VAT status.
2. Establish the supplier's actual registration position for that supply. For
   example, Romanian intra-EU B2B services require the applicable intra-EU
   services VAT registration; a non-VAT/OSS destination rule or foreign VAT
   registration cannot be assumed.
3. Establish any company-wide turnover fact used by a threshold. The current
   fiscal monitor measures Coresome completed orders only; it is an early
   warning unless the evidence explicitly confirms the company-wide scope.
4. Verify the customer identifier requirement. EU reverse-charge policies
   should enable `vies_required`; every quote and order then performs a live
   VIES check and fails closed on invalid or unavailable results.
5. Record the official legal source, registration reference, rate, invoice
   wording, SmartBill tax name and reporting obligation in the MFA-protected
   checkout policy form.
6. Verify both Revolut and SmartBill currency readiness.
7. Test the full quote, checkout, signed webhook, ledger, invoice, collection,
   PDF and email path in an isolated environment before a real purchase.

An individual destination exception does not activate another country or
state. Reusable EU and non-EU group policies cover only their explicit
members, and individual/business VAT statuses remain separate contexts. Never
infer reverse charge solely from a company-type label or a VAT-like string.

## VIES behavior

EU VAT-registered business policies may set `vies_required=true`. The server
calls the official European Commission `checkVat` SOAP endpoint, discards the
returned member-state name and address, and retains only a validity decision in
the live request path. It checks again when the immutable quote is converted
to an order. Invalid syntax/status returns `VAT_ID_NOT_VALID`; provider outage
returns retryable `VAT_VALIDATION_UNAVAILABLE`. Neither creates a payment
order.

## Deployment and rollback

Use `scripts/phase10/deploy_commercial_release.py` only after a verified
encrypted all-service backup. The script:

1. requires zero GPU claims and zero active instances;
2. verifies the four protected containers and financial snapshot;
3. installs one immutable release directory;
4. stops and starts only `coresome-commercial.service`;
5. applies any pending reviewed migration, including
   `020_global_checkout_exceptions` for global group fallback and targeted
   exceptions, and verifies
   unchanged financial counts and purchased-credit units;
6. verifies the three Romanian policies, two EU consumer policies, three global
   non-EU policies, seven targeted exceptions, six group records and zero
   active EU reverse-charge policies;
7. removes the legacy allowlist and duplicate invoicing gate atomically while
   preserving file owner, mode and the current legal document versions;
8. verifies health, protected container identities, fleet state and public
   routes; and
9. writes root-only deployment evidence.

On failure, the script switches `/opt/coresome-commercial/current` back to the
previous release, restores the configuration backup atomically and starts only
the commercial service. The Phase 10 migration is additive; never down-migrate
or delete financial/policy audit evidence as a rollback shortcut.

## Incident controls

- To suspend all checkout, set `payments.checkout_enabled=false` and restart
  only `coresome-commercial.service`.
- To disable a single destination without deleting audit history, retire the
  corresponding policy or version it to an unavailable state through a reviewed
  migration/admin action.
- Keep signed webhooks, PostgreSQL, SmartBill, Purelymail and existing customer
  rows enabled; disabling checkout does not cancel provider callbacks or
  financial reconciliation.
- Do not modify `zecelainfo.ro`, `zecelaexamene.ro`, GPU rigs, Docker daemons,
  mining containers, CDI files or unrelated Caddy routes during a payment
  incident.

