import React, { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  BadgeDollarSign,
  BookOpen,
  ChevronLeft,
  ChevronRight,
  CircleDollarSign,
  Clock3,
  Copy,
  CreditCard,
  FileTerminal,
  FolderOpen,
  Gauge,
  KeyRound,
  LifeBuoy,
  Plus,
  RefreshCw,
  Server,
  ShieldCheck,
  SquareTerminal,
  Trash2,
} from "lucide-react";
import {
  api,
  apiErrorTitle,
  ApiError,
  formatDate,
  formatDuration,
  formatUsd,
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
} from "./components";
import { parseTimestamp } from "./datetime";
import { formatGpuModels } from "./gpu";
import { useApi } from "./hooks";
import { Link } from "./router";
import { SupportListPage } from "./SupportPages";
import { BillingPanel as CommercialBillingPanel } from "./BillingPage";
import { openWorkspaceWindow, type WorkspaceTool } from "./workspace";
import type {
  AuditEvent,
  BillingSummary,
  DashboardOverview,
  Deployment,
  SecurityEventsResponse,
  SshKey,
  User,
} from "./types";

export type DashboardSection =
  | "overview"
  | "instances"
  | "billing"
  | "ssh-keys"
  | "security"
  | "support";

const TEMPLATE_LABELS: Record<string, string> = {
  "ubuntu-cuda": "Ubuntu + CUDA",
  "pytorch-cuda": "PyTorch + CUDA",
  jupyterlab: "JupyterLab",
  "vllm-cuda": "vLLM Inference",
};

const ACTIVE_STATUSES = new Set([
  "PROVISIONING",
  "READY",
  "STOPPING",
  "STOPPED",
  "STARTING",
  "TERMINATING",
  "INTERRUPTED",
]);

const EVENT_LABELS: Record<string, string> = {
  "auth.login": "Successful sign-in",
  "auth.logout": "Signed out",
  "auth.password_reset_requested": "Password reset requested",
  "auth.password_reset": "Password reset completed",
  "operator.account_created": "Account created",
  "account.register": "Registration completed",
  "account.email_verified": "Email verified",
  "account.ssh_key_added": "SSH public key added",
  "account.ssh_key_deleted": "SSH public key removed",
  "instance.deploy_requested": "Deployment requested",
  "instance.deploy_accepted": "Deployment accepted by the scheduler",
  "instance.stop_requested": "Instance stop requested",
  "instance.start_requested": "Instance start requested",
  "instance.restart_requested": "Instance restart requested",
  "instance.terminate_requested": "Instance termination requested",
  "billing.test_topup": "Simulated credit added",
  "billing.balance_exhausted_stop": "Instance stopped after simulated balance exhaustion",
  "workspace.grant_requested": "Browser workspace session authorized",
  "support.ticket_created": "Support ticket created",
  "support.customer_reply": "Reply sent to support",
  "support.admin_reply": "Support replied to your ticket",
  "support.status_changed": "Support ticket status updated",
  "support.closed_by_customer": "Support ticket closed",
  "support.assigned": "Support ticket assigned",
};

function eventLabel(action: string): string {
  if (EVENT_LABELS[action]) return EVENT_LABELS[action];
  const words = action.replaceAll(".", " ").replaceAll("_", " ").trim();
  return words ? words[0].toUpperCase() + words.slice(1) : "Account activity";
}

function targetLabel(type: string | null): string {
  return (
    {
      account: "Account",
      deployment: "Instance",
      credit_account: "Simulated billing",
      support_ticket: "Support ticket",
      ssh_key: "SSH key",
    }[type ?? ""] ?? (type ? type.replaceAll("_", " ") : "Account")
  );
}

function eventDetailSummary(event: AuditEvent): string {
  const values: string[] = [];
  const detail = event.detail ?? {};
  if (detail.gpu_count) values.push(`${detail.gpu_count} GPU${Number(detail.gpu_count) === 1 ? "" : "s"}`);
  if (detail.category) values.push(String(detail.category).replaceAll("_", " "));
  if (detail.status) values.push(String(detail.status).replaceAll("_", " "));
  if (detail.tool) values.push(`${String(detail.tool)} workspace`);
  if (detail.amount_usd) values.push(`${formatUsd(Number(detail.amount_usd), 2)} simulated`);
  return values.join(" · ");
}

function formatRemaining(seconds: number | null): string {
  if (seconds === null) return "No active reserved rate";
  if (seconds <= 0) return "Simulated balance exhausted";
  if (seconds < 60) return `${Math.max(1, Math.floor(seconds))}s`;
  if (seconds < 86_400) return formatDuration(seconds);
  const days = Math.floor(seconds / 86_400);
  const hours = Math.floor((seconds % 86_400) / 3_600);
  return `${days}d ${hours}h`;
}

function LiveDuration({ readyAt }: { readyAt: string | null }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now()), 30_000);
    return () => window.clearInterval(timer);
  }, []);
  const parsed = parseTimestamp(readyAt);
  if (!parsed) return <>—</>;
  return <>{formatDuration(Math.max(0, (now - parsed.getTime()) / 1000))}</>;
}

export function DashboardPage({
  user,
  section,
}: {
  user: User;
  section: DashboardSection;
}) {
  if (section === "overview") return <OverviewPanel user={user} />;
  if (section === "instances") return <InstancesPanel user={user} />;
  if (section === "billing") return <CommercialBillingPanel user={user} />;
  if (section === "ssh-keys") return <SshKeysPanel />;
  if (section === "security") return <SecurityPanel />;
  return <SupportListPage user={user} />;
}

function AccountGate({ user }: { user: User }) {
  if (user.role === "admin" || user.can_deploy) return null;
  if (user.status === "SUSPENDED") {
    return (
      <Notice tone="danger" title="Account suspended">
        Infrastructure actions are disabled. You can still open a support ticket
        from the Help section.
      </Notice>
    );
  }
  return (
    <Notice tone="warning" title="Approval required before deployment">
      Your account can review the workspace, but infrastructure access remains
      disabled until an administrator approves it and email verification is
      complete.
    </Notice>
  );
}

function OverviewPanel({ user }: { user: User }) {
  const overview = useApi<DashboardOverview>("/api/v1/dashboard");
  useEffect(() => {
    const timer = window.setInterval(overview.reload, 20_000);
    return () => window.clearInterval(timer);
  }, [overview.reload]);

  const summary = overview.data?.summary;
  const realFunding = summary?.funding_mode === "REAL";
  return (
    <main className="app-page overview-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Compute"
          title={`Welcome back, ${user.display_name}`}
          description="Review active capacity, service-credit spend, and the next action for your account."
          actions={
            <LinkButton to="/deploy">
              <Plus size={16} /> Deploy GPU
            </LinkButton>
          }
        />
        <AccountGate user={user} />
        {overview.loading && !overview.data && <LoadingBlock label="Loading account overview" />}
        {overview.error && <ErrorState title={apiErrorTitle(overview.error, "Overview unavailable")} message={overview.error.message} retry={overview.reload} />}
        {overview.data && summary && (
          <>
            {overview.data.notifications.length > 0 && (
              <div className="overview-notices">
                {overview.data.notifications.map((item) => (
                  <Notice key={item.title} tone={item.tone} title={item.title}>
                    <span>
                      {item.message}{" "}
                      <Link to={item.href} className="inline-link">Review</Link>
                    </span>
                  </Notice>
                ))}
              </div>
            )}
            <div className="stat-grid four">
              <Stat
                label="Running instances"
                value={summary.running_instances}
                detail={`${summary.stopped_workspaces ?? 0} stopped workspace${summary.stopped_workspaces === 1 ? "" : "s"} retaining storage only`}
                icon={<Activity size={17} />}
              />
              <Stat
                label="Reserved GPUs"
                value={summary.reserved_gpus}
                detail="Held only by running or transitioning compute"
                icon={<Gauge size={17} />}
              />
              <Stat
                label={realFunding ? "Spendable credit" : "Simulated balance"}
                value={formatUsd(summary.balance_usd)}
                detail={realFunding ? `${formatUsd(summary.real_balance_usd ?? 0)} paid · ${formatUsd(Math.max(0, summary.balance_usd - (summary.real_balance_usd ?? 0)))} promotional · ${formatUsd(summary.open_usage_usd, 4)} pending` : `${formatUsd(summary.open_usage_usd, 4)} recorded open usage`}
                icon={<CircleDollarSign size={17} />}
              />
              <Stat
                label="Current hourly cost"
                value={`${formatUsd(summary.current_spending_rate_usd, 4)}/h`}
                detail="Reserved GPU and storage rate"
                icon={<BadgeDollarSign size={17} />}
              />
            </div>
            <Card className="overview-runway">
              <div>
                <p className="eyebrow">{realFunding ? "Service-credit runway" : "Simulated credit runway"}</p>
                <h2>{formatRemaining(summary.estimated_remaining_seconds)}</h2>
                <p>
                  At the current reserved spending rate, after outstanding open
                  usage. This estimate is not a payment or billing guarantee.
                </p>
              </div>
              <dl>
                <div>
                  <dt>After open usage</dt>
                  <dd>{formatUsd(summary.available_after_open_usage_usd)}</dd>
                </div>
                <div>
                  <dt>Reserved rate</dt>
                  <dd>{formatUsd(summary.current_spending_rate_usd, 4)}/hour</dd>
                </div>
                <div>
                  <dt>Support</dt>
                  <dd>{summary.support_unread_count ? `${summary.support_unread_count} unread repl${summary.support_unread_count === 1 ? "y" : "ies"}` : "No unread replies"}</dd>
                </div>
              </dl>
            </Card>
            {overview.data.recent_instances.length === 0 ? (
              <div className="overview-empty-grid">
                <Card className="overview-onboarding">
                  <span className="icon-tile"><Server size={21} /></span>
                  <p className="eyebrow">First deployment</p>
                  <h2>Launch your first GPU instance</h2>
                  <p>
                    Choose live capacity, select a preconfigured AI environment,
                    and connect from the browser without a personal SSH key.
                  </p>
                  <ol>
                    <li>Compare available GPUs and same-host quantities.</li>
                    <li>Review the standard package and signed hourly quote.</li>
                    <li>Open Terminal, File Manager, or JupyterLab after READY.</li>
                  </ol>
                  <div className="overview-onboarding-actions">
                    <LinkButton to="/gpus">Browse GPUs <ArrowRight size={15} /></LinkButton>
                    <LinkButton to="/docs" variant="secondary"><BookOpen size={15} /> Quickstart</LinkButton>
                  </div>
                </Card>
                <Card className="overview-activity-card">
                  <div className="card-heading">
                    <div><h2>Recent account activity</h2><p>Latest security and account events.</p></div>
                  </div>
                  {overview.data.recent_activity.length > 0 ? (
                    <ActivityList events={overview.data.recent_activity.slice(0, 5)} />
                  ) : (
                    <EmptyState title="No recent activity" description="Account events will appear here as you use the platform." />
                  )}
                </Card>
              </div>
            ) : (
              <div className="overview-grid">
                <Card className="table-card overview-instances-card">
                  <div className="card-heading">
                    <div><h2>Recent instances</h2><p>Latest deployments and their accumulated service cost.</p></div>
                    <Link to="/dashboard/instances" className="inline-link">All instances <ArrowRight size={14} /></Link>
                  </div>
                  <div className="responsive-table">
                    <table>
                      <thead><tr><th>Instance</th><th>State</th><th>GPUs</th><th>Hourly</th><th>Accumulated</th><th /></tr></thead>
                      <tbody>
                        {overview.data.recent_instances.map((instance) => (
                          <tr key={instance.id}>
                            <td><Link to={`/dashboard/instances/${instance.id}`}><strong>{instance.name}</strong></Link><small>{formatDate(instance.created_at)}</small></td>
                            <td><StatusBadge status={instance.status} /></td>
                            <td>{formatGpuModels(instance.gpu.models, instance.gpu.model, instance.gpu.count)}</td>
                            <td>{formatUsd(instance.hourly_estimate_usd, 4)}</td>
                            <td>{formatUsd(instance.estimated_cost_usd, 4)}</td>
                            <td><Link to={`/dashboard/instances/${instance.id}`} className="row-link" aria-label={`Open ${instance.name}`}><ArrowRight size={16} /></Link></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
                <Card className="overview-activity-card">
                  <div className="card-heading">
                    <div><h2>Recent activity</h2><p>Authentication, compute, billing, and support events.</p></div>
                    <Link to="/dashboard/security" className="inline-link">View all <ArrowRight size={14} /></Link>
                  </div>
                  {overview.data.recent_activity.length > 0 ? (
                    <ActivityList events={overview.data.recent_activity} />
                  ) : (
                    <EmptyState title="No recent activity" description="New account activity will appear here." />
                  )}
                </Card>
              </div>
            )}
          </>
        )}
      </div>
    </main>
  );
}

function ActivityList({ events }: { events: AuditEvent[] }) {
  return (
    <div className="activity-list">
      {events.map((event) => {
        const detail = eventDetailSummary(event);
        return (
          <div key={event.id} className="activity-row">
            <span className={`activity-dot ${event.outcome === "success" ? "success" : "failed"}`} />
            <div>
              <strong>{eventLabel(event.action)}</strong>
              <small>{detail || targetLabel(event.target_type)} · {formatDate(event.created_at)}</small>
            </div>
          </div>
        );
      })}
    </div>
  );
}

function InstancesPanel({ user }: { user: User }) {
  const instances = useApi<{ instances: Deployment[] }>("/api/v1/instances");
  const [includeHistory, setIncludeHistory] = useState(false);
  const [busyTool, setBusyTool] = useState("");
  const [toolError, setToolError] = useState("");
  useEffect(() => {
    const timer = window.setInterval(instances.reload, 20_000);
    return () => window.clearInterval(timer);
  }, [instances.reload]);

  const all = instances.data?.instances ?? [];
  const visible = includeHistory
    ? all
    : all.filter((instance) => ACTIVE_STATUSES.has(instance.status));
  const running = all.filter((instance) => instance.status === "READY");
  const stopped = all.filter((instance) => instance.status === "STOPPED");
  const reservedGpus = all
    .filter((instance) => instance.status !== "STOPPED" && ACTIVE_STATUSES.has(instance.status))
    .reduce((total, instance) => total + instance.gpu.count, 0);

  async function openTool(instance: Deployment, tool: WorkspaceTool) {
    setBusyTool(`${instance.id}:${tool}`);
    setToolError("");
    try {
      await openWorkspaceWindow(instance.id, tool);
    } catch (caught) {
      setToolError(caught instanceof Error ? caught.message : "The browser workspace could not be opened.");
    } finally {
      setBusyTool("");
    }
  }

  return (
    <main className="app-page instances-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Compute"
          title="Instances"
          description="Manage GPU allocations, open browser tools, review costs, and inspect monitoring."
          actions={
            <>
              <Button variant="secondary" onClick={instances.reload} disabled={instances.loading}><RefreshCw size={15} /> Refresh</Button>
              <LinkButton to="/deploy"><Plus size={16} /> Create instance</LinkButton>
            </>
          }
        />
        <AccountGate user={user} />
        <div className="stat-grid four">
          <Stat label="Running" value={running.length} detail="Ready for interactive work" icon={<Activity size={17} />} />
          <Stat label="Stopped workspaces" value={stopped.length} detail="Files retained · full reserved SSD billed · no GPU reservation" icon={<Clock3 size={17} />} />
          <Stat label="Reserved GPUs" value={reservedGpus} detail="Held only by active compute" icon={<Gauge size={17} />} />
          <Stat label="Current hourly cost" value={formatUsd(all.filter((item) => ["READY", "STOPPED"].includes(item.status)).reduce((sum, item) => sum + (item.current_hourly_estimate_usd ?? item.hourly_estimate_usd), 0), 4)} detail="Running compute plus storage-only stopped workspaces" icon={<BadgeDollarSign size={17} />} />
        </div>
        {toolError && <Notice tone="danger" title="Workspace did not open">{toolError}</Notice>}
        <Card className="table-card instance-list">
          <div className="card-heading">
            <div>
              <h2>Your GPU allocations</h2>
              <p>Stopping releases compute and keeps encrypted files with storage-only billing. Terminating destroys the workspace.</p>
            </div>
            <label className="check-control">
              <input type="checkbox" checked={includeHistory} onChange={(event) => setIncludeHistory(event.target.checked)} />
              Include terminated
            </label>
          </div>
          {instances.loading && !instances.data && <LoadingBlock label="Loading instances" />}
          {instances.error && <ErrorState title={apiErrorTitle(instances.error, "Instances unavailable")} message={instances.error.message} retry={instances.reload} />}
          {instances.data && !instances.loading && visible.length === 0 && (
            <EmptyState
              icon={<Server size={28} />}
              title={includeHistory ? "No instances yet" : "No active instances"}
              description="Choose a GPU and environment, then open the terminal directly in your browser."
              action={<LinkButton to="/gpus">Browse GPU Cloud</LinkButton>}
            />
          )}
          {visible.length > 0 && (
            <div className="responsive-table responsive-table-tall">
              <table className="instances-table">
                <thead>
                  <tr><th>Instance</th><th>State</th><th>GPU / memory</th><th>Environment</th><th>Included resources</th><th>Runtime</th><th>Cost</th><th>Actions</th></tr>
                </thead>
                <tbody>
                  {visible.map((instance) => {
                    const tools = instance.workspace?.tools;
                    const supported = instance.workspace?.supported_tools;
                    const active = instance.status === "READY";
                    return (
                      <tr key={instance.id}>
                        <td>
                          <Link to={`/dashboard/instances/${instance.id}`}><strong>{instance.name}</strong></Link>
                          <small>{instance.location} · {instance.id}</small>
                        </td>
                        <td><StatusBadge status={instance.status} /></td>
                        <td>
                          <strong>{formatGpuModels(instance.gpu.models, instance.gpu.model, instance.gpu.count)}</strong>
                          <small>{(instance.gpu.aggregate_vram_mb / 1024).toFixed(1)} GB aggregate · distributed VRAM</small>
                        </td>
                        <td>
                          <strong>{TEMPLATE_LABELS[instance.template_id] ?? instance.template_id}</strong>
                          <small>{instance.template_version ? `Version ${instance.template_version}` : "Qualified image"}</small>
                        </td>
                        <td>
                          {instance.resources.vcpus} vCPU · {(instance.resources.memory_mb / 1024).toFixed(0)} GiB RAM
                          <small>{instance.resources.storage_gb} GiB encrypted local SSD</small>
                        </td>
                        <td>
                          {active ? <LiveDuration readyAt={instance.ready_at} /> : instance.status === "STOPPED" ? "Files retained" : "—"}
                          <small>{instance.ready_at ? `Ready ${formatDate(instance.ready_at)}` : "Not ready yet"}</small>
                        </td>
                        <td>
                          <strong>{formatUsd(instance.current_hourly_estimate_usd ?? instance.hourly_estimate_usd, instance.status === "STOPPED" ? 6 : 4)}/h</strong>
                          <small>{formatUsd(instance.estimated_cost_usd, 4)} accumulated</small>
                        </td>
                        <td>
                          <div className="instance-quick-actions">
                            {supported?.terminal && (
                              <button type="button" className="instance-quick-action" disabled={!active || !tools?.terminal || Boolean(busyTool)} onClick={() => openTool(instance, "terminal")} aria-label={`Open Web Terminal for ${instance.name}`} title="Web Terminal"><SquareTerminal size={16} /></button>
                            )}
                            {supported?.files && (
                              <button type="button" className="instance-quick-action" disabled={!((active || instance.status === "STOPPED") && tools?.files) || Boolean(busyTool)} onClick={() => openTool(instance, "files")} aria-label={`Open File Manager for ${instance.name}`} title="File Manager"><FolderOpen size={16} /></button>
                            )}
                            {supported?.jupyter && (
                              <button type="button" className="instance-quick-action" disabled={!active || !tools?.jupyter || Boolean(busyTool)} onClick={() => openTool(instance, "jupyter")} aria-label={`Open JupyterLab for ${instance.name}`} title="JupyterLab"><FileTerminal size={16} /></button>
                            )}
                            <Link className="instance-quick-action" to={`/dashboard/instances/${instance.id}?view=monitoring`} aria-label={`Open monitoring for ${instance.name}`} title="Monitoring"><Activity size={16} /></Link>
                            <Link className="instance-quick-action" to={`/dashboard/instances/${instance.id}`} aria-label={`Open details for ${instance.name}`} title="Instance details"><ArrowRight size={16} /></Link>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </Card>
        <p className="rate">Stopped workspaces release GPU, CPU, RAM and compute ports. Only the encrypted reserved SSD is billed, and File Manager/downloads remain available without a GPU.</p>
      </div>
    </main>
  );
}

function BillingPanel() {
  const billing = useApi<BillingSummary>("/api/v1/billing/summary");
  const [pending, setPending] = useState<number | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    const timer = window.setInterval(billing.reload, 20_000);
    return () => window.clearInterval(timer);
  }, [billing.reload]);

  async function topup(amount: number) {
    setPending(amount);
    setError("");
    try {
      await api("/api/v1/billing/topup", { method: "POST", body: { amount_usd: amount } });
      billing.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Simulated credit could not be added.");
    } finally {
      setPending(null);
    }
  }

  const data = billing.data;
  return (
    <main className="app-page billing-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Simulated credit"
          title="Usage & billing"
          description="Understand reserved spending, storage charges, and simulated usage. No real payments are accepted."
          actions={<Badge tone="amber">Simulated test data</Badge>}
        />
        {billing.loading && !data && <LoadingBlock label="Loading simulated billing" />}
        {billing.error && <ErrorState title={apiErrorTitle(billing.error, "Billing unavailable")} message={billing.error.message} retry={billing.reload} />}
        {data && (
          <>
            <Notice tone={data.available_after_open_usage_usd <= 0 ? "danger" : "info"} title="Simulated balance">
              {data.notice}
            </Notice>
            <div className="stat-grid four">
              <Stat label="Available balance" value={formatUsd(data.balance_usd)} detail="Simulated credit, not real money" icon={<CircleDollarSign size={17} />} />
              <Stat label="Recorded open usage" value={formatUsd(data.open_usage_usd, 4)} detail="Estimated until the interval closes" icon={<Activity size={17} />} />
              <Stat label="Current reserved rate" value={`${formatUsd(data.current_spending_rate_usd, 4)}/h`} detail={`${data.billable_reservation_count} billable reservation${data.billable_reservation_count === 1 ? "" : "s"}`} icon={<BadgeDollarSign size={17} />} />
              <Stat label="After open usage" value={formatUsd(data.available_after_open_usage_usd)} detail="New deployments check this value" icon={<CreditCard size={17} />} />
            </div>
            <div className="billing-insights">
              <Card className="billing-runway-card">
                <p className="eyebrow">Estimated remaining runtime</p>
                <h2>{formatRemaining(data.estimated_remaining_seconds)}</h2>
                <p>Calculated from simulated credit remaining after recorded open usage and the current compute plus storage-only hourly rate.</p>
                <div className="billing-rate-grid">
                  <div><span>Per minute</span><strong>{formatUsd(data.current_spending_totals.per_minute_usd, 5)}</strong></div>
                  <div><span>Per hour</span><strong>{formatUsd(data.current_spending_totals.per_hour_usd, 4)}</strong></div>
                  <div><span>Per 24 hours</span><strong>{formatUsd(data.current_spending_totals.per_24h_usd, 2)}</strong></div>
                  <div><span>Per 30 days (720h)</span><strong>{formatUsd(data.current_spending_totals.per_30d_usd, 2)}</strong></div>
                </div>
              </Card>
              <Card className="billing-storage-card">
                <p className="eyebrow">Additional storage</p>
                <h2>{formatUsd(data.additional_storage_rates.per_gib_month_usd, 4)} <small>/ GiB-month</small></h2>
                <p>Each running GPU includes 20 GiB. While stopped, the entire reserved SSD is billed at this rate.</p>
                <dl>
                  <div><dt>Per GiB per hour</dt><dd>{formatUsd(data.additional_storage_rates.per_gib_hour_usd, 8)}</dd></div>
                  <div><dt>Per GiB per 24 hours</dt><dd>{formatUsd(data.additional_storage_rates.per_gib_24h_usd, 6)}</dd></div>
                  <div><dt>Per GiB per 30 days</dt><dd>{formatUsd(data.additional_storage_rates.per_gib_720h_usd, 4)}</dd></div>
                </dl>
              </Card>
            </div>
            <Notice tone="info" title="Stopping keeps files and stops GPU charges">
              Stop confirms workload shutdown, releases the GPU, CPU, RAM and compute port, and keeps the encrypted workspace on its original host. Only the entire reserved SSD is billed at the storage-only rate. Files can still be browsed and downloaded. If simulated credit reaches zero, running compute stops automatically and releases its GPUs while storage-only billing and recovery access remain.
            </Notice>
            {data.available_after_open_usage_usd <= 0 && (
              <Notice tone="danger" title="Simulated balance exhausted">
                Add simulated test credit to restart or deploy, or terminate reserved instances to release resources and stop further charges. No customer data is deleted automatically.
              </Notice>
            )}
            <Card className="topup-card">
              <div>
                <h2>Add simulated test credit</h2>
                <p>This records a clearly marked test transaction and never contacts a payment processor.</p>
              </div>
              <div className="topup-actions">
                {[10, 25, 50].map((amount) => (
                  <Button key={amount} variant="secondary" disabled={pending !== null} onClick={() => topup(amount)}>
                    {pending === amount ? "Adding…" : `+${formatUsd(amount)}`}
                  </Button>
                ))}
              </div>
              {error && <p className="form-error" role="alert">{error}</p>}
            </Card>
            <Card className="table-card">
              <div className="card-heading">
                <div><h2>Usage history</h2><p>Running GPU rental, running additional SSD, and full stopped-storage charges · UTC</p></div>
              </div>
              {data.usage.length === 0 ? (
                <EmptyState title="No metered usage yet" description="Usage begins only after an instance reaches READY." />
              ) : (
                <div className="responsive-table">
                  <table>
                    <thead><tr><th>Instance</th><th>Charge</th><th>Started</th><th>Duration</th><th>GPU seconds</th><th>Cost</th><th>State</th></tr></thead>
                    <tbody>
                      {data.usage.map((usage) => (
                        <tr key={usage.id}>
                          <td><Link to={`/dashboard/instances/${usage.deployment_id}`}><strong>{usage.deployment_name}</strong></Link><small>{usage.gpu_count} × {usage.gpu_models.map((model) => model.replace("NVIDIA GeForce ", "")).join(", ")}</small></td>
                          <td><Badge tone={usage.charge_kind === "STORAGE" ? "cyan" : usage.charge_kind === "STOPPED_STORAGE" || usage.charge_kind === "STOPPED_RESERVATION" ? "amber" : "blue"}>{usage.charge_kind === "COMPUTE_RUNNING" ? "GPU rental + package" : usage.charge_kind === "STOPPED_STORAGE" ? "Stopped full SSD" : usage.charge_kind === "STOPPED_RESERVATION" ? "Grandfathered GPU reservation" : "Running additional SSD"}</Badge></td>
                          <td>{formatDate(usage.started_at)}</td>
                          <td>{formatDuration(usage.billable_seconds)}</td>
                          <td>{usage.gpu_seconds.toFixed(2)}</td>
                          <td>{formatUsd(usage.cost_usd, 4)}</td>
                          <td><Badge tone={usage.open ? "blue" : "neutral"}>{usage.open ? "Open estimate" : "Closed"}</Badge></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
            <Card className="table-card">
              <div className="card-heading"><div><h2>Simulated transactions</h2><p>Test top-ups, adjustments, and finalized usage charges · UTC</p></div></div>
              {data.transactions.length === 0 ? (
                <EmptyState title="No transactions yet" description="Simulated top-ups and finalized charges appear here." />
              ) : (
                <div className="responsive-table">
                  <table>
                    <thead><tr><th>Date</th><th>Type</th><th>Description</th><th>Amount</th></tr></thead>
                    <tbody>
                      {data.transactions.map((entry) => (
                        <tr key={entry.id}>
                          <td>{formatDate(entry.created_at)}</td>
                          <td><Badge>{entry.kind === "TEST_TOPUP" ? "Simulated top-up" : entry.kind.replaceAll("_", " ")}</Badge></td>
                          <td>{entry.description}</td>
                          <td className={entry.amount_usd >= 0 ? "amount-plus" : "amount-minus"}>{entry.amount_usd >= 0 ? "+" : ""}{formatUsd(entry.amount_usd, 4)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </main>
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
      await api("/api/v1/account/ssh-keys", { method: "POST", body: { name, public_key: publicKey } });
      setName("");
      setPublicKey("");
      keys.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not save the public key.");
    } finally {
      setBusy(false);
    }
  }

  async function remove(id: string) {
    if (!window.confirm("Revoke this SSH public key? New and active public SSH sessions using it will be closed. Browser access is not affected.")) return;
    try {
      await api(`/api/v1/account/ssh-keys/${encodeURIComponent(id)}`, { method: "DELETE" });
      keys.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Could not revoke the public key.");
    }
  }

  return (
    <main className="app-page ssh-keys-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Account"
          title="SSH public keys"
          description="Use a public key for conventional SSH, SCP, SFTP, and VS Code Remote SSH. Browser access works without one."
        />
        <Notice tone="info" title="Browser access works without an SSH key">
          Web Terminal, File Manager, and supported apps use short-lived browser sessions tied to your approved account. A public key can be added after an instance is running and takes effect without recreating it.
        </Notice>
        <div className="ssh-key-layout">
          <Card>
            <h2>Add a public key</h2>
            <form onSubmit={addKey} className="stack-form">
              <Field label="Key name" htmlFor="key-name">
                <input id="key-name" value={name} maxLength={80} placeholder="Workstation" required onChange={(event) => setName(event.target.value)} />
              </Field>
              <Field label="Public key" htmlFor="key-value" hint="Starts with ssh-ed25519 or ssh-rsa. Never paste a private key.">
                <textarea id="key-value" rows={5} value={publicKey} placeholder="ssh-ed25519 AAAA… name@device" required onChange={(event) => setPublicKey(event.target.value)} />
              </Field>
              {error && <p className="form-error" role="alert">{error}</p>}
              <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save public key"}</Button>
            </form>
          </Card>
          <Card className="keys-list">
            <h2>Saved keys</h2>
            {keys.loading && <LoadingBlock />}
            {keys.error && <ErrorState title={apiErrorTitle(keys.error, "SSH keys unavailable")} message={keys.error.message} retry={keys.reload} />}
            {keys.data?.ssh_keys.map((key) => (
              <div key={key.id} className="key-row">
                <div><strong>{key.name}</strong><code>{key.fingerprint}</code><small>Added {formatDate(key.created_at)}</small></div>
                <div className="row-actions">
                  <Button size="sm" variant="quiet" onClick={async () => { await navigator.clipboard.writeText(key.public_key); setCopied(key.id); window.setTimeout(() => setCopied(""), 1500); }}><Copy size={14} /> {copied === key.id ? "Copied" : "Copy"}</Button>
                  <Button size="sm" variant="quiet" aria-label={`Revoke ${key.name}`} onClick={() => remove(key.id)}><Trash2 size={14} /> Revoke</Button>
                </div>
              </div>
            ))}
            {keys.data?.ssh_keys.length === 0 && (
              <EmptyState
                icon={<KeyRound size={24} />}
                title="No personal SSH key saved"
                description="Browser-only deployments already work. Add an Ed25519 public key when you want conventional SSH from your own computer."
              />
            )}
          </Card>
        </div>
        <Card className="ssh-guide">
          <div className="card-heading"><div><h2>Create and add an SSH key locally</h2><p>Run these steps on your own computer, never inside a Coresome support ticket.</p></div></div>
          <ol className="ssh-guide-steps">
            <li><span>01</span><div><strong>macOS or Linux</strong><code>ssh-keygen -t ed25519 -f ~/.ssh/coresome_customer -C "name@device"</code><p>Then copy the contents of <code>~/.ssh/coresome_customer.pub</code>.</p></div></li>
            <li><span>02</span><div><strong>Windows PowerShell</strong><code>ssh-keygen -t ed25519 -f $env:USERPROFILE\.ssh\coresome_customer -C "name@device"</code><p>Then run <code>Get-Content $env:USERPROFILE\.ssh\coresome_customer.pub</code>.</p></div></li>
            <li><span>03</span><div><strong>Save only the public key</strong><p>Open the file ending in <code>.pub</code> and paste that single line above. Keep the private file on your computer. Coresome never requests, stores, or displays private keys.</p></div></li>
            <li><span>04</span><div><strong>Connect from the instance page</strong><p>Each READY instance shows its exact <code>ssh -p …</code> command, SCP/SFTP examples, and ingress host-key fingerprint. Verify the fingerprint before accepting it.</p></div></li>
          </ol>
          <Notice tone="info" title="Revocation is immediate and scoped">
            Revoking a key closes active public SSH sessions that use it and rejects new connections. It does not sign you out of this browser, change billing, or stop an instance. Browser access remains available independently.
          </Notice>
        </Card>
      </div>
    </main>
  );
}

function SecurityPanel() {
  const [outcome, setOutcome] = useState("");
  const [category, setCategory] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 25;
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (outcome) query.set("outcome", outcome);
  if (category) query.set("category", category);
  const events = useApi<SecurityEventsResponse>(
    `/api/v1/account/security-events?${query}`,
  );
  const data = events.data;
  const filtered = Boolean(outcome || category);
  return (
    <main className="app-page security-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Account"
          title="Security activity"
          description="Authentication, key, deployment, billing, and support events for this account. Times are shown in UTC."
          actions={<Button variant="secondary" size="sm" onClick={events.reload} disabled={events.loading}><RefreshCw size={14} /> Refresh</Button>}
        />
        <Card className="security-filters">
          <label>Outcome
            <select value={outcome} onChange={(event) => { setOutcome(event.target.value); setOffset(0); }}>
              <option value="">All outcomes</option>
              <option value="success">Successful</option>
              <option value="failure">Failed</option>
            </select>
          </label>
          <label>Activity type
            <select value={category} onChange={(event) => { setCategory(event.target.value); setOffset(0); }}>
              <option value="">All activity</option>
              <option value="auth">Sign-in and passwords</option>
              <option value="account">Account and SSH keys</option>
              <option value="instance">Compute lifecycle</option>
              <option value="billing">Simulated billing</option>
              <option value="workspace">Browser workspace</option>
              <option value="support">Support tickets</option>
            </select>
          </label>
          {filtered && <Button variant="quiet" size="sm" onClick={() => { setOutcome(""); setCategory(""); setOffset(0); }}>Clear filters</Button>}
          <span className="security-filter-note">Showing newest first</span>
        </Card>
        <Card className="table-card security-activity-card">
          {events.loading && !data && <LoadingBlock label="Loading security activity" />}
          {events.error && <ErrorState title={apiErrorTitle(events.error, "Security activity unavailable")} message={events.error.message} retry={events.reload} />}
          {data && data.events.length === 0 && (
            <EmptyState title={filtered ? "No events match" : "No security events yet"} description={filtered ? "Clear the filters to view other account activity." : "Sign-ins and account changes will appear here with UTC timestamps."} />
          )}
          {data && data.events.length > 0 && (
            <div className="security-event-list">
              {data.events.map((event) => {
                const details = eventDetailSummary(event);
                return (
                  <article key={event.id} className="security-event">
                    <span className="event-icon"><ShieldCheck size={16} /></span>
                    <div>
                      <strong>{eventLabel(event.action)}</strong>
                      <p>{details || targetLabel(event.target_type)}</p>
                      <details className="event-details">
                        <summary>Technical details</summary>
                        <dl>
                          <div><dt>Event</dt><dd><code>{event.action}</code></dd></div>
                          <div><dt>Resource</dt><dd>{targetLabel(event.target_type)} {event.target_id ? `· ${event.target_id}` : ""}</dd></div>
                          {event.outcome !== "success" && <div><dt>Outcome</dt><dd>{event.outcome}</dd></div>}
                        </dl>
                      </details>
                    </div>
                    <div className="event-meta">
                      <Badge tone={event.outcome === "success" ? "green" : "red"}>{event.outcome === "success" ? "Successful" : event.outcome}</Badge>
                      <time dateTime={event.created_at ? String(event.created_at) : undefined}>{formatDate(event.created_at)}</time>
                    </div>
                  </article>
                );
              })}
            </div>
          )}
          {data && (offset > 0 || data.pagination.has_more) && (
            <div className="pagination-bar">
              <span>Page {Math.floor(offset / limit) + 1}</span>
              <div>
                <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}><ChevronLeft size={14} /> Previous</Button>
                <Button variant="secondary" size="sm" disabled={!data.pagination.has_more} onClick={() => setOffset(offset + limit)}>Next <ChevronRight size={14} /></Button>
              </div>
            </div>
          )}
        </Card>
      </div>
    </main>
  );
}
