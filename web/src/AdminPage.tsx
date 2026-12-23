import React, { useState } from "react";
import {
  Activity,
  AlertTriangle,
  Ban,
  CheckCircle2,
  CircleDollarSign,
  Cpu,
  DatabaseBackup,
  KeyRound,
  LifeBuoy,
  MapPin,
  Play,
  Plus,
  RefreshCw,
  Server,
  ShieldAlert,
  Square,
  Trash2
} from "lucide-react";
import {
  api,
  apiErrorTitle,
  ApiError,
  formatBytes,
  formatDate,
  formatUsd
} from "./api";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  Field,
  LinkButton,
  LoadingBlock,
  Modal,
  Notice,
  PageHeader,
  Stat,
  StatusBadge,
  Tabs
} from "./components";
import { useApi } from "./hooks";
import { useRouter } from "./router";
import { AdminSupportPanel } from "./SupportPages";
import { AdminSecurityPanel } from "./AdminSecurityPanel";
import { AdminFinancialPanel } from "./AdminFinancialPanel";
import { AdminPromotionsPanel } from "./AdminPromotionsPanel";
import type { AdminOverview, User } from "./types";

type AdminTab =
  | "fleet"
  | "models"
  | "accounts"
  | "instances"
  | "pricing"
  | "templates"
  | "financial"
  | "promotions"
  | "events"
  | "notifications"
  | "support";

const ADMIN_TAB_IDS: AdminTab[] = [
  "fleet",
  "models",
  "accounts",
  "instances",
  "pricing",
  "templates",
  "financial",
  "promotions",
  "events",
  "notifications",
  "support",
];

export function AdminPage({ user }: { user: User }) {
  const { navigate, query } = useRouter();
  const configuredAdminOrigin = (() => {
    if (!user.admin_origin) return "";
    try {
      return new URL(user.admin_origin).origin;
    } catch {
      return "";
    }
  })();
  const privateOriginRequired =
    Boolean(configuredAdminOrigin) &&
    configuredAdminOrigin !== window.location.origin;
  const overview = useApi<AdminOverview>(
    user.role === "admin" && !privateOriginRequired
      ? "/api/v1/admin/overview"
      : null,
  );
  const [search, setSearch] = useState("");
  const requestedTabRaw = query.get("tab");
  const requestedTab = (
    requestedTabRaw === "security" ? "notifications" : requestedTabRaw
  ) as AdminTab | null;
  const tab: AdminTab =
    requestedTab && ADMIN_TAB_IDS.includes(requestedTab)
      ? requestedTab
      : "fleet";
  const supportView = tab === "support";
  const notificationsView = tab === "notifications";
  const financialView = tab === "financial";
  const promotionsView = tab === "promotions";
  const overviewView = !supportView && !notificationsView && !financialView && !promotionsView;
  const [error, setError] = useState("");
  const [inviteOpen, setInviteOpen] = useState(false);
  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteTtl, setInviteTtl] = useState(24);
  const [inviteCode, setInviteCode] = useState("");
  const [actionInstance, setActionInstance] = useState<{
    id: string;
    name: string;
    action: "stop" | "start" | "terminate";
  } | null>(null);
  const [confirmation, setConfirmation] = useState("");
  const [cacheBusy, setCacheBusy] = useState("");
  const [operatorAction, setOperatorAction] = useState<
    | {
        kind: "host";
        id: string;
        label: string;
        state: "NORMAL" | "DRAINING" | "MAINTENANCE";
      }
    | {
        kind: "gpu";
        id: string;
        label: string;
        action: "quarantine" | "requalify";
      }
    | null
  >(null);
  const [operatorReason, setOperatorReason] = useState("");
  const [operatorEvidence, setOperatorEvidence] = useState("");
  const [operatorSanitization, setOperatorSanitization] = useState(
    "qualified_unsanitized"
  );

  if (user.role !== "admin") {
    return (
      <main className="page">
        <div className="container narrow">
          <ErrorState
            title="Administrator access required"
            message="This area is restricted to Coresome infrastructure administrators."
          />
        </div>
      </main>
    );
  }
  if (privateOriginRequired) {
    const destination = `${configuredAdminOrigin}/admin`;
    return (
      <main className="page">
        <div className="container narrow">
          <PageHeader
            eyebrow="Administration"
            title="Open Operations on the private Coresome origin"
            description="The public website intentionally does not serve infrastructure administration endpoints."
          />
          <Card>
            <h2>Private infrastructure access</h2>
            <p>
              Administration and Operations are available only through the
              private Tailscale origin. Open that origin and sign in there to
              view hosts, GPUs, customers, pricing and operational controls.
            </p>
            <LinkButton to={destination}>Open private Operations</LinkButton>
          </Card>
        </div>
      </main>
    );
  }
  if (overview.loading && !overview.data) {
    return (
      <main className="page">
        <div className="container"><LoadingBlock label="Reading infrastructure inventory" /></div>
      </main>
    );
  }
  if (overview.error || !overview.data) {
    return (
      <main className="page">
        <div className="container">
          <ErrorState
            title={apiErrorTitle(overview.error, "Administration unavailable")}
            message={overview.error?.message ?? "Administration data is unavailable."}
            retry={overview.reload}
          />
        </div>
      </main>
    );
  }

  const data = overview.data;
  const summary = data.infrastructure.summary;
  const operations = data.infrastructure.operations as Record<string, any>;
  const activeInstances = data.instances.filter((item) =>
    [
      "PROVISIONING",
      "READY",
      "STOPPING",
      "STARTING",
      "TERMINATING",
      "INTERRUPTED"
    ].includes(item.status)
  ).length;
  const stoppedWorkspaces = data.instances.filter(
    (item) => item.status === "STOPPED"
  ).length;

  async function runCacheAction(
    hostId: string,
    action: "sync" | "cleanup" | "verify",
    cacheIds: string[] = []
  ) {
    setCacheBusy(`${hostId}:${action}`);
    setError("");
    try {
      await api(`/api/v1/admin/model-cache/${encodeURIComponent(hostId)}/${action}`, {
        method: "POST",
        body: {
          cache_ids: cacheIds,
          full_checksum: action === "verify"
        }
      });
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Model cache action failed.");
    } finally {
      setCacheBusy("");
    }
  }

  async function setAccountStatus(
    customerId: string,
    status: string
  ) {
    let reason = "";
    if (status === "SUSPENDED" || status === "REJECTED") {
      reason = window.prompt("Enter the audit reason:") ?? "";
      if (!reason.trim()) return;
    }
    setError("");
    try {
      await api(`/api/v1/admin/accounts/${customerId}/status`, {
        method: "POST",
        body: { status, reason }
      });
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Account update failed.");
    }
  }

  async function adjustCredit(customerId: string) {
    const amount = Number(window.prompt("Credit adjustment in USD (e.g. 25 or -10):"));
    const reason = window.prompt("Reason for this simulated adjustment:") ?? "";
    if (!amount || !reason.trim()) return;
    try {
      await api(`/api/v1/admin/accounts/${customerId}/credit`, {
        method: "POST",
        body: { amount_usd: amount, reason }
      });
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Credit update failed.");
    }
  }

  async function createInvite(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const result = await api<{ invite_code: string }>("/api/v1/admin/invites", {
        method: "POST",
        body: { email: inviteEmail || null, ttl_hours: inviteTtl }
      });
      setInviteCode(result.invite_code);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Invite creation failed.");
    }
  }

  async function confirmInstanceAction() {
    if (!actionInstance || confirmation !== actionInstance.id) return;
    try {
      await api(
        `/api/v1/admin/instances/${actionInstance.id}/${actionInstance.action}`,
        {
          method: "POST",
          body: { confirm_instance_id: confirmation }
        }
      );
      setActionInstance(null);
      setConfirmation("");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Action failed.");
    }
  }

  async function confirmOperatorAction() {
    if (
      !operatorAction ||
      confirmation !== operatorAction.id ||
      operatorReason.trim().length < 3
    ) {
      return;
    }
    setError("");
    try {
      if (operatorAction.kind === "host") {
        await api(
          `/api/v1/admin/hosts/${encodeURIComponent(operatorAction.id)}/operator-state`,
          {
            method: "POST",
            body: {
              state: operatorAction.state,
              reason: operatorReason.trim(),
              confirm_host_id: operatorAction.id
            }
          }
        );
      } else {
        await api(
          `/api/v1/admin/gpus/${encodeURIComponent(operatorAction.id)}/operator-state`,
          {
            method: "POST",
            body: {
              action: operatorAction.action,
              reason: operatorReason.trim(),
              evidence: operatorEvidence.trim(),
              sanitization_status: operatorSanitization,
              confirm_gpu_uuid: operatorAction.id
            }
          }
        );
      }
      setOperatorAction(null);
      setConfirmation("");
      setOperatorReason("");
      setOperatorEvidence("");
      setOperatorSanitization("qualified_unsanitized");
      overview.reload();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Operational state update failed."
      );
    }
  }

  async function updateTemplate(id: string, active: boolean) {
    try {
      await api(`/api/v1/admin/templates/${id}/toggle`, {
        method: "POST",
        body: { active }
      });
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Template update failed.");
    }
  }

  return (
    <main className="page admin-page">
      <div className="container">
        <PageHeader
          eyebrow="Coresome administration"
          title={
            supportView
              ? "Support queue"
              : notificationsView
                ? "Security & alerts"
                : financialView
                  ? "Financial administration"
                : promotionsView
                  ? "Invitations & promotions"
                : "Operations"
          }
          description={
            supportView
              ? "Review, reply to, assign and close customer support tickets."
              : notificationsView
                ? "Manage administrator MFA, operational email policy and independent monitoring status."
                : financialView
                  ? "Reconcile revenue, credits, Revolut payments, invoices, exchange rates and accounting exports."
                : promotionsView
                  ? "Create controlled invitation campaigns, issue one-time links, revoke unused invitations and export conversion statistics."
                : "Infrastructure actions require confirmation and are audited."
          }
          actions={
            <>
              {overviewView && (
                <Button variant="secondary" onClick={() => setInviteOpen(true)}>
                  <Plus size={16} /> Invite customer
                </Button>
              )}
              {!financialView && !promotionsView && (
                <Button variant="quiet" onClick={overview.reload}>
                  <RefreshCw size={16} /> Refresh
                </Button>
              )}
            </>
          }
        />
        {error && <Notice tone="danger" title="Administrative action failed">{error}</Notice>}
        {overviewView && (
          <>
            <Notice tone="warning" title="Public launch remains blocked">
              {data.launch_state.blockers.length} launch gates remaining. Approved internal workloads only.
            </Notice>
            <div className="stat-grid four">
              <Stat
                label="Hosts online"
                value={`${summary.hosts_online ?? 0} / ${summary.hosts_total ?? 0}`}
                detail="Agent heartbeat and certificate protected"
                icon={<Server size={17} />}
              />
              <Stat
                label="Available GPUs"
                value={data.infrastructure.standard_package.currently_available_gpus}
                detail={`${data.infrastructure.standard_package.rentable_gpus} standard-package rentable · ${data.infrastructure.standard_package.capacity_shortfall} capacity shortfall`}
                icon={<Cpu size={17} />}
              />
              <Stat
                label="Active allocations"
                value={activeInstances}
                detail={`${stoppedWorkspaces} stopped workspace${stoppedWorkspaces === 1 ? "" : "s"} retaining storage only`}
                icon={<Activity size={17} />}
              />
              <Stat
                label="Test customers"
                value={data.customers.filter((item) => item.role === "customer").length}
                detail={`${data.customers.filter((item) => item.status === "APPROVED").length} approved accounts`}
                icon={<KeyRound size={17} />}
              />
            </div>
          </>
        )}
        <Tabs
          tabs={[
            { id: "fleet", label: "Fleet & health" },
            { id: "models", label: "Model cache" },
            { id: "accounts", label: "Customers", count: data.customers.length },
            { id: "instances", label: "Instances", count: data.instances.length },
            { id: "pricing", label: "Pricing" },
            { id: "templates", label: "Templates" },
            { id: "financial", label: "Financial" },
            { id: "promotions", label: "Invitations & promotions" },
            { id: "events", label: "Events" },
            { id: "notifications", label: "Security & alerts" },
            { id: "support", label: "Support", count: data.support.unread_tickets }
          ]}
          active={tab}
          onChange={(id) => {
            const nextTab = id as AdminTab;
            setSearch("");
            if (nextTab === tab) return;
            navigate(nextTab === "fleet" ? "/admin" : `/admin?tab=${encodeURIComponent(nextTab)}`);
          }}
        />

        {financialView && <AdminFinancialPanel />}
        {promotionsView && <AdminPromotionsPanel />}

        {(tab === "accounts" || tab === "instances") && <input className="admin-search" type="search" aria-label="Filter records" placeholder="Filter by name or ID" value={search} onChange={e=>setSearch(e.target.value)}/>}
        {tab === "fleet" && (
          <div className="admin-grid">
            <Card className="table-card wide-card location-monitor">
              <div className="card-heading">
                <div>
                  <h2><MapPin size={17} /> Infrastructure locations</h2>
                  <p>
                    Physical locations are monitored separately from individual
                    host identities. Host IDs remain visible only to operators.
                  </p>
                </div>
              </div>
              <div className="responsive-table">
                <table>
                  <thead>
                    <tr>
                      <th>Location</th>
                      <th>Status</th>
                      <th>Hosts</th>
                      <th>GPU capacity</th>
                      <th>Available</th>
                      <th>Free local SSD</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.infrastructure.locations.map((location) => (
                      <tr key={location.id}>
                        <td>
                          <strong>{location.name}</strong>
                          <small>
                            {location.hosts
                              .map((host) => `${host.host_id} · ${host.status}`)
                              .join(" · ") || "No hosts mapped"}
                          </small>
                        </td>
                        <td>
                          <Badge tone={location.status === "OPERATIONAL" ? "green" : location.status === "DEGRADED" ? "amber" : "neutral"}>
                            {location.status.replaceAll("_", " ")}
                          </Badge>
                        </td>
                        <td>{location.hosts_online} / {location.hosts_total} online</td>
                        <td>
                          {location.gpus_installed} installed · {location.hardware_qualified_gpus} qualified
                          <small>{location.standard_package_rentable_gpus} standard-package rentable</small>
                        </td>
                        <td>
                          {location.currently_available_gpus}
                          <small>{location.reserved_or_rented_gpus} reserved or rented</small>
                        </td>
                        <td>{formatBytes(location.physical_storage_available_bytes)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card className="table-card wide-card">
              <div className="card-heading">
                <div>
                  <h2>Host inventory</h2>
                  <p>Dedicated infrastructure rigs preserving stable GPU UUID identity.</p>
                </div>
              </div>
              <div className="responsive-table">
                <table>
                  <thead>
                    <tr>
                      <th>Host</th>
                      <th>Status</th>
                      <th>Agent</th>
                      <th>CPU</th>
                      <th>Memory</th>
                      <th>Storage remaining</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.infrastructure.hosts.map((raw) => {
                      const host = raw as Record<string, any>;
                      return (
                        <tr key={host.host_id}>
                          <td><strong>{host.host_id}</strong><small>{host.name}</small></td>
                          <td>
                            <Badge tone={host.status === "ONLINE" ? "green" : "red"}>{host.status}</Badge>
                            {host.operator_state && host.operator_state !== "NORMAL" && (
                              <small>{host.operator_state} · {host.operator_state_reason}</small>
                            )}
                          </td>
                          <td>{host.agent_version ?? "—"}</td>
                          <td>{host.cpu_threads} threads · {host.usable_vcpus} usable</td>
                          <td>{(host.memory_total_mb / 1024).toFixed(0)} GiB</td>
                          <td>{((host.storage?.remaining_uncommitted_bytes ?? 0) / 1024 ** 3).toFixed(1)} GiB</td>
                          <td>
                            <div className="row-actions">
                              {host.operator_state !== "DRAINING" && (
                                <Button size="sm" variant="quiet" onClick={() => {setOperatorAction({kind:"host", id:host.host_id, label:"Drain host", state:"DRAINING"}); setConfirmation(""); setOperatorReason("");}}>
                                  <Ban size={14} /> Drain
                                </Button>
                              )}
                              {host.operator_state !== "MAINTENANCE" && (
                                <Button size="sm" variant="quiet" onClick={() => {setOperatorAction({kind:"host", id:host.host_id, label:"Enter maintenance", state:"MAINTENANCE"}); setConfirmation(""); setOperatorReason("");}}>
                                  <ShieldAlert size={14} /> Maintenance
                                </Button>
                              )}
                              {host.operator_state !== "NORMAL" && (
                                <Button size="sm" variant="quiet" onClick={() => {setOperatorAction({kind:"host", id:host.host_id, label:"Resume scheduling", state:"NORMAL"}); setConfirmation(""); setOperatorReason("");}}>
                                  <Play size={14} /> Resume
                                </Button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card className="table-card wide-card">
              <div className="card-heading">
                <div>
                  <h2>GPU inventory</h2>
                  <p>Qualification, mining, reservation, health, and telemetry.</p>
                </div>
              </div>
              <div className="responsive-table">
                <table>
                  <thead>
                    <tr>
                      <th>GPU UUID</th>
                      <th>Host / Model</th>
                      <th>State</th>
                      <th>Qualification</th>
                      <th>Sanitization</th>
                      <th>Health</th>
                      <th>Telemetry</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.infrastructure.gpus.map((raw) => {
                      const gpu = raw as Record<string, any>;
                      return (
                        <tr key={gpu.uuid}>
                          <td><code>{gpu.uuid}</code></td>
                          <td><strong>{gpu.host_id}</strong><small>{gpu.model}</small></td>
                          <td><Badge tone={gpu.state === "RENTED" ? "blue" : gpu.state === "MINING" ? "green" : "neutral"}>{gpu.state}</Badge></td>
                          <td>
                            {gpu.operator_quarantine ? (
                              <Badge tone="red">Quarantined</Badge>
                            ) : gpu.commercial_qualified ? (
                              <Badge tone="green">Qualified</Badge>
                            ) : (
                              <Badge tone="amber">Internal only</Badge>
                            )}
                            {(gpu.operator_quarantine_reason || gpu.qualification_reason) && (
                              <small>{gpu.operator_quarantine_reason || gpu.qualification_reason}</small>
                            )}
                          </td>
                          <td><code>{gpu.sanitization_status}</code></td>
                          <td>{gpu.health_status}</td>
                          <td>{gpu.temperature_c ?? "—"}°C · {gpu.power_draw_w?.toFixed(0) ?? "—"} W · {gpu.gpu_utilization_percent ?? "—"}%</td>
                          <td>
                            <div className="row-actions">
                              {!gpu.operator_quarantine ? (
                                <Button size="sm" variant="quiet" onClick={() => {setOperatorAction({kind:"gpu", id:gpu.uuid, label:"Quarantine GPU", action:"quarantine"}); setConfirmation(""); setOperatorReason(""); setOperatorEvidence("");}}>
                                  <Ban size={14} /> Quarantine
                                </Button>
                              ) : (
                                <Button size="sm" variant="quiet" onClick={() => {setOperatorAction({kind:"gpu", id:gpu.uuid, label:"Requalify GPU", action:"requalify"}); setConfirmation(""); setOperatorReason(""); setOperatorEvidence(""); setOperatorSanitization("qualified_unsanitized");}}>
                                  <CheckCircle2 size={14} /> Requalify
                                </Button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card className="table-card wide-card">
              <div className="card-heading">
                <div>
                  <h2>Standard package capacity audit</h2>
                  <p>
                    Rentable capacity is reduced whenever a host cannot
                    guarantee its advertised standard package for every
                    qualified GPU concurrently.
                  </p>
                </div>
              </div>
              <div className="responsive-table">
                <table>
                  <thead>
                    <tr>
                      <th>Host</th>
                      <th>Hardware-qualified</th>
                      <th>Standard-package rentable</th>
                      <th>Reduced capacity</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.infrastructure.standard_capacity.map((capacity) => (
                      <tr key={capacity.host_id}>
                        <td><strong>{capacity.host_id}</strong></td>
                        <td>{capacity.hardware_qualified_count}</td>
                        <td>{capacity.guaranteed_capacity}</td>
                        <td>
                          <Badge
                            tone={
                              capacity.capacity_shortfall > 0
                                ? "amber"
                                : "green"
                            }
                          >
                            {capacity.capacity_shortfall > 0
                              ? `${capacity.capacity_shortfall} GPU${capacity.capacity_shortfall > 1 ? "s" : ""} unadvertised`
                              : "Fully guaranteed"}
                          </Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>
            <Card className="operations-card">
              <h2>Backup & monitoring</h2>
              <div className="operation-row">
                <DatabaseBackup size={18} />
                <div><strong>Control-plane backup</strong><small>{String(operations.backup?.integrity ?? "unknown")} · {String(operations.backup?.completed_at ?? "not reported")}</small></div>
                <Badge tone={operations.backup?.integrity === "ok" ? "green" : "amber"}>{operations.backup?.integrity ?? "unknown"}</Badge>
              </div>
              <div className="operation-row">
                <Activity size={18} />
                <div><strong>Controller monitor</strong><small>SQLite {String(operations.controller?.database_integrity ?? "unknown")}</small></div>
                <Badge tone={operations.controller?.database_integrity === "ok" ? "green" : "red"}>{operations.controller?.database_integrity ?? "unknown"}</Badge>
              </div>
              <div className="operation-row">
                <ShieldAlert size={18} />
                <div><strong>External paging</strong><small>Not represented as complete until configured outside VPS</small></div>
                <Badge tone="amber">Open gate</Badge>
              </div>
            </Card>
            <Card className="blockers-card">
              <h2>Public launch blockers</h2>
              <ul>
                {data.launch_state.blockers.map((blocker) => (
                  <li key={blocker}><AlertTriangle size={15} /> {blocker}</li>
                ))}
              </ul>
            </Card>
          </div>
        )}

        {tab === "models" && (
          <div className="admin-grid">
            <Card className="table-card wide-card">
              <div className="card-heading">
                <div>
                  <h2>Shared model cache</h2>
                  <p>
                    Host-local read-only artifacts. Budgets never consume a
                    customer reservation, and in-use revisions cannot be evicted.
                  </p>
                </div>
                <Badge tone="blue">
                  {formatBytes(summary.model_cache_used_bytes ?? 0)} used
                </Badge>
              </div>
              <div className="responsive-table">
                <table>
                  <thead>
                    <tr>
                      <th>Host</th>
                      <th>Capacity</th>
                      <th>Integrity</th>
                      <th>Controls</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.infrastructure.model_cache.map((cache) => {
                      const missing = cache.entries
                        .filter((entry: any) => entry.state !== "ready")
                        .map((entry: any) => String(entry.cache_id));
                      const ready = cache.entries
                        .filter((entry: any) => entry.state === "ready")
                        .map((entry: any) => String(entry.cache_id));
                      return (
                        <tr key={cache.host_id}>
                          <td>
                            <strong>{cache.host_id}</strong>
                            <small>{cache.name}</small>
                          </td>
                          <td>
                            {formatBytes(cache.used_bytes)} / {formatBytes(cache.budget_bytes)}
                            <small>{formatBytes(cache.free_bytes)} budget remaining</small>
                          </td>
                          <td>
                            <Badge tone={cache.entries.some((entry: any) => entry.state === "integrity_error") ? "red" : "green"}>
                              {cache.integrity_checked ?? "pending"}
                            </Badge>
                          </td>
                          <td>
                            <div className="instance-quick-actions">
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={Boolean(cacheBusy)}
                                onClick={() => void runCacheAction(cache.host_id, "verify")}
                              >
                                Verify SHA-256
                              </Button>
                              {missing.length > 0 && (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  disabled={Boolean(cacheBusy)}
                                  onClick={() => void runCacheAction(cache.host_id, "sync", missing)}
                                >
                                  Sync approved
                                </Button>
                              )}
                              {ready.length > 0 && (
                                <Button
                                  size="sm"
                                  variant="quiet"
                                  disabled={Boolean(cacheBusy)}
                                  onClick={() => {
                                    const selected = window.prompt(
                                      `Cache IDs to evict on ${cache.host_id} (comma separated):`,
                                      ready.join(",")
                                    );
                                    if (!selected) return;
                                    void runCacheAction(
                                      cache.host_id,
                                      "cleanup",
                                      selected.split(",").map((item) => item.trim()).filter(Boolean)
                                    );
                                  }}
                                >
                                  Cleanup
                                </Button>
                              )}
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </Card>
            {data.infrastructure.model_cache.map((cache) => (
              <Card key={`${cache.host_id}-entries`} className="table-card wide-card">
                <div className="card-heading">
                  <div>
                    <h2>{cache.host_id} artifacts</h2>
                    <p>Pinned public revisions with exact sizes and checksums.</p>
                  </div>
                </div>
                <div className="responsive-table">
                  <table>
                    <thead>
                      <tr><th>Model</th><th>Revision</th><th>Size</th><th>State</th><th>Progress / integrity</th></tr>
                    </thead>
                    <tbody>
                      {cache.entries.map((raw: any) => {
                        const entry = raw as Record<string, any>;
                        const progress = entry.progress || {};
                        return (
                          <tr key={entry.cache_id}>
                            <td><strong>{entry.cache_id}</strong><small>{entry.model_id} · {entry.license}</small></td>
                            <td><code>{String(entry.revision || "").slice(0, 12)}</code><small>{entry.pinned ? "pinned" : "unpinned"}</small></td>
                            <td>{formatBytes(entry.total_bytes)}</td>
                            <td><Badge tone={entry.state === "ready" ? "green" : entry.state === "missing" ? "neutral" : "amber"}>{entry.state}</Badge></td>
                            <td>
                              {entry.state === "downloading" && progress.total_bytes
                                ? `${formatBytes(progress.bytes_downloaded)} / ${formatBytes(progress.total_bytes)}`
                                : entry.full_checksum_verified
                                  ? "Full SHA-256 verified"
                                  : entry.error || `${entry.verified_files ?? 0} files checked`}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </Card>
            ))}
          </div>
        )}

        {tab === "accounts" && (
          <Card className="table-card">
            <div className="card-heading">
              <div>
                <h2>Customer accounts</h2>
                <p>New registrations stay pending until explicitly approved here.</p>
              </div>
            </div>
            <div className="responsive-table">
              <table>
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Role / status</th>
                    <th>Verified</th>
                    <th>Simulated credit</th>
                    <th>Created</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {data.customers.filter(row => [row.id, row.display_name].join(" ").toLowerCase().includes(search.toLowerCase())).map((customer) => (
                    <tr key={customer.id}>
                      <td><strong>{customer.display_name}</strong><small>{customer.email}</small></td>
                      <td><Badge>{customer.role}</Badge> <StatusBadge status={customer.status} /></td>
                      <td>{customer.email_verified ? "Yes" : "Pending"}</td>
                      <td>{formatUsd(customer.balance_usd)}</td>
                      <td>{formatDate(customer.created_at)}</td>
                      <td>
                        <div className="row-actions">
                          {customer.status !== "APPROVED" && (
                            <Button size="sm" variant="secondary" onClick={() => setAccountStatus(customer.id, "APPROVED")}>
                              <CheckCircle2 size={14} /> Approve
                            </Button>
                          )}
                          {customer.status !== "SUSPENDED" && customer.id !== user.id && (
                            <Button size="sm" variant="quiet" onClick={() => setAccountStatus(customer.id, "SUSPENDED")}>
                              <Ban size={14} /> Suspend
                            </Button>
                          )}
                          <Button size="sm" variant="quiet" onClick={() => adjustCredit(customer.id)}>
                            <CircleDollarSign size={14} /> Credit
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}

        {tab === "instances" && (
          <Card className="table-card">
            <div className="card-heading">
              <div>
                <h2>All customer instances</h2>
                <p>Infrastructure-interrupting actions require the exact instance ID.</p>
              </div>
            </div>
            <div className="responsive-table">
              <table>
                <thead>
                  <tr>
                    <th>Instance</th>
                    <th>Customer</th>
                    <th>Status</th>
                    <th>Host / GPUs</th>
                    <th>Resources</th>
                    <th>Cost</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {data.instances.filter(row => [row.id, row.name].join(" ").toLowerCase().includes(search.toLowerCase())).map((instance) => (
                    <tr key={instance.id}>
                      <td><strong>{instance.name}</strong><small>{instance.id}</small></td>
                      <td>{instance.customer_email}</td>
                      <td>
                        <StatusBadge status={instance.status} />
                        {instance.status_reason && <small>{instance.status_reason}</small>}
                        {instance.error && <small>{instance.error}</small>}
                      </td>
                      <td><strong>{instance.host_id}</strong><small>{instance.gpu_count} × {instance.model.replace("NVIDIA GeForce ", "")}</small></td>
                      <td>{instance.vcpus} vCPU · {instance.memory_mb / 1024} GiB · {instance.storage_gb} GiB</td>
                      <td>{formatUsd(instance.estimated_cost_usd, 4)}</td>
                      <td>
                        <div className="row-actions">
                          {instance.status === "READY" && (
                            <Button size="sm" variant="quiet" onClick={() => {setActionInstance({id: instance.id, name: instance.name, action: "stop"}); setConfirmation("");}}>
                              <Square size={14} /> Stop
                            </Button>
                          )}
                          {instance.status === "STOPPED" && (
                            <Button size="sm" variant="quiet" onClick={() => {setActionInstance({id: instance.id, name: instance.name, action: "start"}); setConfirmation("");}}>
                              <Play size={14} /> Start
                            </Button>
                          )}
                          {!["TERMINATED", "FAILED"].includes(instance.status) && (
                            <Button size="sm" variant="quiet" onClick={() => {setActionInstance({id: instance.id, name: instance.name, action: "terminate"}); setConfirmation("");}}>
                              <Trash2 size={14} /> Terminate
                            </Button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        )}

        {tab === "pricing" && (
          <>
            <StandardPolicyEditor
              policy={data.standard_package_policy}
              onSaved={overview.reload}
              onError={setError}
            />
            <div className="pricing-admin-grid">
              {data.pricing.map((price) => (
                <PricingEditor
                  key={price.model}
                  price={price}
                  onSaved={overview.reload}
                  onError={setError}
                />
              ))}
            </div>
          </>
        )}

        {tab === "templates" && (
          <div className="template-admin-grid">
            {data.templates.map((template) => (
              <Card key={template.id} className="template-admin-card">
                <div className="card-heading">
                  <div>
                    <h2>{template.name}</h2>
                    <code>{template.image || "No image assigned"}</code>
                  </div>
                  <Badge tone={template.qualification === "internal-qualified" ? "green" : "amber"}>
                    {template.qualification}
                  </Badge>
                </div>
                <p>{template.qualification_note}</p>
                <dl>
                  <div>
                    <dt>Template version</dt>
                    <dd>{template.template_version}</dd>
                  </div>
                  <div>
                    <dt>Qualification scopes</dt>
                    <dd>
                      {template.qualification_scopes.length === 0
                        ? "None"
                        : template.qualification_scopes
                            .map(
                              (scope) =>
                                `${scope.host_id} · ${scope.gpu_model.replace("NVIDIA GeForce ", "")} · ${scope.min_gpu_count}–${scope.max_gpu_count} GPU · driver ${scope.driver_min}`
                            )
                            .join("; ")}
                    </dd>
                  </div>
                </dl>
                <Button
                  variant={template.active ? "danger" : "secondary"}
                  disabled={template.qualification !== "internal-qualified"}
                  onClick={() => updateTemplate(template.id, !template.active)}
                >
                  {template.active ? "Disable deployment" : "Enable deployment"}
                </Button>
              </Card>
            ))}
          </div>
        )}

        {tab === "events" && (
          <>
            <div className="two-column event-columns">
            <Card className="table-card">
              <h2>Security and administrative events</h2>
              <div className="event-compact-list">
                {data.security_events.map((event) => (
                  <div key={event.id}>
                    <Badge tone={event.outcome === "success" ? "green" : "red"}>{event.outcome}</Badge>
                    <span><strong>{event.action}</strong><small>{event.target_id ?? "—"} · {formatDate(event.created_at)}</small></span>
                  </div>
                ))}
              </div>
            </Card>
            <Card className="table-card">
              <h2>Infrastructure events</h2>
              <div className="event-compact-list">
                {data.infrastructure.infrastructure_events.slice(0, 80).map((raw) => {
                  const event = raw as Record<string, any>;
                  return (
                    <div key={event.id}>
                      <Badge tone={event.severity === "error" ? "red" : event.severity === "warning" ? "amber" : "neutral"}>{event.kind}</Badge>
                      <span><strong>{event.message}</strong><small>{formatDate(event.created_at)}</small></span>
                    </div>
                  );
                })}
              </div>
            </Card>
            </div>
            <Card className="table-card">
              <h2>GPU state and health history</h2>
              <div className="event-compact-list">
                {data.infrastructure.gpu_history.slice(0, 120).map((raw) => {
                  const event = raw as Record<string, any>;
                  return (
                    <div key={event.id}>
                      <Badge tone={event.to_state === "UNHEALTHY" ? "red" : "neutral"}>
                        {event.from_state ?? "new"} → {event.to_state}
                      </Badge>
                      <span>
                        <strong>{event.reason}</strong>
                        <small>{event.gpu_uuid} · {formatDate(event.created_at)}</small>
                      </span>
                    </div>
                  );
                })}
              </div>
            </Card>
          </>
        )}
        {tab === "notifications" && (
          <AdminSecurityPanel adminEmail={user.email} />
        )}
        {tab === "support" && <AdminSupportPanel adminId={user.id} />}
      </div>
      <Modal
        open={inviteOpen}
        title="Create internal invitation"
        description="The invitation code is shown once. Share it through a secure channel."
        onClose={() => {setInviteOpen(false); setInviteCode("");}}
        footer={
          inviteCode ? (
            <Button onClick={() => {setInviteOpen(false); setInviteCode("");}}>Done</Button>
          ) : undefined
        }
      >
        {inviteCode ? (
          <div className="invite-result">
            <Notice tone="success" title="Invitation created">
              This code works once and will not appear again.
            </Notice>
            <code>{inviteCode}</code>
            <Button
              variant="secondary"
              onClick={() => navigator.clipboard.writeText(inviteCode)}
            >
              Copy invitation
            </Button>
          </div>
        ) : (
          <form onSubmit={createInvite} className="stack-form">
            <Field label="Email restriction (optional)" htmlFor="invite-email">
              <input
                id="invite-email"
                type="email"
                value={inviteEmail}
                placeholder="customer@example.com"
                onChange={(event) => setInviteEmail(event.target.value)}
              />
            </Field>
            <Field label="Expires after" htmlFor="invite-ttl">
              <select
                id="invite-ttl"
                value={inviteTtl}
                onChange={(event) => setInviteTtl(Number(event.target.value))}
              >
                <option value={1}>1 hour</option>
                <option value={24}>24 hours</option>
                <option value={72}>72 hours</option>
                <option value={168}>7 days</option>
              </select>
            </Field>
            <Button type="submit">Create one-time invitation</Button>
          </form>
        )}
      </Modal>
      <Modal
        open={Boolean(actionInstance)}
        title={`Confirm ${actionInstance?.action ?? ""} action`}
        description="This action can interrupt a running customer workload and will create an audit event."
        onClose={() => setActionInstance(null)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setActionInstance(null)}>Cancel</Button>
            <Button
              variant={actionInstance?.action === "terminate" ? "danger" : "primary"}
              disabled={confirmation !== actionInstance?.id}
              onClick={confirmInstanceAction}
            >
              Confirm {actionInstance?.action}
            </Button>
          </>
        }
      >
        <div className="field">
          <label htmlFor="admin-confirm">
            Type the exact instance ID <code>{actionInstance?.id}</code>
          </label>
          <input
            id="admin-confirm"
            value={confirmation}
            autoComplete="off"
            onChange={(event) => setConfirmation(event.target.value)}
          />
        </div>
      </Modal>
      <Modal
        open={Boolean(operatorAction)}
        title={operatorAction?.label ?? "Operational state"}
        description="This changes future allocation eligibility and creates an audited operator event. It never stops a running workload."
        onClose={() => {setOperatorAction(null); setConfirmation(""); setOperatorReason(""); setOperatorEvidence("");}}
        footer={
          <>
            <Button variant="secondary" onClick={() => setOperatorAction(null)}>Cancel</Button>
            <Button
              variant={operatorAction?.kind === "gpu" && operatorAction.action === "quarantine" ? "danger" : "primary"}
              disabled={
                !operatorAction ||
                confirmation !== operatorAction.id ||
                operatorReason.trim().length < 3 ||
                (operatorAction.kind === "gpu" &&
                  operatorAction.action === "requalify" &&
                  operatorEvidence.trim().length < 3)
              }
              onClick={confirmOperatorAction}
            >
              Confirm
            </Button>
          </>
        }
      >
        <div className="stack-form">
          <Notice tone="warning" title="Existing workloads remain active">
            A host drain, maintenance state, or GPU quarantine prevents only
            new allocations. Release or terminate an active workload through
            its normal lifecycle when that is safe.
          </Notice>
          <Field label="Exact operator confirmation" htmlFor="admin-operator-confirm">
            <input
              id="admin-operator-confirm"
              value={confirmation}
              autoComplete="off"
              placeholder={operatorAction?.id}
              onChange={(event) => setConfirmation(event.target.value)}
            />
          </Field>
          <Field label="Reason" htmlFor="admin-operator-reason">
            <input
              id="admin-operator-reason"
              value={operatorReason}
              maxLength={200}
              onChange={(event) => setOperatorReason(event.target.value)}
            />
          </Field>
          {operatorAction?.kind === "gpu" && operatorAction.action === "requalify" && (
            <>
              <Field label="Measured evidence reference" htmlFor="admin-operator-evidence">
                <input
                  id="admin-operator-evidence"
                  value={operatorEvidence}
                  maxLength={500}
                  placeholder="docs/evidence/... or qualification record"
                  onChange={(event) => setOperatorEvidence(event.target.value)}
                />
              </Field>
              <Field label="Sanitization status" htmlFor="admin-sanitization-status">
                <select
                  id="admin-sanitization-status"
                  value={operatorSanitization}
                  onChange={(event) => setOperatorSanitization(event.target.value)}
                >
                  <option value="qualified_unsanitized">Qualified, unverified sanitization</option>
                  <option value="sanitization_verified">Sanitization verified within tested threat model</option>
                </select>
              </Field>
            </>
          )}
        </div>
      </Modal>
    </main>
  );
}

function PricingEditor({
  price,
  onSaved,
  onError
}: {
  price: AdminOverview["pricing"][number];
  onSaved: () => void;
  onError: (message: string) => void;
}) {
  const [values, setValues] = useState({
    gpu_hour_usd: price.gpu_hour_usd
  });
  const [busy, setBusy] = useState(false);
  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await api(`/api/v1/admin/pricing/${encodeURIComponent(price.model)}`, {
        method: "PUT",
        body: values
      });
      onSaved();
    } catch (caught) {
      onError(caught instanceof ApiError ? caught.message : "Pricing update failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card className="pricing-editor">
      <h2>{price.model.replace("NVIDIA GeForce ", "")}</h2>
      <Badge tone="amber">
        Simulated test · version {price.pricing_version}
      </Badge>
      <p className="pricing-version-note">
        Saving increments the pricing version. Existing rentals retain their
        stored snapshot.
      </p>
      <form onSubmit={save}>
        <Field
          label="GPU rent / GPU-hour (standard package included)"
          htmlFor={`${price.model}-gpu-hour`}
        >
          <input
            id={`${price.model}-gpu-hour`}
            type="number"
            min="0"
            max="100"
            step="0.0001"
            value={values.gpu_hour_usd}
            onChange={(event) =>
              setValues({
                gpu_hour_usd: Number(event.target.value)
              })
            }
          />
        </Field>
        <Button type="submit" disabled={busy}>{busy ? "Saving…" : "Save pricing"}</Button>
      </form>
    </Card>
  );
}

function StandardPolicyEditor({
  policy,
  onSaved,
  onError
}: {
  policy: AdminOverview["standard_package_policy"];
  onSaved: () => void;
  onError: (message: string) => void;
}) {
  const [values, setValues] = useState({
    vcpus_per_gpu: policy.vcpus_per_gpu,
    ram_ratio_to_nominal_vram: policy.ram_ratio_to_nominal_vram,
    included_storage_gib_per_gpu: policy.included_storage_gib_per_gpu,
    additional_storage_gib_month_usd:
      policy.additional_storage_gib_month_usd,
    min_vcpus_per_gpu: policy.min_vcpus_per_gpu,
    min_memory_gib_per_gpu: policy.min_memory_gib_per_gpu,
    max_gpus_per_allocation: policy.max_gpus_per_allocation
  });
  const [busy, setBusy] = useState(false);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    try {
      await api("/api/v1/admin/standard-package-policy", {
        method: "PUT",
        body: values
      });
      onSaved();
    } catch (caught) {
      onError(
        caught instanceof ApiError
          ? caught.message
          : "Standard package update failed."
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card className="standard-policy-editor">
      <div className="card-heading">
        <div>
          <h2>Standard GPU package policy</h2>
          <p>
            Version {policy.policy_version}. Changes update the scheduler
            capacity rules atomically and apply only to new quotes and rentals.
          </p>
        </div>
        <Badge tone="blue">Included in every GPU price</Badge>
      </div>
      <form onSubmit={save}>
        <Field label="vCPU per rented GPU" htmlFor="policy-vcpus">
          <input
            id="policy-vcpus"
            type="number"
            min="1"
            max="64"
            step="1"
            value={values.vcpus_per_gpu}
            onChange={(event) =>
              setValues({
                ...values,
                vcpus_per_gpu: Number(event.target.value)
              })
            }
          />
        </Field>
        <Field
          label="RAM multiplier of nominal VRAM"
          htmlFor="policy-ram-ratio"
          hint="Minimum 1.0×. For example 1.0 gives 16 GiB RAM for a 16 GiB GPU."
        >
          <input
            id="policy-ram-ratio"
            type="number"
            min="1"
            max="4"
            step="0.1"
            value={values.ram_ratio_to_nominal_vram}
            onChange={(event) =>
              setValues({
                ...values,
                ram_ratio_to_nominal_vram: Number(event.target.value)
              })
            }
          />
        </Field>
        <Field label="Included SSD GiB per GPU" htmlFor="policy-storage">
          <input
            id="policy-storage"
            type="number"
            min="0"
            max="1024"
            step="1"
            value={values.included_storage_gib_per_gpu}
            onChange={(event) =>
              setValues({
                ...values,
                included_storage_gib_per_gpu: Number(event.target.value)
              })
            }
          />
        </Field>
        <Field
          label="Additional SSD USD / GiB / 30-day month"
          htmlFor="policy-additional-storage"
          hint="Prorated over 720 hours and billed while reserved, including stop."
        >
          <input
            id="policy-additional-storage"
            type="number"
            min="0"
            max="100"
            step="0.0001"
            value={values.additional_storage_gib_month_usd}
            onChange={(event) =>
              setValues({
                ...values,
                additional_storage_gib_month_usd: Number(event.target.value)
              })
            }
          />
        </Field>
        <Field label="Minimum safe vCPU per GPU" htmlFor="policy-min-vcpus">
          <input
            id="policy-min-vcpus"
            type="number"
            min="1"
            max={values.vcpus_per_gpu}
            step="1"
            value={values.min_vcpus_per_gpu}
            onChange={(event) => setValues({ ...values, min_vcpus_per_gpu: Number(event.target.value) })}
          />
        </Field>
        <Field label="Minimum safe RAM GiB per GPU" htmlFor="policy-min-memory">
          <input
            id="policy-min-memory"
            type="number"
            min="1"
            max="1024"
            step="1"
            value={values.min_memory_gib_per_gpu}
            onChange={(event) => setValues({ ...values, min_memory_gib_per_gpu: Number(event.target.value) })}
          />
        </Field>
        <Field label="Maximum GPUs per allocation" htmlFor="policy-max-gpus">
          <input
            id="policy-max-gpus"
            type="number"
            min="1"
            max="256"
            step="1"
            value={values.max_gpus_per_allocation}
            onChange={(event) => setValues({ ...values, max_gpus_per_allocation: Number(event.target.value) })}
          />
        </Field>
        <Button type="submit" disabled={busy}>
          {busy ? "Updating scheduler policy…" : "Save standard package policy"}
        </Button>
      </form>
    </Card>
  );
}
