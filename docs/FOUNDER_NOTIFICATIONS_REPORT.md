# Coresome Founder Notifications Report

**Status:** Implemented, tested, deployed and live-delivery verified on
2026-12-25.

**Implementation commit:** `6287aa053775340a52022a8476b52358efbb1154`

The founder now receives real-time emails for customer acquisition, verified
payments, financial exceptions and GPU instance activity, plus one daily
business digest. The default recipient is `paul.somesan02@gmail.com` and the
default sender is `alerts@coresome.eu`.

## Administration

Open:

**Administration → Security & alerts → Founder notifications**

Direct URL: `https://coresome.eu/admin?tab=notifications`

The section is available under the existing administrator authentication,
authorization and fresh-MFA write protection. It provides:

- independent enable/disable and delivery mode per notification category;
- recipient, sender, digest enablement, time and IANA timezone controls;
- a clearly labelled non-financial test action;
- pending, sent, failed, retried and suppressed delivery counters;
- searchable-by-eye delivery history with status, failures, attempts and an
  audited manual retry action;
- plain-text and sandboxed branded-HTML template previews;
- a Founding Beta summary with generated, redeemed, unused, expired and revoked
  invitations; registered, launched and paying customers; promotional credit
  granted/consumed; and conversion rates;
- desktop and mobile layouts in light and dark themes.

Every settings change, test queue action and manual retry is written to the
commercial audit log. Payment, promotional and administrative balances are
never changed by test or retry actions.

## Event and notification inventory

| Category | Trigger | Default | Delivery |
| --- | --- | --- | --- |
| New customer registration | Committed invitation-gated registration | Enabled | Immediate; configurable as digest-only |
| Founding Beta redemption | Atomic invitation redemption and $10 promotional grant | Enabled | Immediate; configurable as digest-only |
| First GPU instance ready | First authoritative `READY` transition for a customer | Enabled | Immediate; configurable as digest-only |
| Every instance launch | Subsequent `READY` launch/start transition | Enabled | Immediate; configurable as digest-only |
| Instance termination | Confirmed `TERMINATED` transition with runtime and billed total | Enabled | Immediate; configurable as digest-only |
| Successful real credit purchase | Signed Revolut webhook after the completed financial ledger transaction | Enabled | Immediate only |
| Confirmed refund | Reconciled completed provider refund | Enabled | Immediate only |
| New dispute or chargeback | Reconciled provider dispute or lost chargeback | Enabled | Immediate only |
| Invoice issuance failure | Authoritative invoice record is failed or ambiguous | Enabled | Immediate only |
| Invoice PDF failure | Original invoice PDF retrieval is failed | Enabled | Immediate only |
| Customer invoice email failure | Invoice delivery is failed or delivery-uncertain | Enabled | Immediate only |
| Customer credit exhausted | New recorded paid/promotional balance exhaustion | Disabled, configurable | Immediate only |
| Confirmed instance failure | Authoritative scheduler `FAILED` state | Disabled, configurable | Immediate only |
| Daily business digest | Once per local date at or after configured time | Enabled | 09:00 `Europe/Bucharest` |

The first successful launch uses the `first_instance_ready` category; later
launches use `instance_launch`. This avoids two overlapping emails for the same
first launch while keeping both controls independent.

Successful payment events are generated only inside the verified Revolut
webhook processing path, after `reconcile_order` has committed the payment order,
credit ledger entry and any invoice record. A Hosted Checkout browser return or
ordinary background reconciliation never creates that notification. Duplicate
and replayed signed webhooks reuse the unique
`founder.payment.completed:<payment-order>` event key and cannot create a second
email.

Registration and redemption events include customer name/email, timestamp,
billing country when available, acquisition source, invitation campaign and
internal note, promotional credit, registered-customer count and redeemed-code
count. Raw invitation codes, passwords, sessions, private host addresses, SSH
private keys, Jupyter secrets and workload contents are excluded.

## Payment and reliability behavior

The commercial PostgreSQL database retains separate settings and immutable
business-event records. Event keys and database constraints enforce idempotency.
Notification generation runs in isolation from the authoritative payment, credit
and lifecycle transaction, so an email or relay failure cannot roll back a
completed financial or infrastructure operation.

The existing transactional outbox carries rendered HTML and plain-text messages.
Transient network/SMTP failures retry with bounded backoff; definite 5xx
rejections are classified permanent; uncertain disconnects are not automatically
resent. Manual retries and settings changes are audited.

The existing Purelymail `alerts@coresome.eu` credential remains root-only on
Rig 2. The commercial service submits a narrow rendered-message batch over its
existing authenticated commercial-to-control channel. The control-plane relay
stores bounded rows, the existing Rig 2 monitor claims them through normal mTLS
sync, sends through the local `alerts` identity, and returns acceptance results.
Both relay and external-sender paths are idempotent and recover expired leases
after a monitor failure.

The daily digest reports both the previous local day and cumulative values for
registrations, paying customers, provider-confirmed cash receipts, refunds and
chargebacks, purchased credits, paid usage, promotional grants/usage,
administrative adjustments, GPU hours, fleet and model allocation, active
instances, Founding Beta activity and unresolved financial errors. It explicitly
labels accounting revenue as not calculated and never classifies promotional or
administrative credits as cash receipts.

## Validation

All checks ran against the completed implementation:

| Check | Result |
| --- | --- |
| Full Python backend suite | **525 tests passed**, 11 PostgreSQL-only tests skipped in the SQLite run |
| Isolated PostgreSQL 17 suite | **11 tests passed**, including migration, application-role, event capture, ledger and concurrency checks |
| Frontend TypeScript and production builds | Passed for commercial and workspace bundles |
| Founder notifications browser acceptance | Passed: settings, category controls, digest, test, history/retry, template previews, desktop/mobile and light/dark |
| Founding Beta promotions browser regression | Passed |
| Founding Beta customer redemption/registration browser regression | Passed |
| `npm audit` | 0 vulnerabilities |
| `pip-audit` for pinned PostgreSQL dependency | No known vulnerabilities |
| Repository documentation and legal validators | Passed |
| Secret-pattern and `git diff --check` scans | Passed |

Automated financial tests cover the first and subsequent verified payments,
duplicate/replayed webhooks, returns before the webhook, refunds, disputes,
chargebacks, invoice issuance/PDF/customer-email failures, paid/promotional/
administrative separation, SMTP transient/permanent failures, retry recovery,
digest scheduling/deduplication, MFA protection and PostgreSQL concurrency.

Browser evidence and screenshots are under
[`docs/evidence/founder-notifications/`](evidence/founder-notifications/):

- `browser-acceptance.json`
- `screenshots/desktop-light.png`
- `screenshots/desktop-dark.png`
- `screenshots/mobile-light.png`
- `screenshots/mobile-dark.png`
- `production-delivery.json`
- `production-validation.json`

## Production deployment and live verification

Before deployment, a fresh AES-256 encrypted backup was created with the
deployed baseline verifier, decrypted and restored into an isolated controller,
verified by SQLite integrity and live-start checks, replicated off site, and
checksum-matched on the second replica:

- file: `control-plane-20261225T200900Z.tar.gz.gpg`
- SHA-256: `5a994676989a04bf88dfdb91f62d146dcf0b8881ac77db6a59d6d1ae60e7ad57`
- integrity: `ok`; restore drill: `ok`; second replica verified: `true`;
  active claims: `0`.

The additive migrations `postgres:003_founder_notification_relay` (control) and
`postgres:027_founder_notifications` (commercial) were applied. No historical
invitation, payment, invoice, credit or ledger row was rewritten.

An authentic live customer instance became active after the backup baseline and
before the commercial restart. Deployment preserved it: its state and GPU-claim
fingerprint were identical before and after the control/commercial restarts, the
same 19 GPUs remained mining, and all four protected Docker IDs remained
unchanged. That customer terminated the instance naturally after deployment,
which returned the fleet to 4 hosts / 20 GPUs / 20 mining / 0 claims / 0 active.
The resulting real termination notification exercised the production lifecycle
path without synthetic financial data.

The production bundle was verified at `https://coresome.eu/admin?tab=notifications`
and contains the founder panel, Founding Beta summary and branded preview. The
unauthenticated founder API returns `401`. `coresome.eu`, `zecelaexamene.ro` and
`zecelainfo.ro` all returned HTTP 200.

A single clearly labelled non-financial test was queued to
`paul.somesan02@gmail.com` through the installed service. Rig 2 accepted it
through Purelymail, recorded a local delivery receipt and returned the result.
The commercial event/outbox and control relay all show one successful attempt:

- commercial event/outbox status: `SENT`;
- control relay status: `delivered`;
- attempts: `1`;
- Purelymail SMTP accepted: `true`;
- no customer, payment, invoice, credit purchase or promotional grant was
  created by the test.

Sanitized evidence is in
[`production-delivery.json`](evidence/founder-notifications/production-delivery.json).

## Rollback

Rollback only the isolated Coresome services and their managed release links:

- control previous release:
  `/opt/coresome/releases/phase14-control-21f68d5-20261224`
- commercial previous release:
  `/opt/coresome-commercial/releases/founding-beta-0135213-20261225T1857Z`
- external monitor previous release:
  `/opt/coresome-external/releases/phase52-0058c91-20261220`

Atomically switch the managed `current` symlink, restart only the corresponding
isolated service, and verify health, fleet state, protected container IDs and
public administration. The two additive database migrations remain in place and
are harmless to the previous code. Do not drop the relay or founder-event tables
and do not delete delivery history to roll back. The detailed procedure is in
[`docs/internal/FOUNDER_NOTIFICATIONS_RUNBOOK.md`](internal/FOUNDER_NOTIFICATIONS_RUNBOOK.md).

## Remaining limitations

- Rig 2 remains a single external monitor and sender failure domain.
- SMTP cannot guarantee mathematically exact once-only delivery if a process
  dies after server acceptance but before the local receipt or database result
  is written. Unique event/message identifiers and the local ledger minimise
  that window.
- The digest runs on the first healthy worker tick at or after its configured
  time; a service outage can delay it.
- Accounting revenue is explicitly unavailable in this business-activity report.
  Cash receipts, purchased credits, consumed credits, promotional credit and
  administrative adjustments remain distinct real records.
- Confirmed instance failure and credit exhaustion are implemented but disabled
  by default and can be enabled by the administrator.
- No real payment, refund, dispute, invoice failure or fake production customer
  was created to test the feature; those paths are covered by isolated automated
  fixtures and existing financial regression suites.
