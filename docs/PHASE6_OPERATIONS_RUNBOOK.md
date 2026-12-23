# Phase 6 Operations Runbook

## Operating boundary

Coresome production consists of four self-operated GPU rigs, one Hostinger VPS,
and the existing dedicated PostgreSQL 17 container. Treat all four rigs and
the VPS as shared production infrastructure.

Never restart or reconfigure `zle-prod`, the VPS Docker daemon, Caddy,
unrelated databases, Tailscale or host networking during routine Coresome
operation. Never run global Docker prune. Never reboot a rig without a
separate recovery and maintenance decision.

The existing runtime is rootful Docker with hardened native-container settings.
It remains trusted-internal only until independent review and explicit owner
risk acceptance close the public multi-tenancy gate.

## Normal checks

Run read-only checks before and after every change:

```bash
python3 scripts/phase5/check_launch_gates.py --allow-pending
```

Verify:

- `coresome-control-plane`, `coresome-commercial`, `coresome-gateway` and
  `coresome-public-ssh` are active;
- 4/4 hosts are online and 20/20 GPUs are accounted and commercially
  qualified; inspect any health warning rather than assuming warning-free
  state;
- zero active instances, GPU claims or orphaned local claims;
- every unallocated GPU has exactly one independent Pearl miner;
- each miner/GPU retains its 320 W configured limit;
- protected container IDs match the baseline;
- the latest encrypted backup and offsite replica match;
- public `coresome.eu`, `zecelaexamene.ro` and `zecelainfo.ro` return HTTP 200;
- the webhook check reports 13/13 events and performs no provider mutation.

The latest checks are visible at:

```text
https://coresome.eu/api/v1/public/status
```

This is public sanitized status only. It does not expose host IDs, GPU UUIDs,
secrets or customer data.

## Real wallet and promotions

Production `funding_mode` is `real`. Paid credit and promotional credit are
separate append-only ledgers:

| Ledger | Meaning |
|---|---|
| `real_credit_ledger` | Paid purchases, paid usage, refunds, chargebacks, corrections and audited administrative adjustments |
| `promotional_credit_ledger` | Campaign grants, promotional usage, usage reversals and expiry |

Do not edit or delete rows in either ledger. Do not convert promotional credit
or archived legacy funding rows into paid credit. Do not use direct SQL to credit, debit
or change campaign activation when the application workflow can perform the
operation with audit and idempotency.

When the real wallet is active:

- `/api/v1/billing/topup` and the former account credit-adjustment endpoint do
  not exist and return `404`;
- configuration with a funding-mode other than the real-only implementation is
  rejected at service startup;
- new `PROMOTIONAL_CREDIT` rows in `real_credit_ledger` are rejected;
- spendable credit is paid balance plus unexpired promotional balance; the
  legacy `credit_accounts` and `billing_entries` tables are removed;
- open usage is subtracted before deployment/start reserve checks;
- usage consumes promotional credit first and paid credit for the remainder;
- a usage correction restores paid usage first, then promotional usage.

### Campaign and invitation operations

1. Require an administrator session with enrolled TOTP MFA.
2. Open **Administration → Invitations & promotions**.
3. Create the campaign disabled and review its immutable credit amount and
   expiry periods.
4. Activate it only after the owner approves the cohort and terms.
5. Generate at most 200 links in one batch. Copy the links once; do not expect
   to recover codes because only hashes are stored.
6. Revoke unused invitations when an outreach recipient is removed.
7. Disable or archive the campaign when the approved cohort closes.
8. Export the campaign CSV for reconciliation and conversion review.

Share links use a URL fragment. Do not convert them to query parameters and do
not send codes by automated bulk email from this release.

### Promotional expiry and reconciliation

The commercial background worker reconciles due expiries. Expired grants are
excluded immediately by the expiry timestamp and receive one append-only
`PROMO_EXPIRY` entry when reconciled. Replays of the reconciler are
idempotent.

For reconciliation, compare for each campaign:

- invitations total = unused + expired + revoked + redeemed;
- each redeemed invitation corresponds to at most one grant;
- one account has at most one promotional grant;
- grant initial units equal the sum of the grant and all usage/expiry entries;
- remaining campaign credit equals unexpired, unrevoked positive grant
  balances;
- no promotional balance is represented as paid credit, cash or transferable
  credit.

## Payments and SmartBill

Production payment and invoice flags are currently false. Do not enable them
outside the approved checklist and activation window. The primary payment
trigger is the signed Revolut webhook; provider reconciliation supplements it.

If a webhook or provider alert occurs:

1. Disable new checkout first if payment integrity is uncertain.
2. Keep the webhook endpoint and signing secret available so outstanding signed
   events are durably recorded.
3. Preserve all provider events, orders, ledger rows, invoice rows and logs.
4. Reconcile each `CREATING`, `PENDING`, `SUBMITTING` or `AMBIGUOUS` record
   against Revolut or SmartBill without blindly retrying a mutation.
5. Do not manually edit balances or delete financial records.
6. Escalate any unexplained difference before re-enabling checkout or
   invoicing.

Never issue a duplicate SmartBill document after a timeout. Search SmartBill
Cloud using the exact Coresome payment reference, verify the CORE number and
amount, then use the audited reconciliation action described in
`SMARTBILL_PRODUCTION_RUNBOOK.md`.

## GPU and miner lifecycle

The scheduler must reserve GPU UUIDs, CPU, RAM, storage and one SSH port in one
transaction. Claims, ports and active instance resources remain protected by
unique constraints.

Before accepting a deployment or teardown result, verify:

- exact requested NVIDIA UUIDs and exact CDI device names;
- no other GPU is visible in the workload;
- unrelated miner container names and IDs are unchanged;
- a released GPU returns to its independent miner;
- power limits remain at the validated 320 W setting;
- customer containers retain the v3 capability, seccomp, AppArmor, read-only
  root, namespace, resource, tmpfs, mount and SSH controls.

Never consolidate miners, restart Docker or the NVIDIA driver for a customer
lifecycle action, reset a production GPU, or weaken isolation to make a test
pass.

All GPUs remain `qualified_unsanitized`. Do not accept a workload requiring
verified hardware erase until a supported reset/sanitization procedure is
qualified on isolated canary hardware.

## Backups and restore

Run the installed backup workflow on Rig 2:

```bash
sudo /opt/coresome-backup/current/scripts/phase2a/backup-control-plane.sh
```

The workflow must:

1. stream PostgreSQL custom-format dumps for control, commercial and gateway;
2. encrypt before writing ciphertext outside the VPS;
3. verify isolation restore and live-start the restored controller;
4. replicate the ciphertext to Rig 4 and compare SHA-256;
5. publish sanitized verified status to `/var/lib/coresome/backup-status.json`.

A partial or failed backup never replaces the last known-good backup. Record
the filename, checksum and verification result in evidence. Follow
`BACKUP_AND_DISASTER_RECOVERY.md` for restore; never restore over current data
without identifying the reconciliation gap.

## Email and alerts

Operational alerts go to `paul.somesan02@gmail.com`. Coresome does not use
Telegram. Transactional identities are `alerts`, `billing`, `contact`,
`noreply` and `support` at `coresome.eu`.

Verify SMTP delivery, IMAP synchronization and outbox failures without logging
credentials or message bodies containing customer secrets. Rotate credentials
only after the replacement path is installed and verified. Do not revoke the
old application password first.

## Credential handling

Secret files remain service-owned and outside Git. Do not use `cat`, shell
tracing, environment dumps, screenshots, browser bundles or logs to inspect
secrets. For provider checks use scripts that load the file in-process and
print only allowlisted metadata.

The production Revolut merchant and webhook secrets, SmartBill credentials and
Purelymail application passwords are distinct from the sister sites. Never copy
credentials between Coresome, `zecelaexamene.ro`, `zecelainfo.ro` or
CloudGaming.

## Release verification

For the Phase 6 release, inspect:

```bash
cat /var/backups/coresome-commercial/deploy-phase6-final-9dba882-20261223.json
```

The record must show:

- `migration.result=applied` (first wallet cutover; `already-applied` on the
  final release) for version
  `postgres:008_phase6_invitations_promotions`;
- `grants.privileges=16` and `grants.expected=16`;
- `config.funding_mode_after=real`;
- all four financial activation flags false;
- unchanged protected Docker IDs;
- zero active work before release;
- HTTP 200 for Coresome and both protected sister sites.

Run the public Phase 6 browser suite after a UI release:

```bash
npm --prefix web run test:phase6-public
```

It is non-mutating and verifies desktop/mobile, light/dark, fleet status,
public copy and invitation-fragment handling.

## Service degradation

If the commercial service is unavailable, keep checkout and invoice flags
false, preserve PostgreSQL and the current release symlink, and follow the
rollback runbook. Do not restart the control plane, gateway, public SSH broker,
Docker or a rig merely because the commercial UI is failing.

If a host or GPU reports an incident, quarantine only the affected UUID or
host after evidence capture. Keep already allocated sibling workloads and
unrelated miners running. Never delete or reset unknown resources to recover.
