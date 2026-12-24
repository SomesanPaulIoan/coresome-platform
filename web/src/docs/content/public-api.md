# Public catalog API

Coresome exposes a small, read-only public catalog used by the website to render current inventory, pricing, templates, applications and qualified models. These endpoints are public and require no account. The product currently has no general-purpose customer deployment API, public API token system, SDK or command-line client.

## Base URL

~~~text
https://coresome.eu/api/v1/public
~~~

All responses are JSON with `Content-Type: application/json`. The base URL is routed by Coresome's public site; it is not an instruction to connect to a host, scheduler or internal service.

## Public endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/status` | High-level fleet availability and service state |
| GET | `/offers` | Same-host GPU offers, capacity, included package and current availability |
| GET | `/pricing` | Current GPU-hour and additional-storage rates and policy |
| GET | `/apps` | Qualified application catalog and compatible configurations |
| GET | `/models` | Qualified model catalog with configurations, VRAM and licence data |
| GET | `/templates` | Qualified runtime templates for an optional offer and GPU count |
| GET | `/configuration` | Resource constraints and a sample configuration for an offer/template |
| GET | `/pricing/quote` | Authoritative itemized quote for a proposed configuration |
| POST | `/contact` | Submit the public contact form |

The website uses these endpoints as live data sources. Documentation examples read them directly so a client can inspect the same catalog without scraping the site.

## Fetching the catalog

:::tabs
::tab cURL
~~~bash
curl -fsS \
  -H 'Accept: application/json' \
  https://coresome.eu/api/v1/public/pricing
~~~
::endtab
::tab Python
~~~python
import json
import urllib.request

request = urllib.request.Request(
    "https://coresome.eu/api/v1/public/pricing",
    headers={"Accept": "application/json"},
)
with urllib.request.urlopen(request, timeout=15) as response:
    payload = json.load(response)

for model in payload["models"]:
    print(model["model"], model["gpu_hour_usd"], model["currency"])
~~~
::endtab
::tab JavaScript
~~~javascript
const response = await fetch("/api/v1/public/pricing", {
  headers: { Accept: "application/json" },
});

if (!response.ok) {
  throw new Error(`Catalog request failed: ${response.status}`);
}

const payload = await response.json();
console.log(payload.models);
~~~
::endtab
::endtabs

When called from a browser, use the same-origin path shown in the JavaScript tab. Server-side clients can use the full `https://coresome.eu` origin. The example does not include a card, credential or account token.

## Offers and filtering

`GET /offers` returns an `offers` array and a `count`. Each offer contains an opaque ID, model name, VRAM per GPU, supported GPU counts, available and qualified counts, location label, standard package, price object, availability state and whether the offer is currently deployable.

Optional query parameters let a client narrow the result:

| Parameter | Meaning |
| --- | --- |
| `model` | Filter by GPU model text |
| `location` | Filter by public location label |
| `min_gpus` | Minimum number of GPUs currently available on the offer |
| `min_vram_gb` | Minimum VRAM per GPU |
| `max_price` | Maximum hourly price |
| `min_ram_gb` | Minimum available system RAM |
| `min_storage_gb` | Minimum available local SSD |
| `multi_gpu=true` | Return offers supporting more than one GPU |
| `sort` | Public sort label such as `price`, `vram`, `capacity` or `recommended` |

Availability is a snapshot. Always request a fresh quote before a deployment; an offer that was available when a page loaded can become fully reserved.

## Pricing and quote schema

`GET /pricing` returns `models`, `resources`, `standard_package_policy` and a notice. Each model entry carries a currency, hourly rate, policy version, pricing version and additional-storage rates. Rates are decimal numbers in USD and are intended for display and comparison; the product's internal ledger uses exact monetary arithmetic.

`GET /pricing/quote` accepts `offer_id`, `template_id`, `gpu_count`, `storage_gb` and optional `vcpus`/`memory_mb` values where the public configuration permits them. The response includes:

- `quote_id` and pricing/policy versions;
- the configuration's GPU count, vCPU, memory, included SSD and additional SSD;
- itemized `components`;
- `totals` and `stopped_totals` for minute, hour, 24-hour and 30-day projections;
- `standard_package`, `units` and `policy` objects.

The quote IDs and offer IDs are opaque. Do not parse a model name from an ID or construct an ID by concatenating fields. Keep the exact accepted `quote_id` and version values when explaining a quote to a user.

## Applications, models and templates

`GET /apps` returns `apps`, `count`, `categories` and a generated timestamp. Each app has an ID, name, category, summary, qualification note, deployability, compatible configurations and an informational hourly rate. A non-deployable app carries a reason and must not be assumed available.

`GET /models` returns a `models` array with model revision metadata, licence, workload, precision, artifact size, required/recommended VRAM, supported GPUs, qualification state, cache state and `configurations`. Each configuration carries its offer, GPU model/count, parallelism, precision, context length and hourly/daily/monthly estimate.

`GET /templates?offer_id=...&gpu_count=...` evaluates exact template compatibility for an offer and count. The response includes qualification checks and actionable disabled reasons. Do not treat a template that is absent or disabled as deployable.

## Public contact form

`POST /contact` accepts the website contact form fields described by the contact page and has validation and rate protection. It is not a transactional API and does not guarantee delivery if a client retries an ambiguous network request. Contact `contact@coresome.eu` instead of resubmitting sensitive content. Do not put private keys, passwords, payment-card data or other secrets in the request.

## HTTP status and errors

- `200` — the read request succeeded.
- `400` — a query parameter or request body is invalid.
- `404` — the requested public object is not present.
- `429` — the client has exceeded a protection limit; wait before retrying.
- `500` — an unexpected service error occurred.
- `502`/`503` — a dependency or catalog source is temporarily unavailable.

Errors use a stable JSON shape such as:

~~~json
{
  "error": "INVALID_INPUT",
  "message": "The request parameters are invalid.",
  "request_id": "example12345"
}
~~~

Treat the code as the machine-readable identifier and the message as user-facing text. Do not expose server traces or internal details by treating an error as instruction. There is no pagination cursor on the current public catalog responses; filter the returned arrays client-side or use the documented filters.

## Retry and automation guidance

Use exponential backoff for transient `429`, `502`, `503` and network failures, cap attempts and stop when the user has cancelled the operation. `GET` requests are safe to retry; do not automatically retry a `POST /contact` submission without checking for a duplicate. Cache catalog responses for a short period and display their `generated_at` timestamp if freshness matters.

There is no public lifecycle polling or deployment endpoint. To manage an instance, use the authenticated Coresome dashboard and its accessible session cookie. Future automation features such as an API token scope, deployment endpoints, webhooks or an SDK require a separately approved product design; they are not implied by the public catalog API.
