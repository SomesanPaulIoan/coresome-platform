# Founder Notifications Operations Runbook

Use this procedure for the Founding Beta business-activity notifications and
daily digest. The public operator controls are under **Administration →
Security & alerts → Founder notifications** at `/admin?tab=notifications`.

## Authority and delivery path

- **Commercial PostgreSQL:** `founder_notification_settings`,
  `founder_notification_events` and the existing `transactional_email_outbox`
  retain configuration, event identity, payload, delivery state and attempts.
- **Control-plane PostgreSQL:** `alert_founder_messages` is the narrow durable
  relay. It accepts commercial-scope requests only and carries rendered messages
  with their unique Message-ID.
- **Rig 2 external monitor:** claims pending relay rows over the existing
  authenticated agent sync, sends through the root-only local
  `alerts@coresome.eu` Purelymail configuration, keeps a protected local
  deduplication ledger and returns acceptance results.
- **Evidence boundary:** the `alerts` credential never enters Git, the VPS,
  logs, reports or the commercial database. Founder events exclude invitation
  codes, passwords, sessions, private host addresses, SSH private keys, Jupyter
  secrets and workload contents.

Rig 2 claims up to 20 messages per sync and receives at most a 300-second lease.
An expired `queued` lease can be reclaimed. Results update the control relay and
then mirror to the commercial event ledger on a later worker tick.

## Routine checks

1. Open `/admin?tab=notifications` as an MFA-authenticated administrator.
2. Confirm the sender is `alerts@coresome.eu`, the default recipient is
   `paul.somesan02@gmail.com` and the delivery badge reports the Rig 2 relay.
3. Inspect pending, failed and retried counts and the newest history rows.
4. Confirm a verified payment appears once after the signed Revolut webhook
   commits the ledger, and that no event was created by the browser return.
5. Review the Founding Beta summary. Promotional credit must remain separate
   from paid credit, cash receipts and accounting revenue.
6. On Rig 2, inspect only sanitized service status and report fields:

   ```bash
   systemctl status coresome-external-monitor.timer
   journalctl -u coresome-external-monitor.service -n 50 --no-pager
   ```

The root-only credentials live under `/etc/coresome-alerting` and the protected
delivery ledger is under `/var/lib/coresome-alerts`.

## Payment and financial-event incidents

Only the signed Revolut webhook processing path may create a successful real
payment event. The payment, credit append and invoice record are committed
before the founder event is requested. A browser return and background
reconciliation must never create that notification.

If a verified payment was committed but the founder event is missing:

1. Confirm the provider webhook outcome and the `founder.payment.completed:<order>`
   event key in commercial PostgreSQL.
2. Confirm the corresponding `CREDIT_PURCHASE` ledger row and completed payment
   order exist.
3. Use the authenticated production service call to capture the missing verified
   event; do not insert a customer balance, payment or invoice row.
4. Verify one event is generated and that replaying the same webhook cannot add
   another.

Refund, dispute, chargeback, invoice issuance, PDF and customer invoice-email
failures are derived idempotently from their authoritative tables. A financial
error notification does not alter the underlying ledger, invoice or delivery
state.

## Retry and failure handling

- Transient SMTP or network failures remain retryable with bounded backoff.
- Definite SMTP 5xx recipient/server rejections are `FAILED_PERMANENT`.
- A disconnect after message data may leave an uncertain delivery. Do not
  automatically resend an uncertain message; verify provider logs first.
- Use the audited **Retry** action in the founder section for a failed or
  credential-pending message.
- Relay recovery is idempotent by message id and event id. Never delete a
  delivery row, rewrite its payload or manually re-send a message with a new
  Message-ID.
- A failed notification never rolls back a completed payment, credit grant,
  instance launch or termination.

## Digest checks

The digest defaults to 09:00 `Europe/Bucharest` and is created once per local
date by a unique event key. It reports the previous local day and cumulative
values through the start of that day. The worker sends a pending digest on its
next tick after the configured time; a long outage can therefore delay delivery.

Verify that the report distinguishes:

- provider-confirmed cash receipts and net cash after refunds/chargebacks;
- purchased service credits and paid usage consumption;
- promotional credit granted/consumed;
- administrative adjustments;
- accounting revenue, which is not calculated by this report;
- GPU hours, fleet utilization and approved model allocation;
- Founding Beta invitations, conversions and customer categories;
- operational incidents and unresolved financial errors.

## Deployment and rollback

Before a release, create and verify an encrypted backup, then record four hosts
online, 20 qualified/mining GPUs, zero claims, zero active instances and the
protected container IDs.

The additive migrations are:

- `commercial/migrations/postgres/027_founder_notifications.sql`
- `migrations/postgres/003_founder_notification_relay.sql`

Deploy the control-plane route before the commercial relay starts using it, and
install the matching `scripts/phase2a2/external-monitor.py` on Rig 2. Restart
only the isolated Coresome control-plane, commercial and external-monitor
services. Do not touch mining units, GPU drivers, Docker daemon, Caddy's
co-tenants, Revolut, SmartBill or Purelymail credentials.

Rollback switches the managed control-plane and commercial release symlinks to
their recorded previous directories and restarts only those isolated services.
The additive tables remain in place and are harmless to older code; do not drop
them or delete delivery/financial history. On Rig 2, repoint
`/opt/coresome-external/current` to the previous immutable monitor release.

## Verification gates

After deployment verify:

1. commercial and control migrations are recorded in `schema_migrations`;
2. `/admin?tab=notifications` loads under administrator MFA;
3. a clearly labelled non-financial test is claimed by Rig 2 and reaches
   `SENT` only after Purelymail accepts it;
4. replaying the test request or relay batch creates no duplicate SMTP message;
5. fleet state remains 4 hosts / 20 GPUs / 20 mining / 0 claims / 0 active and
   protected container IDs are unchanged;
6. `zecelaexamene.ro` and `zecelainfo.ro` remain healthy;
7. no real customer, balance, payment, invoice or invitation was created for
   testing.

## Known limits

- SMTP cannot provide mathematically exact once-only delivery if a process dies
  after the server accepts data but before the local acceptance record is
  written; the local ledger and unique identifiers minimise that window.
- Rig 2 remains a single delivery and monitoring failure domain.
- The digest reports real operational records but does not calculate accounting
  revenue or fabricate missing provider state.
