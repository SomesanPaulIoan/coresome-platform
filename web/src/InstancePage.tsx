import { parseTimestamp, type TimestampInput } from "./datetime";
import { Activity as WorkProgress } from "./Activity";
import { applyLifecycle, canOpen, currentRate, launchLabel, lifecycleLabel, reconcileDeployment, workloadName } from "./workload";
import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  Activity,
  AppWindow,
  AlertTriangle,
  ArrowLeft,
  Check,
  CircleStop,
  Clock3,
  Copy,
  Cpu,
  ExternalLink,
  FileTerminal,
  FolderOpen,
  Gauge,
  HardDrive,
  KeyRound,
  Maximize2,
  MemoryStick,
  Play,
  Power,
  RefreshCw,
  RotateCw,
  ShieldCheck,
  SquareTerminal,
  Trash2,
  Wifi,
  X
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
  LinkButton,
  LoadingBlock,
  Modal,
  Notice,
  PageHeader,
  SimpleLineChart,
  Stat,
  StatusBadge,
  Tabs
} from "./components";
import { formatGpuModels, gpuModelName } from "./gpu";
import { InferenceAccessPanel } from "./InferenceAccessPanel";
import { useApi, useInstanceEvents } from "./hooks";
import { Link, useRouter } from "./router";
import type { Deployment, MetricsResponse } from "./types";

type EmbeddedPanel = {
  tool: "terminal" | "files";
  url: string;
  minimized: boolean;
  expanded: boolean;
  size: number;
  loading: boolean;
};

function LocalTime({value}: {value: TimestampInput}) {
  const date = parseTimestamp(value);
  return date ? <time dateTime={date.toISOString()} title={date.toUTCString()}
    aria-label={date.toLocaleString() + " · " + date.toUTCString()}>{date.toLocaleString()}</time> : <>—</>;
}

export function InstancePage({ deploymentId }: { deploymentId: string }) {
  const { navigate, query } = useRouter();
  const detail = useApi<Deployment>(
    `/api/v1/instances/${encodeURIComponent(deploymentId)}`, [], reconcileDeployment
  );
  const metrics = useApi<MetricsResponse>(
    detail.data?.status === "READY" ? `/api/v1/instances/${encodeURIComponent(deploymentId)}/metrics` : null, [detail.data?.ready_at]
  );
  const [tab, setTab] = useState(() =>
    ["monitoring", "api"].includes(query.get("view") ?? "") ? query.get("view")! : "overview"
  );
  const [busyAction, setBusyAction] = useState("");
  const [actionError, setActionError] = useState("");
  const [terminateOpen, setTerminateOpen] = useState(false);
  const [terminateConfirm, setTerminateConfirm] = useState("");
  const [acknowledge, setAcknowledge] = useState(false);
  const [logs, setLogs] = useState("");
  const [logsLoading, setLogsLoading] = useState(false);
  const [copied, setCopied] = useState("");
  const [workspaceBusy, setWorkspaceBusy] = useState("");
  const [jupyterOpened, setJupyterOpened] = useState(false);
  const [terminalPanel, setTerminalPanel] = useState<EmbeddedPanel | null>(null);
  const [filesPanel, setFilesPanel] = useState<EmbeddedPanel | null>(null);
  const [stopOpen, setStopOpen] = useState(false);
  const actionLock = useRef(false);
  const grantEpoch = useRef(0);
  const [clock, setClock] = useState(Date.now);
  const terminalDockRef = useRef<HTMLDivElement>(null);
  const filesDockRef = useRef<HTMLDivElement>(null);

  const currentStatus = detail.data?.status ?? "REQUESTING";
  const displayName = detail.data && workloadName(detail.data);
  useEffect(() => {
    if (displayName) document.title = displayName + " · " + detail.data?.name;
  }, [displayName, detail.data?.name]);
  useEffect(() => {
    grantEpoch.current++;
    setTerminateOpen(false);
    setTerminateConfirm("");
    setAcknowledge(false);
    setStopOpen(false);
    setActionError("");
    setTerminalPanel(null);
    setFilesPanel(null);
    setJupyterOpened(false);
    return () => { grantEpoch.current++; };
  }, [currentStatus]);
  useEffect(() => {
    if (currentStatus !== "READY") return;
    setClock(Date.now());
    const timer = window.setInterval(() => setClock(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [currentStatus]);
  // SSE signals changes, but a quiet stream does not refresh usage estimates.
  useEffect(() => {
    if (!detail.data || ["TERMINATED", "FAILED"].includes(currentStatus)) return;
    const stable = ["READY", "STOPPED"].includes(currentStatus);
    const timer = window.setInterval(() => {
      if (!document.hidden && !detail.loading && !actionLock.current) detail.reload();
    }, stable ? 60000 : 5000);
    return () => window.clearInterval(timer);
  }, [currentStatus, detail.loading, detail.reload]);
  // A dropped status GET clears the detail and disables lifecycle events.
  // Recover that read without ever replaying a start, stop or other action.
  const reconnects = useRef(0);
  useEffect(() => { reconnects.current = 0; }, [deploymentId]);
  useEffect(() => {
    if (detail.data) reconnects.current = 0;
    if (detail.loading || detail.error?.code !== "NETWORK_ERROR") return;
    const delay = [1500, 4000, 10000][reconnects.current];
    if (delay === undefined) return;
    const timer = window.setTimeout(() => {
      reconnects.current += 1;
      detail.reload();
    }, delay);
    return () => window.clearTimeout(timer);
  }, [deploymentId, detail.data, detail.error, detail.loading, detail.reload]);
  // Lifecycle SSE carries state transitions, not resource samples.
  useEffect(() => {
    if (currentStatus !== "READY" || metrics.loading) return;
    const update = () => { if (!document.hidden) metrics.reload(); };
    const timer = window.setInterval(update, Math.max(15, metrics.data?.refresh_after_s ?? 15) * 1000);
    document.addEventListener("visibilitychange", update);
    return () => { window.clearInterval(timer); document.removeEventListener("visibilitychange", update); };
  }, [currentStatus, metrics.loading, metrics.reload, metrics.data?.refresh_after_s]);
  useInstanceEvents({
    enabled: Boolean(detail.data),
    transitional: [
      "REQUESTING",
      "PROVISIONING",
      "STARTING",
      "STOPPING",
      "RESTARTING",
      "TERMINATING",
    ].includes(currentStatus),
    onSnapshot: (snapshot) => {
      const current = snapshot.instances.find(
        (instance) => instance.id === deploymentId,
      );
      if (current) detail.setData(current);
    },
    onLifecycle: (event) => {
      if (event.deployment_id !== deploymentId) return;
      detail.update(previous => applyLifecycle(previous, event));
      detail.reload();
    },
    poll: detail.reload,
  });

  useEffect(() => {
    const view = query.get("view");
    if (view === "monitoring" || view === "api") {
      setTab(view);
    }
    if (query.get("view") === "connection" && detail.data) {
      window.setTimeout(() => {
        document
          .querySelector(".ssh-card")
          ?.scrollIntoView({ behavior: "smooth", block: "start" });
      }, 0);
    }
  }, [query, detail.data]);

  async function action(name: "stop" | "start" | "restart" | "terminate") {
    if (actionLock.current || !detail.data) return;
    if (name === "terminate" && (!canTerminate || !acknowledge || terminateConfirm !== detail.data.name)) return;
    if (name !== "terminate" && currentStatus !== (name === "start" ? "STOPPED" : "READY")) return;
    actionLock.current = true;
    grantEpoch.current++;
    setBusyAction(name);
    setActionError("");
    try {
      const accepted = await api<Deployment | {deployment_id: string}>(
        `/api/v1/instances/${encodeURIComponent(deploymentId)}/${name}`,
        { method: "POST", body: name === "terminate" ? {acknowledge_data_loss: true} : {} }
      );
      if ("status" in accepted && accepted.id === deploymentId) {
        detail.setData(accepted);
      } else if (name === "restart") {
        detail.update(previous => previous.status === "READY" ? {...previous, status:"RESTARTING"} : previous);
      }
      setTerminateOpen(false);
      await closeAllEmbedded();
      detail.reload();
    } catch (caught) {
      setActionError(caught instanceof ApiError ? caught.message : "Action failed.");
      detail.reload();
    } finally {
      actionLock.current = false;
      setBusyAction("");
    }
  }

  async function requestWorkspaceGrant(
    tool: "terminal" | "files" | "jupyter" | "application"
  ): Promise<string> {
    const grant = await api<{ connect_url: string }>(
      `/api/v1/instances/${encodeURIComponent(deploymentId)}/workspace/grants`,
      { method: "POST", body: { tool } }
    );
    return grant.connect_url;
  }

  async function openInlineWorkspace(tool: "terminal" | "files") {
    if (!detail.data || !canOpen(detail.data, tool) || actionLock.current || workspaceBusy) return;
    const epoch = grantEpoch.current;
    const existing = tool === "terminal" ? terminalPanel : filesPanel;
    if (existing) {
      const restore = (current: EmbeddedPanel | null) =>
        current && current.tool === tool
          ? { ...current, minimized: false }
          : current;
      if (tool === "terminal") setTerminalPanel(restore);
      else setFilesPanel(restore);
      return;
    }
    setWorkspaceBusy(tool);
    setActionError("");
    try {
      const url = await requestWorkspaceGrant(tool);
      if (grantEpoch.current !== epoch) return;
      const panel: EmbeddedPanel = {
        tool,
        url,
        minimized: false,
        expanded: false,
        size: tool === "terminal" ? Math.round(window.innerHeight * 0.42) : Math.round(window.innerWidth * 0.32),
        loading: true
      };
      if (tool === "terminal") setTerminalPanel(panel);
      else setFilesPanel(panel);
    } catch (caught) {
      if (epoch !== grantEpoch.current) return;
      setActionError(
        caught instanceof ApiError
          ? caught.message
          : "The integrated workspace could not be opened."
      );
    } finally {
      setWorkspaceBusy("");
    }
  }

  function closeEmbedded(tool: "terminal" | "files"): Promise<void> {
    if (tool === "terminal") setTerminalPanel(null);
    else setFilesPanel(null);
    return api(
      `/api/v1/instances/${encodeURIComponent(deploymentId)}/workspace/sessions?tool=${encodeURIComponent(tool)}`,
      { method: "DELETE" }
    ).then(
      () => undefined,
      () => undefined,
    );
  }

  async function closeAllEmbedded(): Promise<void> {
    const pending: Promise<void>[] = [];
    if (terminalPanel) pending.push(closeEmbedded("terminal"));
    if (filesPanel) pending.push(closeEmbedded("files"));
    await Promise.all(pending);
  }

  function beginPanelResize(
    tool: "terminal" | "files",
    event: React.PointerEvent<HTMLDivElement>
  ) {
    event.preventDefault();
    const startX = event.clientX;
    const startY = event.clientY;
    const active = tool === "terminal" ? terminalPanel : filesPanel;
    const startSize = active?.size ?? (tool === "terminal" ? 360 : 460);
    const move = (moveEvent: PointerEvent) => {
      if (tool === "terminal") {
        const next = Math.round(
          Math.max(220, Math.min(window.innerHeight * 0.88, startSize + (startY - moveEvent.clientY)))
        );
        setTerminalPanel((current) => current ? { ...current, size: next, expanded: false } : current);
      } else {
        const next = Math.round(
          Math.max(320, Math.min(window.innerWidth * 0.5, startSize + (startX - moveEvent.clientX)))
        );
        setFilesPanel((current) => current ? { ...current, size: next, expanded: false } : current);
      }
    };
    const stop = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", stop);
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", stop);
  }

  async function fullscreenPanel(tool: "terminal" | "files") {
    const target = tool === "terminal" ? terminalDockRef.current : filesDockRef.current;
    if (!target) return;
    if (document.fullscreenElement) await document.exitFullscreen().catch(() => undefined);
    else await target.requestFullscreen().catch(() => undefined);
  }

  async function loadLogs() {
    setLogsLoading(true);
    setActionError("");
    try {
      const result = await api<{ logs: string }>(
        `/api/v1/instances/${encodeURIComponent(deploymentId)}/logs?tail=200`
      );
      setLogs(result.logs || "No log output is available.");
    } catch (caught) {
      setActionError(caught instanceof ApiError ? caught.message : "Logs are unavailable.");
    } finally {
      setLogsLoading(false);
    }
  }

  function openWorkspace(tool: "terminal" | "files" | "jupyter" | "application") {
    const epoch = grantEpoch.current;
    if (!canOpen(instance, tool) || actionLock.current || workspaceBusy) {
      return;
    }
    const popup = window.open("", "_blank");
    if (!popup) {
      setActionError(
        "Allow pop-ups for Coresome so the browser workspace can open in a protected tab."
      );
      return;
    }
    popup.opener = null;
    popup.document.title = tool === "application" ? workloadName(instance) : "Opening Coresome workspace";
    popup.document.body.textContent = "Authorizing your browser workspace session…";
    setWorkspaceBusy(tool);
    setActionError("");
    requestWorkspaceGrant(tool)
      .then((grant) => {
        if (epoch !== grantEpoch.current) { popup.close(); return; }
        popup.location.replace(grant);
        if (tool === "jupyter") setJupyterOpened(true);
      })
      .catch((caught) => {
        popup.close();
        if (epoch !== grantEpoch.current) return;
        setActionError(
          caught instanceof ApiError
            ? caught.message
            : "The browser workspace could not be opened."
        );
      })
      .finally(() => setWorkspaceBusy(""));
  }

  function showSshConnection() {
    setTab("overview");
    window.setTimeout(() => {
      document
        .querySelector(".ssh-card")
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    }, 0);
  }

  if (detail.loading && !detail.data) {
    return (
      <main className="page">
        <div className="container"><LoadingBlock label="Loading instance state" /></div>
      </main>
    );
  }
  if (detail.error || !detail.data) {
    return (
      <main className="page">
        <div className="container narrow">
          <ErrorState
            title="Instance unavailable"
            message={detail.error?.message ?? "Instance not found."}
            retry={detail.reload}
          />
          <LinkButton to="/dashboard/instances" variant="secondary">
            <ArrowLeft size={15} /> Back to instances
          </LinkButton>
        </div>
      </main>
    );
  }

  const instance = detail.data;
  const status = instance.status;
  const gpuModels = instance.gpu.models ?? [];
  const heterogeneousGpus = gpuModels.length > 1;
  const gpuAllocation = formatGpuModels(
    gpuModels,
    instance.gpu.model,
    instance.gpu.count,
  );
  const gpuStatValue = heterogeneousGpus
    ? `${instance.gpu.count} GPUs`
    : `${instance.gpu.count} × ${gpuModelName(
        gpuModels[0]?.model ?? instance.gpu.model,
      )}`;
  const running = status === "READY";
  const stopped = status === "STOPPED";
  const terminal = ["TERMINATED", "FAILED"].includes(status);
  const transition = [
    "REQUESTING",
    "PROVISIONING",
    "STOPPING",
    "STARTING",
    "TERMINATING",
    "INTERRUPTED",
    "RESTARTING"
  ].includes(status);
  const application = instance.workspace?.application ?? null;
  const canTerminate = ["PROVISIONING", "READY", "STARTING", "STOPPING", "STOPPED", "RESTARTING", "INTERRUPTED"].includes(status);
  const label = lifecycleLabel(instance);
  const unavailable = Boolean(busyAction || workspaceBusy);
  const available = !busyAction && (["application", "files", "terminal", "jupyter"] as const)
    .some(tool => canOpen(instance, tool));
  const rate = currentRate(instance);
  const publicSsh =
    instance.public_ssh?.mode === "public" ? instance.public_ssh : null;
  const sshConnection =
    instance.ssh ?? (publicSsh?.available ? publicSsh : null);
  const publicSshEnabled = Boolean(publicSsh?.host && publicSsh.port);
  const boundary = parseTimestamp(instance.ready_at)?.getTime() ?? Infinity;
  const samples = running && metrics.data?.deployment_id === instance.id ? metrics.data : null;
  const valid = (time: string | null) => {
    const at = parseTimestamp(time)?.getTime();
    return !!at && at > boundary && at <= Date.now();
  };
  const points = samples?.metrics.filter(p => p.running && valid(p.collected_at)) ?? [];
  const last = points[points.length - 1];
  const telemetryFresh = !!last && Date.now() - Date.parse(last.collected_at) <= 60000;
  const latest = telemetryFresh ? last : null;
  const gpuReadings = samples?.gpu.filter(g => g.state === "RENTED" && g.current && valid(g.collected_at)
    && Date.now() - Date.parse(g.collected_at!) <= 60000) ?? [];
  const starting = ["PROVISIONING", "REQUESTING"].includes(status);
  const runtimeSeconds = running && Number.isFinite(boundary)
    ? Math.max(0, Math.floor((clock - boundary) / 1000))
    : instance.recorded_compute_seconds;
  const steps = starting ? instance.progress.filter(step => step.id !== "ready") : [
    {id:status, label, state:transition ? "active" : status === "FAILED" ? "failed" : "complete"}
  ];

  return (
    <main
      className={`page instance-page ${terminalPanel ? "terminal-open" : ""} ${filesPanel ? "files-open" : ""}`}
      style={{
        "--terminal-dock-height": `${terminalPanel?.expanded ? Math.round(window.innerHeight * 0.86) : terminalPanel?.size ?? 360}px`,
        "--file-panel-width": `${filesPanel?.expanded ? Math.round(window.innerWidth * 0.5) : filesPanel?.size ?? 460}px`
      } as React.CSSProperties}
    >
      <div className="container">
        <div className="instance-breadcrumb">
          <Link to="/dashboard/instances"><ArrowLeft size={15} /> All instances</Link>
          <Link to="/dashboard/support?feedback=deployment">Beta feedback</Link>
        </div>
        <div className="instance-topline">
          <div>
            <div className="instance-title-row">
              <h1>{instance.name}</h1>
              <StatusBadge status={status} />
            </div>
            <p className="instance-id">{workloadName(instance)}</p>
          </div>
          <div className="instance-actions">
            {running && (
              <>
                <Button
                  variant="secondary"
                  disabled={Boolean(busyAction)}
                  onClick={() => setStopOpen(true)}
                >
                  <CircleStop size={16} /> {busyAction === "stop" ? "Stopping…" : "Stop"}
                </Button>
                <Button
                  variant="secondary"
                  disabled={Boolean(busyAction)}
                  onClick={() => action("restart")}
                >
                  <RotateCw size={16} /> {busyAction === "restart" ? "Restarting…" : "Restart"}
                </Button>
              </>
            )}
            {stopped && !instance.storage?.gpu_released && (
              <Button
                disabled={Boolean(busyAction)}
                onClick={() => action("start")}
              >
                <Play size={16} /> {busyAction === "start" ? "Starting…" : "Start"}
              </Button>
            )}
            {canTerminate && (
              <Button
                variant="danger" disabled={Boolean(busyAction)}
                onClick={() => setTerminateOpen(true)}
              >
                <Trash2 size={16} /> Terminate
              </Button>
            )}
            <Button variant="quiet" onClick={detail.reload} aria-label="Refresh instance">
              <RefreshCw size={16} />
            </Button>
          </div>
        </div>
        {actionError && (
          <Notice tone="danger" title="Lifecycle action failed">
            {actionError}
          </Notice>
        )}
        {transition && status !== "INTERRUPTED" && <div className="work-banner">
          <WorkProgress key={status} label={label}
            since={starting ? parseTimestamp(instance.created_at)?.getTime() : undefined}/>
          <p>{starting ? "Compute is free until Ready. Access opens after the host confirms the workspace is ready."
            : status === "TERMINATING" ? "Removing the workspace and releasing resources."
            : status === "STOPPING" ? "Waiting for shutdown confirmation before releasing compute."
            : "Restoring your workspace and checking access."} This page updates automatically.</p>
        </div>}
        {status === "INTERRUPTED" && <Notice tone="warning">Instance interrupted. Check lifecycle events for details.</Notice>}
        {stopped && !instance.storage?.gpu_released && (
          <Notice
            tone="warning" title="Workspace stopped"
          >
            {instance.stopped_resource_policy}
          </Notice>
        )}
        {stopped && instance.storage?.gpu_released && (
          <Card className="stopped-retained-card">
            <div className="stopped-retained-copy">
              <Badge tone="green">GPU RELEASED</Badge>
              <h2>Workspace stopped</h2>
              <p>
                {instance.stopped_resource_policy}
              </p>
              <dl>
                <div><dt>Storage reservation</dt><dd>{instance.storage.reserved_gib} GiB</dd></div>
                <div><dt>Ongoing charge</dt><dd>{formatUsd(instance.storage.storage_only_hourly_usd, 6)}/hour</dd></div>
                <div>
                  <dt>Compatible GPUs now</dt>
                  <dd>
                    {instance.restart_availability
                      ? `${instance.restart_availability.available_compatible_gpu_count} available on the storage host`
                      : "Revalidated when you start"}
                  </dd>
                </div>
              </dl>
              {instance.restart_availability && !instance.restart_availability.compatible && (
                <Notice tone="warning" title="Waiting for compatible GPU capacity">
                  {instance.restart_availability.message}
                </Notice>
              )}
            </div>
            <div className="stopped-retained-actions">
              <Button onClick={() => action("start")} disabled={Boolean(busyAction)}>
                <Play size={16} /> Start instance
              </Button>
              <Button variant="secondary" disabled={unavailable || !canOpen(instance, "files")} onClick={() => void openInlineWorkspace("files")}>
                <FolderOpen size={16} /> Open File Manager
              </Button>
            </div>
          </Card>
        )}
        {status === "FAILED" && (
          <Notice
            tone="danger"
            title={application ? "Application failed" : "Deployment failed"}
          >
            {instance.status_reason || "The workspace could not be prepared. Contact support with the instance name."}
          </Notice>
        )}
        {terminal && status === "TERMINATED" && (
          <Notice tone="info" title="Workspace deleted">
            {instance.terminated_data_policy}
          </Notice>
        )}

        <div className="stat-grid four">
          <Stat
            label="GPUs"
            value={gpuStatValue}
            detail={
              heterogeneousGpus
                ? `${gpuAllocation} · ${(instance.gpu.aggregate_vram_mb / 1024).toFixed(1)} GiB distributed VRAM`
                : `${(instance.gpu.aggregate_vram_mb / 1024).toFixed(1)} GiB ${instance.gpu.count === 1 ? "VRAM" : "distributed VRAM"}`
            }
            icon={<Gauge size={17} />}
          />
          <Stat
            label="Resources"
            value={`${instance.resources.vcpus} vCPU · ${instance.resources.memory_mb / 1024} GiB system RAM`}
            detail={`${instance.resources.storage_gb} GiB encrypted local SSD`}
            icon={<Cpu size={17} />}
          />
          <Stat
            label={running ? "Runtime" : "Recorded runtime"}
            value={runtimeSeconds != null ? formatDuration(runtimeSeconds) : "—"}
            detail={running ? <>Ready <LocalTime value={instance.ready_at}/></> :
              starting ? "Runtime begins when ready" : runtimeSeconds != null ? "Total recorded compute time" : "No recorded compute time"}
            icon={<Clock3 size={17} />}
          />
          <Stat
            label="Estimated cost"
            value={formatUsd(instance.estimated_cost_usd, 4)}
            detail={rate != null ? `${formatUsd(rate, stopped ? 6 : 4)} / hour ${stopped ? "stopped" : status === "STOPPING" ? "until shutdown" : running ? "running" : "under current terms"}`
              : terminal ? "Rental ended" : starting ? "Compute starts at Ready" : "Recorded usage · updating"}
            icon={<Activity size={17} />}
          />
        </div>

        {instance.workspace && <Card className="workspace-card">
          <div className="card-heading">
            <div>
              <h2>Browser workspace</h2>
            </div>
            <Badge tone={available ? "green" : "neutral"}>
              {available ? "AVAILABLE" : status}
            </Badge>
          </div>
          <div className="workspace-actions">
            {instance.workspace.supported_tools.application &&
              instance.workspace.application && (
                <button
                  type="button"
                  className="workspace-action workspace-action-primary"
                  disabled={!canOpen(instance, "application") || unavailable}
                  onClick={() => openWorkspace("application")}
                >
                  <AppWindow size={20} />
                  <span>
                    <strong>
                      {workspaceBusy === "application"
                        ? "Opening…"
                        : launchLabel(instance)}
                    </strong>
                    <small>
                      {busyAction ? "Updating workspace…" : label}
                    </small>
                  </span>
                  <ExternalLink size={15} />
                </button>
              )}
            {instance.workspace.supported_tools.terminal && (
              <div className="workspace-action-stack">
                <button
                  type="button"
                  className="workspace-action"
                  disabled={!canOpen(instance, "terminal") || unavailable}
                  onClick={() => void openInlineWorkspace("terminal")}
                >
                  <SquareTerminal size={20} />
                  <span>
                    <strong>
                      {workspaceBusy === "terminal"
                        ? "Opening…"
                        : "Open Terminal"}
                    </strong>
                    <small>{canOpen(instance, "terminal") ? "Docked in this instance" : "Unavailable"}</small>
                  </span>
                  <Maximize2 size={15} />
                </button>
                <button
                  type="button"
                  className="workspace-action-secondary"
                  disabled={!canOpen(instance, "terminal") || unavailable}
                  onClick={() => openWorkspace("terminal")}
                >
                  <ExternalLink size={13} /> Open in a separate window
                </button>
              </div>
            )}
            {instance.workspace.supported_tools.files && (
              <div className="workspace-action-stack">
                <button
                  type="button"
                  className="workspace-action"
                  disabled={!canOpen(instance, "files") || unavailable}
                  onClick={() => void openInlineWorkspace("files")}
                >
                  <FolderOpen size={20} />
                  <span>
                    <strong>
                      {workspaceBusy === "files"
                        ? "Opening…"
                        : stopped
                          ? "Open File Manager"
                          : "File Manager"}
                    </strong>
                    <small>{!canOpen(instance, "files") ? "Unavailable" : stopped ? "Files retained · no GPU required" : "Integrated side panel"}</small>
                  </span>
                  <Maximize2 size={15} />
                </button>
                <button
                  type="button"
                  className="workspace-action-secondary"
                  disabled={!canOpen(instance, "files") || unavailable}
                  onClick={() => openWorkspace("files")}
                >
                  <ExternalLink size={13} /> Open in a separate window
                </button>
              </div>
            )}
            {instance.workspace.supported_tools.jupyter && (
              <button
                type="button"
                className="workspace-action"
                disabled={!canOpen(instance, "jupyter") || unavailable}
                onClick={() => openWorkspace("jupyter")}
              >
                <FileTerminal size={20} />
                <span>
                  <strong>
                    {workspaceBusy === "jupyter"
                      ? (jupyterOpened ? "Reconnecting…" : "Preparing…")
                      : "Open JupyterLab"}
                  </strong>
                  <small>{canOpen(instance, "jupyter") ? "Ready · separate origin" : running ? "Unavailable" : label}</small>
                </span>
                <ExternalLink size={15} />
              </button>
            )}
            {(sshConnection || publicSshEnabled) && (
              <button
                type="button"
                className="workspace-action"
                disabled={!running || unavailable} onClick={showSshConnection}
              >
                <KeyRound size={20} />
                <span>
                  <strong>Connect via SSH</strong>
                  <small>
                    {sshConnection
                      ? "Public Internet · SSH public key"
                      : "Optional · add a public key"}
                  </small>
                </span>
                <ExternalLink size={15} />
              </button>
            )}
          </div>
          {!available && !terminal && !transition && instance.workspace.reason && (
            <Notice tone="info">{instance.workspace.reason}</Notice>
          )}
          {available &&
            !instance.workspace.personal_ssh_available && (
              <p className="workspace-note">
                Browser tools work without SSH. <Link to="/dashboard/ssh-keys">Set up optional SSH access</Link>
              </p>
            )}
          {running && <p className="workspace-note">{instance.workspace.closing_note}</p>}
        </Card>}

        <Tabs
          tabs={[
            { id: "overview", label: "Overview" },
            { id: "monitoring", label: "Monitoring" },
            ...(instance.inference_api_supported ? [{ id: "api", label: "API Access" }] : []),
            { id: "events", label: "Events", count: instance.events.length },
            { id: "logs", label: "Logs" }
          ]}
          active={tab}
          onChange={setTab}
        />

        {tab === "api" && instance.inference_api_supported && (
          <InferenceAccessPanel key={deploymentId} deploymentId={deploymentId} status={instance.status} />
        )}

        {(tab === "overview" || (tab === "api" && !instance.inference_api_supported)) && (
          <div className="instance-grid">
            <div className="instance-column">
              <Card>
                <div className="card-heading">
                  <div>
                    <h2>Lifecycle</h2>
                    <p>Live update from confirmed provisioning and lifecycle events.</p>
                  </div>
                </div>
                <ol className="progress-list">
                  {steps.map((step) => (
                    <li key={step.id} className={step.state}>
                      <span className="progress-marker">
                        {step.state === "complete" ? <Check size={14} /> : null}
                      </span>
                      <div>
                        <strong>{step.label}</strong>
                        <small>{step.state}</small>
                      </div>
                    </li>
                  ))}
                </ol>
                {running && instance.infrastructure_events &&
                  instance.infrastructure_events.length > 0 && (
                    <div className="actual-events">
                    <h3>Provisioning confirmations</h3>
                      {instance.infrastructure_events.map((event, index) => (
                        <div key={`${event.kind}-${index}`}>
                          <span>{event.kind.replaceAll("_", " ")}</span>
                          <small><LocalTime value={event.created_at}/></small>
                        </div>
                      ))}
                    </div>
                  )}
              </Card>
              {running && (publicSshEnabled || sshConnection) && (
                <Card className="ssh-card">
                  <div className="card-heading">
                    <div>
                      <h2>Connect to this instance</h2>
                      <p>
                        Browser Terminal, File Manager, and supported apps work
                        without an SSH key. Conventional SSH connects through
                        the public Coresome ingress directly to this isolated
                        workload.
                      </p>
                    </div>
                    <Badge tone={sshConnection ? "green" : "amber"}>
                      {sshConnection
                        ? sshConnection.publicly_exposed
                          ? "Public SSH"
                          : "Private route"
                        : "Optional SSH setup"}
                    </Badge>
                  </div>
                  {!sshConnection && publicSsh ? (
                    <Notice tone="info" title="Add a public key to use SSH">
                      <p>{publicSsh.reason}</p>
                      <LinkButton to="/dashboard/ssh-keys" size="sm">
                        Open SSH Keys
                      </LinkButton>
                    </Notice>
                  ) : sshConnection ? (
                    <>
                      <ConnectionRow
                        label="SSH command"
                        value={sshConnection.command}
                        onCopy={setCopied}
                        copied={copied}
                      />
                      <ConnectionRow
                        label="SCP example"
                        value={sshConnection.scp_example}
                        onCopy={setCopied}
                        copied={copied}
                      />
                      <ConnectionRow
                        label="SFTP"
                        value={sshConnection.sftp_command}
                        onCopy={setCopied}
                        copied={copied}
                      />
                      {sshConnection.vs_code_config && (
                        <ConnectionRow
                          label="VS Code"
                          value={sshConnection.vs_code_config}
                          onCopy={setCopied}
                          copied={copied}
                          multiline
                        />
                      )}
                      <Notice tone="info" title="Verify the SSH host identity">
                        <p>
                          Coresome ingress {sshConnection.host_key_algorithm}
                          {" "}host key fingerprint:
                        </p>
                        <ConnectionRow
                          label="Host key"
                          value={
                            sshConnection.host_key_fingerprint ??
                            "Fingerprint is still being confirmed."
                          }
                          onCopy={setCopied}
                          copied={copied}
                        />
                        {sshConnection.workload_host_key_fingerprint &&
                          sshConnection.publicly_exposed && (
                            <ConnectionRow
                              label="Workload key"
                              value={sshConnection.workload_host_key_fingerprint}
                              onCopy={setCopied}
                              copied={copied}
                            />
                          )}
                        <small>{sshConnection.host_key_verification}</small>
                      </Notice>
                      {sshConnection.publicly_exposed && (
                        <div className="ssh-quickstart">
                          <h3>First connection</h3>
                          <ol>
                            <li>
                              Create a local key on macOS, Linux, or Windows
                              PowerShell:{" "}
                              <code>{sshConnection.key_setup_command}</code>
                            </li>
                            <li>
                              Copy the <code>.pub</code> file into{" "}
                              <Link to="/dashboard/ssh-keys">SSH Keys</Link>.
                              The private key stays on your computer.
                            </li>
                            <li>
                              Run the SSH command above, confirm the displayed
                              host-key fingerprint matches this page, then open{" "}
                              <code>/workspace</code>.
                            </li>
                          </ol>
                          <p>
                            Any active public key on your account can connect
                            to this route. A key added later works without
                            recreating the instance. Revoking it closes new and
                            active public SSH access.
                          </p>
                        </div>
                      )}
                    </>
                  ) : null}
                </Card>
              )}
              <Card className="configuration-card">
                <h2>Configuration</h2>
                <dl className="detail-grid">
                  <div>
                    <dt>Environment</dt>
                    <dd>{workloadName(instance)}<details><summary>Technical IDs</summary>{instance.template_id} · {instance.id}</details></dd>
                  </div>
                  <div><dt>GPU configuration</dt><dd>{gpuAllocation}</dd></div>
                  <div>
                    <dt>Quoted running rate</dt>
                    <dd>{formatUsd(instance.pricing.totals.per_hour_usd, 4)} / hour</dd>
                  </div>
                  <div><dt>Location</dt><dd>{instance.location}</dd></div>
                  <div><dt>Storage</dt><dd>Encrypted local SSD. Files in /workspace survive Stop and Start within the retention period. Termination deletes them. Keep a separate backup.</dd></div>
                  <div><dt>Created</dt><dd><LocalTime value={instance.created_at}/></dd></div>
                  <div><dt>{running ? "Ready since" : "Last ready"}</dt><dd><LocalTime value={instance.ready_at}/></dd></div>
                  <div><dt>VRAM model</dt><dd>{instance.gpu.aggregate_vram_note}</dd></div>
                </dl>
              </Card>
            </div>
            <aside className="instance-column">
              <Card className="instance-live-card">
                <div className="card-heading">
                  <div>
                    <h2>Live snapshot</h2>
                    {running ? <p>
                      Refreshes every {metrics.data?.refresh_after_s ?? 15}s ·
                      sampled <LocalTime value={metrics.data?.sampled_at ?? null}/>
                    </p> : <p>Live monitoring is unavailable while the workspace is offline.</p>}
                  </div>
                  <Badge
                    tone={
                      running && telemetryFresh
                        ? "green"
                        : running
                          ? "amber"
                          : "neutral"
                    }
                  >
                    {running
                      ? telemetryFresh
                        ? "LIVE"
                        : last ? "STALE" : "WAITING"
                      : status}
                  </Badge>
                </div>
                {metrics.loading && !metrics.data && <LoadingBlock />}
                {metrics.error && !metrics.data && (
                  <EmptyTelemetry />
                )}
                {metrics.data && (
                  <>
                    {!gpuReadings.length && <p role="status">Waiting for verified GPU samples from this Ready interval.</p>}
                    <div className="live-gpu-grid">
                      {gpuReadings.map((gpu, index) => (
                        <div key={index} className="live-gpu">
                          <span>GPU {index + 1}</span>
                          <strong>
                            {gpu.utilization_status !== "measured" || gpu.utilization_percent === null
                              ? "Unavailable"
                              : `${gpu.utilization_percent.toFixed(1)}%`}
                          </strong>
                          <small>
                            {gpu.utilization_status === "unreliable"
                              ? "driver reading rejected"
                              : "utilization"}
                          </small>
                          <div>
                            <span>{gpu.temperature_c ?? "—"}°C</span>
                            <span>{gpu.power_draw_w?.toFixed(0) ?? "—"} W</span>
                            <span>
                              {gpu.vram_used_mb !== null
                                ? `${(gpu.vram_used_mb / 1024).toFixed(1)} / ${(gpu.vram_total_mb / 1024).toFixed(1)} GiB`
                                : "VRAM pending"}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                    <dl className="live-resource-list">
                      <div>
                        <dt><Cpu size={15} /> CPU</dt>
                        <dd>
                          {latest?.cpu_percent?.toFixed(1) ?? "—"}% of{" "}
                          {latest?.cpu_vcpus_entitled ?? instance.resources.vcpus} vCPU
                        </dd>
                      </div>
                      <div>
                        <dt><MemoryStick size={15} /> System RAM</dt>
                        <dd>
                          {latest?.memory_mb == null ? "—" : (latest.memory_mb / 1024).toFixed(2)} /{" "}
                          {latest
                            ? Math.round(latest.memory_limit_mb / 1024)
                            : Math.round(instance.resources.memory_mb / 1024)}{" "}
                          GiB
                        </dd>
                      </div>
                      <div>
                        <dt><HardDrive size={15} /> SSD</dt>
                        <dd>
                          {formatBytes(latest?.storage_used_bytes)} /{" "}
                          {formatBytes(
                            latest?.storage_limit_bytes ??
                              instance.resources.storage_gb * 1024 ** 3
                          )}
                        </dd>
                      </div>
                      <div><dt><Wifi size={15} /> Network</dt><dd>↓ {latest?.download_mbps ?? "—"} Mb/s · ↑ {latest?.upload_mbps ?? "—"} Mb/s</dd></div>
                    </dl>
                    {latest?.network_rate_reason && (
                      <small>{latest.network_rate_reason}</small>
                    )}
                  </>
                )}
              </Card>
              <Card>
                <div className="card-heading">
                  <div>
                    <h2>Running price snapshot</h2>
                    <p>
                      Pricing version {instance.pricing.pricing_version} ·
                      quote {instance.pricing.quote_id.slice(0, 10)}
                    </p>
                  </div>
                  <Badge tone="green">Commercial rate</Badge>
                </div>
                <div className="instance-price-totals">
                  <div><span>Per minute</span><strong>{formatUsd(instance.pricing.totals.per_minute_usd, 5)}</strong></div>
                  <div><span>Per hour</span><strong>{formatUsd(instance.pricing.totals.per_hour_usd, 4)}</strong></div>
                  <div><span>24 hours</span><strong>{formatUsd(instance.pricing.totals.per_24h_usd, 2)}</strong></div>
                  <div><span>30 days</span><strong>{formatUsd(instance.pricing.totals.per_30d_usd, 2)}</strong></div>
                </div>
                <div className="instance-price-lines">
                  {instance.pricing.components.map((component) => (
                    <div key={component.id}>
                      <span>{component.label}</span>
                      <small>
                        {component.included
                          ? "Included"
                          : `${formatUsd(component.unit_rate_usd, 4)} / ${component.rate_unit}`}
                      </small>
                      <strong>{formatUsd(component.cost_per_hour_usd, 4)}/hr</strong>
                    </div>
                  ))}
                </div>
                <div className="cost-row">
                  <span>Accumulated estimate</span>
                  <strong>{formatUsd(instance.estimated_cost_usd, 4)}</strong>
                </div>
                {!instance.pricing.legacy_snapshot && (
                  <div className="cost-row">
                    <span>{instance.pricing.engine_version >= 6 ? "Ongoing charge when stopped" : "Stopped rate under accepted quote"}</span>
                    <strong>
                      {formatUsd(instance.pricing.stopped_totals.per_hour_usd, 4)}/hr
                    </strong>
                  </div>
                )}
                {!terminal && <p className="summary-note">
                  {instance.stopped_resource_policy}
                </p>}
              </Card>
            </aside>
          </div>
        )}
        {tab === "monitoring" && (
          <div className="monitoring-panel">
            {!metrics.data && metrics.loading && <LoadingBlock label="Checking measurements" />}
            {!running && <p>Live monitoring requires a running instance.</p>}
            {metrics.data && (
              <>
                <p className="rate">{points.length ? `${formatDate(points[0].collected_at)} – ${formatDate(points[points.length-1].collected_at)} UTC · ${points.length} samples` : "Waiting for telemetry"} · CPU relative to {instance.resources.vcpus} vCPU · SSD {formatBytes(latest?.storage_used_bytes)} / {formatBytes(latest?.storage_limit_bytes)}{!telemetryFresh && " · No fresh sample"}</p>
                <div className="chart-grid">
                  <Card>
                    <SimpleLineChart
                      values={points.map((point) => point.cpu_percent)}
                      label="CPU utilization"
                      suffix="%"
                    />
                  </Card>
                  <Card>
                    <SimpleLineChart
                      values={points.map((point) => point.memory_mb)}
                      label="Memory use"
                      color="amber"
                      suffix=" MiB"
                    />
                  </Card>
                  <Card><SimpleLineChart label="SSD use" suffix=" GiB"
                    values={points.map(p => p.storage_used_bytes == null ? null : p.storage_used_bytes / 1024 ** 3)} /></Card>
                  <Card>
                    <SimpleLineChart
                      values={points.map((point) => point.download_mbps)}
                      label="Download"
                      color="green"
                      suffix=" Mb/s"
                    />
                  </Card>
                  <Card>
                    <SimpleLineChart
                      values={points.map((point) => point.upload_mbps)}
                      label="Upload"
                      suffix=" Mb/s"
                    />
                  </Card>
                </div>
                {!gpuReadings.length && <p>GPU samples are unavailable or no longer current.</p>}
                <div className="gpu-monitor-grid">
                  {gpuReadings.map((gpu, index) => (
                    <Card key={index} className="gpu-monitor-card">
                      <div className="card-heading">
                        <div>
                          <p className="eyebrow">Allocated GPU {index + 1}</p>
                          <h2>{gpu.model.replace("NVIDIA GeForce ", "")}</h2>
                        </div>
                        <Badge tone={gpu.utilization_percent && gpu.utilization_percent > 0 ? "blue" : "neutral"}>
                          {gpu.state}
                        </Badge>
                      </div>
                      <div className="gpu-metrics-grid">
                        <div>
                          <span>Utilization</span>
                          <strong>
                            {gpu.utilization_status !== "measured" || gpu.utilization_percent === null
                              ? "Unavailable"
                              : `${gpu.utilization_percent.toFixed(1)}%`}
                          </strong>
                        </div>
                        <div>
                          <span>VRAM used</span>
                          <strong>
                            {gpu.vram_used_mb !== null
                              ? `${gpu.vram_used_mb} / ${gpu.vram_total_mb} MiB`
                              : "—"}
                          </strong>
                        </div>
                        {gpu.utilization_status === "measured" && gpu.utilization_percent != null &&
                          <meter min={0} max={100} value={gpu.utilization_percent} aria-label="GPU utilization"/>}
                        {gpu.vram_used_mb != null && gpu.vram_total_mb > 0 &&
                          <meter min={0} max={gpu.vram_total_mb} value={gpu.vram_used_mb} aria-label="VRAM use"/>}
                        <div><span>Temperature</span><strong>{gpu.temperature_c ?? "—"}°C</strong></div>
                        <div><span>Power</span><strong>{gpu.power_draw_w?.toFixed(0) ?? "—"} W</strong></div>
                      </div>
                      {gpu.utilization_status === "unreliable" && (
                        <Notice tone="warning" title="GPU utilization unavailable">
                          {gpu.utilization_reason}. The driver reported{" "}
                          {gpu.utilization_reported_percent?.toFixed(1) ?? "—"}%,
                          but that value is not shown as live load.
                        </Notice>
                      )}
                      <small>
                        Sampled <LocalTime value={gpu.collected_at}/>
                        {gpu.age_seconds !== null
                          ? ` · ${gpu.age_seconds.toFixed(0)}s ago`
                          : ""}
                        {gpu.performance_state
                          ? ` · ${gpu.performance_state}`
                          : ""}
                        {gpu.compute_process_count !== null
                          ? ` · ${gpu.compute_process_count} compute process${gpu.compute_process_count === 1 ? "" : "es"}`
                          : ""}
                      </small>
                    </Card>
                  ))}
                </div>
                <Notice tone="info">
                  Telemetry is scoped to this instance's allocated GPU UUIDs and
                  container metrics. Host-level statistics for unrelated workloads
                  are never returned.
                </Notice>
              </>
            )}
            {metrics.error && (
              <ErrorState title={apiErrorTitle(metrics.error, "Metrics unavailable")} message={metrics.error.message} retry={metrics.reload} />
            )}
          </div>
        )}
        {tab === "events" && (
          <Card className="event-timeline">
            <h2>Recent lifecycle events</h2>
            {instance.events.length === 0 && (
              <p>No commercial application events have been recorded yet.</p>
            )}
            {instance.events.map((event) => (
              <div key={event.id} className="timeline-row">
                <span className="timeline-dot" />
                <div>
                  <strong>{event.message}</strong>
                  <small>{event.kind} · <LocalTime value={event.created_at}/></small>
                </div>
              </div>
            ))}
          </Card>
        )}
        {tab === "logs" && (
          <Card className="logs-card">
            <div className="card-heading">
              <div>
                <h2>Recent logs</h2>
                <p>Redacted by the control plane and limited to 200 recent lines.</p>
              </div>
              <Button variant="secondary" onClick={loadLogs} disabled={logsLoading}>
                <FileTerminal size={16} /> {logsLoading ? "Fetching…" : "Load logs"}
              </Button>
            </div>
            {logs ? (
              <pre className="log-output">{logs}</pre>
            ) : (
              <div className="state-block">
                <SquareTerminal size={26} />
                <h3>Logs are fetched on demand</h3>
                <p>This avoids unnecessary host-agent polling.</p>
              </div>
            )}
          </Card>
        )}
      </div>
      <Modal
        open={stopOpen && running}
        title="Stop instance and keep files?"
        description={workloadName(instance) + " · " + instance.stopped_resource_policy}
        onClose={() => setStopOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setStopOpen(false)}>
              Cancel
            </Button>
            <Button
              disabled={Boolean(busyAction)}
              onClick={() => {
                setStopOpen(false);
                void action("stop");
              }}
            >
              <CircleStop size={16} />
              {busyAction === "stop" ? "Stopping…" : "Stop and keep files"}
            </Button>
          </>
        }
      >
        <div className="stop-confirmation-summary">
          <div><span>Running cost</span><strong>{formatUsd(instance.pricing.totals.per_hour_usd, 4)}/hour</strong></div>
          <div><span>Storage retained</span><strong>{instance.resources.storage_gb} GiB</strong></div>
          <div><span>Stopped cost</span><strong>{formatUsd(instance.pricing.stopped_totals.per_hour_usd, 6)}/hour</strong></div>
          <div><span>Estimated stopped cost</span><strong>{formatUsd(instance.pricing.stopped_totals.per_30d_usd, 2)} / 30 days</strong></div>
        </div>
        {instance.pricing.policy?.gpu_rental_charged_while_stopped === false && instance.workspace?.supported_tools.files && <Notice tone="info" title="Your files stay available">
          You can browse, upload and download files without restarting the GPU.
          Restarting compute depends on a compatible GPU on the host where your
          files are stored.
        </Notice>}
        <Notice tone="warning" title="Running processes will stop">
          GPU memory, system RAM, running jobs, terminals and unsaved in-memory
          state are not preserved. Files stored in the documented encrypted
          workspace remain.
        </Notice>
      </Modal>

      {terminalPanel && (
        <section
          ref={terminalDockRef}
          className={`instance-terminal-dock ${terminalPanel.minimized ? "minimized" : ""} ${terminalPanel.expanded ? "expanded" : ""}`}
          aria-label="Integrated web terminal"
        >
          <div
            className="panel-resize-handle horizontal"
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize terminal panel"
            onPointerDown={(event) => beginPanelResize("terminal", event)}
          />
          <header className="embedded-panel-header">
            <div><SquareTerminal size={16} /><strong>Web Terminal</strong><span>Connected inside this instance</span></div>
            <div>
              <button type="button" onClick={() => setTerminalPanel((current) => current ? { ...current, minimized: !current.minimized } : current)}>{terminalPanel.minimized ? "Restore" : "Minimize"}</button>
              <button type="button" onClick={() => setTerminalPanel((current) => current ? { ...current, expanded: !current.expanded, minimized: false } : current)}>{terminalPanel.expanded ? "Dock" : "Expand"}</button>
              <button type="button" onClick={() => void fullscreenPanel("terminal")} aria-label="Fullscreen terminal"><Maximize2 size={14} /></button>
              <button type="button" onClick={() => openWorkspace("terminal")}>Open separately</button>
              <button type="button" aria-label="Close terminal panel" onClick={() => closeEmbedded("terminal")}><X size={15} /></button>
            </div>
          </header>
          <div className="embedded-panel-body">
            {terminalPanel.loading && <div className="embedded-panel-loading">Authorizing secure terminal session…</div>}
            <iframe
              key={terminalPanel.url}
              name={`coresome-dock-terminal-${deploymentId}`}
              title="Web Terminal"
              src={terminalPanel.url}
              referrerPolicy="no-referrer"
              allow="clipboard-read; clipboard-write; fullscreen"
              onLoad={() => setTerminalPanel((current) => current ? { ...current, loading: false } : current)}
            />
          </div>
        </section>
      )}

      {filesPanel && (
        <aside
          ref={filesDockRef}
          className={`instance-files-panel ${filesPanel.expanded ? "expanded" : ""}`}
          aria-label="Integrated file manager"
        >
          <div
            className="panel-resize-handle vertical"
            role="separator"
            aria-orientation="vertical"
            aria-label="Resize file manager panel"
            onPointerDown={(event) => beginPanelResize("files", event)}
          />
          <header className="embedded-panel-header">
            <div><FolderOpen size={16} /><strong>File Manager</strong><span>{stopped ? "Files retained — GPU released" : "Encrypted workspace"}</span></div>
            <div>
              <button type="button" onClick={() => setFilesPanel((current) => current ? { ...current, expanded: !current.expanded } : current)}>{filesPanel.expanded ? "Dock" : "Expand"}</button>
              <button type="button" onClick={() => void fullscreenPanel("files")} aria-label="Fullscreen file manager"><Maximize2 size={14} /></button>
              <button type="button" onClick={() => openWorkspace("files")}>Open separately</button>
              <button type="button" aria-label="Close file manager panel" onClick={() => closeEmbedded("files")}><X size={15} /></button>
            </div>
          </header>
          <div className="embedded-panel-body">
            {filesPanel.loading && <div className="embedded-panel-loading">Authorizing encrypted file access…</div>}
            <iframe
              key={filesPanel.url}
              name={`coresome-dock-files-${deploymentId}`}
              title="File Manager"
              src={filesPanel.url}
              referrerPolicy="no-referrer"
              allow="clipboard-read; clipboard-write; fullscreen"
              onLoad={() => setFilesPanel((current) => current ? { ...current, loading: false } : current)}
            />
          </div>
        </aside>
      )}

      <Modal
        open={terminateOpen && canTerminate}
        title="Permanently terminate this instance?"
        description={workloadName(instance) + " · This operation cannot be undone."}
        onClose={() => setTerminateOpen(false)}
        footer={
          <>
            <Button variant="secondary" onClick={() => setTerminateOpen(false)}>
              Keep instance
            </Button>
            <Button
              variant="danger"
              disabled={
                !acknowledge ||
                terminateConfirm !== instance.name ||
                busyAction === "terminate"
              }
              onClick={() => void action("terminate")}
            >
              <Power size={16} />
              {busyAction === "terminate" ? "Terminating…" : "Terminate permanently"}
            </Button>
          </>
        }
      >
        <Notice tone="danger" title="All instance data will be destroyed">
          Coresome will stop the workload, unmount its encrypted local volume,
          destroy the key, remove the backing file, release every resource, and
          restore mining on eligible released GPUs.
        </Notice>
        <label className="confirm-check">
          <input
            type="checkbox"
            checked={acknowledge}
            onChange={(event) => setAcknowledge(event.target.checked)}
          />
          I understand that all files in /workspace will be permanently deleted.
        </label>
        <div className="field">
          <label htmlFor="terminate-name">
            Type <code>{instance.name}</code> to confirm
          </label>
          <input
            id="terminate-name"
            value={terminateConfirm}
            onChange={(event) => setTerminateConfirm(event.target.value)}
            autoComplete="off"
            data-autofocus
          />
        </div>
      </Modal>
    </main>
  );
}

function ConnectionRow({
  label,
  value,
  copied,
  onCopy,
  multiline = false
}: {
  label: string;
  value: string;
  copied: string;
  onCopy: (value: string) => void;
  multiline?: boolean;
}) {
  return (
    <div className={`connection-row${multiline ? " multiline" : ""}`}>
      <span>{label}</span>
      <code>{value}</code>
      <Button
        size="sm"
        variant="quiet"
        onClick={async () => {
          await navigator.clipboard.writeText(value);
          onCopy(label);
          window.setTimeout(() => onCopy(""), 1400);
        }}
      >
        <Copy size={14} /> {copied === label ? "Copied" : "Copy"}
      </Button>
    </div>
  );
}

function EmptyTelemetry() {
  return (
    <div className="state-block compact">
      <Activity size={24} />
      <h3>Telemetry is not available yet</h3>
      <p>Metrics begin when the container is running and the agent reports.</p>
    </div>
  );
}
