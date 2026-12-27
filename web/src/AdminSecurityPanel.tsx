import React, { useEffect, useMemo, useState } from "react";
import qrcode from "qrcode-generator";
import {
  BellRing,
  CheckCircle2,
  Clock3,
  Copy,
  KeyRound,
  Mail,
  RefreshCw,
  Save,
  Send,
  ShieldCheck,
  Smartphone,
  Trash2
} from "lucide-react";
import { api, ApiError, apiErrorTitle, formatDate } from "./api";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  Field,
  LoadingBlock,
  Modal,
  Notice
} from "./components";
import { useApi } from "./hooks";
import { FounderNotificationsPanel } from "./FounderNotificationsPanel";


type CategorySetting = {
  enabled: boolean;
  severity: "info" | "warning" | "error" | "critical";
  min_duration_s: number;
};

type MaintenanceWindow = {
  start: string;
  end: string;
  categories: string[];
  subjects: string[];
  reason: string;
};

type NotificationSettings = {
  version: number;
  enabled: boolean;
  recipient: string;
  minimum_severity: CategorySetting["severity"];
  grouping_window_s: number;
  reminder_interval_s: number;
  admin_url: string;
  thresholds: {
    gpu_temperature_c: number;
    storage_free_bytes: number;
    api_error_rate_percent: number;
    api_latency_ms: number;
    workload_failure_rate_percent: number;
  };
  categories: Record<string, CategorySetting>;
  maintenance_windows: MaintenanceWindow[];
};

type NotificationPayload = {
  settings: NotificationSettings;
  recipient: string;
  recipient_fixed: boolean;
  category_definitions: Record<
    string,
    {
      group: string;
      label: string;
      default_severity: CategorySetting["severity"];
      default_min_duration_s: number;
      action: string;
    }
  >;
  delivery: {
    operational: boolean;
    status: string;
    configured: boolean | null;
    credentials_pending: boolean | null;
    ready: boolean;
    note?: string;
    smtp_security?: string | null;
    sender_address?: string | null;
    last_attempt_at?: string | null;
    last_success_at?: string | null;
    last_error?: string | null;
    pending_queue?: number | null;
    failed_24h?: number | null;
  };
  control: {
    available: boolean;
    error: string | null;
    synced: boolean;
    sync_error: string | null;
    settings_version: number;
    synced_version: number;
  };
  monitor: {
    host_id: string;
    generated_at: string;
    checks: Record<string, Record<string, unknown>>;
    failures: string[];
    fleet_observations: number;
  } | null;
  alert_state: {
    active_incidents?: Array<Record<string, unknown>>;
    outbox?: Array<Record<string, unknown>>;
    history?: Array<Record<string, unknown>>;
  } | null;
  test_requests: Array<{
    id: string;
    status: string;
    requested_by: string;
    requested_at: string;
    processed_at: string | null;
    result: Record<string, unknown>;
  }>;
  updated_at: string;
};

type EmailIdentityStatus = {
  address: string;
  remote_manager?: string;
  smtp_configured: boolean;
  smtp_error: string | null;
  smtp_host: string;
  smtp_port: number;
  smtp_security: string;
  imap_required: boolean;
  imap_configured: boolean | null;
  imap_error: string | null;
  smtp_status: string;
  imap_status: string;
  smtp_last_checked_at: number | string | null;
  smtp_last_success_at: number | string | null;
  smtp_last_error: string | null;
  imap_last_checked_at: number | string | null;
  imap_last_success_at: number | string | null;
  imap_last_error: string | null;
  last_test_at: number | string | null;
  last_test_status: string | null;
  last_test_error: string | null;
};

type EmailIntegrationStatus = {
  enabled: boolean;
  provider: string;
  configured: boolean;
  credentials_pending: boolean;
  identities: Record<string, EmailIdentityStatus>;
  outbox: {
    transactional: Record<string, number>;
    billing: Record<string, number>;
  };
  failed_messages: Array<{
    id: string;
    source: "transactional" | "billing" | string;
    identity: string;
    template: string;
    subject?: string;
    status: string;
    attempt_count: number;
    error: string | null;
    updated_at: number | string | null;
    recipient: string | null;
  }>;
  events: Array<{
    id: string;
    identity: string;
    direction: string;
    event_type: string;
    status: string;
    message_id: string | null;
    detail: Record<string, unknown>;
    created_at: string | number | null;
  }>;
  mailboxes: Record<
    string,
    {
      identity: string;
      uidvalidity: string | null;
      last_uid: number;
      last_success_at: number | string | null;
      last_error: string | null;
      updated_at: number | string | null;
    }
  >;
  test_recipient: string;
  last_success_at: number | string | null;
};

type MfaStatus = {
  email: string;
  enabled: boolean;
  enrolled_at: string | null;
  enrollment_pending: boolean;
  recovery_codes_remaining: number;
};

type MfaSetup = {
  email: string;
  secret: string;
  provisioning_uri: string;
  expires_at: string;
  mfa_currently_enabled: boolean;
};


function cloneSettings(value: NotificationSettings): NotificationSettings {
  return JSON.parse(JSON.stringify(value)) as NotificationSettings;
}

async function copyText(value: string): Promise<void> {
  try {
    if (navigator.clipboard) {
      await navigator.clipboard.writeText(value);
      return;
    }
  } catch {
    // Fall through to the local textarea path on a private non-HTTPS origin.
  }
  const area = document.createElement("textarea");
  area.value = value;
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  document.execCommand("copy");
  area.remove();
}

function localQrDataUrl(value: string): string {
  const qr = qrcode(0, "M");
  qr.addData(value, "Byte");
  qr.make();
  return qr.createDataURL(6, 4);
}

const IDENTITY_ORDER = ["alerts", "billing", "noreply", "support", "contact"];

function emailStatusTone(value: string): "green" | "amber" | "red" | "blue" {
  if (value === "READY" || value === "CONNECTED") return "green";
  if (value === "FAILED" || value === "INVALID_CONFIGURATION") return "red";
  if (value === "CONFIGURED" || value === "AUTHENTICATED") return "blue";
  return "amber";
}

function EmailHealthPanel() {
  const status = useApi<EmailIntegrationStatus>("/api/v1/admin/email/status");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function runAction(
    path: string,
    body: Record<string, unknown>,
    label: string,
    success: string,
  ) {
    setBusy(label);
    setError("");
    setNotice("");
    try {
      const result = await api<Record<string, unknown>>(path, { method: "POST", body });
      if (Array.isArray(result.results)) {
        const results = result.results as Array<Record<string, unknown>>;
        setNotice(
          results
            .map((item) => `${String(item.identity ?? "test")}: ${String(item.status ?? item.imap_status ?? "checked")}`)
            .join(" · ") || success,
        );
      } else {
        setNotice(success);
      }
      status.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Email action could not be completed.");
    } finally {
      setBusy("");
    }
  }

  async function retryMessage(item: EmailIntegrationStatus["failed_messages"][number]) {
    setBusy(`retry:${item.id}`);
    setError("");
    setNotice("");
    try {
      const result = await api<{ retried: boolean }>("/api/v1/admin/email/outbox/retry", {
        method: "POST",
        body: { source: item.source, id: item.id },
      });
      setNotice(result.retried ? "Message queued for retry." : "Message was no longer eligible for retry.");
      status.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The message could not be retried.");
    } finally {
      setBusy("");
    }
  }

  const data = status.data;
  const deliveryFailed = Boolean(
    data && (
      data.failed_messages.some((item) => item.status === "FAILED") ||
      Object.values(data.identities).some((row) => row.last_test_status === "FAILED")
    )
  );
  const outbox = (counts: Record<string, number>) =>
    Object.entries(counts)
      .map(([key, value]) => `${key.replaceAll("_", " ").toLowerCase()} ${value}`)
      .join(" · ") || "empty";

  return (
    <Card className="email-health-panel">
      <div className="card-heading">
        <div>
          <h2><Mail size={17} /> Purelymail identity health</h2>
          <p>
            Five dedicated identities use SMTP over implicit TLS on port 465.
            support@ and contact@ also use IMAP over TLS on port 993. Secrets
            are loaded from protected server-side files and are never shown.
          </p>
        </div>
        {data && (
          <Badge tone={deliveryFailed ? "red" : data.configured && data.enabled ? "green" : "amber"}>
            {deliveryFailed
              ? "delivery failing"
              : data.enabled
                ? data.configured
                  ? "active"
                  : "credentials pending"
                : "delivery disabled"}
          </Badge>
        )}
      </div>
      {error && <Notice tone="danger" title="Email action failed">{error}</Notice>}
      {notice && <Notice tone="success" title="Email status">{notice}</Notice>}
      {status.error && (
        <ErrorState
          title={apiErrorTitle(status.error, "Email health unavailable")}
          message={status.error.message}
          retry={status.reload}
        />
      )}
      {data && (
        <>
          <div className="security-actions">
            <Button
              variant="secondary"
              disabled={Boolean(busy)}
              onClick={() => void runAction("/api/v1/admin/email/probe", { identity: "all" }, "probe", "SMTP and IMAP credentials verified.")}
            >
              <ShieldCheck size={15} /> {busy === "probe" ? "Verifying…" : "Verify credentials"}
            </Button>
            <Button
              variant="secondary"
              disabled={Boolean(busy)}
              onClick={() => void runAction("/api/v1/admin/email/test", { identity: "all" }, "test", "Controlled test messages sent.")}
            >
              <Send size={15} /> {busy === "test" ? "Sending…" : "Test commercial identities"}
            </Button>
            <Button
              variant="secondary"
              disabled={Boolean(busy)}
              onClick={() => void runAction("/api/v1/admin/email/sync", {}, "sync", "support@ and contact@ IMAP mailboxes synchronized.")}
            >
              <RefreshCw size={15} /> {busy === "sync" ? "Syncing…" : "Sync IMAP"}
            </Button>
            <Button variant="quiet" onClick={status.reload} disabled={status.loading}>
              Refresh status
            </Button>
          </div>
          <Notice tone="info" title="Controlled test recipient">
            SMTP tests from this service are sent only to <code>{data.test_recipient}</code>.
            The independent Rig 2 alert monitor tests <code>alerts@coresome.eu</code>.
            Test messages are clearly labelled and are never sent to educational customers.
          </Notice>
          <div className="responsive-table" tabIndex={0}>
            <table>
              <thead>
                <tr>
                  <th>Identity</th>
                  <th>SMTP</th>
                  <th>IMAP</th>
                  <th>Last check</th>
                  <th>Last test</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {IDENTITY_ORDER.map((identity) => {
                  const row = data.identities[identity];
                  if (!row) return null;
                  return (
                    <tr key={identity}>
                      <td>
                        <strong>{row.address}</strong>
                        <small>{row.smtp_host}:{row.smtp_port} · {row.smtp_security.toUpperCase()}</small>
                      </td>
                      <td>
                        <Badge tone={emailStatusTone(row.smtp_status)}>{row.smtp_status.replaceAll("_", " ").toLowerCase()}</Badge>
                        {row.smtp_last_error && <small>{row.smtp_last_error}</small>}
                      </td>
                      <td>
                        {row.imap_required ? (
                          <>
                            <Badge tone={emailStatusTone(row.imap_status)}>{row.imap_status.replaceAll("_", " ").toLowerCase()}</Badge>
                            {row.imap_last_error && <small>{row.imap_last_error}</small>}
                          </>
                        ) : (
                          <span className="muted">SMTP only</span>
                        )}
                      </td>
                      <td>{formatDate(row.smtp_last_success_at ?? row.smtp_last_checked_at)}</td>
                      <td>{row.last_test_status ? `${row.last_test_status} · ${formatDate(row.last_test_at)}` : "Not tested"}</td>
                      <td>
                        {row.remote_manager === "external_monitor" ? (
                          <span className="muted">External monitor</span>
                        ) : (
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={Boolean(busy)}
                            onClick={() => void runAction("/api/v1/admin/email/test", { identity }, `test:${identity}`, `${row.address} test message accepted by SMTP.`)}
                          >
                            {busy === `test:${identity}` ? "Sending…" : "Test"}
                          </Button>
                        )}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <div className="email-health-grid">
            <div>
              <h3>Outbox</h3>
              <p><strong>Transactional:</strong> {outbox(data.outbox.transactional)}</p>
              <p><strong>Billing:</strong> {outbox(data.outbox.billing)}</p>
              <p><strong>Last successful send:</strong> {formatDate(data.last_success_at)}</p>
            </div>
            <div>
              <h3>Mailbox sync</h3>
              {Object.values(data.mailboxes).length === 0 ? (
                <p className="muted">No IMAP synchronization has completed yet.</p>
              ) : (
                Object.values(data.mailboxes).map((mailbox) => (
                  <p key={mailbox.identity}>
                    <strong>{mailbox.identity}@coresome.eu:</strong> UID {mailbox.last_uid} · {" "}
                    {formatDate(mailbox.last_success_at)}{mailbox.last_error ? ` · ${mailbox.last_error}` : ""}
                  </p>
                ))
              )}
            </div>
          </div>
          <section className="email-health-section">
            <h3>Failed and pending messages</h3>
            {data.failed_messages.length === 0 ? (
              <p className="muted">No failed or credential-pending messages.</p>
            ) : (
              <div className="responsive-table" tabIndex={0}>
                <table>
                  <thead>
                    <tr>
                      <th>Identity</th>
                      <th>Message</th>
                      <th>Status</th>
                      <th>Attempts</th>
                      <th>Updated</th>
                      <th />
                    </tr>
                  </thead>
                  <tbody>
                    {data.failed_messages.map((item) => (
                      <tr key={`${item.source}:${item.id}`}>
                        <td>{item.identity}</td>
                        <td>
                          <strong>{item.template}</strong>
                          <small>{item.recipient ?? "recipient hidden"} {item.error ? `· ${item.error}` : ""}</small>
                        </td>
                        <td><Badge tone={item.status === "FAILED" ? "red" : "amber"}>{item.status.replaceAll("_", " ").toLowerCase()}</Badge></td>
                        <td>{item.attempt_count}</td>
                        <td>{formatDate(item.updated_at)}</td>
                        <td>
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={Boolean(busy)}
                            onClick={() => void retryMessage(item)}
                          >
                            {busy === `retry:${item.id}` ? "Queueing…" : "Retry"}
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
          <section className="email-health-section">
            <h3>Sanitized delivery log</h3>
            {data.events.length === 0 ? (
              <p className="muted">No email provider events recorded yet.</p>
            ) : (
              <div className="alert-history-list">
                {data.events.slice(0, 20).map((event) => (
                  <div key={event.id}>
                    <Badge tone={event.status === "ACCEPTED" || event.status === "READY" || event.status === "COMPLETED" ? "green" : event.status === "FAILED" || event.status === "REJECTED" ? "red" : "blue"}>
                      {event.status.toLowerCase()}
                    </Badge>
                    <span>
                      <strong>{event.identity} · {event.event_type.replaceAll("_", " ").toLowerCase()}</strong>
                      <small>{event.direction.toLowerCase()} · {formatDate(event.created_at)}</small>
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </Card>
  );
}


export function AdminSecurityPanel({ adminEmail }: { adminEmail: string }) {
  const notifications = useApi<NotificationPayload>(
    "/api/v1/admin/notifications"
  );
  const mfa = useApi<MfaStatus>("/api/v1/admin/mfa");
  const [settings, setSettings] = useState<NotificationSettings | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [windowStart, setWindowStart] = useState("");
  const [windowEnd, setWindowEnd] = useState("");
  const [windowReason, setWindowReason] = useState("");
  const [windowSubjects, setWindowSubjects] = useState("");
  const [mfaSetup, setMfaSetup] = useState<MfaSetup | null>(null);
  const [mfaCode, setMfaCode] = useState("");
  const [recoveryCodes, setRecoveryCodes] = useState<string[]>([]);
  const [mfaBusy, setMfaBusy] = useState(false);

  useEffect(() => {
    if (notifications.data && !dirty) {
      setSettings(cloneSettings(notifications.data.settings));
    }
  }, [notifications.data, dirty]);

  const groupedCategories = useMemo(() => {
    if (!notifications.data) return [];
    const groups = new Map<string, Array<[string, NotificationPayload["category_definitions"][string]]>>();
    for (const entry of Object.entries(notifications.data.category_definitions)) {
      const group = entry[1].group;
      const rows = groups.get(group) ?? [];
      rows.push(entry);
      groups.set(group, rows);
    }
    return Array.from(groups.entries());
  }, [notifications.data]);

  if (notifications.loading && !notifications.data) {
    return <LoadingBlock label="Reading notification settings" />;
  }
  if (notifications.error || !notifications.data || mfa.error || !mfa.data) {
    return (
      <ErrorState
        title="Security settings unavailable"
        message={
          notifications.error?.message ??
          mfa.error?.message ??
          "Administrator security settings could not be loaded."
        }
        retry={() => {
          notifications.reload();
          mfa.reload();
        }}
      />
    );
  }

  const payload = notifications.data;
  const mfaStatus = mfa.data;
  const qrDataUrl = mfaSetup
    ? localQrDataUrl(mfaSetup.provisioning_uri)
    : "";

  function editSettings(update: (draft: NotificationSettings) => void) {
    setSettings((current) => {
      if (!current) return current;
      const draft = cloneSettings(current);
      update(draft);
      return draft;
    });
    setDirty(true);
    setMessage("");
  }

  async function saveSettings() {
    if (!settings) return;
    setBusy("save");
    setError("");
    setMessage("");
    try {
      const result = await api<NotificationPayload>(
        "/api/v1/admin/notifications",
        { method: "PUT", body: { settings } }
      );
      setSettings(cloneSettings(result.settings));
      setDirty(false);
      notifications.reload();
      setMessage(
        result.control.synced
          ? "Notification settings saved and mirrored to the independent monitor."
          : "Settings were saved locally; the control-plane mirror is pending retry."
      );
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Notification settings could not be saved."
      );
    } finally {
      setBusy("");
    }
  }

  async function sendTest() {
    setBusy("test");
    setError("");
    setMessage("");
    try {
      const result = await api<{ queued: boolean; delivery_note: string }>(
        "/api/v1/admin/notifications/test",
        { method: "POST", body: {} }
      );
      setMessage(
        `${result.delivery_note} Reload after the next independent monitor cycle to see the result.`
      );
      notifications.reload();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "The test message could not be queued."
      );
    } finally {
      setBusy("");
    }
  }

  async function beginMfa() {
    setMfaBusy(true);
    setError("");
    setRecoveryCodes([]);
    try {
      const result = await api<MfaSetup>("/api/v1/admin/mfa/begin", {
        method: "POST",
        body: {}
      });
      setMfaSetup(result);
      setMfaCode("");
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "MFA enrollment could not be started."
      );
    } finally {
      setMfaBusy(false);
    }
  }

  async function confirmMfa() {
    if (mfaCode.trim().length < 6) return;
    setMfaBusy(true);
    setError("");
    try {
      const result = await api<{
        recovery_codes: string[];
        sessions_revoked: number;
      }>("/api/v1/admin/mfa/confirm", {
        method: "POST",
        body: { mfa_code: mfaCode.trim() }
      });
      setRecoveryCodes(result.recovery_codes);
      setMfaSetup(null);
      mfa.reload();
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "The authenticator code did not verify."
      );
    } finally {
      setMfaBusy(false);
    }
  }

  function addMaintenanceWindow() {
    if (!windowStart || !windowEnd || !windowReason.trim()) return;
    const start = new Date(windowStart);
    const end = new Date(windowEnd);
    if (!Number.isFinite(start.getTime()) || !Number.isFinite(end.getTime()) || end <= start) {
      setError("The maintenance end time must be after the start time.");
      return;
    }
    editSettings((draft) => {
      draft.maintenance_windows.push({
        start: start.toISOString(),
        end: end.toISOString(),
        categories: [],
        subjects: windowSubjects
          .split(",")
          .map((item) => item.trim())
          .filter(Boolean),
        reason: windowReason.trim()
      });
    });
    setWindowStart("");
    setWindowEnd("");
    setWindowReason("");
    setWindowSubjects("");
  }

  const deliveryTone =
    payload.delivery.status === "delivery_verified"
      ? "green"
      : payload.delivery.status === "pending_credentials" ||
          payload.delivery.status === "configured_not_yet_verified"
        ? "amber"
        : "neutral";

  return (
    <div className="security-admin-grid">
      {error && (
        <Notice tone="danger" title="Security action failed">
          {error}
        </Notice>
      )}
      {message && (
        <Notice tone="success" title="Security settings">
          {message}
        </Notice>
      )}

      <div className="security-admin-column">
        <Card className="security-status-card">
          <div className="card-heading">
            <div>
              <h2><Mail size={17} /> Operational email delivery</h2>
              <p>
                Independent Rig 2 monitoring sends Coresome-branded messages
                when this VPS or an endpoint is unavailable.
              </p>
            </div>
            <Badge tone={deliveryTone}>
              {payload.delivery.status.replaceAll("_", " ")}
            </Badge>
          </div>
          <dl className="security-facts">
            <div>
              <dt>Fixed owner recipient</dt>
              <dd><code>{payload.recipient}</code></dd>
            </div>
            <div>
              <dt>Real sender</dt>
              <dd>
                {payload.delivery.sender_address || "Not configured"}
              </dd>
            </div>
            <div>
              <dt>SMTP security</dt>
              <dd>{payload.delivery.smtp_security || "Not configured"}</dd>
            </div>
            <div>
              <dt>Queue / 24h failures</dt>
              <dd>
                {payload.delivery.pending_queue ?? 0} / {payload.delivery.failed_24h ?? 0}
              </dd>
            </div>
            <div>
              <dt>Last delivery attempt</dt>
              <dd>{formatDate(payload.delivery.last_attempt_at)}</dd>
            </div>
            <div>
              <dt>Last successful delivery</dt>
              <dd>{formatDate(payload.delivery.last_success_at)}</dd>
            </div>
            <div>
              <dt>Independent monitor</dt>
              <dd>
                {payload.monitor
                  ? `${payload.monitor.host_id} · ${formatDate(payload.monitor.generated_at)}`
                  : "No report received"}
              </dd>
            </div>
            <div>
              <dt>Control mirror</dt>
              <dd>
                {payload.control.synced
                  ? `Version ${payload.control.synced_version} synced`
                  : "Sync pending"}
              </dd>
            </div>
          </dl>
          {payload.delivery.note && (
            <Notice tone="warning" title="Delivery not yet operational">
              {payload.delivery.note} The integration, templates and bounded
              retries remain available; delivery is marked operational only
              after the independent monitor reports a successful delivery.
            </Notice>
          )}
          <div className="security-actions">
            <Button
              variant="secondary"
              disabled={busy === "test" || !payload.control.available}
              onClick={() => void sendTest()}
            >
              <Send size={15} />
              {busy === "test" ? "Queueing…" : "Send test email"}
            </Button>
            <Button variant="quiet" onClick={notifications.reload}>
              <RefreshCw size={15} /> Refresh status
            </Button>
          </div>
          {payload.monitor && payload.monitor.failures.length > 0 && (
            <Notice tone="danger" title="External checks currently failing">
              {payload.monitor.failures.join(", ")}
            </Notice>
          )}
        </Card>

        <Card className="security-settings-card">
          <div className="card-heading">
            <div>
              <h2><BellRing size={17} /> Alert policy</h2>
              <p>
                Thresholds apply before an incident is created. Deduplication,
                grouping, reminders and maintenance suppressions are enforced
                by the external monitor.
              </p>
            </div>
          </div>
          {settings && (
            <>
              <div className="notification-global-grid">
                <label className="check-field">
                  <input
                    type="checkbox"
                    checked={settings.enabled}
                    onChange={(event) => editSettings((draft) => {
                      draft.enabled = event.target.checked;
                    })}
                  />
                  <span>Enable operational emails</span>
                </label>
                <Field label="Fixed recipient" htmlFor="notification-recipient">
                  <input
                    id="notification-recipient"
                    value={payload.recipient}
                    readOnly
                    aria-describedby="notification-recipient-note"
                  />
                </Field>
                <Field label="Minimum severity" htmlFor="minimum-severity">
                  <select
                    id="minimum-severity"
                    value={settings.minimum_severity}
                    onChange={(event) => editSettings((draft) => {
                      draft.minimum_severity = event.target.value as CategorySetting["severity"];
                    })}
                  >
                    <option value="info">Info and above</option>
                    <option value="warning">Warning and above</option>
                    <option value="error">Error and above</option>
                    <option value="critical">Critical only</option>
                  </select>
                </Field>
                <Field label="Grouping window (seconds)" htmlFor="grouping-window">
                  <input
                    id="grouping-window"
                    type="number"
                    min={0}
                    max={3600}
                    value={settings.grouping_window_s}
                    onChange={(event) => editSettings((draft) => {
                      draft.grouping_window_s = Number(event.target.value);
                    })}
                  />
                </Field>
                <Field label="Reminder interval (seconds)" htmlFor="reminder-interval">
                  <input
                    id="reminder-interval"
                    type="number"
                    min={300}
                    max={604800}
                    value={settings.reminder_interval_s}
                    onChange={(event) => editSettings((draft) => {
                      draft.reminder_interval_s = Number(event.target.value);
                    })}
                  />
                </Field>
                <Field label="GPU temperature threshold (°C)" htmlFor="temperature-threshold">
                  <input
                    id="temperature-threshold"
                    type="number"
                    min={50}
                    max={110}
                    value={settings.thresholds.gpu_temperature_c}
                    onChange={(event) => editSettings((draft) => {
                      draft.thresholds.gpu_temperature_c = Number(event.target.value);
                    })}
                  />
                </Field>
                <Field label="Critical free storage (GiB)" htmlFor="storage-threshold">
                  <input
                    id="storage-threshold"
                    type="number"
                    min={1}
                    max={100000}
                    value={Math.round(settings.thresholds.storage_free_bytes / 1024 ** 3)}
                    onChange={(event) => editSettings((draft) => {
                      draft.thresholds.storage_free_bytes = Number(event.target.value) * 1024 ** 3;
                    })}
                  />
                </Field>
              </div>
              <p id="notification-recipient-note" className="field-hint">
                The owner recipient is intentionally fixed on the server for
                this phase. Sender credentials are the only remaining Phase 5
                email setup item.
              </p>

              <div className="notification-category-list">
                {groupedCategories.map(([group, entries]) => (
                  <section key={group}>
                    <h3>{group}</h3>
                    <div className="responsive-table" tabIndex={0}>
                      <table>
                        <thead>
                          <tr>
                            <th>Alert</th>
                            <th>Enabled</th>
                            <th>Severity</th>
                            <th>Minimum duration</th>
                          </tr>
                        </thead>
                        <tbody>
                          {entries.map(([id, definition]) => {
                            const value = settings.categories[id];
                            return (
                              <tr key={id}>
                                <td>
                                  <strong>{definition.label}</strong>
                                  <small>{id}</small>
                                </td>
                                <td>
                                  <input
                                    type="checkbox"
                                    aria-label={`Enable ${definition.label}`}
                                    checked={value.enabled}
                                    onChange={(event) => editSettings((draft) => {
                                      draft.categories[id].enabled = event.target.checked;
                                    })}
                                  />
                                </td>
                                <td>
                                  <select
                                    aria-label={`${definition.label} severity`}
                                    value={value.severity}
                                    onChange={(event) => editSettings((draft) => {
                                      draft.categories[id].severity = event.target.value as CategorySetting["severity"];
                                    })}
                                  >
                                    <option value="warning">Warning</option>
                                    <option value="error">Error</option>
                                    <option value="critical">Critical</option>
                                    <option value="info">Info</option>
                                  </select>
                                </td>
                                <td>
                                  <input
                                    type="number"
                                    min={0}
                                    max={86400}
                                    aria-label={`${definition.label} minimum duration seconds`}
                                    value={value.min_duration_s}
                                    onChange={(event) => editSettings((draft) => {
                                      draft.categories[id].min_duration_s = Number(event.target.value);
                                    })}
                                  />
                                  <small>seconds</small>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </section>
                ))}
              </div>

              <section className="maintenance-config">
                <div>
                  <h3><Clock3 size={16} /> Maintenance suppression</h3>
                  <p>
                    Expected host or workload events stay suppressed only
                    inside an explicit window.
                  </p>
                </div>
                {settings.maintenance_windows.length === 0 ? (
                  <p className="muted">No maintenance windows configured.</p>
                ) : (
                  <div className="maintenance-list">
                    {settings.maintenance_windows.map((window, index) => (
                      <div key={`${window.start}-${index}`}>
                        <span>
                          <strong>{window.reason || "Scheduled maintenance"}</strong>
                          <small>
                            {formatDate(window.start)} → {formatDate(window.end)}
                            {window.subjects.length > 0
                              ? ` · ${window.subjects.join(", ")}`
                              : " · fleet"}
                          </small>
                        </span>
                        <Button
                          size="sm"
                          variant="quiet"
                          onClick={() => editSettings((draft) => {
                            draft.maintenance_windows.splice(index, 1);
                          })}
                        >
                          <Trash2 size={14} /> Remove
                        </Button>
                      </div>
                    ))}
                  </div>
                )}
                <div className="maintenance-fields">
                  <Field label="Start" htmlFor="maintenance-start">
                    <input
                      id="maintenance-start"
                      type="datetime-local"
                      value={windowStart}
                      onChange={(event) => setWindowStart(event.target.value)}
                    />
                  </Field>
                  <Field label="End" htmlFor="maintenance-end">
                    <input
                      id="maintenance-end"
                      type="datetime-local"
                      value={windowEnd}
                      onChange={(event) => setWindowEnd(event.target.value)}
                    />
                  </Field>
                  <Field label="Reason" htmlFor="maintenance-reason">
                    <input
                      id="maintenance-reason"
                      value={windowReason}
                      maxLength={200}
                      onChange={(event) => setWindowReason(event.target.value)}
                    />
                  </Field>
                  <Field label="Subjects (optional, comma separated)" htmlFor="maintenance-subjects">
                    <input
                      id="maintenance-subjects"
                      value={windowSubjects}
                      placeholder="rig3, GPU-uuid"
                      onChange={(event) => setWindowSubjects(event.target.value)}
                    />
                  </Field>
                </div>
                <Button size="sm" variant="secondary" onClick={addMaintenanceWindow}>
                  Add maintenance window
                </Button>
              </section>

              <div className="security-actions">
                <Button
                  disabled={!dirty || busy === "save"}
                  onClick={() => void saveSettings()}
                >
                  <Save size={15} />
                  {busy === "save" ? "Saving…" : "Save alert policy"}
                </Button>
                <Button
                  variant="quiet"
                  disabled={!dirty}
                  onClick={() => {
                    setSettings(cloneSettings(payload.settings));
                    setDirty(false);
                    setError("");
                  }}
                >
                  Discard changes
                </Button>
              </div>
            </>
          )}
        </Card>
      </div>

      <div className="security-admin-column">
        <Card className="mfa-card">
          <div className="card-heading">
            <div>
              <h2><ShieldCheck size={17} /> Administrator MFA</h2>
              <p>
                TOTP enrollment is completed by the owner in this interface.
                Coresome never enrolls an authenticator automatically.
              </p>
            </div>
            <Badge tone={mfaStatus.enabled ? "green" : "amber"}>
              {mfaStatus.enabled ? "Enabled" : "Enrollment required"}
            </Badge>
          </div>
          <dl className="security-facts">
            <div>
              <dt>Administrator</dt>
              <dd>{mfaStatus.email || adminEmail}</dd>
            </div>
            <div>
              <dt>Enrolled</dt>
              <dd>{mfaStatus.enrolled_at ? formatDate(mfaStatus.enrolled_at) : "Not enrolled"}</dd>
            </div>
            <div>
              <dt>Unused recovery codes</dt>
              <dd>{mfaStatus.recovery_codes_remaining}</dd>
            </div>
          </dl>
          <Notice tone={mfaStatus.enabled ? "success" : "warning"}>
            {mfaStatus.enabled
              ? "Password login requires a TOTP or one-time recovery code. Existing access remains active until a replacement authenticator is confirmed."
              : "Password-only administrator access is still active. Enroll an authenticator and store the one-time recovery codes offline."}
          </Notice>
          <div className="security-actions">
            <Button
              variant={mfaStatus.enabled ? "secondary" : "primary"}
              disabled={mfaBusy}
              onClick={() => void beginMfa()}
            >
              <KeyRound size={15} />
              {mfaStatus.enabled ? "Rotate authenticator" : "Start MFA enrollment"}
            </Button>
          </div>
        </Card>

        <Card className="security-history-card">
          <div className="card-heading">
            <div>
              <h2><Send size={17} /> Recent alert activity</h2>
              <p>Delivery state reported by the independent Rig 2 monitor.</p>
            </div>
          </div>
          {(payload.test_requests ?? []).length > 0 && (
            <section>
              <h3>Test messages</h3>
              <div className="alert-history-list">
                {payload.test_requests.slice(0, 5).map((request) => (
                  <div key={request.id}>
                    <Badge tone={request.status === "delivered" ? "green" : request.status === "failed" ? "red" : "amber"}>
                      {request.status.replaceAll("_", " ")}
                    </Badge>
                    <span>
                      <strong>{request.id.slice(0, 12)}</strong>
                      <small>{formatDate(request.requested_at)}</small>
                    </span>
                  </div>
                ))}
              </div>
            </section>
          )}
          <section>
            <h3>Active incidents</h3>
            {(payload.alert_state?.active_incidents ?? []).length === 0 ? (
              <p className="muted">No active monitor incidents.</p>
            ) : (
              <div className="alert-history-list">
                {(payload.alert_state?.active_incidents ?? []).slice(0, 20).map((incident) => (
                  <div key={String(incident.fingerprint)}>
                    <Badge tone={incident.severity === "critical" ? "red" : incident.severity === "warning" ? "amber" : "blue"}>
                      {String(incident.severity ?? "event")}
                    </Badge>
                    <span>
                      <strong>{String(incident.subject_name ?? incident.category ?? "Incident")}</strong>
                      <small>{String(incident.reference ?? "")} · {formatDate(incident.first_seen as string)}</small>
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
          <section>
            <h3>Recent notifications</h3>
            {(payload.alert_state?.history ?? []).length === 0 ? (
              <p className="muted">No email events have been evaluated yet.</p>
            ) : (
              <div className="alert-history-list">
                {(payload.alert_state?.history ?? []).slice(-12).reverse().map((event, index) => (
                  <div key={`${String(event.id ?? index)}-${index}`}>
                    <Badge tone={event.final_status === "delivered" ? "green" : event.final_status === "failed" ? "red" : "amber"}>
                      {String(event.kind ?? "event")}
                    </Badge>
                    <span>
                      <strong>{String(event.final_status ?? event.delivery_status ?? "pending").replaceAll("_", " ")}</strong>
                      <small>{formatDate(event.sent_at as string | number)}</small>
                    </span>
                  </div>
                ))}
              </div>
            )}
          </section>
        </Card>
      </div>

      <EmailHealthPanel />

      <FounderNotificationsPanel />

      <Modal
        open={Boolean(mfaSetup)}
        title="Enroll administrator authenticator"
        description="Scan this QR code locally or enter the setup key. This secret is displayed only for this enrollment attempt."
        onClose={() => {
          if (mfaBusy) return;
          setMfaSetup(null);
          setMfaCode("");
        }}
        footer={
          <>
            <Button
              variant="secondary"
              disabled={mfaBusy}
              onClick={() => {
                setMfaSetup(null);
                setMfaCode("");
              }}
            >
              Cancel
            </Button>
            <Button
              disabled={mfaBusy || mfaCode.replace(/\s/g, "").length < 6}
              onClick={() => void confirmMfa()}
            >
              {mfaBusy ? "Verifying…" : "Verify and enable MFA"}
            </Button>
          </>
        }
      >
        {mfaSetup && (
          <div className="mfa-enrollment">
            <Notice tone="warning" title="Existing access stays active until verification">
              Completing verification enables MFA, revokes existing sessions and
              issues ten one-time recovery codes. Use an authenticator app on
              your own device.
            </Notice>
            <div className="mfa-qr-layout">
              <img
                src={qrDataUrl}
                width={220}
                height={220}
                alt="QR code for Coresome administrator MFA enrollment"
              />
              <div className="stack-form">
                <Field label="Authenticator setup key" htmlFor="mfa-secret">
                  <div className="copy-row">
                    <code id="mfa-secret">{mfaSetup.secret}</code>
                    <Button
                      size="sm"
                      variant="quiet"
                      onClick={() => void copyText(mfaSetup.secret)}
                    >
                      <Copy size={14} /> Copy
                    </Button>
                  </div>
                </Field>
                <Field
                  label="Six-digit verification code"
                  htmlFor="mfa-verify-code"
                  hint={`Setup expires ${formatDate(mfaSetup.expires_at)}.`}
                >
                  <input
                    id="mfa-verify-code"
                    data-autofocus
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    value={mfaCode}
                    maxLength={8}
                    onChange={(event) => setMfaCode(event.target.value)}
                  />
                </Field>
              </div>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={recoveryCodes.length > 0}
        title="Store your MFA recovery codes now"
        description="These ten one-time codes are shown once and cannot be recovered. Existing sessions have been revoked."
        onClose={() => undefined}
        footer={
          <Button
            onClick={() => {
              setRecoveryCodes([]);
              window.location.assign("/login");
            }}
          >
            <CheckCircle2 size={15} /> I stored these codes — sign in again
          </Button>
        }
      >
        <Notice tone="success" title="MFA enabled">
          Keep these codes offline and separate from your password. Each code
          works once. Do not paste them into support tickets or chat.
        </Notice>
        <div className="recovery-code-grid" role="list" aria-label="MFA recovery codes">
          {recoveryCodes.map((code, index) => (
            <code key={code} role="listitem">{index + 1}. {code}</code>
          ))}
        </div>
        <Button
          variant="secondary"
          onClick={() => void copyText(recoveryCodes.join("\n"))}
        >
          <Copy size={15} /> Copy recovery codes
        </Button>
      </Modal>
    </div>
  );
}
