# Instance inference API release candidate

This guide describes the checked-in managed API candidate. Customer activation requires the production gateway, the matching host agent, authorized Founding Beta acceptance, and the published runtime qualification for the deployment. The existing terminal vLLM guide covers live manual serving.

The gateway and commercial service each check the approved accounts and model profiles. A vLLM terminal alone does not provide API Access. Only use the endpoint shown by the selected deployment. [Production acceptance status](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md)

## Start with an Apps configuration

After customer activation, open Apps and choose an eligible signed configuration. The candidate uses the exact assigned GPUs, pinned model cache and signed vLLM image from the accepted offer. The managed engine listens on loopback inside the deployment. Your instance pays the accepted GPU-hour rate and API usage is informational. [Eligible profiles and release status](PHASE_23_2_FINAL_INFERENCE_AND_TRAINING_CLOSURE.md#physical-managed-runtime-acceptance)

Once a managed deployment is READY, open **API Access**, enable the endpoint, then create a named key. Choose an expiration when possible. Copy the full key at creation and store it in your server’s secret store. The panel retains the identifying prefix, timestamps and expiration. It also shows the instance’s versioned base URL and exact model identifier. One credential works with one deployment. To rotate it, create a replacement, update your application and revoke the old key.

## HTTP contract

The base URL is `https://<gateway-origin>/inference/<deployment-id>/v1`. Send `Authorization: Bearer <key>` on every request. Use ordinary TLS verification. The API accepts fixed-length JSON requests up to 64 KiB.

| Method and suffix | Supported request |
| --- | --- |
| `GET /models` | Returns the single served model after upstream model discovery succeeds |
| `POST /chat/completions` | Text messages with `role` and `content`, exact `model`, optional `stream`, `stream_options.include_usage`, `max_tokens` or `max_completion_tokens`, `temperature`, `top_p`, and integer `seed` |

The accepted roles are `system`, `user` and `assistant`. End the conversation with a user message. The history limit is 64 messages. The qualified engine enforces the full prompt plus output context shown in **API Access** for the selected instance. The output cap is 1,024 tokens and the default is 128. Temperature ranges from zero to two. Use `top_p` greater than zero and at most one. Seeds range from zero to 2³¹ − 1. The endpoint rejects files, images, tools, structured outputs, completions, embeddings and Responses API requests. Use the Chat Completions client method.

### curl

~~~bash
curl --fail-with-body --no-buffer "$CORESOME_BASE_URL/chat/completions" \
  -H "Authorization: Bearer $CORESOME_API_KEY" \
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

## Limits, lifecycle and errors

The candidate uses two concurrent requests and two concurrent streams per instance and 30 requests per minute per instance. The shared gateway adds an account concurrency cap and a global resource cap. Operators can tune limits within implementation ceilings. Streams have a 45-second default idle limit and requests have a 120-second default inference deadline. Cancel a stream by closing the response or aborting the client. A stream ends successfully on `[DONE]`. Treat an error event or a connection that ends before `[DONE]` as incomplete.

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

## Release gate

Confirm the private agent route, scoped SSH host-key verification, signed digest and SBOM, and the existing GPU and billing fences. During production acceptance, the commercial configuration can limit new managed rentals, key management and bearer authorization to an explicit account allowlist. Keep the rollout restricted until the two authorized accounts complete the authenticated production acceptance cases in the Phase 23.2 report. Publish this guide to the customer documentation site after the corresponding endpoint passes that gate.

### Production acceptance record

The Phase 24.3 [client exercise](evidence/phase24-3/clients.json) verifies the examples against an isolated upstream. Two verified customers reached signed production reviews. [Financial MFA and instance acceptance](CORESOME_SECURITY_AND_PRODUCTION_ACCEPTANCE.md) remain pending. The posted examples do not grant an endpoint. With the two assigned test identities, check the exact HTTPS origin, one-time key presentation, hash-only database representation and absence of raw keys from logs, storage and downloaded evidence. Use each key with its own deployment and confirm denial at the other test deployment. Confirm model discovery, streaming cancellation, concurrency and rate-limit responses, a near-limit request and an oversized context rejection. Revoke a key and immediately retry a new request. Check dashboard session expiry separately from API key expiry. Repeat availability checks through Stop, Start and termination, then compare usage with the accepted rental terms. Record only outcomes and redacted identifiers.
