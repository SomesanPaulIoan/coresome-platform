# Coresome Incident Response Runbook

## Operating principles

- Protect customer files, financial integrity and the four production rigs.
- Never restart the shared VPS Docker daemon, Tailscale daemon, global firewall,
  `zle-prod-*`, the `zecelaexamene.ro` site or `zecelainfo.ro` as an incident
  shortcut.
- Never publish credentials, private keys, decrypted backups, card data or
  customer file content in logs, chat, reports or screenshots.
- Alerts are sent by email through `alerts@coresome.eu` to
  `paul.somesan02@gmail.com`. Telegram and unapproved paging destinations are
  not operational paths.
- Preserve uncertain GPU claims and financial records. Expiry or a stale
  heartbeat is not proof that cleanup or a refund succeeded.
- One scheduler/controller authority only. Do not start a second writer.

## Severity and response

| Severity | Examples | Immediate response |
|---|---|---|
| Critical | Real ledger mismatch, duplicate credits, webhook forgery/compromise, cross-account data access, controller/database outage, GPU escape suspicion, backup corruption, wrong GPU reset | Stop the affected financial or allocation path, preserve evidence, protect remaining hosts and notify the owner immediately |
| Error | Repeated webhook processing failure, invoice ambiguity/failure, SMTP identity failure, provisioning/cleanup failure, host agent offline, disk pressure | Contain the affected capability, keep claims fenced, restore service and document the measured timeline |
| Warning | Repeated MFA/login/SSH denials, duplicate signed deliveries, elevated temperature or queue backlog | Investigate, increase observation and prevent escalation; do not release resources on a timeout |

The owner is incident commander until delegating a specific technical lead.
Write decisions with UTC timestamps, actor and evidence reference. Do not wait
for complete diagnosis before stopping a confirmed path that could create
duplicate money, cross-tenant access or hardware damage.

## First 15 minutes

1. Identify alert category, affected host/account/order/UUID and first measured
   time from the alert email and private administration.
2. Confirm the protected VPS containers remain the recorded IDs:
   `zle-prod-app-1`, `zle-prod-caddy-1`, `zle-prod-postgres-1`.
3. Do not reboot or drain unrelated hardware. Do not issue broad Docker,
   nftables, Tailscale or database commands.
4. Capture read-only status: host agents, 20 GPU states, active claims,
   controller/database, public HTTPS, backup age and external monitor.
5. For a financial event, set `checkout_enabled=false` first, then
   `payments.enabled=false` if required. Keep the signed webhook endpoint online
   so delayed provider events can reconcile.
6. Record a sanitized incident ID and start the timeline.

## Payment webhook incident

### Invalid signature or spoofed callback

- The endpoint must return 401 and create no order/credit change.
- Preserve only the event hash, timestamp, provider IDs, status and source
  metadata. Do not store the signing secret.
- Check for rate spikes and confirm the public route still points to the
  Coresome commercial listener, not an educational service.
- If secret compromise is credible, rotate via
  `configure_revolut_webhook.py --rotate-secret --overlap-hours 24
  --replace-secret-file`, verify a new signed event, then allow overlap expiry.

### Valid signed but failed processing

- Keep the webhook record `RETRY_PENDING`; do not manually mark it processed.
- Fetch the provider order by server-side ID/reference and compare type,
  amount, currency and merchant reference.
- Fix the dependency or operator error, then use the normal idempotent
  reconciliation path. A successful retry cannot create a second ledger entry
  because the payment-order idempotency key is unique.

### Duplicate, delayed or out-of-order event

- Duplicate signed events are expected provider behavior. The unique event
  fingerprint and ledger key suppress duplicate effects.
- Never credit from the browser redirect.
- Terminal `COMPLETED` must not regress from a late cancel/fail event.
- Reconcile current provider state before changing status.

## Financial ledger or provider discrepancy

1. Freeze new real spending/checkout without deleting data.
2. Compare immutable `payment_orders`, provider orders/refunds/disputes,
   `real_credit_ledger` and `invoice_records`.
3. Run the read-only reconciliation queries/report and preserve the output with
   customer PII removed.
4. Never update or delete an append-only ledger row. Record an approved
   `CORRECTION` or `REVERSAL` only with a unique idempotency key, administrator
   MFA, reason and evidence.
5. For a duplicate credit suspicion, disable spending and payment activation
   first, identify both source events, and obtain owner approval for the exact
   reversing entry after provider confirmation.
6. Reconcile refunds only from a provider refund object whose type, related
   order, amount and currency all match. The credit debit is proportional and
   idempotent.
7. Verify zero missing credits, zero negative wallets, zero ledger-chain
   mismatches and the expected outstanding USD total before re-enabling.

## SmartBill invoice incident

- A definite rejection may be corrected and retried with backoff.
- HTTP 5xx, timeout, malformed success or missing invoice number becomes
  `AMBIGUOUS` and must never be retried with `POST /invoice/v2`.
- Search SmartBill Cloud manually for the Coresome payment reference, then use
  the private administrative Reconcile action. The server verifies CORE series,
  exact total, PDF and uniqueness before association.
- A full approved correction may use SmartBill reverse/storno with evidence.
  Partial fiscal corrections require the accountant-approved method.
- If a wrong company/CIF/series is discovered, disable invoicing immediately,
  preserve documents, notify the owner/accountant and obtain written
  correction instructions. Never reuse ZECE LA INFORMATICA credentials.

## Email degradation

### SMTP failure

- Check the exact identity health: `billing`, `noreply`, `support`, `contact`
  on the VPS and `alerts` on Rig 2. Alerts must continue from Rig 2 outside the
  VPS failure domain.
- Do not paste passwords into tickets, shell arguments or incident reports.
- Reinstall a replacement app password with the protected interactive script,
  verify one controlled delivery, then revoke the old app password.
- Keep outbox rows and their idempotency keys. Retrying a delivery never
  creates a second financial event.

### IMAP/support failure

- Customers can still use authenticated workspace tickets; do not discard
  inbox state.
- Preserve UID validity and last UID. Do not reset mailbox synchronization to
  force a rescan unless the owner approves the duplicate-risk plan.
- Confirm no automatic reply loops for own-domain, list, postmaster or
  Auto-Submitted mail.

## GPU, host or sanitization incident

1. Identify the exact GPU UUID and host. Never use a broad GPU index or reset
   all devices.
2. If health/Xid/release/process evidence is uncertain, quarantine that UUID in
   the control plane and preserve the local claim/fence.
3. Stop only the affected instance or that UUID's miner as required. Preserve
   unrelated miner container IDs.
4. Inspect Xid, Remapped Rows, ECC, temperature, power, PCIe link and sibling
   processes read-only. Do not run `nvidia-smi --gpu-reset`, a PCIe/sysfs reset,
   driver unload or host reboot on a production mining rig.
5. If cleanup is incomplete, keep `recovery_required` and require acknowledged
   cleanup. Do not let timeout release the claim.
6. Hardware reset/sanitization experiments require a separate isolated canary
   or explicitly approved maintenance window. Rig 3 IOMMU group 32 contains two
   GPUs sharing a reset domain; Rig 2 `GPU-4d894d9b...` has two historical
   uncorrectable remapped rows.
7. After any approved host work, verify all GPUs, original independent miners,
   claimed Uuids and container IDs before leaving maintenance.

## Administrator, session or cross-tenant access

- Suspend the affected account/session immediately where authorized by policy;
  do not suspend unrelated accounts by email guess.
- Revoke public SSH routes/keys, browser grants and ephemeral gateway keys.
- Preserve audit events with hashed IP/source data; never expose tokens or raw
  customer files.
- For MFA compromise, reset TOTP only through the audited owner-controlled
  process, invalidate sessions and issue new recovery codes offline.
- Verify cross-account requests return not-found and cannot be used to prove
  resource existence.

## PostgreSQL, backup or controller outage

- Agents retain local legal fences while the controller is unavailable. Do not
  start a second controller or restore an old database into the live volume.
- Check the bounded `coresome-postgres` health, connections and disk without
  restarting the VPS Docker daemon.
- Keep the last known-good encrypted backup and Rig 4 ciphertext replica.
- Restore only into a disposable/isolated PostgreSQL instance first, verify
  integrity, ledger sums, schema migration state and a live controller start.
- A backup failure must never overwrite the last known-good snapshot.
- Only after reconciliation and owner approval may a controlled restore replace
  live data. Record the accepted write gap.

## Recovery and closure

Before closing an incident:

- affected path is restored or remains explicitly fenced;
- no duplicate financial credit, usage debit, invoice, email, GPU claim or
  container was created;
- unrelated mining container IDs and protected educational container IDs are
  unchanged;
- exact GPU health/power/temperature and scheduler states are verified;
- PostgreSQL integrity and backup freshness are verified;
- public HTTPS/TLS, public SSH host key, SMTP and the external monitor are
  healthy;
- an encrypted backup and isolated restore check pass;
- owner receives a recovery notification;
- permanent fixes and regression tests are committed separately from
  sanitized evidence and secrets.
