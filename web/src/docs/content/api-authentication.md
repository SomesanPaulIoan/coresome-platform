# API authentication and limits

The current public catalog API is intentionally read-only. It lets a browser or server-side client inspect the same GPU, pricing, template and model data that the public website renders. It does not authenticate a customer for deployment and cannot create, start, stop or terminate an instance.

## What is public

The `/api/v1/public/status`, `/offers`, `/pricing`, `/apps`, `/models`, `/templates`, `/configuration` and `/pricing/quote` GET endpoints are available without a Coresome account. Their data is scoped to public catalog information: no host IDs, GPU UUIDs, private addresses, internal ports or customer records are returned.

The public contact form uses POST and applies normal validation and abuse protection. It is not a substitute for an authenticated account action.

## What requires an account

Customer actions such as deploying an instance, opening an SSH key, viewing files, starting or stopping a workload, buying credits, downloading an invoice or administering an invitation require an authenticated browser session and the appropriate account role. Those flows use the same origin as the website:

- an HttpOnly session cookie that browser JavaScript cannot read;
- a separate CSRF token cookie/header pair for authenticated mutations;
- an exact-origin check for state-changing requests;
- ownership and role checks in the backend;
- short-lived grants for browser tools and instance access.

Do not copy a session cookie into a script, a shared document or an external API client. A browser session is revocable; treating it as a permanent bearer token can expose the account and its credit.

## What is not offered yet

Coresome does not currently provide:

- self-service API keys or OAuth applications;
- a public deployment or lifecycle API;
- a supported command-line interface;
- a public JavaScript/Python SDK;
- public webhooks for customer automation;
- cross-account resource identifiers or machine-readable admin APIs.

The public marketing and catalog endpoints are not an implicit promise that these features exist. Keep automation against the supported UI or request a documented product addition when the workflow requires one. An arbitrary request to an internal endpoint is not supported and may be blocked.

## Rate limits and abuse controls

Public requests are protected by application and edge controls. Rate limits are not published as a contractual quota; a well-behaved client should use a clear user agent, limit polling, respect `generated_at` and cache responses briefly. On `429`, back off and retry with jitter. Do not distribute traffic across accounts or paths to bypass limits, scrape personal data or automate invitation redemption.

Account security also uses bounded login attempts, session expiration, CSRF validation and administrative TOTP where applicable. If a client sees repeated authorization failures, stop and verify the session rather than retrying credentials.

## Safe examples

Read the pricing endpoint with an explicit timeout:

~~~bash
curl --fail --silent --show-error \
  --max-time 15 \
  -H 'Accept: application/json' \
  https://coresome.eu/api/v1/public/pricing
~~~

For an authenticated product workflow, use the dashboard and its normal cookies:

1. Sign in at `https://coresome.eu`.
2. Visit the billing or instance page in the same browser origin.
3. Use the visible action; the frontend attaches the CSRF header for you.

If an integration needs unattended deployment, a separate token scope and audit design must be approved and documented. It should carry the narrowest account, instance, expiry and action permissions possible and must not expose a general administrative token or a payment secret.

## Instance inference

Managed instance keys remain gated in the Founding Beta. A signed GPU quote or a running Playground does not issue a bearer key. Use the workspace tools shown on your instance. A private model server in Web Terminal listens inside that workspace. Keep it private. Do not copy browser cookies into SDK configuration or expose the runtime to the Internet.
