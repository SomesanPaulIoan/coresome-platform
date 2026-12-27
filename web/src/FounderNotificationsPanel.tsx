import React, { useEffect, useMemo, useState } from "react";
import {
  BellRing,
  CheckCircle2,
  Clock3,
  History,
  Mail,
  RefreshCw,
  RotateCcw,
  Save,
  Send,
} from "lucide-react";
import { api, ApiError, apiErrorTitle, formatDate } from "./api";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  LoadingBlock,
  Notice,
  Stat,
} from "./components";
import { useApi } from "./hooks";


type FounderCategory = {
  enabled: boolean;
  delivery_mode: "immediate" | "digest";
};

type FounderSettings = {
  enabled: boolean;
  recipient_email: string;
  categories: Record<string, FounderCategory>;
  digest_enabled: boolean;
  digest_time: string;
  digest_timezone: string;
  sender_identity: string;
  sender_address: string;
  version: number;
  updated_at: string | null;
  updated_by: string | null;
};

type FounderEvent = {
  id: string;
  event_type: string;
  category: string;
  recipient_email: string;
  occurred_at: string;
  subject: string;
  delivery_mode: string;
  status: string;
  failure_class: string;
  attempt_count: number;
  retried: boolean;
  last_error: string | null;
  next_attempt_at: string | null;
  message_id: string | null;
  sent_at: string | null;
  test: boolean;
  title: string;
  summary: string;
  details: Array<[string, string]>;
  note: string;
};

type FounderTemplate = {
  category: string;
  label: string;
  description: string;
  critical: boolean;
  default_enabled: boolean;
  subject: string;
  text: string;
  html: string;
  rows: Array<[string, string]>;
};

type FounderOverview = {
  generated_at: string;
  settings: FounderSettings;
  definitions: Array<{
    id: string;
    label: string;
    description: string;
    critical: boolean;
    default_enabled: boolean;
  }>;
  delivery: {
    sender_address: string;
    mode: "local_smtp" | "rig2_monitor_relay" | "unconfigured";
    sender_ready: boolean;
    pending: number;
    sent: number;
    failed: number;
    retried: number;
    suppressed: number;
  };
  founding_beta: {
    invitations_generated: number;
    invitations_redeemed: number;
    invitations_unused: number;
    invitations_expired: number;
    invitations_revoked: number;
    registered_beta_customers: number;
    promotional_credit_granted_usd: string;
    promotional_credit_consumed_usd: string;
    customers_launched: number;
    customers_purchased: number;
    invitation_to_registration_conversion_percent: number;
    registration_to_first_instance_conversion_percent: number;
    beta_to_paid_conversion_percent: number;
  };
  history: FounderEvent[];
  templates: FounderTemplate[];
};

function cloneSettings(settings: FounderSettings): FounderSettings {
  return JSON.parse(JSON.stringify(settings)) as FounderSettings;
}

function statusTone(status: string): "green" | "red" | "amber" | "blue" | "neutral" {
  if (status === "SENT") return "green";
  if (status === "FAILED" || status === "FAILED_PERMANENT" || status === "FAILED_UNCERTAIN") {
    return "red";
  }
  if (status === "SUPPRESSED" || status === "CANCELLED") return "neutral";
  if (status === "DIGESTED") return "blue";
  return "amber";
}

export function FounderNotificationsPanel() {
  const overview = useApi<FounderOverview>("/api/v1/admin/founder-notifications");
  const data = overview.data;
  const [draft, setDraft] = useState<FounderSettings | null>(null);
  const [dirty, setDirty] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [testCategory, setTestCategory] = useState("delivery");
  const [previewCategory, setPreviewCategory] = useState("customer_registration");

  useEffect(() => {
    if (data?.settings) {
      setDraft(cloneSettings(data.settings));
      setDirty(false);
    }
  }, [data?.settings.version]);

  const preview = useMemo(
    () => data?.templates.find((item) => item.category === previewCategory) ?? data?.templates[0],
    [data?.templates, previewCategory],
  );

  function edit(update: (next: FounderSettings) => void) {
    setDraft((current) => {
      if (!current) return current;
      const next = cloneSettings(current);
      update(next);
      return next;
    });
    setDirty(true);
  }

  async function saveSettings() {
    if (!draft) return;
    setBusy("save");
    setError("");
    setNotice("");
    try {
      await api<FounderOverview>("/api/v1/admin/founder-notifications", {
        method: "PUT",
        body: {
          enabled: draft.enabled,
          recipient_email: draft.recipient_email,
          categories: draft.categories,
          digest_enabled: draft.digest_enabled,
          digest_time: draft.digest_time,
          digest_timezone: draft.digest_timezone,
        },
      });
      setNotice("Founder notification preferences saved.");
      setDirty(false);
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Founder notification settings could not be saved.");
    } finally {
      setBusy("");
    }
  }

  async function sendTest() {
    setBusy("test");
    setError("");
    setNotice("");
    try {
      const result = await api<{ notice: string }>(
        "/api/v1/admin/founder-notifications/test",
        {
          method: "POST",
          body: { category: testCategory, confirm_test: true },
        },
      );
      setNotice(result.notice);
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The test notification could not be queued.");
    } finally {
      setBusy("");
    }
  }

  async function retry(event: FounderEvent) {
    setBusy(`retry:${event.id}`);
    setError("");
    setNotice("");
    try {
      await api(`/api/v1/admin/founder-notifications/${encodeURIComponent(event.id)}/retry`, {
        method: "POST",
        body: {},
      });
      setNotice("Founder notification queued for an audited retry.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The notification could not be retried.");
    } finally {
      setBusy("");
    }
  }

  return (
    <Card className="founder-notification-panel">
      <div className="card-heading">
        <div>
          <h2><BellRing size={17} /> Founder notifications</h2>
          <p>
            Real-time business activity and a daily activity digest, delivered
            through the existing Purelymail integration. Critical events always
            use immediate delivery.
          </p>
        </div>
        {data && (
          <Badge tone={data.delivery.sender_ready ? "green" : "amber"}>
            {data.delivery.mode === "rig2_monitor_relay"
              ? "Rig 2 alerts relay"
              : data.delivery.mode === "local_smtp"
                ? "Local alerts SMTP"
                : "Sender unavailable"}
          </Badge>
        )}
      </div>
      {error && <Notice tone="danger" title="Founder notification action failed">{error}</Notice>}
      {notice && <Notice tone="success" title="Founder notifications">{notice}</Notice>}
      {overview.error && (
        <ErrorState
          title={apiErrorTitle(overview.error, "Founder notifications unavailable")}
          message={overview.error.message}
          retry={overview.reload}
        />
      )}
      {overview.loading && !data && <LoadingBlock label="Loading founder notification settings" />}
      {data && draft && (
        <div className="founder-notification-body">
          <Notice tone="info" title="Notification scope">
            Sender: <code>{data.delivery.sender_address}</code>. Promotional credit,
            administrative balances and synthetic tests are never represented as
            cash receipts. Test messages are clearly labelled and contain no
            customer or financial transaction data.
          </Notice>

          <div className="stat-grid four">
            <Stat label="Pending delivery" value={data.delivery.pending} detail="Queued, digest-pending or awaiting credentials" icon={<Clock3 size={17} />} />
            <Stat label="Sent" value={data.delivery.sent} detail="Accepted by the configured sender" icon={<CheckCircle2 size={17} />} />
            <Stat label="Failed" value={data.delivery.failed} detail="Transient, permanent or uncertain" icon={<Mail size={17} />} />
            <Stat label="Retried" value={data.delivery.retried} detail="Messages with more than one attempt" icon={<RotateCcw size={17} />} />
          </div>

          <section className="founder-settings-section">
            <h3>Founding Beta summary</h3>
            <div className="stat-grid four">
              <Stat label="Invitations generated" value={data.founding_beta.invitations_generated} detail="All campaign invitations" />
              <Stat label="Redeemed" value={data.founding_beta.invitations_redeemed} detail={`${data.founding_beta.invitation_to_registration_conversion_percent.toFixed(1)}% invitation conversion`} />
              <Stat label="Unused" value={data.founding_beta.invitations_unused} detail={`${data.founding_beta.invitations_revoked} revoked separately`} />
              <Stat label="Expired" value={data.founding_beta.invitations_expired} detail="Unused past their expiration" />
              <Stat label="Beta customers" value={data.founding_beta.registered_beta_customers} detail={`${data.founding_beta.registration_to_first_instance_conversion_percent.toFixed(1)}% launched an instance`} />
              <Stat label="Launched an instance" value={data.founding_beta.customers_launched} detail={`${data.founding_beta.beta_to_paid_conversion_percent.toFixed(1)}% became paying customers`} />
              <Stat label="Purchased real credits" value={data.founding_beta.customers_purchased} detail="Cash purchases, separate from promotional credit" />
              <Stat label="Promotional credit" value={data.founding_beta.promotional_credit_granted_usd} detail={`${data.founding_beta.promotional_credit_consumed_usd} consumed`} />
            </div>
            <small>Promotional credit is always reported separately and is never counted as cash receipts or real revenue.</small>
          </section>

          <section className="founder-settings-section">
            <h3>Delivery and digest settings</h3>
            <div className="notification-global-grid">
              <label className="check-field">
                <input
                  type="checkbox"
                  checked={draft.enabled}
                  onChange={(event) => edit((next) => { next.enabled = event.target.checked; })}
                />
                <span>Enable founder notifications</span>
              </label>
              <Field label="Founder recipient" htmlFor="founder-recipient">
                <input
                  id="founder-recipient"
                  type="email"
                  required
                  value={draft.recipient_email}
                  onChange={(event) => edit((next) => { next.recipient_email = event.target.value; })}
                />
              </Field>
              <Field label="Sender" htmlFor="founder-sender">
                <input id="founder-sender" value={draft.sender_address} readOnly />
              </Field>
              <label className="check-field">
                <input
                  type="checkbox"
                  checked={draft.digest_enabled}
                  onChange={(event) => edit((next) => { next.digest_enabled = event.target.checked; })}
                />
                <span>Enable daily digest</span>
              </label>
              <Field label="Digest time" htmlFor="founder-digest-time">
                <input
                  id="founder-digest-time"
                  type="time"
                  value={draft.digest_time}
                  onChange={(event) => edit((next) => { next.digest_time = event.target.value; })}
                />
              </Field>
              <Field label="Digest timezone" htmlFor="founder-digest-timezone" hint="Use an IANA timezone such as Europe/Bucharest.">
                <input
                  id="founder-digest-timezone"
                  value={draft.digest_timezone}
                  onChange={(event) => edit((next) => { next.digest_timezone = event.target.value; })}
                />
              </Field>
            </div>
            <div className="security-actions">
              <Button disabled={!dirty || busy === "save"} onClick={() => void saveSettings()}>
                <Save size={15} /> {busy === "save" ? "Saving…" : "Save founder settings"}
              </Button>
              <Button
                variant="quiet"
                disabled={!dirty}
                onClick={() => { setDraft(cloneSettings(data.settings)); setDirty(false); setError(""); }}
              >
                Discard changes
              </Button>
            </div>
          </section>

          <section className="founder-settings-section">
            <h3>Notification categories</h3>
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead>
                  <tr><th>Event</th><th>Enabled</th><th>Delivery</th><th>Policy</th></tr>
                </thead>
                <tbody>
                  {data.definitions.map((definition) => {
                    const value = draft.categories[definition.id];
                    if (!value) return null;
                    return (
                      <tr key={definition.id}>
                        <td>
                          <strong>{definition.label}</strong>
                          <small>{definition.description}</small>
                        </td>
                        <td>
                          <input
                            type="checkbox"
                            aria-label={`Enable ${definition.label}`}
                            checked={value.enabled}
                            onChange={(event) => edit((next) => { next.categories[definition.id].enabled = event.target.checked; })}
                          />
                        </td>
                        <td>
                          <select
                            aria-label={`${definition.label} delivery`}
                            value={definition.critical ? "immediate" : value.delivery_mode}
                            disabled={definition.critical}
                            onChange={(event) => edit((next) => {
                              next.categories[definition.id].delivery_mode = event.target.value as "immediate" | "digest";
                            })}
                          >
                            <option value="immediate">Immediate</option>
                            {!definition.critical && <option value="digest">Digest only</option>}
                          </select>
                        </td>
                        <td>
                          <Badge tone={definition.critical ? "amber" : "blue"}>
                            {definition.critical ? "critical · immediate" : "configurable"}
                          </Badge>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>

          <section className="founder-settings-section founder-test-section">
            <div>
              <h3><Send size={16} /> Controlled test notification</h3>
              <p>
                Queues one clearly labelled test to the configured founder
                recipient. No customer, payment, invoice or balance is changed.
              </p>
            </div>
            <div className="founder-test-controls">
              <Field label="Test template" htmlFor="founder-test-category">
                <select
                  id="founder-test-category"
                  value={testCategory}
                  onChange={(event) => setTestCategory(event.target.value)}
                >
                  <option value="delivery">Generic delivery verification</option>
                  {data.definitions.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
                  <option value="daily_digest">Daily digest</option>
                </select>
              </Field>
              <Button variant="secondary" disabled={busy === "test"} onClick={() => void sendTest()}>
                <Mail size={15} /> {busy === "test" ? "Queueing…" : "Send labelled test"}
              </Button>
            </div>
          </section>

          <section className="founder-settings-section">
            <div className="founder-template-grid">
              <div>
                <h3>Email template preview</h3>
                <Field label="Preview template" htmlFor="founder-preview-category">
                  <select
                    id="founder-preview-category"
                    value={previewCategory}
                    onChange={(event) => setPreviewCategory(event.target.value)}
                  >
                    {data.templates.map((item) => <option key={item.category} value={item.category}>{item.label}</option>)}
                  </select>
                </Field>
              </div>
              {preview && (
                <div className="founder-template-preview">
                  <strong>{preview.subject}</strong>
                  <div className="founder-html-preview">
                    <iframe
                      title={`Branded email preview: ${preview.label}`}
                      srcDoc={preview.html}
                      sandbox=""
                      loading="lazy"
                    />
                  </div>
                  <pre>{preview.text}</pre>
                  <small>Branded HTML and plain-text alternatives are generated from this structured content.</small>
                </div>
              )}
            </div>
          </section>

          <section className="founder-settings-section">
            <div className="card-heading">
              <div>
                <h3><History size={16} /> Notification delivery history</h3>
                <p>Pending, sent, failed and retried founder notifications, including test messages.</p>
              </div>
              <Button variant="quiet" size="sm" onClick={overview.reload} disabled={overview.loading}>
                <RefreshCw size={14} /> Refresh
              </Button>
            </div>
            {data.history.length === 0 ? (
              <EmptyState title="No founder notifications yet" description="Activity and controlled test messages will appear here after they are generated." />
            ) : (
              <div className="responsive-table" tabIndex={0}>
                <table>
                  <thead>
                    <tr><th>Event</th><th>Recipient</th><th>Status</th><th>Attempts</th><th>Time</th><th /></tr>
                  </thead>
                  <tbody>
                    {data.history.map((event) => (
                      <tr key={event.id}>
                        <td>
                          <strong>{event.subject}</strong>
                          <small>{event.test ? "TEST · " : ""}{event.category} · {event.delivery_mode.toLowerCase()}</small>
                          {event.last_error && <small>{event.last_error}</small>}
                        </td>
                        <td>{event.recipient_email}</td>
                        <td>
                          <Badge tone={statusTone(event.status)}>{event.status.replaceAll("_", " ").toLowerCase()}</Badge>
                          {event.failure_class !== "NONE" && <small>{event.failure_class}</small>}
                        </td>
                        <td>{event.attempt_count}{event.retried ? " · retried" : ""}</td>
                        <td>{formatDate(event.sent_at ?? event.occurred_at)}</td>
                        <td>
                          {(event.status === "FAILED" || event.status === "FAILED_PERMANENT" || event.status === "PENDING_CREDENTIALS") && (
                            <Button
                              size="sm"
                              variant="secondary"
                              disabled={busy === `retry:${event.id}`}
                              onClick={() => void retry(event)}
                            >
                              <RotateCcw size={14} /> Retry
                            </Button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>
        </div>
      )}
    </Card>
  );
}
