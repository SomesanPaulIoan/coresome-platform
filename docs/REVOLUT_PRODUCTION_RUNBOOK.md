# Revolut Merchant Production Runbook

## Supported integration

- Provider: Revolut Merchant API
- Base URL: `https://merchant.revolut.com`
- Pinned API version: `2025-12-04`
- Dedicated Coresome webhook path:
  `POST /api/v1/payments/revolut/webhook`
- Production URL: `https://coresome.eu/api/v1/payments/revolut/webhook`
- Code: `commercial/revolut.py`, `commercial/billing.py`

Coresome creates payment orders server-side, redirects the customer to Revolut
Hosted Checkout, and credits the USD service-credit ledger only after verified
server-to-server order state. A browser return URL is never financial proof.
Coresome never receives or stores full card numbers or security codes.

## Production activation record — 2026-12-21

The owner supplied a dedicated Coresome production Merchant API key, attested
that it belongs to **ZECE LA GRILE S.R.L., CIF 53193948**, and authorized its
use for Coresome.eu. The key was installed through the protected no-echo
installer at `/etc/coresome-commercial/secrets/revolut-secret.key`, mode
`0600`, owner `coresome-commercial:coresome-commercial`. The key value is not
present in Git, reports, browser bundles, configuration or logs.

Read-only production verification established:

- authentication against `https://merchant.revolut.com` with API version
  `2025-12-04`;
- order read access and pending-order creation/cancellation for both **RON and
  USD** (non-financial probe orders cancelled immediately);
- dispute read access and the documented JSON-array response parsing;
- dedicated webhook registration at
  `https://coresome.eu/api/v1/payments/revolut/webhook` with 13 supported
  order/payment/dispute events;
- separate webhook signing secret installed at
  `/etc/coresome-commercial/secrets/revolut-webhook.key`, mode `0600`, owner
  `coresome-commercial:coresome-commercial`;
- existing `zecelainfo.ro` and `cloudgaming.ro` webhooks were listed and left
  untouched;
- public HTTPS invalid-signature and stale-timestamp requests return `401`; a
  valid signed synthetic event on a cancelled probe order returns `204`; replay
  returns `204` without a second row; PostgreSQL retains one `IGNORED` event
  with duplicate telemetry.

No real charge, credit or invoice was created. `payments.enabled`,
`payments.checkout_enabled`, `funding_mode=real` and invoicing remain closed.
The commercial service supports a per-account checkout allowlist for the
future controlled purchase. Evidence:
`docs/evidence/phase5_final/revolut-production-activation.json` and
`docs/evidence/phase5_final/revolut-webhook-transport-probe.json`.

## Mandatory entity and credential gate

Before reading, installing or activating credentials, the owner must confirm
in Revolut Business that the merchant account belongs to
**ZECE LA GRILE S.R.L., CIF 53193948**. Do not use an account for ZECE LA
INFORMATICA S.R.L. or the educational platform.

Prefer dedicated Coresome API and webhook-signing credentials. Reusing an
existing company credential requires written owner approval after confirming
the legal entity, narrow permissions, no cross-site webhook interaction and a
safe rotation/rollback plan. Never print secret values.

The production commercial service expects:

| Setting | Meaning | Required protection |
|---|---|---|
| `payments.secret_key_file` | Revolut Merchant secret API key file | Regular file, mode `0600`, service-readable, outside Git |
| `payments.webhook_secret_file` | Dedicated webhook signing secret | Regular file, mode `0600`, service-readable, outside Git |
| `payments.api_base_url` | `https://merchant.revolut.com` | HTTPS origin without path/query |
| `payments.api_version` | `2025-12-04` | Exact supported value |
| `payments.webhook_url` | `https://coresome.eu/api/v1/payments/revolut/webhook` | HTTPS and exact configured path |

The Revolut key should have only the permissions required for order, refund,
dispute and webhook operations. Do not place credentials in JSON, systemd CLI
arguments, shell history, Git or browser code.

## Existing ZECE LA GRILE integration discovered read-only

The authorized `zecelainfo-vps` inspection confirmed that the main educational
integration uses production `https://merchant.revolut.com`, API version
`2025-12-04`, SmartBill CIF `53193948`, and has existing production webhooks
for `zecelainfo.ro` and `cloudgaming.ro`. The separate meditations integration
uses SmartBill CIF `53408044` and a different Revolut credential; it must not
be used for Coresome. Evidence:
`docs/evidence/phase5_3/revolut-upstream-discovery.json`.

The Merchant API does not return the merchant legal company name, CIF or a
complete supported-currency list, and it cannot create a Merchant API secret
key. The owner must confirm the merchant/settlement account and USD support in
Revolut Business before installing a dedicated key or approving reuse of the
existing ZECE LA GRILE key. Existing observed orders were RON only; that does
not prove USD is disabled. No educational credential or webhook was copied,
modified or revoked.

## Installing the Coresome API secret

After the protected paths are configured and the owner has created a dedicated
key or explicitly approved reuse, run as root on the commercial VPS:

```bash
sudo /opt/coresome-commercial/current/scripts/phase5/install_revolut_credentials.py
```

The installer requires typing `ZECE LA GRILE S.R.L.`, reads the key with echo
disabled, verifies it with a read-only webhook-list request, and writes it
atomically as mode `0600` owned by `coresome-commercial`. It never changes the
payment flags or prints the key. The configured environment must be
`production` with base URL `https://merchant.revolut.com`; mismatches are
rejected by configuration validation.

## Registering or rotating the dedicated webhook

Use the root-protected installation on the commercial VPS:

```bash
# Read-only check: never prints a secret and makes no changes
sudo python3 /opt/coresome-commercial/current/scripts/phase5/configure_revolut_webhook.py --check-only

# Register the exact Coresome URL if it does not exist
sudo python3 /opt/coresome-commercial/current/scripts/phase5/configure_revolut_webhook.py

# Rotate an existing exact-URL webhook with a bounded dual-signature overlap
sudo python3 /opt/coresome-commercial/current/scripts/phase5/configure_revolut_webhook.py \
  --rotate-secret --overlap-hours 24 --replace-secret-file
```

The script:

- lists existing webhooks and matches the exact Coresome URL;
- creates or updates only that URL with order and dispute events;
- refuses to continue if more than one Coresome URL exists;
- never deletes or modifies the educational-platform webhook;
- writes the returned signing secret atomically as mode `0600`;
- never changes payment or invoicing flags.

Revolut represents refunds as `Order` objects with `type=refund`; the Merchant
API has no separate refund-completed event name. Coresome subscribes to the
order events, fetches the signed event's provider order, and follows
`related_order_id` to the original purchase. A completed refund debits the
proportional USD credit once; a failed refund leaves the balance unchanged.

If rotation succeeds at Revolut but local installation fails, the overlap
period keeps dual signatures valid while the operator reruns the script or
manually installs the secret. Complete the local step immediately and verify a
signed event before ending the overlap.

## Pre-activation checks

1. Confirm the merchant account URL, legal entity and settlement account in
   Revolut Business. Record the operator, date and evidence reference outside
   secrets.
2. Verify the commercial config points to the dedicated `coresome.eu` URL and
   pinned `2025-12-04` API version.
3. Run the webhook script with `--check-only`; events must match the Coresome
   event set and the secret file must be present.
4. Verify file ownership/mode without printing content:

   ```bash
   sudo stat -c '%F %a %U:%G' /etc/coresome-commercial/secrets/revolut-secret.key \
     /etc/coresome-commercial/secrets/revolut-webhook.key
   ```

5. Confirm legal policy versions are no longer draft and the approved fiscal
   policy rows exist. Checkout must remain disabled until the accountant gate
   is recorded.
6. Run the machine gate check against the proposed config:

   ```bash
   sudo python3 /opt/coresome-commercial/current/scripts/phase5/check_launch_gates.py
   ```

7. Confirm a PostgreSQL backup and restore drill are current and protected
   containers are unchanged.

`payments.enabled`, `payments.checkout_enabled`, `funding_mode=real` and
`invoicing.enabled` are separate flags. Enable them only in an approved change
window and only after the machine checklist passes.

## Controlled real payment

Production checkout has an independent per-account allowlist gate. Before any
controlled purchase, configure the commercial service with:

```json
"payments": {
  "checkout_restrict_to_allowlist": true,
  "checkout_allowed_user_ids": ["usr-<approved-owner-test-account>"]
}
```

With the restriction enabled, the quote and payment-order endpoints fail
closed with `403 CHECKOUT_NOT_ALLOWED` for every account outside that list.
The billing summary reports `checkout_allowed=false` for those accounts, and an
empty allowlist is rejected by configuration validation. This allows one
controlled owner test without enabling normal checkout for other approved
customers. Remove the restriction only after the owner separately approves
normal production checkout and every launch gate is satisfied.

No real charge may start until the owner explicitly approves the amount,
currency, expected USD credits, BNR rate when applicable, taxes, invoice
behavior and refund method. A proposed test is 5.00 USD of credits at the
configured minimum. At the BNR publication of `4.9910` dated 2026-12-18, the
Romanian RON total for five USD is `24.96 RON`; a valid quote generated at
checkout time remains authoritative until expiry. A non-Romanian USD profile
would pay `5.00 USD` only after Revolut confirms USD support for the merchant.
Taxes remain subject to the approved fiscal policy; no real invoice is allowed
while the fiscal gate is closed.

The owner completes Hosted Checkout manually. Afterward verify:

1. Revolut shows one completed order with the expected reference, amount and
   currency;
2. one exactly matching Coresome payment order exists;
3. one `CREDIT_PURCHASE` ledger entry exists with the exact requested credit;
4. the retired funding archive and promotional balance did not change;
5. the provider webhook is verified and duplicate delivery is suppressed;
6. customer confirmation email was accepted;
7. if fiscally approved, exactly one permitted CORE invoice/PDF is associated;
8. no second credit or invoice appears after replaying the callback; and
9. refund procedure below is exercised only if the approved test plan requires
   a refund.

Never test by editing provider events, applying an unverified amount or
crediting an account manually to mimic success.

## Runtime financial controls

- **Immutable quotes:** the quote token is HMAC-signed with a derived key,
  bound to the user, normalized billing profile, exact amounts, tax and BNR
  snapshot, and expiry. The payment order stores only the token hash and an
  immutable billing snapshot. One quote token can create only one local order.
- **Provider expiration:** new Revolut orders send `expire_pending_after`
  bounded by the quote lifetime. Reconciliation cancels stale pending orders
  and re-reads authoritative provider state.
- **Parallel creation:** a database claim prevents two workers from creating
  provider orders for the same local order. A provider timeout is retried by
  reference lookup before another create attempt.
- **Identity checks:** amount, currency, type and merchant reference are
  checked before attachment or credit. A signed webhook whose order ID and
  merchant reference conflict is rejected.
- **Webhook verification:** raw bytes are verified with
  `HMAC-SHA256(secret, "v1." + timestamp + "." + raw_body)`, a five-minute
  timestamp window and a unique event fingerprint. The URL bypasses browser
  CSRF/origin checks only because it requires this provider signature.
- **Delayed/out-of-order events:** terminal status never regresses from
  `COMPLETED`; event reconciliation fetches current provider order state.
- **Usage and balances:** GPU/storage charges use exact 1e-8 USD units and
  unique idempotency keys. The ledger is append-only. PostgreSQL serializes
  financial writer transactions.

## Refunds and disputes

Administrators with MFA use private **Administration → Financial**. A refund
requires a detailed reason, explicit confirmation and an idempotency key.
Coresome sends a partial or full refund and records the provider refund order.
The USD credit debit is booked only after provider state confirms completion.

The system verifies that the provider object is a refund, relates to the exact
original payment, and matches the requested amount and currency. Cumulative
non-failed refunds cannot exceed the original payment total. Repeating the
same idempotency key does not create another refund.

Disputes are read from Revolut, recorded with provider ID, amount, currency and
status, and reconciled through opened/under-review/won/lost transitions. A lost
dispute debits the proportional USD credit once; a won dispute appends one
reversal. Never issue a second manual ledger debit for a provider dispute.

Refund fiscal documents are not issued by the Revolut code. Use only the
accountant-approved SmartBill procedure in
[`SMARTBILL_PRODUCTION_RUNBOOK.md`](SMARTBILL_PRODUCTION_RUNBOOK.md).

## Monitoring and incident response

The commercial background worker publishes sanitized observations through the
narrow commercial control-plane token. Rig 2's external monitor converts them
into email alerts:

- verified webhook processing failure;
- reconciliation discrepancy;
- repeated signed duplicate delivery;
- invoice failure or ambiguity;
- ledger chain or completed-order credit mismatch;
- PostgreSQL connection pressure.

On a financial discrepancy, disable checkout/payment writes where appropriate,
preserve the database and provider evidence, and follow
[`INCIDENT_RESPONSE_RUNBOOK.md`](INCIDENT_RESPONSE_RUNBOOK.md). Do not delete
ledger rows or manually edit balances.

## Rollback and recovery

1. Set `payments.checkout_enabled=false` and then `payments.enabled=false` if
   necessary; keep existing orders queryable for reconciliation.
2. Do not disable webhooks while external orders may still complete. Keep
   processing signed callbacks read-only for reconciliation even when new
   checkout is disabled.
3. Preserve the current `payment_orders`, ledger, webhooks, invoices and
   provider exports.
4. Reconcile every `CREATING`/`PENDING` order from the provider before closing
   the incident.
5. Restore an encrypted backup only under the database recovery runbook; never
   overwrite current data without establishing the reconciliation gap.
