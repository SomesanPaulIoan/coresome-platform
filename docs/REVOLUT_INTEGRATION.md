# Revolut Merchant Integration — Phase 5

## Verified provider API

The official Revolut Merchant API documentation was checked on 2026-12-20 and
the implementation pins:

```text
Revolut-Api-Version: 2025-12-04
base URL: https://merchant.revolut.com
```

The configuration validator rejects an API version other than `2025-12-04` and
requires an HTTPS origin. The server secret is read from a root/service-owned
file, never from a browser request or a committed configuration value.

## Proven Zece la Info pattern reviewed

The read-only VPS discovery reviewed `revolutSmartbill.service.ts`,
`revolutWebhook.service.ts`, the webhook route and billing-profile service. The
working integration established:

- server-side order creation with `Authorization: Bearer <secret>` and
  `Revolut-Api-Version`;
- hosted checkout URL returned by Revolut;
- raw-body webhook signature verification using
  `HMAC-SHA256("v1.<timestamp>.<raw-body>", webhook_secret)` and a five-minute
  timestamp window;
- server-to-server retrieve-order verification before granting value;
- periodic reconciliation of pending orders;
- separate merchant credentials for the separate Zece la Grile and meditation
  integrations.

Coresome reuses those proven patterns but uses its own database, order
namespace, webhook route, state machine and secrets. It never calls the Zece
la Info application or modifies its webhook/DNS/Caddy/container configuration.

## Implemented endpoints

`commercial/revolut.py` implements:

- `POST /api/orders` with exact minor-unit amount, RON/USD currency, hosted
  redirect URL, customer email/name, and `merchant_order_data.reference`;
- `GET /api/orders/{order_id}` for authoritative server verification;
- `GET /api/orders?merchant_order_data_reference=...` to recover an uncertain
  creation without blindly creating a second order;
- `POST /api/orders/{order_id}/cancel` for expired pending orders;
- `POST /api/orders/{order_id}/refund` with `Idempotency-Key`;
- `GET /api/disputes` and `GET /api/disputes/{dispute_id}` for dispute state.

The create endpoint does not promise a provider idempotency header in the
pinned spec. Coresome therefore persists the local order and unique
`CORESOME-...` reference before the provider call, and reconciles by merchant
reference after any ambiguous response.

## Coresome webhook

Default route:

```text
POST https://coresome.eu/api/v1/payments/revolut/webhook
```

The checkout return target is
`https://coresome.eu/dashboard/billing?payment=return`, with the local order id
added as a query parameter. The prepared cancellation target is
`https://coresome.eu/dashboard/billing?payment=cancelled`. Revolut Merchant API
`2025-12-04` documents `redirect_url` as the hosted-checkout redirect; Coresome
does not send an undocumented cancellation field.

The dedicated route is served by the commercial service before browser
authentication/origin/CSRF enforcement. Required headers:

- `Revolut-Signature` (`v1=<hex>`; rotation may supply comma-separated values);
- `Revolut-Request-Timestamp` (milliseconds);

The verifier compares signatures in constant time, accepts only the five-minute
window, rejects malformed timestamps/signatures, and does not log the raw
body. The body is limited to 1 MiB. The event fingerprint is stored with a
unique constraint; exact duplicate callbacks are acknowledged without repeating
the financial transition.

The webhook is a trigger, not financial proof. For an order event, the service
fetches the order from Revolut and validates it. For a dispute event, it fetches
the dispute directly from Revolut.

## Order and event safety

Each browser checkout has a unique server-side idempotency key and unique
Coresome order ID. Repeating the same request returns the existing order rather
than creating another provider order.

Before crediting, all of these must match:

- provider order ID attached to the local order;
- exact integer amount in checkout currency;
- exact currency (`RON` or `USD`);
- `merchant_order_data.reference` or metadata reference when returned;
- authoritative provider state `completed`;
- no outstanding amount.

The local payment-order quote fields are protected by a database trigger.
`ORDER_COMPLETED` cannot be regressed by late `ORDER_CANCELLED` or
`ORDER_FAILED` events. The real ledger has an independent unique idempotency key
`payment:<order-id>`.

## Refunds and chargebacks

An administrator can request a refund only for a completed payment, with an
explicit confirmation and audit reason. The provider request uses the
administrator-supplied idempotency key. The local refund remains pending until
Revolut reports a final state. The ledger debits credits only after the refund
is verified completed, using the original immutable payment total and actual
provider refunded amount.

A lost dispute appends one proportional `CHARGEBACK` debit for the frozen
payment and may produce a negative wallet. Running compute is stopped by the
normal balance guard. A later won/reversed dispute appends one idempotent
`REVERSAL`. Storage is not deleted merely because of a chargeback.

## Dedicated Coresome configuration

Required non-secret config (all live flags remain false in this deployment):

```json
{
  "payments": {
    "enabled": false,
    "checkout_enabled": false,
    "provider": "revolut",
    "api_base_url": "https://merchant.revolut.com",
    "api_version": "2025-12-04",
    "webhook_url": "https://coresome.eu/api/v1/payments/revolut/webhook",
    "return_url": "https://coresome.eu/dashboard/billing?payment=return",
    "cancel_url": "https://coresome.eu/dashboard/billing?payment=cancelled",
    "secret_key_file": "/etc/coresome-commercial/secrets/revolut-secret.key",
    "webhook_secret_file": "/etc/coresome-commercial/secrets/revolut-webhook.key",
    "merchant_account_reference": "zlg-coresome"
  }
}
```

The secret files must be outside Git, non-world-readable and owned by the
service account. The preferred activation is a dedicated Coresome API key and
webhook under the verified Zece la Grile merchant account. Owner confirmation
of the Revolut Business legal entity remains required because the Merchant API
does not expose a legal-entity lookup by secret key.

## Test coverage

Automated tests cover Romanian RON and international USD checkout, invalid
signature/timestamp, duplicate webhook delivery, simultaneous reconciliation,
amount mismatch, currency mismatch, completed-state monotonicity, idempotent
double-credit prevention, refund completion, lost/won disputes, invoice
deduplication and provider outage behavior. These are sandbox/mock-provider
tests; they do not claim a real production purchase. A small owner-controlled
production purchase remains a separate activation test.
