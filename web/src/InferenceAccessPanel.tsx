import { useState } from "react";
import { api, formatDate } from "./api";
import { Button, Card, ErrorState, LoadingBlock, Notice, Stat, Tabs, Badge } from "./components";
import { useApi } from "./hooks";

type InferenceAccess = {
  supported: boolean;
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
  const [expires, setExpires] = useState("");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [language, setLanguage] = useState("Python");
  const [copied, setCopied] = useState("");

  async function change(operation: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await operation();
      access.reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The change could not be saved.");
    } finally {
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
  const examples = {
    curl: `curl --fail-with-body --no-buffer ${endpoint}/chat/completions \\\n  -H "Authorization: Bearer $CORESOME_API_KEY" \\\n  -H 'Content-Type: application/json' \\\n  -d '${JSON.stringify({ model: detail.model, messages: [{ role: "user", content: "Explain tensor parallelism." }], max_tokens: 128, stream: true })}'`,
    Python: `import os
from openai import OpenAI

client = OpenAI(base_url=${endpoint}, api_key=os.environ["CORESOME_API_KEY"], max_retries=0)
stream = client.chat.completions.create(
    model=${model},
    messages=[{"role": "user", "content": "Explain tensor parallelism."}],
    max_tokens=128,
    stream=True,
)
with stream:
    for event in stream:
        if event.choices:
            print(event.choices[0].delta.content or "", end="", flush=True)`,
    JavaScript: `import OpenAI from "openai";

const client = new OpenAI({
  baseURL: ${endpoint},
  apiKey: process.env.CORESOME_API_KEY,
  maxRetries: 0,
});
const result = await client.chat.completions.create({
  model: ${model},
  messages: [{ role: "user", content: "Explain tensor parallelism." }],
  max_tokens: 128,
});
console.log(result.choices[0].message.content);`
  };

  return <div className="instance-column inference-access-panel">
    {error && <Notice tone="danger" title="API Access">{error}</Notice>}
    <Card>
      <div className="card-heading"><h2>API Access</h2>
        <Badge tone={detail.enabled && status === "READY" ? "blue" : "neutral"}>
          {!detail.enabled ? "Disabled" : status === "READY" ? "Enabled" : "Waiting for instance"}
        </Badge>
      </div>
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
      <Button disabled={busy || ended} onClick={() => void change(async () => {
        await api(path, { method: "PUT", body: { enabled: !detail.enabled } });
      })}>{detail.enabled ? "Disable API access" : "Enable API access"}</Button>
      <span role="status">{copied && ` ${copied} copied`}</span>
    </Card>
    <Card>
      <h2>API keys</h2>
      <form className="api-credentials" onSubmit={(event) => {
        event.preventDefault();
        void change(async () => {
          const key = await api<{ secret: string }>(`${path}/keys`, {
            method: "POST",
            body: { name, expires_in_days: expires ? Number(expires) : null },
          });
          setSecret(key.secret);
          setName("");
          setExpires("");
        });
      }}>
        <div className="field">
          <label htmlFor="inference-key-name">Key name</label>
          <input id="inference-key-name" value={name} onChange={(event) => setName(event.target.value)} maxLength={60} required />
        </div>
        <div className="field">
          <label htmlFor="inference-key-expiry">Expires in days (optional)</label>
          <input id="inference-key-expiry" value={expires} onChange={(event) => setExpires(event.target.value)} type="number" min={1} max={365} />
        </div>
        <Button type="submit" disabled={busy || ended || Boolean(secret)}>Create API key</Button>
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
          {key.revoked_at ? <span>Revoked</span> : <Button disabled={busy}
            onClick={() => void change(async () => {
              await api(`${path}/keys/${key.id}`, { method: "DELETE" });
            })}>Revoke {key.name}</Button>}
        </li>)}
      </ul>
    </Card>
    <Card>
      <h2>Usage</h2>
      <Button disabled={access.loading} onClick={access.reload}>Refresh usage</Button>
      <div className="stat-grid four">
        <Stat label="Requests" value={detail.requests.toLocaleString()} />
        <Stat label="Successful" value={detail.successful.toLocaleString()} />
        <Stat label="Failed" value={(detail.requests - detail.successful).toLocaleString()} />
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
      <p>Set CORESOME_API_KEY in your server environment. A 401 means the key is invalid for this instance. A 429 means a request limit was reached. A 503 can indicate the model is still loading.</p>
      <Tabs active={language} onChange={setLanguage} tabs={Object.keys(examples).map(label => ({id:label, label}))} />
      {Object.entries(examples).map(([label, code]) => label === language && <div key={label}>
        <pre tabIndex={0} aria-label={`${label} example`}><code>{code}</code></pre>
        <Button variant="secondary" onClick={() => void copy(`${label} example`, code)}>Copy {label} example</Button>
        {copied === label + " example" && <span role="status"> Copied</span>}
      </div>)}
    </Card>
  </div>;
}
