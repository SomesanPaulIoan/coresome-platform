# Production Configuration Checklist — Phase 6

Date: 2026-12-23 UTC
Final release: `phase6-final-9dba882-20261223`
Git commit: `9dba882`
Evidence: `docs/evidence/phase6/production-after-wallet-cutover.json` and
`docs/evidence/phase6/deployment-phase6-final-9dba882-20261223.json`.

## Current production state

| Setting or invariant | Observed value | Classification |
|---|---|---|
| Service | `coresome-commercial.service` active | DEPLOYED / LIVE VERIFIED |
| Customer funding source | `funding_mode=real` | DEPLOYED / LIVE VERIFIED |
| Balance enforcement | enabled | DEPLOYED |
| Registration | `registration_mode=invite` | DEPLOYED / FAIL CLOSED |
| Revolut payment API | `payments.enabled=false` | BLOCKED — OWNER ACTION REQUIRED |
| Hosted Checkout | `payments.checkout_enabled=false` | BLOCKED — OWNER ACTION REQUIRED |
| SmartBill issuance | `invoicing.enabled=false` | BLOCKED — OWNER ACTION REQUIRED |
| Fiscal gate | `invoicing.fiscal_gate_approved=false` | BLOCKED — OWNER ACTION REQUIRED |
| SmartBill company | `53193948`, `ZECE LA GRILE S.R.L.` | LIVE VERIFIED READ-ONLY |
| SmartBill series | `CORE` | LIVE VERIFIED READ-ONLY |
| Registration and checkout data | 9 approved customers; no campaign or real payment | MEASURED |
| Retired legacy funding archive | `1682.41655777 USD` in isolated immutable archive; operational tables removed | PRESERVED / NON-SPENDABLE / APP-INACCESSIBLE |
| Real payment orders / ledger / invoices | 0 / 0 / 0 | MEASURED |
| Promotional campaigns / grants / ledger | 0 / 0 / 0 | MEASURED |
| Promotion migration | `postgres:008_phase6_invitations_promotions` applied | DEPLOYED |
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

## What the real-wallet cutover does

`funding_mode=real` changes the customer wallet and deployment checks to the
real USD service-credit ledger plus active promotional credits. It does not:

- enable Revolut checkout or charge a card;
- issue a SmartBill invoice;
- approve tax or VAT treatment;
- change GPU or storage prices;
- convert archived legacy funding rows into credit or make them spendable;
- expose a test top-up endpoint;
- enable public registration or a public invitation campaign.

The service exposes no funding-mode switch or credit-generation endpoint.
Configuration containing a non-real legacy mode fails to load, and production
deployment refuses to proceed if payment, checkout or invoicing flags are
already enabled.

## Activation prerequisites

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
python3 /path/to/source/scripts/phase6/deploy_commercial_release.py \
  --source /path/to/source \
  --release-id phase6-wallet-<short-sha>-<UTC> \
  --backup-file /tmp/control-plane-<UTC>.tar.gz.gpg \
  --enable-real-wallet
```

The tool restarts only `coresome-commercial.service`, applies only migration
`postgres:008_phase6_invitations_promotions`, verifies least-privilege grants,
keeps the payment and invoicing flags false, requires unchanged protected
container IDs and rolls back the release/config on failure.

## Post-deployment checklist

- [ ] `coresome-commercial.service` active and local health is 200.
- [ ] `funding_mode` is `real`.
- [ ] Payment, checkout and invoice flags remain false.
- [ ] Migration row and 16/16 grants exist.
- [ ] Archived legacy balance manifest matches the pre-migration count and
  exact total; retired operational tables are absent and inaccessible to the
  application role.
- [ ] Real ledger, payment-order, invoice, campaign and promotion counts match
  the pre-change state.
- [ ] 4/4 hosts are online; 20/20 GPUs are accounted and commercially
  qualified; any historical Remapped Rows warning has an unchanged counter and
  explicit owner disposition; 20/20 miners are active.
- [ ] GPU power limits remain 320 W and no claims/orphans exist.
- [ ] Webhook check still reports 13/13 events and performs no mutation.
- [ ] `check_launch_gates.py` has no violations.
- [ ] `coresome.eu`, `zecelaexamene.ro` and `zecelainfo.ro` remain HTTP 200.
- [ ] Protected container IDs are unchanged.

## Rollback trigger

Roll back the application release if health fails, the wallet cannot read the
real/promotional ledgers, migration grants are incomplete, protected container
IDs change or fleet/claim invariants regress. Follow
`PHASE6_ROLLBACK_RUNBOOK.md`. Never drop the additive promotion tables or
delete financial history.
