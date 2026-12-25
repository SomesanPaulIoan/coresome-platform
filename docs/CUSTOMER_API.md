# Customer and Administrative API

## Base and authentication

The production browser origin is:

~~~text
https://coresome.eu
~~~

The commercial API is served on the same origin. Internal scheduler, database, host-agent and administrative transports are not customer endpoints.

JSON requests use `Content-Type: application/json`. A successful sign-in sets:

- `coresome_session`: HttpOnly, SameSite=Strict, transport-protected session cookie;
- `coresome_csrf`: SameSite=Strict CSRF cookie readable by the frontend.

Authenticated mutations require:

~~~http
X-CSRF-Token: <coresome_csrf value>
~~~

Deployment and other retryable mutations require an idempotency key where the route accepts one. Errors use a stable shape:

~~~json
{
  "error": "STABLE_CODE",
  "message": "Human-readable explanation",
  "request_id": "safe-correlation-id"
}
~~~

Unexpected failures return a generic 500 without stack traces, host paths or database detail. The browser never receives an infrastructure or scheduler administration token.

## Public endpoints

These endpoints require no account and return public catalog data only. Private host identities, GPU UUIDs, infrastructure addresses and customer records are excluded.

### `GET /healthz`

Process health.

### `GET /api/v1/public/status`

Returns aggregate fleet and service state:

- online and total hosts;
- installed, hardware-qualified, standard-package rentable and currently available GPUs;
- reserved/rented counts and capacity shortfall;
- aggregate location and storage capacity;
- controller, customer API and agent health.

Availability is a snapshot. The scheduler rechecks capacity in the deployment transaction.

### `GET /api/v1/public/offers`

Returns deployable same-host offers and optional filters for model, location, minimum GPU/storage/RAM/VRAM, maximum price, multi-GPU support and sort order.

Each offer includes an opaque ID, public model and location labels, per-GPU VRAM, supported counts, aggregate package, availability, included resources and current public price information.

### `GET /api/v1/public/pricing`

Returns the authoritative GPU-hour rates, standard-package policy, additional-storage rates, billing policy and version identifiers. CPU and RAM are included in the configured GPU package rather than sold as separate line items.

### `GET /api/v1/public/pricing/quote`

Query inputs include:

- `offer_id`;
- `template_id`;
- `gpu_count`;
- `storage_gb`;
- supported CPU/RAM values when the public capacity-balanced range permits them.

The response contains the opaque quote, pricing and policy versions, exact package, memory and storage, itemized components, running and stopped projections, and the stopped-storage policy. A stale or incompatible combination fails instead of returning an assumed price.

### `GET /api/v1/public/apps`

Returns the qualified application catalog, compatible configurations, model/workflow details, cache state and customer-facing unavailable reasons. An application is deployable only for an exact compatible scope.

### `GET /api/v1/public/models`

Returns model family, revision, licence, workload, precision, artifact size, required and recommended VRAM, supported GPUs, qualification state, cache state and configurations. A configuration includes GPU count, topology, context and public rate information.

### `GET /api/v1/public/templates`

Query: `offer_id` and `gpu_count`.

Returns exact template evaluation with image identity, qualification checks, CUDA/driver scope, topology requirement and an actionable disabled reason. The deployment path must revalidate the accepted version.

### `GET /api/v1/public/configuration`

Returns an offer/template/count configuration boundary, public resource constraints, a sample quote and the reminder that the scheduler performs final atomic validation.

### `GET /api/v1/public/legal-documents`

Returns the active legal package, all active document versions, registration
and checkout requirements, and the separate immediate-performance statement.
The current package exposes 15 documents in English and Romanian. No account,
session or Tailscale connection is required.

### `GET /api/v1/public/legal-documents/<language>/<slug>`

Returns one active document's version metadata, canonical URL, available
languages and Markdown body. The server verifies the body hash against the
immutable document row before responding. A stale or mismatched publication
fails closed.

### `POST /api/v1/public/contact`

Submits a bounded public contact form with validation and anti-abuse controls. Clients must not include passwords, keys, card data or other secrets.

## Authentication and account endpoints

| Method and path | Purpose |
| --- | --- |
| `POST /api/v1/auth/register` | Atomically redeem a valid invitation, create an activated unverified account and allocate any campaign promotional grant; requires matching `password` and `confirm_password` |
| `POST /api/v1/auth/login` | Sign in and establish session/CSRF cookies |
| `POST /api/v1/auth/logout` | Revoke the current session |
| `POST /api/v1/auth/forgot-password` | Queue a hashed, expiring reset token with a generic response |
| `POST /api/v1/auth/reset-password` | Consume one reset token and replace the password |
| `POST /api/v1/auth/verify-email` | Verify a one-use email token |
| `GET /api/v1/auth/session` | Return the safe current-session profile |
| `GET /api/v1/account/summary` | Return account, approval and entitlement state |
| `GET /api/v1/account/ssh-keys` | List account-owned keys |
| `POST /api/v1/account/ssh-keys` | Add a validated public SSH key |
| `DELETE /api/v1/account/ssh-keys/<id>` | Revoke an account-owned key and active grants |
| `GET /api/v1/account/security-events` | List account-scoped authentication and security history |
| `GET/PUT /api/v1/account/notifications` | Read or modify safe notification preferences |
| `GET /api/v1/account/legal` | Return active document versions, immutable historical acceptances and any required reacceptance |
| `POST /api/v1/account/legal/reacceptance` | Record affirmative acceptance of the current Terms of Service and Privacy Policy in the existing session |

Invitation, verification, reset and session tokens are stored as hashes. Cross-account account objects return not-found.

## Instance endpoints

### `GET /api/v1/instances`

Returns only the authenticated account's deployments, synchronized from the scheduler.

### `POST /api/v1/instances`

The body includes a name, opaque offer, template, GPU count, storage, optional personal SSH key, optional non-reserved environment values and accepted pricing identifiers. The backend derives owner, host, exact GPU UUIDs, availability, qualification, image identity, package and final price.

If accepted pricing or policy changed, the route returns `409 PRICE_CHANGED` with a fresh quote. The client must present the new quote for confirmation before resubmitting. Accepted deployments store immutable pricing, standard-package and qualification snapshots.

### `GET /api/v1/instances/<deployment-id>`

Returns safe lifecycle state, accepted configuration and price, progress, events, scoped access details and telemetry summary. Another account receives `404`. SSH details appear only after the host has verified the authenticated session path and the deployment is READY.

### Lifecycle mutations

| Path | Behavior |
| --- | --- |
| `POST /api/v1/instances/<id>/stop` | Confirm shutdown, release compute and retain encrypted storage |
| `POST /api/v1/instances/<id>/start` | Revalidate credit and same-host capacity, then restore compute |
| `POST /api/v1/instances/<id>/restart` | Restore READY while preserving the workspace |
| `POST /api/v1/instances/<id>/terminate` | Require `acknowledge_data_loss: true` and permanently clean the selected instance |

All lifecycle actions are idempotent and fenced. Stop does not delete files. Terminate destroys the workspace and revokes access.

### Telemetry and diagnostics

- `GET /api/v1/instances/<id>/metrics` returns bounded, deployment-scoped metrics. CPU percentage is normalized to the vCPU entitlement; raw Docker CPU and quality metadata are retained. Inconsistent host-driver GPU utilization is returned as unavailable rather than as a fabricated zero.
- `GET /api/v1/instances/<id>/logs?tail=200` retrieves bounded, redacted container logs for the owner.

### Workspace grants

`POST /api/v1/instances/<id>/workspace/grants` accepts a fixed tool selector: `terminal`, `files`, `jupyter` or `application`.

The commercial service verifies owner, READY state and template capability, then returns a short-lived connect URL whose one-time code is in the fragment. Opening the tool never creates a GPU, storage, support or billing record. Cross-account requests receive `404`. Grants are revoked on logout, suspension and lifecycle transitions.

## Billing and payment endpoints

| Method and path | Purpose |
| --- | --- |
| `GET /api/v1/billing/summary` | Paid/promotional balance, pending usage, available credit, rate and transaction history |
| `GET /api/v1/billing/options` | Approved credit amounts, policies and currencies |
| `POST /api/v1/billing/quote` | Create an immutable checkout quote from the authenticated profile |
| `GET/POST/PUT /api/v1/billing/profiles` | Manage account-owned billing profiles and safe snapshots |
| `POST /api/v1/billing/payments` | Create or recover a Revolut Hosted Checkout order from an accepted quote |
| `GET /api/v1/billing/payments` | List account-owned payment orders and provider state |
| `GET /api/v1/billing/invoices` | List account-owned invoices, PDF and delivery state |
| `GET /api/v1/billing/invoices/<id>/pdf` | Download the verified original PDF for the owning account |
| `POST /api/v1/billing/payments/<id>/reconcile` | Request server-side provider reconciliation without changing a trusted amount |
| `POST /api/v1/payments/revolut/webhook` | Provider callback after raw-body signature and replay verification |

Balances and rates are real service values, not simulated data. Only the provider-confirmed completion can post paid credit. Promotional credit remains separate and expires under its immutable grant.

Registration sends the current Terms and Privacy versions returned by the
public legal catalog. Checkout accepts and records every active incorporated
English policy against the immutable order reference. Existing customers whose
records do not cover the active Terms and Privacy versions receive a dashboard
notice and a deduplicated email; they can confirm through
`/api/v1/account/legal/reacceptance` without creating a new session or changing
payment eligibility. Historical acceptance rows are append-only.

## Support endpoints

Account-scoped routes under `/api/v1/support/tickets` create, read and reply to tickets. Attachments are bounded and ownership-checked. Support does not expose another account's ticket, message or attachment.

## Administrative routes

Routes beneath `/api/v1/admin` are served by the commercial application through `https://coresome.eu`; public edge routing does not expose the separate scheduler or infrastructure administration APIs. The server requires the immutable administrator identity, administrator role, completed TOTP MFA, exact origin and CSRF protection on every request.

Ordinary administrator navigation reuses the authenticated session. Sensitive writes require an MFA proof within `admin_sensitive_mfa_ttl_s` (default 600 seconds). A stale proof returns `403 MFA_STEP_UP_REQUIRED`; the caller confirms once through `POST /api/v1/admin/mfa/step-up` with `mfa_code`, then retries the original request in the same session. TOTP replay and recovery-code reuse are rejected, and failed MFA and write attempts are rate-limited and audited.

Administrative capabilities include:

- overview, accounts, approvals, pricing and template policy;
- fleet operations with exact confirmation and audit;
- support queue and email health;
- invitation campaigns, promotions and exports;
- financial overview, refunds, audited adjustments, invoice reconciliation and thresholds;
- notification settings and tests;
- MFA enrollment and recovery.

Administrative API responses do not return provider secrets, passwords, MFA secrets, session tokens or private keys. Infrastructure enrollment and host-certificate authority remain in the internal control plane and are not exposed through the commercial API.

## Rate and error behavior

Read endpoints are safe to retry with bounded backoff. Operations with side effects require idempotency and must not be retried blindly after an ambiguous response. On `429`, respect backoff; on `401`, refresh or sign in; on `403`, stop and verify role or account state; on `404`, do not probe other identifiers. `409` indicates stale pricing, qualification, capacity or lifecycle state and requires a fresh authoritative object.

There is currently no public API key, OAuth application, customer deployment API, SDK, CLI or customer webhook product. Browser session credentials must not be extracted into unattended automation.
