import { ThermalPanel } from "./ThermalPanel";
import { Activity as WorkProgress } from "./Activity";
import React, { useState } from "react";
import {
  Activity,
  AlertTriangle,
  Ban,
  CheckCircle2,
  Cpu,
  DatabaseBackup,
  KeyRound,
  LifeBuoy,
  MapPin,
  Play,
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
  formatDuration,
  formatUsd
} from "./api";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  Field,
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

const Owner = React.lazy(() => import("./home/Owner"));
const discoveryTabs = { "early-access":"Early Access", showcase:"Showcase", conversions:"Conversions" };
type AdminTab =
  | keyof typeof discoveryTabs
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
  "promotions", "early-access", "showcase", "conversions",
  "events",
  "notifications",
  "support",
];

export function AdminPage({ user }: { user: User }) {
  const { navigate, query } = useRouter();
  const overview = useApi<AdminOverview>(
    user.role === "admin" ? "/api/v1/admin/overview" : null,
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
  React.useEffect(()=>{
    if(tab==="accounts")setSearch(query.get("customer")??"");
  },[tab,query]);
  const discovery = discoveryTabs[tab as keyof typeof discoveryTabs];
  const supportView = tab === "support";
  const notificationsView = tab === "notifications";
  const financialView = tab === "financial";
  const promotionsView = tab === "promotions";
  const overviewView = tab === "fleet";
  const [page, setPage] = useState(0);
  const [error, setError] = useState("");
  const [actionInstance, setActionInstance] = useState<{
    id: string;
    name: string;
    action: "stop" | "start" | "terminate";
  } | null>(null);
  const [suspendAccount, setSuspendAccount] = useState<{id:string; email:string} | null>(null);
  const [auditReason, setAuditReason] = useState("");
  const [savingStatus, setSavingStatus] = useState(false);
  const [confirmation, setConfirmation] = useState("");
  const [cacheBusy, setCacheBusy] = useState("");
  const [cacheSelections, setCacheSelections] = useState<Record<string, string>>({});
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
  const fleet = data.infrastructure.gpus;
  const matches = (...values: unknown[]) => values.join(" ").toLowerCase().includes(search.trim().toLowerCase());
  const customers = data.customers.filter(row=>matches(row.id,row.display_name,row.email,row.status));
  const instances = data.instances.filter(row=>matches(row.id,row.name,row.status,row.customer_email));
  const devices = fleet.filter(row=>matches(row.uuid,row.host_id,row.model,row.state,row.health_status));
  const total = tab === "fleet" ? devices.length : tab === "accounts" ? customers.length : instances.length;
  const securityEvents = tab === "events" ? data.security_events.filter(event => matches(event.action, event.outcome, event.target_id)) : [];
  const infrastructureEvents = tab === "events" ? data.infrastructure.infrastructure_events.filter(raw => {
    const event = raw as Record<string, unknown>;
    return matches(event.kind, event.severity, event.message);
  }) : [];
  const gpuEvents = tab === "events" ? data.infrastructure.gpu_history.filter(raw => {
    const event = raw as Record<string, unknown>;
    return matches(event.gpu_uuid, event.reason, event.to_state, event.from_state);
  }) : [];
  const size = 25;
  const offset = Math.min(page, Math.max(0, Math.ceil(total / size)-1))*size;
  const controls = <div className="record-controls">
    <input className="record-search" type="search" aria-label="Filter records" placeholder={tab==="fleet" ? "GPU, host, UUID or state" : "Name, email, ID or state"} value={search} onChange={e=>{setSearch(e.target.value); setPage(0);}}/>
    <span role="status">{total ? `${offset+1}–${Math.min(offset+size,total)} of ${total}` : "No records"}</span>
    {total>size && <><Button size="sm" variant="secondary" disabled={!offset} onClick={()=>setPage(offset/size-1)}>Previous</Button>
      <Button size="sm" variant="secondary" disabled={offset+size>=total} onClick={()=>setPage(offset/size+1)}>Next</Button></>}
  </div>;
  const operations = data.infrastructure.operations as Record<string, any>;
  const activeInstances = data.instances.filter((item) =>
    [
      "PROVISIONING",
      "READY",
      "STOPPING",
      "STARTING",
      "RESTARTING",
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

  async function setAccountStatus(customerId: string, status: "APPROVED" | "SUSPENDED", reason = "") {
    if (savingStatus || (status === "SUSPENDED" && !reason.trim())) return;
    setSavingStatus(true);
    setError("");
    try {
      await api(`/api/v1/admin/accounts/${customerId}/status`, {
        method: "POST",
        body: { status, reason }
      });
      setSuspendAccount(null);
      setAuditReason("");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Account update failed.");
    } finally {
      setSavingStatus(false);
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
    <main className={`page admin-page${tab==="early-access"?" ea-page":""}`}>
      <div className="container">
        <PageHeader
          eyebrow="Coresome administration"
          title={discovery ?? (
            supportView
              ? "Support queue"
              : notificationsView
                ? "Security & alerts"
                : financialView
                  ? "Financial administration"
                : promotionsView
                  ? "Invitations & promotions"
                : "Operations")
          }
          description={tab==="early-access" ? undefined : discovery ? "Owner review and publication. Changes require current administrator MFA." :
            supportView
              ? "Review, reply to, assign and close customer support tickets."
              : notificationsView
                ? "Manage administrator MFA, operational email policy and independent monitoring status."
                : financialView
                  ? "Reconcile revenue, credits, Revolut payments, invoices, exchange rates and accounting exports."
                : promotionsView
                  ? "Create invitations, personalize messages and review redemptions."
                : "Infrastructure actions require confirmation and are audited."
          }
          actions={
            <>
              {!discovery && !financialView && !promotionsView && (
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
            {data.launch_state.public_launch_blocked && <Notice tone="warning" title="Public launch remains blocked">
              {data.launch_state.blockers.length} launch gates remaining. Access follows the current Founding Beta policy.
            </Notice>}
            <div className="stat-grid four">
              <Stat
                label="Hosts online"
                value={`${summary.hosts_online ?? 0} / ${summary.hosts_total ?? 0}`}
                detail={`${(summary.hosts_total ?? 0) - (summary.hosts_online ?? 0)} offline`}
                icon={<Server size={17} />}
              />
              <Stat
                label="Available GPUs"
                value={data.infrastructure.standard_package.currently_available_gpus}
                detail={`${data.infrastructure.standard_package.rentable_gpus} commercially available · ${data.infrastructure.standard_package.capacity_shortfall} capacity shortfall`}
                icon={<Cpu size={17} />}
              />
              <Stat
                label="Active allocations"
                value={activeInstances}
                detail={`${stoppedWorkspaces} stopped workspace${stoppedWorkspaces === 1 ? "" : "s"} retaining storage only`}
                icon={<Activity size={17} />}
              />
              <Stat
                label="Customers"
                value={data.customers.filter((item) => item.role === "customer").length}
                detail={`${data.customers.filter((item) => item.role === "customer" && item.status === "APPROVED").length} approved accounts`}
                icon={<KeyRound size={17} />}
              />
            </div>
            {fleet.length > 0 && <div className="fleet-strip" aria-label="GPU inventory by state">
              <strong>{fleet.length} GPUs</strong>
              {[...new Set(fleet.map(g=>String(g.state || "Unknown")))].map(state=><span key={state}>{state.replaceAll("_"," ")} <b>{fleet.filter(g=>String(g.state || "Unknown")===state).length}</b></span>)}
              <span>Quarantined <b>{fleet.filter(g=>g.operator_quarantine).length}</b></span>
            </div>}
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
            ...Object.entries(discoveryTabs).map(([id,label])=>({id,label})),
            { id: "events", label: "Events" },
            { id: "notifications", label: "Security & alerts" },
            { id: "support", label: "Support", count: data.support.unread_tickets }
          ]}
          active={tab}
          onChange={(id) => {
            const nextTab = id as AdminTab;
            setSearch(""); setPage(0);
            if (nextTab === tab) return;
            navigate(nextTab === "fleet" ? "/admin" : `/admin?tab=${encodeURIComponent(nextTab)}`);
          }}
        />

        {discovery && <React.Suspense fallback={<LoadingBlock/>}><Owner key={tab} tab={tab}/></React.Suspense>}
        {financialView && <AdminFinancialPanel />}
        {promotionsView && <AdminPromotionsPanel />}

        {(tab === "accounts" || tab === "instances") && controls}
        {tab === "fleet" && (
          <div className="admin-grid">
            <ThermalPanel />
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
              <div className="responsive-table" tabIndex={0}>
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
                          <small>{location.standard_package_rentable_gpus} commercially available</small>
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
              <div className="responsive-table" tabIndex={0}>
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
                  {controls}
                </div>
              </div>
              <div className="responsive-table" tabIndex={0}>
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
                    {devices.slice(offset,offset+size).map((raw) => {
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
                  <h2>Host capacity</h2>
                  <p>Available GPUs can run a qualified workload now. Expand a host for CPU choices and pressure readings.</p>
                </div>
              </div>
              <div className="responsive-table" tabIndex={0}>
                <table>
                  <thead>
                    <tr>
                      <th>Host</th><th>GPUs</th><th>Commercial availability</th>
                      <th>CPU capacity</th><th>CPU usage</th><th>Admission</th>
                    </tr>
                  </thead>
                  <tbody>
                    {data.infrastructure.standard_capacity.map(({host_id, cpu, guaranteed_capacity}) => (
                      <tr key={host_id}>
                        <td><strong>{host_id}</strong></td>
                        {cpu ? <>
                          <td>{cpu.installed} installed<small>{cpu.healthy} healthy · {cpu.qualified} qualified</small></td>
                          <td>{guaranteed_capacity} available · {cpu.rented} rented
                            {cpu.configurations.length > 0 && <details>
                              <summary>CPU choices</summary>
                              {cpu.configurations.map(c => <small key={c.count}>
                                {c.count} GPU · {c.minimum}–{c.maximum} vCPUs · {c.balanced} balanced
                              </small>)}
                            </details>}
                          </td>
                          <td>{cpu.threads} threads<small>{cpu.reserved_cpu ?? "—"} reserved · {cpu.allocatable_cpu} allocatable</small></td>
                          <td>{cpu.pressure.utilization == null ? "Awaiting sample" : <details>
                            <summary>{cpu.pressure.utilization}% busy</summary>
                            <small>I/O wait {cpu.pressure.iowait}% · CPU stalls {cpu.pressure.cpu_some}%</small>
                            <small>Full stalls · I/O {cpu.pressure.io_full}% · RAM {cpu.pressure.memory_full}%</small>
                          </details>}</td>
                          <td>{cpu.restrictions.length ? cpu.restrictions.join(" · ") :
                            <Badge tone={guaranteed_capacity ? "green" : "neutral"}>{guaranteed_capacity ?
                              (cpu.configurations[0]?.balanced < 8 ? "Flexible CPU" : "Available") : "No free GPUs"}</Badge>}</td>
                        </> : <td colSpan={5}>Waiting for host measurements</td>}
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
          <div className="admin-grid model-cache-panel">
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
              <div className="responsive-table" tabIndex={0}>
                <table role="table">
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
                      const selection = cacheSelections[cache.host_id];
                      const selectedCacheId = missing.includes(selection) ? selection : missing[0];
                      const ready = cache.entries
                        .filter((entry: any) => entry.state === "ready")
                        .map((entry: any) => String(entry.cache_id));
                      return (
                        <tr key={cache.host_id}>
                          <td data-label="Host">
                            <strong>{cache.host_id}</strong>
                            <small>{cache.name}</small>
                          </td>
                          <td data-label="Capacity">
                            {formatBytes(cache.used_bytes)} / {formatBytes(cache.budget_bytes)}
                            <small>{formatBytes(cache.free_bytes)} budget remaining</small>
                            {cache.filesystem_available_bytes != null &&
                              <small>{formatBytes(cache.filesystem_available_bytes)} free on filesystem</small>}
                            {!!cache.reserved_bytes && <small>{formatBytes(cache.reserved_bytes)} reserved for import</small>}
                          </td>
                          <td data-label="Integrity">
                            <Badge tone={cache.entries.some((entry: any) => entry.state === "integrity_error") ? "red" : "green"}>
                              {cache.integrity_checked ?? "pending"}
                            </Badge>
                          </td>
                          <td data-label="Controls">
                            <div className="instance-quick-actions model-cache-actions">
                              <Button
                                size="sm"
                                variant="secondary"
                                disabled={Boolean(cacheBusy)}
                                onClick={() => void runCacheAction(cache.host_id, "verify")}
                              >
                                Verify SHA-256
                              </Button>
                              {selectedCacheId && cache.reservation_protocol === 1 && (
                                <>
                                  <select
                                    className="model-cache-select"
                                    aria-label={`Model to cache on ${cache.name}`}
                                    value={selectedCacheId}
                                    onChange={(event) => {
                                      const value = event.target.value;
                                      setCacheSelections((current) => ({ ...current, [cache.host_id]: value }));
                                    }}
                                  >
                                    {missing.map((cacheId) => <option key={cacheId} value={cacheId}>{cacheId}</option>)}
                                  </select>
                                  <Button
                                    size="sm"
                                    variant="secondary"
                                    disabled={Boolean(cacheBusy || cache.reserved_bytes)}
                                    onClick={() => void runCacheAction(cache.host_id, "sync", [selectedCacheId])}
                                  >
                                    Download model
                                  </Button>
                                </>
                              )}
                              {ready.length > 0 && (
                                <Button
                                  size="sm"
                                  variant="quiet"
                                  disabled={Boolean(cacheBusy)}
                                  onClick={() => {
                                    const selected = window.prompt(
                                      `Cache IDs to evict on ${cache.host_id} (comma separated):`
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
                <div className="responsive-table" tabIndex={0}>
                  <table role="table">
                    <thead>
                      <tr><th>Model</th><th>Revision</th><th>Size</th><th>State</th><th>Progress / integrity</th></tr>
                    </thead>
                    <tbody>
                      {cache.entries.map((raw: any) => {
                        const entry = raw as Record<string, any>;
                        const progress = entry.progress || {};
                        return (
                          <tr key={entry.cache_id}>
                            <td data-label="Model"><strong>{entry.cache_id}</strong><small>{entry.model_id} · {entry.license}</small></td>
                            <td data-label="Revision"><code>{String(entry.revision || "").slice(0, 12)}</code><small>{entry.pinned ? "pinned" : "unpinned"}</small></td>
                            <td data-label="Size">{formatBytes(entry.total_bytes)}</td>
                            <td data-label="State"><Badge tone={entry.state === "ready" ? "green" : entry.state === "missing" ? "neutral" : "amber"}>{entry.state === "missing" && progress.state ? progress.state : entry.state}</Badge></td>
                            <td data-label="Progress / integrity">
                              {progress.state === "downloading" ?
                                <WorkProgress label={Number.isFinite(progress.bytes_downloaded) && progress.total_bytes
                                  ? `Downloading · ${formatBytes(progress.bytes_downloaded)} of ${formatBytes(progress.total_bytes)}`
                                  : "Downloading model"} done={progress.bytes_downloaded} total={progress.total_bytes} />
                                : progress.state === "paused" && progress.total_bytes
                                ? `${formatBytes(progress.bytes_downloaded)} / ${formatBytes(progress.total_bytes)}`
                                : entry.full_checksum_verified
                                  ? "Full SHA-256 verified"
                                  : entry.error || progress.error || `${entry.verified_files ?? 0} files checked`}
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
          <>
          {data.activation && (
            <section aria-labelledby="beta-activation-heading">
              <div className="card-heading">
                <div>
                  <h2 id="beta-activation-heading">Founding Beta activation</h2>
                  <p>All-time totals from invitations, customer accounts and compute usage.</p>
                </div>
              </div>
              <div className="stat-grid four">
                <Stat label="Invitations redeemed" value={data.activation.invitations_redeemed}
                  detail={`${data.activation.invitations_created} generated`} />
                <Stat label="Verified customers" value={data.activation.verified_customers}
                  detail={`${data.activation.customers_who_deployed} requested a deployment`} />
                <Stat label="Customers who reached Ready" value={data.activation.customers_who_reached_ready}
                  detail={`${data.activation.repeat_customers} reached Ready on multiple instances`} />
                <Stat label="Metered GPU hours" value={data.activation.metered_gpu_hours}
                  detail={data.activation.average_seconds_to_ready === null ? "First Ready time unavailable" :
                    `Average signup to Ready · ${formatDuration(data.activation.average_seconds_to_ready)}`} />
              </div>
            </section>
          )}
          <Card className="table-card">
            <div className="card-heading">
              <div>
                <h2>Customer accounts</h2>
                <p>Review account verification, access and spendable credit.</p>
              </div>
            </div>
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead>
                  <tr>
                    <th>Account</th>
                    <th>Role / status</th>
                    <th>Verified</th>
                    <th>Spendable credit</th>
                    <th>Created</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {customers.slice(offset,offset+size).map((customer) => (
                    <tr key={customer.id}>
                      <td><strong>{customer.display_name}</strong><small>{customer.email}</small></td>
                      <td><Badge>{customer.role}</Badge> <StatusBadge status={customer.status} /></td>
                      <td>{customer.email_verified ? "Yes" : "Pending"}</td>
                      <td>{formatUsd(customer.spendable_balance_usd)}</td>
                      <td>{formatDate(customer.created_at)}</td>
                      <td>
                        <div className="row-actions">
                          {customer.status !== "APPROVED" && (
                            <Button size="sm" variant="secondary" disabled={savingStatus} onClick={() => setAccountStatus(customer.id, "APPROVED")}>
                              <CheckCircle2 size={14} /> Approve
                            </Button>
                          )}
                          {customer.status !== "SUSPENDED" && customer.id !== user.id && (
                            <Button size="sm" variant="quiet" disabled={savingStatus} onClick={() => {
                              setError("");
                              setAuditReason("");
                              setSuspendAccount({id:customer.id, email:customer.email});
                            }}>
                              <Ban size={14} /> Suspend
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
          </>
        )}

        {tab === "instances" && (
          <Card className="table-card">
            <div className="card-heading">
              <div>
                <h2>All customer instances</h2>
                <p>Infrastructure-interrupting actions require the exact instance ID.</p>
              </div>
            </div>
            <div className="responsive-table" tabIndex={0}>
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
                  {instances.slice(offset,offset+size).map((instance) => (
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
                  <Badge tone={["internal-qualified", "production-qualified"].includes(template.qualification) ? "green" : "amber"}>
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
                    <dt>Commercial supply chain</dt>
                    <dd>{template.commercial_supply_chain_qualified ? "Qualified" : "Not qualified"}</dd>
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
                  disabled={!["internal-qualified", "production-qualified"].includes(template.qualification) && !template.commercial_supply_chain_qualified}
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
            <div className="record-controls">
              <input className="record-search" type="search" aria-label="Filter recent events" placeholder="Action, status, message or GPU" value={search} onChange={event => setSearch(event.target.value)} />
              <span role="status">{securityEvents.length} account · {infrastructureEvents.length} infrastructure · {gpuEvents.length} GPU events</span>
            </div>
            <div className="two-column event-columns">
            <Card className="table-card">
              <h2>Security and administrative events</h2>
              <div className="event-compact-list" tabIndex={0}>
                {securityEvents.length === 0 && <p>No recent events match this view.</p>}
                {securityEvents.map((event) => (
                  <div key={event.id}>
                    <Badge tone={event.outcome === "success" ? "green" : "red"}>{event.outcome}</Badge>
                    <span><strong>{event.action}</strong><small>{event.target_id ?? "—"} · {formatDate(event.created_at)}</small></span>
                  </div>
                ))}
              </div>
            </Card>
            <Card className="table-card">
              <h2>Infrastructure events</h2>
              <div className="event-compact-list" tabIndex={0}>
                {infrastructureEvents.length === 0 && <p>No recent events match this view.</p>}
                {infrastructureEvents.map((raw) => {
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
              <div className="event-compact-list" tabIndex={0}>
                {gpuEvents.length === 0 && <p>No recent events match this view.</p>}
                {gpuEvents.map((raw) => {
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
        open={Boolean(suspendAccount)}
        title="Suspend customer access?"
        description="This restricts account access. The reason is recorded in the audit log."
        onClose={() => { if (!savingStatus) setSuspendAccount(null); }}
        footer={<>
          <Button variant="secondary" disabled={savingStatus} onClick={() => setSuspendAccount(null)}>Cancel</Button>
          <Button variant="danger" disabled={savingStatus || !auditReason.trim()}
            onClick={() => suspendAccount && setAccountStatus(suspendAccount.id, "SUSPENDED", auditReason.trim())}>
            {savingStatus ? "Suspending…" : "Suspend access"}
          </Button>
        </>}
      >
        <strong>{suspendAccount?.email}</strong>
        <Field label="Audit reason" htmlFor="suspend-reason">
          <textarea id="suspend-reason" required rows={3} value={auditReason} onChange={event => setAuditReason(event.target.value)} />
        </Field>
        {error && <Notice tone="danger" title="Suspension failed">{error}</Notice>}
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
        Published commercial price · version {price.pricing_version}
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

  if (policy.included_resources_effective_at) {
    return <Card><h2>Included resources</h2><p>Each GPU includes a host-specific CPU allocation and system RAM specified in the deployment quote. The RTX 4090 host includes 20 GiB system RAM per GPU. SSD capacity is calculated per host after the mandatory filesystem reserve. New workspaces accrue no separate storage charges.</p></Card>;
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
