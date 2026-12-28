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

- general account API keys or OAuth applications;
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

The managed Inference API is active for the approved Founding Beta cohort on new deployments of these exact configurations. Access is explicitly granted to each account. A running private server or an Ollama Playground does not issue a managed key.

| Served model | Configuration | USD per READY hour |
|---|---|---:|
| `deepseek-r1-distill-qwen-7b` | 1 × RTX 4090 | 0.35 |
| `qwen3-32b-awq` | 2 × RTX 4080 SUPER, tensor parallel | 0.40 |
| `qwen3-14b-awq` | 2 × RTX 5080, Năsăud, tensor parallel | 0.54 |
| `qwen2.5-72b-instruct-awq` | 4 × RTX 4090, tensor parallel | 1.40 |

### Start with an Apps configuration

Choose **Apps → LLM Inference**, select the model, compare hardware and review the signed rate and resources. Launch the matching configuration. On a managed deployment the engine starts privately. Use the same instance for every key and request. Running a second server can exhaust its GPU memory. Your accepted rental rate covers inference. There is no separate per-token fee. The instance continues to accrue READY time between requests.

Once a managed deployment is READY, open **API Access**, enable the endpoint, then create a named key. Choose an expiration when possible. Copy the full key at creation and store it in your server’s secret store. The panel retains the identifying prefix, timestamps and expiration. It also shows the instance’s versioned base URL and exact model identifier. One credential works with one deployment. To rotate it, create a replacement, update your application and revoke the old key.

### HTTP contract

The base URL is `https://<gateway-origin>/inference/<deployment-id>/v1`. Send `Authorization: Bearer <key>` on every request. Use ordinary TLS verification. The API accepts fixed-length JSON requests up to 64 KiB.

| Method and suffix | Supported request |
| --- | --- |
| `GET /models` | Returns the single served model after upstream model discovery succeeds |
| `POST /chat/completions` | Text messages with `role` and `content`, exact `model`, optional `stream`, `stream_options.include_usage`, `max_tokens` or `max_completion_tokens`, `temperature`, `top_p`, and integer `seed` |

The accepted roles are `system`, `user` and `assistant`. End the conversation with a user message. The history limit is 64 messages. The qualified engine enforces the full prompt plus output context shown in **API Access** for the selected instance. The output cap is 1,024 tokens and the default is 128. Temperature ranges from zero to two. Use `top_p` greater than zero and at most one. Seeds range from zero to 2³¹ − 1. The endpoint rejects files, images, tools, structured outputs, completions, embeddings and Responses API requests. Use the Chat Completions client method.

Use the base URL and model identifier displayed on the instance. The examples below use the 14B model. Set `CORESOME_BASE_URL` and `CORESOME_API_KEY` in your server environment through a secret manager. Disable command tracing and keep keys out of history and logs. The Python and JavaScript examples use the OpenAI SDK configured with the Coresome URL.

### curl

~~~bash
printf 'Authorization: Bearer %s\n' "$CORESOME_API_KEY" |
  curl --disable --fail-with-body --no-buffer "$CORESOME_BASE_URL/chat/completions" -H @- \
  -H 'Content-Type: application/json' \
  -d '{"model":"qwen3-14b-awq","messages":[{"role":"user","content":"Explain tensor parallelism."}],"stream":true,"max_tokens":128}'
~~~

### Python

~~~python
import os

from openai import OpenAI

client = OpenAI(
    base_url=os.environ["CORESOME_BASE_URL"],
    api_key=os.environ["CORESOME_API_KEY"],
    max_retries=0,
)
with client.chat.completions.create(
    model="qwen3-14b-awq",
    messages=[{"role": "user", "content": "Explain tensor parallelism."}],
    stream=True,
    stream_options={"include_usage": True},
    max_tokens=128,
) as stream:
    for event in stream:
        if event.choices:
            print(event.choices[0].delta.content or "", end="", flush=True)
~~~

### JavaScript on your server

~~~javascript
import OpenAI from "openai";

const client = new OpenAI({
  baseURL: process.env.CORESOME_BASE_URL,
  apiKey: process.env.CORESOME_API_KEY,
  maxRetries: 0,
});
const result = await client.chat.completions.create({
  model: "qwen3-14b-awq",
  messages: [{ role: "user", content: "Explain tensor parallelism." }],
  max_tokens: 128,
});
console.log(result.choices[0].message.content);
~~~

### Limits, lifecycle and errors

The service allows two concurrent requests and two concurrent streams per instance and 30 requests per minute per instance. The shared gateway adds an account concurrency cap and a global resource cap. Operators can tune limits within implementation ceilings. Streams have a 45-second default idle limit and requests have a 120-second default inference deadline. Cancel a stream by closing the response or aborting the client. A stream ends successfully on `[DONE]`. Treat an error event or a connection that ends before `[DONE]` as incomplete.

Provisioning, starting, stopping, stopped and failed instances deny new work. A ready instance can still be loading the model. Stop and Start keep workspace data and unrevoked, unexpired credentials for the same deployment. Termination permanently invalidates access. A request never starts or deploys a rental. Disable access to suspend all keys for an instance. Revocation applies to new requests immediately. Active connections recheck authorization periodically and close on denial or authorization-service failure.

| HTTP status | Customer action |
| --- | --- |
| 400 | Check model, message format, accepted parameters and the context limit |
| 401 | Check the deployment URL and create a replacement for an expired or revoked key |
| 402 | Check available rental credit |
| 403 | Check the instance’s API access setting and account approval |
| 404 | Check the versioned URL and supported methods |
| 409 | Wait for the instance to reach READY |
| 413 | Reduce the JSON request size |
| 429 | Reduce request rate and parallel requests |
| 502, 503 | Check the instance and runtime readiness before sending another request |
| 504 | Reduce context or output length and review model readiness |

The dashboard reports admitted requests and recent latency. It shows input and output totals only for requests where the runtime returned usage. Time to first token is measured at the gateway’s first generated content event. Counts can have gaps when the information service is unavailable. The platform excludes prompts, outputs and raw keys from inference metrics. Send bearer keys from your backend, protect them with your regular secret rotation policy, and keep streaming clients configured for deliberate retries.
