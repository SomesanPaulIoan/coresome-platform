import React, { useState } from "react";
import {
  Activity,
  CircuitBoard,
  LifeBuoy,
  ArrowRight,
  BadgeDollarSign,
  CircleDollarSign,
  Clock3,
  Copy,
  CreditCard,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Plus,
  Server,
  ShieldCheck,
  Trash2
} from "lucide-react";
import {
  api,
  ApiError,
  formatDate,
  formatDuration,
  formatUsd
} from "./api";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  LinkButton,
  LoadingBlock,
  Notice,
  PageHeader,
  Stat,
  StatusBadge,
  Tabs
} from "./components";
import { useApi } from "./hooks";
import { Link, useRouter } from "./router";
import type {
  AuditEvent,
  BillingSummary,
  Deployment,
  SshKey,
  User
} from "./types";

type Section = "instances" | "billing" | "ssh-keys" | "security";

export function DashboardPage({
  user,
  section
}: {
  user: User;
  section: Section;
}) {
  return (
    <main className="dashboard-page">
      <div className="container dashboard-layout">
        <aside className="dashboard-sidebar">
          <div className="dashboard-account">
            <span className="avatar">
              {user.display_name.slice(0, 1).toUpperCase()}
            </span>
            <div>
              <strong>{user.display_name}</strong>
              <small>{user.email}</small>
            </div>
          </div>
          <nav aria-label="Dashboard navigation">
            <Link to="/dashboard" className={section === "instances" ? "active" : ""}>
              <LayoutDashboard size={17} /> Instances
            </Link>
            <Link
              to="/dashboard/billing"
              className={section === "billing" ? "active" : ""}
            >
              <CreditCard size={17} /> Usage & billing
            </Link>
            <Link
              to="/dashboard/ssh-keys"
              className={section === "ssh-keys" ? "active" : ""}
            >
              <KeyRound size={17} /> SSH keys
            </Link>
            <Link
              to="/dashboard/security"
              className={section === "security" ? "active" : ""}
            >
              <ShieldCheck size={17} /> Security
            </Link>
            <Link to="/gpus"><CircuitBoard size={17}/> GPU marketplace</Link>
            <Link to="/contact"><LifeBuoy size={17}/> Support</Link>
            {user.role === "admin" && (
              <Link to="/admin">
                <Server size={17} /> Administration
              </Link>
            )}
          </nav>
          <button
            className="sidebar-logout"
            onClick={async () => {
              await api("/api/v1/auth/logout", {
                method: "POST",
                body: {}
              }).catch(() => undefined);
              window.location.assign("/");
            }}
          >
            <LogOut size={16} /> Sign out
          </button>
        </aside>
        <div className="dashboard-content">
          {section === "instances" && <InstancesOverview user={user} />}
          {section === "billing" && <BillingPanel />}
          {section === "ssh-keys" && <SshKeysPanel />}
          {section === "security" && <SecurityPanel />}
        </div>
      </div>
    </main>
  );
}

function AccountGate({ user }: { user: User }) {
  if (user.role === "admin" || user.can_deploy) return null;
  if (user.status === "SUSPENDED") {
    return (
      <Notice tone="danger" title="Account suspended">
        Infrastructure actions are disabled. Contact the internal support path
        assigned to your test account.
      </Notice>
    );
  }
  return (
    <Notice tone="warning" title="Approval required before deployment">
      Your account can review the interface, but infrastructure access remains
      disabled until an administrator approves it and email verification is complete.
    </Notice>
  );
}

function InstancesOverview({ user }: { user: User }) {
  const instances = useApi<{ instances: Deployment[] }>("/api/v1/instances");
  const billing = useApi<BillingSummary>("/api/v1/billing/summary");
  const [history, setHistory] = useState(false);
  const all = instances.data?.instances ?? [];
  const list = history ? all : all.filter(item => item.status !== "TERMINATED");
  const active = list.filter((item) =>
    [
      "PROVISIONING",
      "READY",
      "STOPPING",
      "STOPPED",
      "STARTING",
      "TERMINATING",
      "INTERRUPTED"
    ].includes(item.status)
  );
  const running = list.filter((item) => item.status === "READY");
  return (
    <>
      <PageHeader
        eyebrow="Compute"
        title="Instances"
        actions={
          <LinkButton to="/deploy">
            <Plus size={16} /> Create instance
          </LinkButton>
        }
      />
      <AccountGate user={user} />
      <div className="stat-grid four">
        <Stat
          label="Running now"
          value={instances.data ? running.length : "—"}
          detail="Ready for work"
          icon={<Activity size={17} />}
        />
        <Stat
          label="Active allocations"
          value={instances.data ? active.length : "—"}
          detail="Stopped instances keep resources"
          icon={<Server size={17} />}
        />
        <Stat
          label="Simulated balance"
          value={formatUsd(billing.data?.balance_usd ?? user.credit_balance_usd)}
          detail="Test credit, no real payment"
          icon={<CircleDollarSign size={17} />}
        />
        <Stat
          label="Open usage"
          value={billing.data ? formatUsd(billing.data.open_usage_usd, 3) : "—"}
          detail="Estimated until the interval closes"
          icon={<Clock3 size={17} />}
        />
      </div>
      {billing.error && <ErrorState message={billing.error.message} retry={billing.reload}/>}
      <Card className="table-card instance-list">
        <div className="card-heading">
          <label className="check-control"><input type="checkbox" checked={history} onChange={e=>setHistory(e.target.checked)}/> Include terminated</label>
          <Button variant="quiet" size="sm" onClick={()=>{instances.reload();billing.reload()}}>Refresh</Button>
        </div>
        {instances.loading && <LoadingBlock label="Refreshing instances" />}
        {instances.error && (
          <ErrorState message={instances.error.message} retry={instances.reload} />
        )}
        {instances.data && !instances.loading && list.length === 0 && (
          <EmptyState
            icon={<Server size={28} />}
            title="No active instances"
            description="Choose a GPU and environment. Open the terminal in your browser when the instance is ready."
            action={<LinkButton to="/gpus">Browse GPUs</LinkButton>}
          />
        )}
        {list.length > 0 && (
          <div className="responsive-table">
            <table>
              <thead>
                <tr>
                  <th>Instance</th>
                  <th>Status</th>
                  <th>GPUs</th>
                  <th>Resources</th>
                  <th>Location</th>
                  <th>Est. cost</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {list.map((instance) => (
                  <tr key={instance.id}>
                    <td>
                      <Link to={`/dashboard/instances/${instance.id}`}><strong>{instance.name}</strong></Link>
                      <small>{instance.id}</small>
                    </td>
                    <td><StatusBadge status={instance.status} /></td>
                    <td>
                      {instance.gpu.count} ×{" "}
                      {instance.gpu.model.replace("NVIDIA GeForce ", "")}
                    </td>
                    <td>
                      {instance.resources.vcpus} vCPU ·{" "}
                      {instance.resources.memory_mb / 1024} GiB ·{" "}
                      {instance.resources.storage_gb} GiB
                    </td>
                    <td>{instance.location}</td>
                    <td>{formatUsd(instance.estimated_cost_usd, 4)}</td>
                    <td>
                      <Link
                        to={`/dashboard/instances/${instance.id}`}
                        className="row-link"
                        aria-label={`Open ${instance.name}`}
                      >
                        <ArrowRight size={17} />
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
      <p className="rate">Stopping reserves your resources and continues charges. Terminating releases them and deletes your files.</p>
    </>
  );
}

function BillingPanel() {
  const billing = useApi<BillingSummary>("/api/v1/billing/summary");
  const [pending, setPending] = useState<number | null>(null);
  const [error, setError] = useState("");
  async function topup(amount: number) {
    setPending(amount);
    setError("");
    try {
      await api("/api/v1/billing/topup", {
        method: "POST",
        body: { amount_usd: amount }
      });
      billing.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Top-up failed.");
    } finally {
      setPending(null);
    }
  }
  return (
    <>
      <PageHeader
        eyebrow="Simulated credit"
        title="Usage & billing"
        description="No real payments. Charges begin when your instance is ready."
      />
      {billing.loading && <LoadingBlock />}
      {billing.error && (
        <ErrorState message={billing.error.message} retry={billing.reload} />
      )}
      {billing.data && (
        <>
          <div className="stat-grid three">
            <Stat
              label="Available balance"
              value={formatUsd(billing.data.balance_usd)}
              detail="Simulated credit"
              icon={<CircleDollarSign size={17} />}
            />
            <Stat
              label="Open usage"
              value={formatUsd(billing.data.open_usage_usd, 3)}
              detail="Estimated charges in progress"
              icon={<Activity size={17} />}
            />
            <Stat
              label="After open usage"
              value={formatUsd(billing.data.available_after_open_usage_usd)}
              detail="New deployments checked against this"
              icon={<BadgeDollarSign size={17} />}
            />
          </div>
          <p className="rate">GPU rental and extra SSD remain billable while stopped until termination. Earlier rentals retain their original terms.</p>
          <Card className="topup-card">
            <div>
              <h2>Add simulated test credit</h2>
              <p>
                This immediately records a clearly marked test transaction. It
                never contacts a payment processor.
              </p>
            </div>
            <div className="topup-actions">
              {[10, 25, 50].map((amount) => (
                <Button
                  key={amount}
                  variant="secondary"
                  disabled={pending !== null}
                  onClick={() => topup(amount)}
                >
                  {pending === amount ? "Adding…" : `+${formatUsd(amount)}`}
                </Button>
              ))}
            </div>
            {error && <p className="form-error" role="alert">{error}</p>}
          </Card>
          <Card className="table-card">
            <div className="card-heading">
              <div>
                <h2>Usage history</h2>
                <p>Running, stopped and extra storage charges · UTC</p>
              </div>
            </div>
            <div className="responsive-table">
              <table>
                <thead>
                  <tr>
                    <th>Instance</th>
                    <th>Charge type</th>
                    <th>Started</th>
                    <th>Duration</th>
                    <th>GPU seconds</th>
                    <th>Cost</th>
                    <th>State</th>
                  </tr>
                </thead>
                <tbody>
                  {billing.data.usage.map((usage) => (
                    <tr key={usage.id}>
                      <td><strong>{usage.deployment_name}</strong></td>
                      <td>
                        <Badge
                          tone={
                            usage.charge_kind === "STORAGE"
                              ? "violet"
                              : usage.charge_kind === "STOPPED_RESERVATION"
                                ? "amber"
                                : "blue"
                          }
                        >
                          {usage.charge_kind === "COMPUTE_RUNNING"
                            ? "GPU rental + package"
                            : usage.charge_kind === "STOPPED_RESERVATION"
                              ? "Stopped GPU reservation"
                              : "Additional SSD"}
                        </Badge>
                      </td>
                      <td>{formatDate(usage.started_at)}</td>
                      <td>{formatDuration(usage.billable_seconds)}</td>
                      <td>{usage.gpu_seconds.toFixed(2)}</td>
                      <td>{formatUsd(usage.cost_usd, 4)}</td>
                      <td>
                        <Badge tone={usage.open ? "blue" : "neutral"}>
                          {usage.open ? "Open" : "Closed"}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {billing.data.usage.length === 0 && (
              <EmptyState
                title="No metered usage yet"
                description="Usage begins only after an instance reaches READY."
              />
            )}
          </Card>
          <Card className="table-card">
            <div className="card-heading">
              <div>
                <h2>Simulated transactions</h2>
                <p>Top-ups, adjustments, and finalized usage charges.</p>
              </div>
            </div>
            <div className="responsive-table">
              <table>
                <thead>
                  <tr>
                    <th>Date</th>
                    <th>Type</th>
                    <th>Description</th>
                    <th>Amount</th>
                  </tr>
                </thead>
                <tbody>
                  {billing.data.transactions.map((entry) => (
                    <tr key={entry.id}>
                      <td>{formatDate(entry.created_at)}</td>
                      <td><Badge>{entry.kind}</Badge></td>
                      <td>{entry.description}</td>
                      <td className={entry.amount_usd >= 0 ? "amount-plus" : "amount-minus"}>
                        {entry.amount_usd >= 0 ? "+" : ""}
                        {formatUsd(entry.amount_usd, 4)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}
    </>
  );
}

function SshKeysPanel() {
  const keys = useApi<{ ssh_keys: SshKey[] }>("/api/v1/account/ssh-keys");
  const [name, setName] = useState("");
  const [publicKey, setPublicKey] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState("");
  async function addKey(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await api("/api/v1/account/ssh-keys", {
        method: "POST",
        body: { name, public_key: publicKey }
      });
      setName("");
      setPublicKey("");
      keys.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not save key.");
    } finally {
      setBusy(false);
    }
  }
  async function remove(id: string) {
    if (!window.confirm("Remove this SSH public key?")) return;
    try {
      await api(`/api/v1/account/ssh-keys/${encodeURIComponent(id)}`, {
        method: "DELETE"
      });
      keys.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not remove key.");
    }
  }
  return (
    <>
      <PageHeader
        eyebrow="Access"
        title="SSH public keys"
        description="Only public keys are stored. Never paste a private key into Coresome."
      />
      <div className="two-column">
        <Card>
          <h2>Add a public key</h2>
          <form onSubmit={addKey} className="stack-form">
            <Field label="Key name" htmlFor="key-name">
              <input
                id="key-name"
                value={name}
                maxLength={80}
                placeholder="Workstation"
                required
                onChange={(event) => setName(event.target.value)}
              />
            </Field>
            <Field
              label="Public key"
              htmlFor="key-value"
              hint="Typically starts with ssh-ed25519 or ssh-rsa."
            >
              <textarea
                id="key-value"
                rows={5}
                value={publicKey}
                placeholder="ssh-ed25519 AAAA… name@device"
                required
                onChange={(event) => setPublicKey(event.target.value)}
              />
            </Field>
            {error && <p className="form-error" role="alert">{error}</p>}
            <Button type="submit" disabled={busy}>
              {busy ? "Saving…" : "Save public key"}
            </Button>
          </form>
        </Card>
        <Card className="keys-list">
          <h2>Saved keys</h2>
          {keys.loading && <LoadingBlock />}
          {keys.error && (
            <ErrorState message={keys.error.message} retry={keys.reload} />
          )}
          {keys.data?.ssh_keys.map((key) => (
            <div key={key.id} className="key-row">
              <div>
                <strong>{key.name}</strong>
                <code>{key.fingerprint}</code>
                <small>Added {formatDate(key.created_at)}</small>
              </div>
              <div className="row-actions">
                <Button
                  size="sm"
                  variant="quiet"
                  onClick={async () => {
                    await navigator.clipboard.writeText(key.public_key);
                    setCopied(key.id);
                    setTimeout(() => setCopied(""), 1500);
                  }}
                >
                  <Copy size={14} /> {copied === key.id ? "Copied" : "Copy"}
                </Button>
                <Button
                  size="sm"
                  variant="quiet"
                  aria-label={`Delete ${key.name}`}
                  onClick={() => remove(key.id)}
                >
                  <Trash2 size={14} />
                </Button>
              </div>
            </div>
          ))}
          {keys.data?.ssh_keys.length === 0 && (
            <EmptyState
              icon={<KeyRound size={24} />}
              title="No SSH keys"
              description="Add a public key before deploying an instance."
            />
          )}
        </Card>
      </div>
    </>
  );
}

function SecurityPanel() {
  const events = useApi<{ events: AuditEvent[] }>(
    "/api/v1/account/security-events"
  );
  return (
    <>
      <PageHeader
        eyebrow="Account"
        title="Security activity"
        description="Recent authentication, key, deployment, and account events for this user."
      />
      <Card className="table-card">
        {events.loading && <LoadingBlock />}
        {events.error && (
          <ErrorState message={events.error.message} retry={events.reload} />
        )}
        <div className="security-event-list">
          {events.data?.events.map((event) => (
            <div key={event.id} className="security-event">
              <span className="event-icon"><ShieldCheck size={16} /></span>
              <div>
                <strong>{event.action.replaceAll(".", " · ")}</strong>
                <p>
                  {event.target_type ?? "account"} · {event.target_id ?? "self"}
                </p>
              </div>
              <div className="event-meta">
                <Badge tone={event.outcome === "success" ? "green" : "red"}>
                  {event.outcome}
                </Badge>
                <small>{formatDate(event.created_at)}</small>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}
