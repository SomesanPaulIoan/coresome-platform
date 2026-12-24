# Production Configuration Checklist — Owner Payment Activation

Date: 2026-12-23 UTC
Current release: `owner-payment-prep-4ce6085-20261223`
Git commit: `4ce6085`
Evidence: `docs/evidence/owner-payment-activation/activation-2026-12-23.json`,
`docs/evidence/phase7/production-final.json` and
`docs/evidence/owner-payment-activation/preflight-2026-12-23.json`.

## Current production state

| Setting or invariant | Observed value | Classification |
|---|---|---|
| Service | `coresome-commercial.service` active | DEPLOYED / LIVE VERIFIED |
| Customer funding source | paid ledger + active promotional grants only; no funding-mode key | DEPLOYED / LIVE VERIFIED |
| Balance enforcement | enabled | DEPLOYED |
| Registration | `registration_mode=invite` | DEPLOYED / FAIL CLOSED |
| Revolut payment API | enabled for controlled owner test | DEPLOYED / RESTRICTED |
| Hosted Checkout | enabled; only `paul.somesan02@gmail.com` allowlisted | LIVE VERIFIED / RESTRICTED |
| SmartBill issuance | enabled; no invoice issued yet | DEPLOYED / AWAITING FIRST PAYMENT |
| Fiscal gate | approved only for `RO / INDIVIDUAL / NO`, zero-rate owner test | LIVE VERIFIED / LIMITED |
| SmartBill company | `53193948`, `ZECE LA GRILE S.R.L.` | LIVE VERIFIED READ-ONLY |
| SmartBill series | `CORE` | LIVE VERIFIED READ-ONLY |
| Registration | `invite`; public onboarding disabled | LIVE VERIFIED |
| Checkout data | 0 payment orders, 0 invoices before owner test | MEASURED |
| Retired legacy funding archive | `1682.41655777 USD` in isolated immutable archive; operational tables removed | PRESERVED / NON-SPENDABLE / APP-INACCESSIBLE |
| Real payment orders / 842 reconciled correction ledger rows (net 0 units) / invoices | 0 / 842 / 0 | RECONCILED |
| Promotional campaigns / grants / ledger | 0 / 0 / 0 | MEASURED |
| Migration chain | `postgres:009`–`012` applied | DEPLOYED / LIVE VERIFIED |
| Promotion application grants | 16/16 expected DML grants | LIVE VERIFIED |
| Webhook URL | `https://coresome.eu/api/v1/payments/revolut/webhook` | LIVE VERIFIED |
| Webhook ID | `4ceb353d-6698-476a-bcb6-e9f97f8f000c` | LIVE VERIFIED |
| Webhook events | 13/13 expected order, payment and dispute events | LIVE VERIFIED |
| Hosts | 4/4 online | LIVE VERIFIED |
| GPUs | 20/20 accounted and commercially qualified; 19 `ok`, 1 historical Remapped Rows warning (`counter=2`) | LIVE VERIFIED WITH DOCUMENTED LIMITATION |
| Unallocated GPU miners | 20/20 independent miners active | LIVE VERIFIED |
| Power limits | 20/20 at 320 W | LIVE VERIFIED |
| GPU allocations / claims / orphans | 0 / 0 / 0 | LIVE VERIFIED |
| Protected containers | `27f3c9f251b1`, `331dcc667b24`, `66e392389e1f`, `d9ae6154d8f2` all unchanged | LIVE VERIFIED |
| Public sites | `coresome.eu`, `zecelaexamene.ro`, `zecelainfo.ro` HTTP 200 | LIVE VERIFIED |

Underlying configuration paths are outside Git. Secret values were not read
into documentation, logs or reports. Dedicated Revolut and SmartBill files
remain service-owned with restricted permissions; Purelymail SMTP/IMAP
configuration remains outside Git.

## What the final funding removal does

The production application supports only the paid USD service-credit ledger
plus active promotional credits. It does not:

- restore any simulated funding path;
- enable business, international or reverse-charge checkout;
- approve public commercial tax categories;
- change GPU or storage prices;
- convert archived legacy funding rows into credit or make them spendable;
- expose a test top-up endpoint;
- enable public registration or a public invitation campaign.

The service and configuration expose no funding-mode switch or
credit-generation endpoint. The operational balance and billing tables are
removed, and the immutable legacy archive has no privilege for the commercial
application role. Production migration `010` also reversed an observed
421-row legacy rebilling regression with 421 append-only reversals; migration
`011` removed the recreated empty usage snapshots. Final ledger units are zero
and every user balance is non-negative.

The owner-controlled payment activation is a separate, narrowly scoped
configuration on top of these guarantees. It enables real Hosted Checkout and
`CORE` invoicing only for the single allowlisted Romanian individual account.
The final legal version is `owner-test-2026-12-23`; the approved tax policy is
`ro-individual-owner-test-2026-12-23`.

## Broader commercial activation prerequisites

The requirements below are satisfied for the restricted owner test. They
remain required before wider customer categories, international checkout or
public onboarding are enabled.

### Revolut checkout

Do not set `payments.enabled=true` or `payments.checkout_enabled=true` until:

1. `fiscal_policy_approved` is satisfied and the evidence reference is checked
   in;
2. final legal document versions are approved and configured;
3. the owner has enrolled TOTP MFA and retained recovery codes;
4. the controlled real payment test is approved and its checkout allowlist
   contains exactly the approved test account ID;
5. a fresh encrypted backup and restore check are current;
6. `python3 scripts/phase5/check_launch_gates.py` reports no violations.

Use a separate maintenance window. First enable only the restricted allowlist,
prove one approved purchase, and remove the restriction only under a later
owner-approved commercial activation.

### SmartBill issuance

Do not set `invoicing.fiscal_gate_approved=true` or `invoicing.enabled=true`
until the accountant/owner decision in `FISCAL_POLICY_REVIEW.md` is recorded,
including RO e-Factura treatment, approved tax rows, CORE wording, bank details
and refund/correction procedure. The company must remain `ZECE LA GRILE S.R.L.`,
CIF `53193948`, series `CORE`.

### Invitation campaigns

Campaigns are created disabled. Owner MFA is required before the private
promotion panel can be used. Before distributing any link, the owner must
approve:

- the named cohort;
- the credit amount and both expiry periods;
- final promotional credit terms;
- the exact list of recipients;
- the approved private outreach channel.

Activation is a separate confirmed action. No automatic distribution exists.

### Public registration and commercial onboarding

Keep `registration_mode=invite` until the owner explicitly approves public
registration, independent security review is complete, residual Docker/NVIDIA
risk is accepted, legal/fiscal gates are closed, controlled real payment and
20-instance lifecycle tests pass, and email credentials have been rotated.

## Pre-deployment checklist

- [ ] Zero active customer instances, GPU claims and local claims.
- [ ] Fresh encrypted backup verified by isolation restore and live controller
  start.
- [ ] Ciphertext replicated off-site with matching SHA-256.
- [ ] Current service and protected container IDs recorded.
- [ ] `payments.enabled`, `checkout_enabled`, `invoicing.enabled` and
  `fiscal_gate_approved` are false.
- [ ] PostgreSQL migration is additive and reviewed for SQLite and PostgreSQL.
- [ ] Full Python, PostgreSQL, frontend and Go tests pass.
- [ ] Public site and webhook checks are current.
- [ ] Rollback release path exists and config backup is root-only.

## Deployment command

On the VPS, after staging an exact repository snapshot and verified encrypted
backup:

```bash
python3 /path/to/source/scripts/phase7/deploy_commercial_release.py \
  --source /path/to/source \
  --release-id phase7-cleanup-<short-sha>-<UTC> \
  --backup-file /tmp/control-plane-<UTC>.tar.gz.gpg
```

The tool stops and restarts only `coresome-commercial.service`, applies the
reviewed migrations in one transaction each, verifies archived legacy data,
removes the configuration key, verifies application-role archive denial, keeps
payment and invoicing flags false and requires unchanged protected container
IDs. Because the retired tables are removed, it never rolls back to code that
can recreate simulated funding.

## Post-deployment checklist

- [ ] `coresome-commercial.service` active and local health is 200.
- [ ] No `funding_mode` configuration key exists and a legacy mode is rejected.
- [ ] Checkout and invoicing are enabled only for the exact owner allowlist.
- [ ] Migrations `009`–`012` exist; the 421 reversals match the
  remediation manifest and net ledger units are zero.
- [ ] Archived legacy balance manifest matches the pre-migration count and
  exact total; retired operational tables are absent and inaccessible to the
  application role.
- [ ] Before the first payment: real payment orders=0, live invoices=0 and the
  reconciled correction-ledger net remains zero.
- [ ] `credit_accounts` and `billing_entries` are absent; no legacy deployment
  usage snapshots or meters remain and no negative user balances exist.
- [ ] 4/4 hosts are online; 20/20 GPUs are accounted and commercially
  qualified; any historical Remapped Rows warning has an unchanged counter and
  explicit owner disposition; 20/20 miners are active.
- [ ] GPU power limits remain 320 W and no claims/orphans exist.
- [ ] Webhook check still reports 13/13 events and performs no mutation.
- [ ] The controlled owner activation record exists; broader launch gates are
  still reported as unsatisfied until their requirements close.
- [ ] `coresome.eu`, `zecelaexamene.ro` and `zecelainfo.ro` remain HTTP 200.
- [ ] Protected container IDs are unchanged.

## Phase 7.1 production status - 2026-12-23

| Item | Verified production state | Classification |
|---|---|---|
| Commercial release | phase7_1-8f3151c-20261223 | DEPLOYED |
| Database migration | postgres:013_phase7_1_billing_notifications | DEPLOYED |
| Invoice PDF cache | CORE-0001 AVAILABLE, 39971 bytes, provider content verified | LIVE VERIFIED |
| Authenticated PDF route | 200 application/pdf, CORE-0001.pdf, no-store | LIVE VERIFIED |
| Invoice email | one outbox row, SENT on attempt 1, SMTP ACCEPTED | LIVE VERIFIED |
| Owner balance | $5.00 paid and available, $0/hour, no estimate | LIVE VERIFIED |
| Idle low warning | low_balance=false; zero new warnings after deployment | LIVE VERIFIED |
| Financial duplicates | payment 1, purchase credit 1, invoice 1, delivery 1 | LIVE VERIFIED |
| SmartBill collection | effective unpaid; optional recording workflow disabled | OWNER/ACCOUNTANT DECISION |
| e-Factura | no provider REST operation; manual status not asserted | OWNER/ACCOUNTANT DECISION |

Private config expectations for this release:

- payments and checkout remain enabled only for the approved allowlist;
- invoice series remains CORE and CIF remains 53193948;
- invoicing.record_collection remains false until the accounting decision is
  recorded;
- invoice PDF bytes, email attempts and balance notification state remain in
  PostgreSQL and must be included in encrypted backups;
- administrator balance thresholds are stored in
  balance_notification_settings with defaults $5 / 3 hours / 1 hour.

### Phase 7.2 production status - 2026-12-23

| Item | Verified state | Classification |
|---|---|---|
| Commercial release | phase7_2-73f59eb-20261223 | DEPLOYED |
| Migration | postgres:014_phase7_2_billing_profiles | DEPLOYED |
| Profile management | independent modal; edit/default/archive | LIVE VERIFIED |
| Add credits state | starts at step one; no default $50 selection | AUTOMATED + BROWSER VERIFIED |
| UAE profile | saveable; emirate required; postal optional | LIVE VERIFIED |
| UAE checkout | 409 CHECKOUT_REGION_UNAVAILABLE, no order | LIVE VERIFIED |
| Romanian checkout | $5 USD credits -> 25.04 RON at 5.0073 | LIVE VERIFIED |
| Existing records | CORE-0001, $5 credit and one accepted email unchanged | LIVE VERIFIED |
| International tax categories | matrix prepared; accountant approval absent | BLOCKED - OWNER/ACCOUNTANT |

Production migration 014 adds profile_label and archived_at to billing_profiles.
Archived profiles remain for foreign-key, order-snapshot and invoice-snapshot
integrity. Never hard-delete a billing_profiles row referenced by payment
orders.

### Phase 7.3 production status - 2026-12-24

| Item | Verified state | Classification |
|---|---|---|
| Commercial release | phase7_3-57c13bd-20261224 | DEPLOYED |
| Migrations | 015 checkout readiness, 016 provider currency readiness | DEPLOYED |
| Checkbox UI | 18px accessible global checkbox in light/dark and admin/customer | AUTOMATED + BROWSER VERIFIED |
| Business VAT model | explicit VAT_REGISTERED / NOT_VAT_REGISTERED; no ID inference | IMPLEMENTED |
| Selector eligibility | RO available, saved AE unavailable and Review disabled | LIVE VERIFIED |
| Approved contexts | restricted RO individual only | LIVE VERIFIED |
| Policy activation | MFA, evidence, SmartBill and Revolut currency checks | IMPLEMENTED + DEPLOYED |
| International tax policies | none beyond restricted owner RO test | BLOCKED - OWNER/ACCOUNTANT |
| USD provider readiness | fail-closed until Revolut and SmartBill verified | BLOCKED - PROVIDER CHECK |
| CORE-0001 and $5 balance | unchanged; PDF and email preserved | LIVE VERIFIED |

Migration 016 sets RON provider readiness from the completed live transaction.
USD policies cannot appear in checkout contexts until an authorized
administrator records both Revolut USD and SmartBill USD verification while
activating an accountant-approved tax policy.

## Rollback trigger

Roll back the application release if health fails, the wallet cannot read the
real/promotional ledgers, migration grants are incomplete, protected container
IDs change or fleet/claim invariants regress. Follow
`PHASE6_ROLLBACK_RUNBOOK.md`. Never drop the additive promotion tables or
delete financial history.
