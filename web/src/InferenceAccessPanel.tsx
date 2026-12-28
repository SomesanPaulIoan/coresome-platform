import { useEffect, useRef, useState } from "react";
import { api, formatDate } from "./api";
import { Button, Card, ErrorState, LoadingBlock, Notice, Stat, Tabs, Badge } from "./components";
import { useApi } from "./hooks";

type InferenceAccess = {
  supported: boolean;
  short_expiry_minutes?: number;
  enabled: boolean;
  base_url: string;
  model: string;
  context_tokens: number;
  max_output_tokens: number;
  requests: number;
  successful: number;
  input_tokens: number | null;
  output_tokens: number | null;
  keys: {
    id: string;
    prefix: string;
    name: string;
    created_at: number;
    expires_at: number | null;
    last_used_at: number | null;
    revoked_at: number | null;
  }[];
  activity: {
    finished_at: number;
    outcome: string;
    latency_ms: number;
    ttft_ms: number | null;
    output_tokens: number | null;
  }[];
};

export function InferenceAccessPanel({ deploymentId, status }: { deploymentId: string; status: string }) {
  const path = `/api/v1/instances/${encodeURIComponent(deploymentId)}/inference`;
  const access = useApi<InferenceAccess>(path, [status]);
  const [name, setName] = useState("");
  const [temporary, setTemporary] = useState(false);
  const [expires, setExpires] = useState("");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [language, setLanguage] = useState("Python");
  const [copied, setCopied] = useState("");

  const changing = useRef(false);
  const lifecycle = useRef(0);

  useEffect(() => {
    const dismiss = () => {
      lifecycle.current += 1;
      setSecret("");
      setCopied("");
    };
    dismiss();
    window.addEventListener("pagehide", dismiss);
    return () => {
      lifecycle.current += 1;
      window.removeEventListener("pagehide", dismiss);
    };
  }, [deploymentId, status]);
  useEffect(() => {
    if (!copied) return;
    const timeout = window.setTimeout(() => setCopied(""), 3000);
    return () => window.clearTimeout(timeout);
  }, [copied]);
  useEffect(() => {
    if (access.error || access.data?.supported === false) setSecret("");
  }, [access.error, access.data]);

  async function change(operation: () => Promise<void>) {
    if (changing.current || access.loading) return;
    changing.current = true;
    setBusy(true);
    setError("");
    try {
      await operation();
      access.reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The change could not be saved.");
    } finally {
      changing.current = false;
      setBusy(false);
    }
  }

  async function copy(label: string, value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setCopied(label);
    } catch {
      setError("Clipboard access failed. Select and copy the displayed value.");
    }
  }

  if (access.error) return <ErrorState title="API Access unavailable" message={access.error.message} retry={access.reload} />;
  if (!access.data) return <LoadingBlock label="Loading API Access…" />;
  const detail = access.data;
  if (!detail.supported) return <Notice tone="info" title="API Access unavailable">Choose a deployment with managed inference to create API keys.</Notice>;
  const ended = ["TERMINATED", "TERMINATING", "FAILED"].includes(status);
  const endpoint = JSON.stringify(detail.base_url);
  const model = JSON.stringify(detail.model);
  // Read the header on stdin so a process listing never contains the expanded key.
  const curl = `printf 'Authorization: Bearer %s\\n' "$CORESOME_API_KEY" |
  curl --disable --fail-with-body -H @-`;
  const examples = {
    Discovery: `${curl} "${detail.base_url}/models"`,
    curl: `${curl} --no-buffer "${detail.base_url}/chat/completions" \\\n  -H 'Content-Type: application/json' \\\n  -d '${JSON.stringify({ model: detail.model, messages: [{ role: "user", content: "Explain tensor parallelism." }], max_tokens: 128, stream: true })}'`,
    Python: `import os
from openai import OpenAI

client = OpenAI(base_url=${endpoint}, api_key=os.environ["CORESOME_API_KEY"], max_retries=0)
stream = client.chat.completions.create(
    model=${model},
    messages=[{"role": "user", "content": "Explain tensor parallelism."}],
    max_tokens=128,
    stream=True,
    stream_options={"include_usage": True},
)
with stream:
    for event in stream:
        if event.choices:
            print(event.choices[0].delta.content or "", end="", flush=True)`,
    "Python HTTP": `import json, os
from urllib.request import Request, urlopen

request = Request(
    ${endpoint} + "/chat/completions",
    headers={"Authorization": "Bearer " + os.environ["CORESOME_API_KEY"],
             "Content-Type": "application/json"},
    data=json.dumps({"model": ${model}, "max_tokens": 128,
                     "messages": [{"role": "user", "content": "Explain tensor parallelism."}]}).encode(),
)
with urlopen(request, timeout=120) as response:
    print(json.load(response)["choices"][0]["message"]["content"])`,
    JavaScript: `import OpenAI from "openai";

const client = new OpenAI({
  baseURL: ${endpoint},
  apiKey: process.env.CORESOME_API_KEY,
  maxRetries: 0,
});
const stream = await client.chat.completions.create({
  model: ${model},
  messages: [{ role: "user", content: "Explain tensor parallelism." }],
  max_tokens: 128,
  stream: true,
});
for await (const event of stream) {
  process.stdout.write(event.choices[0]?.delta?.content ?? "");
}`
  };

  return <div className="instance-column inference-access-panel">
    {error && <Notice tone="danger" title="API Access">{error}</Notice>}
    <Card>
      <div className="card-heading"><h2>API Access</h2>
        <Badge tone={detail.enabled && status === "READY" ? "blue" : "neutral"}>
          {!detail.enabled ? "Disabled" : status === "READY" ? "Enabled" : "Waiting for instance"}
        </Badge>
      </div>
      <p>Instance · {status}</p>
      <p>{!detail.enabled ? "API access is disabled." : status === "READY"
        ? "API access is enabled. Requests check model runtime readiness."
        : "API requests are unavailable until this instance is READY."}</p>
      <p>Requests use your existing GPU rental. Usage metrics carry no separate charge.</p>
      <div className="api-addresses">
      <div className="field">
        <label htmlFor="inference-url">Base URL</label>
        <input id="inference-url" readOnly value={detail.base_url} />
        <Button onClick={() => void copy("Base URL", detail.base_url)}>Copy base URL</Button>
      </div>
      <div className="field">
        <label htmlFor="inference-model">Model identifier</label>
        <input id="inference-model" readOnly value={detail.model} />
        <Button onClick={() => void copy("Model identifier", detail.model)}>Copy model identifier</Button>
      </div>
      </div>
      <p>{detail.context_tokens.toLocaleString()} context tokens · up to {detail.max_output_tokens.toLocaleString()} output tokens</p>
      <p><code>GET /models</code> · <code>POST /chat/completions</code> · text and SSE streaming</p>
      <details className="api-help">
        <summary>Limits and instance lifecycle</summary>
        <p>Send up to 64 messages in 64 KiB of uncompressed JSON. The prompt and output share the context limit. End with a user message.</p>
        <p>Gateway defaults allow 30 requests per minute and two concurrent requests per instance. Concurrent streams share those slots. Account and gateway limits also apply.</p>
        <p>Stop suspends access. After Start, unexpired and unrevoked keys work again when the instance is ready and access is enabled. Termination ends access permanently.</p>
      </details>
      <Button disabled={busy || access.loading || ended} onClick={() => void change(async () => {
        await api(path, { method: "PUT", body: { enabled: !detail.enabled } });
      })}>{detail.enabled ? "Disable API access" : "Enable API access"}</Button>
      <span role="status">{copied && ` ${copied} copied`}</span>
    </Card>
    <Card>
      <h2>API keys</h2>
      <p>Each key works only on this instance. To rotate, create and test a replacement, then revoke the old key. Keep at most 10 active keys.</p>
      <form className="api-credentials" onSubmit={(event) => {
        event.preventDefault();
        if (secret || ended || !name.trim()) return;
        const issuedDuring = lifecycle.current;
        void change(async () => {
          const key = await api<{ secret: string }>(`${path}/keys`, {
            method: "POST",
            body: temporary
              ? { name, expires_in_days: 0, expires_in_minutes: 5 }
              : { name, expires_in_days: expires ? Number(expires) : null },
          });
          if (issuedDuring === lifecycle.current) setSecret(key.secret);
          else setError("The page or instance changed. Revoke the unseen key and create a replacement.");
          setName("");
          setExpires("");
        });
      }}>
        <div className="field">
          <label htmlFor="inference-key-name">Key name</label>
          <input id="inference-key-name" value={name} onChange={(event) => setName(event.target.value)} maxLength={60} required />
        </div>
        <div className="field">
          {detail.short_expiry_minutes === 5 && (
            <label className="temporary-key-choice">
              <input type="checkbox" checked={temporary} onChange={(event) => setTemporary(event.target.checked)} />
              Expire after 5 minutes
            </label>
          )}
          <label htmlFor="inference-key-expiry">Expires in days (optional)</label>
          <input id="inference-key-expiry" disabled={temporary} value={temporary ? "" : expires} onChange={(event) => setExpires(event.target.value)} type="number" min={1} max={365} />
        </div>
        <Button type="submit" disabled={busy || access.loading || ended || Boolean(secret) || !name.trim()}>Create API key</Button>
      </form>
      {secret && <Notice tone="success" title="Save your new API key">
        <p>This is the only time the full key is shown.</p>
        <input aria-label="New API key" readOnly value={secret} autoComplete="off" spellCheck={false} />
        <Button onClick={() => void copy("API key", secret)}>Copy API key</Button>
        <Button onClick={() => setSecret("")}>Done</Button>
      </Notice>}
      {detail.keys.length === 0 && <p>No API keys yet.</p>}
      <ul className="activity-list">
        {detail.keys.map((key) => <li className="activity-row" key={key.id}>
          <div>
            <strong>{key.name}</strong> <code>{key.prefix}…</code>
            <p>Created {formatDate(key.created_at)} · Last used {key.last_used_at ? formatDate(key.last_used_at) : "Never"}
              {" · "}{key.expires_at ? `Expires ${formatDate(key.expires_at)}` : "No expiry"}</p>
          </div>
          {key.revoked_at ? <span>Revoked</span> : <Button disabled={busy || access.loading}
            onClick={() => void change(async () => {
              setSecret("");
              await api(`${path}/keys/${key.id}`, { method: "DELETE" });
            })}>Revoke {key.name}</Button>}
        </li>)}
      </ul>
    </Card>
    <Card>
      <h2>Usage</h2>
      <Button disabled={access.loading} onClick={access.reload}>Refresh usage</Button>
      <p>Recent activity includes completed requests, errors and cancellations. Token totals include only usage reported by the runtime.</p>
      <div className="stat-grid four">
        <Stat label="Requests" value={detail.requests.toLocaleString()} />
        <Stat label="Successful" value={detail.successful.toLocaleString()} />
        <Stat label="Unsuccessful" value={(detail.requests - detail.successful).toLocaleString()} />
        <Stat label="Input tokens reported" value={detail.input_tokens?.toLocaleString() ?? "Unavailable"} />
        <Stat label="Output tokens reported" value={detail.output_tokens?.toLocaleString() ?? "Unavailable"} />
      </div>
      {detail.activity.length > 0 && <ul className="activity-list">
        {detail.activity.map((item, index) => {
          const steadyMs = item.ttft_ms == null ? 0 : item.latency_ms - item.ttft_ms;
          const rate = steadyMs > 0 && item.output_tokens != null && item.output_tokens > 1
            ? ((item.output_tokens - 1) * 1000 / steadyMs).toFixed(1) : null;
          return <li className="activity-row" key={`${item.finished_at}-${index}`}>
            <span>{formatDate(item.finished_at)} · {item.outcome}</span>
            <span>{item.latency_ms.toLocaleString()} ms
              {item.ttft_ms != null && ` · first token ${item.ttft_ms.toLocaleString()} ms`}
              {rate && ` · ${rate} tokens/s after first output`}</span>
          </li>;
        })}
      </ul>}
    </Card>
    <Card>
      <h2>Example requests</h2>
      <p>Set <code>CORESOME_API_KEY</code> in your server environment. Every request uses bearer authentication. Install the OpenAI SDK for Python or JavaScript, or choose Python HTTP for the standard library.</p>
      <details className="api-help">
        <summary>Troubleshoot a request</summary>
        <p>400 or 413 · Check the model, message roles, context and body size. 401 · Check the key, expiry and instance URL. 402 or 403 · Review credit and API access.</p>
        <p>409 or 503 · Check instance and model readiness. 429 · Reduce concurrency and wait before retrying. 504 · Try a shorter prompt or smaller output limit.</p>
        <p>Close the stream to cancel. Check activity before resubmitting an interrupted request.</p>
      </details>
      <Tabs active={language} onChange={setLanguage} tabs={Object.keys(examples).map(label => ({id:label, label}))} />
      {Object.entries(examples).map(([label, code]) => label === language && <div key={label}>
        <pre tabIndex={0} aria-label={`${label} example`}><code>{code}</code></pre>
        <Button variant="secondary" onClick={() => void copy(`${label} example`, code)}>Copy {label} example</Button>
        {copied === label + " example" && <span role="status"> Copied</span>}
      </div>)}
    </Card>
  </div>;
}
