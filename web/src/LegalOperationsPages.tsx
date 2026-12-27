import React, { useRef, useState } from "react";
import {
  CheckCircle2,
  Download,
  FileCheck2,
  LockKeyhole,
  RefreshCw,
  ShieldCheck,
  Trash2,
  Undo2,
} from "lucide-react";
import { api, formatDate, newIdempotencyKey } from "./api";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  LoadingBlock,
  Notice,
  PageHeader,
} from "./components";
import { useApi } from "./hooks";

type WithdrawalReceipt = {
  receipt_reference: string;
  request_id: string;
  received_at: string;
  contract_reference: string;
  service_description: string;
  status: string;
  confirmation: string;
  next_steps: string;
};

type WithdrawalSubmission = {
  accepted: boolean;
  request: {
    id: string;
    status: string;
    received_at: string;
  };
  receipt: WithdrawalReceipt;
};

type AccountLegalData = {
  catalog: {
    package: {
      version: string;
      publication_date: string;
      effective_date: string;
    };
    documents: Array<{
      slug: string;
      title: string;
      language: string;
      public_path: string;
      version: string;
    }>;
    immediate_performance: {
      version: string;
      statement: string;
    };
  };
  reacceptance: {
    required: boolean;
    package_version: string;
    effective_date: string;
    documents: Array<{
      slug: string;
      title: string;
      language: string;
      public_path: string;
      version: string;
    }>;
  };
  acceptances: Array<{
    id: string;
    document_slug: string;
    version: string;
    language: string;
    context: string;
    order_reference: string | null;
    acceptance_kind: string;
    accepted_at: string;
  }>;
  immediate_performance_consents: Array<{
    id: string;
    contract_reference: string;
    service_type: string;
    consent_version: string;
    granted_at: string;
  }>;
  withdrawal_requests: Array<{
    id: string;
    contract_reference: string;
    service_description: string;
    status: string;
    received_at: string;
    period_expires_at: string | null;
    receipt_reference: string | null;
    receipt: WithdrawalReceipt | null;
  }>;
  closure_requests: Array<{
    id: string;
    status: string;
    reason: string;
    active_instance_count: number;
    decision_note: string;
    created_at: string;
    completed_at: string | null;
  }>;
  privacy_requests: Array<{
    id: string;
    request_type: string;
    status: string;
    received_at: string;
    due_at: string;
    response_summary: string;
    export: {
      artifact_id: string;
      content_sha256: string;
      expires_at: string;
      download_available: boolean;
    } | null;
  }>;
  legal_hold_active: boolean;
  retention: {
    workspace: string;
    automatic_non_payment_deletion: boolean;
  };
};

function statusTone(status: string): "green" | "amber" | "blue" | "red" | "neutral" {
  if (["ACTIVE", "APPROVED", "COMPLETED", "RECEIVED"].includes(status)) return "green";
  if (["BLOCKED_ACTIVE_RESOURCES", "BLOCKED_LEGAL_HOLD", "NEEDS_INFORMATION"].includes(status)) return "amber";
  if (["REJECTED", "FAILED"].includes(status)) return "red";
  if (["UNDER_REVIEW", "IN_PROGRESS", "REQUESTED"].includes(status)) return "blue";
  return "neutral";
}

export function PublicWithdrawalPage() {
  const idempotencyKey = useRef(newIdempotencyKey());
  const [form, setForm] = useState({
    consumer_name: "",
    email: "",
    contract_reference: "",
    service_description: "",
    reason: "",
  });
  const [acknowledgeEffect, setAcknowledgeEffect] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [receipt, setReceipt] = useState<WithdrawalReceipt | null>(null);

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (receipt) return;
    setBusy(true);
    setError("");
    try {
      const result = await api<WithdrawalSubmission>("/api/v1/consumer-withdrawals", {
        method: "POST",
        idempotencyKey: idempotencyKey.current,
        body: {
          ...form,
          confirm_withdrawal: true,
          acknowledge_effect: acknowledgeEffect,
        },
      });
      setReceipt(result.receipt);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The withdrawal request could not be recorded.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="page legal-page">
      <div className="container narrow legal-operations-page">
        <PageHeader
          eyebrow="Consumer statutory request"
          title="Withdraw from a Coresome contract"
          description="Use this online function to send a durable withdrawal statement for a qualifying consumer distance contract."
        />
        <Notice tone="info" title="What this function does">
          Coresome records receipt and sends a durable confirmation. The receipt
          does not decide identity, the applicable withdrawal period or a
          proportionate deduction. Mandatory statutory rights remain protected.
          Read the <a href="/legal/en/refund-service-compensation-policy">Refund and Service Compensation Policy</a>{" "}
          and <a href="/legal/en/legal-notice-consumer-information">Legal Notice and Consumer Information</a>.
        </Notice>
        {receipt ? (
          <Card className="legal-receipt-card">
            <CheckCircle2 size={34} aria-hidden="true" />
            <div>
              <p className="eyebrow">Durable receipt</p>
              <h2>{receipt.receipt_reference}</h2>
              <p>{receipt.confirmation}</p>
              <dl className="legal-facts">
                <div><dt>Received</dt><dd>{formatDate(receipt.received_at)}</dd></div>
                <div><dt>Contract reference</dt><dd><code>{receipt.contract_reference}</code></dd></div>
                <div><dt>Service</dt><dd>{receipt.service_description}</dd></div>
                <div><dt>Status</dt><dd><Badge tone="green">{receipt.status}</Badge></dd></div>
              </dl>
              <p>{receipt.next_steps}</p>
              <p className="legal-small-note">
                Keep this receipt reference. Never include passwords, private
                keys or payment-card details in later correspondence.
              </p>
            </div>
          </Card>
        ) : (
          <Card className="legal-form-card">
            {error && <Notice tone="danger" title="Request not recorded">{error}</Notice>}
            <form onSubmit={submit} className="legal-operations-form">
              <Field label="Consumer name" htmlFor="withdraw-name">
                <input
                  id="withdraw-name"
                  required
                  autoComplete="name"
                  minLength={2}
                  maxLength={200}
                  value={form.consumer_name}
                  onChange={(event) => setForm({ ...form, consumer_name: event.target.value })}
                />
              </Field>
              <Field label="Account or checkout email" htmlFor="withdraw-email">
                <input
                  id="withdraw-email"
                  type="email"
                  required
                  autoComplete="email"
                  value={form.email}
                  onChange={(event) => setForm({ ...form, email: event.target.value })}
                />
              </Field>
              <Field label="Payment or instance reference" htmlFor="withdraw-reference" hint="For example a Coresome payment-order or instance reference shown in your account.">
                <input
                  id="withdraw-reference"
                  required
                  minLength={4}
                  maxLength={200}
                  value={form.contract_reference}
                  onChange={(event) => setForm({ ...form, contract_reference: event.target.value })}
                />
              </Field>
              <Field label="Covered service" htmlFor="withdraw-service" hint="Identify the credit purchase, GPU instance or other service you are withdrawing from.">
                <input
                  id="withdraw-service"
                  required
                  minLength={4}
                  maxLength={500}
                  value={form.service_description}
                  onChange={(event) => setForm({ ...form, service_description: event.target.value })}
                />
              </Field>
              <Field label="Additional explanation (optional)" htmlFor="withdraw-reason">
                <textarea
                  id="withdraw-reason"
                  rows={4}
                  maxLength={1000}
                  value={form.reason}
                  onChange={(event) => setForm({ ...form, reason: event.target.value })}
                />
              </Field>
              <label className="check-field legal-confirm-check">
                <input
                  type="checkbox"
                  checked={acknowledgeEffect}
                  onChange={(event) => setAcknowledgeEffect(event.target.checked)}
                />
                <span>
                  I understand that withdrawal ends the contractual obligations
                  for the covered service and that Coresome must review any
                  proportionate amount for service actually supplied.
                </span>
              </label>
              <div className="legal-form-actions">
                <Button
                  type="submit"
                  disabled={
                    busy ||
                    !acknowledgeEffect ||
                    form.consumer_name.trim().length < 2 ||
                    !form.email.trim() ||
                    form.contract_reference.trim().length < 4 ||
                    form.service_description.trim().length < 4
                  }
                >
                  <Undo2 size={16} /> {busy ? "Recording…" : "Confirm withdrawal"}
                </Button>
              </div>
            </form>
          </Card>
        )}
      </div>
    </main>
  );
}

export function AccountLegalPanel() {
  const data = useApi<AccountLegalData>("/api/v1/account/legal");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [closureConfirm, setClosureConfirm] = useState(false);
  const [closureReason, setClosureReason] = useState("");
  const [deletionConfirm, setDeletionConfirm] = useState(false);
  const [deletionDetails, setDeletionDetails] = useState("");
  const [acceptUpdatedTerms, setAcceptUpdatedTerms] = useState(false);
  const [ackUpdatedPrivacy, setAckUpdatedPrivacy] = useState(false);

  if (data.loading && !data.data) return <LoadingBlock label="Loading account legal records" />;
  if (data.error || !data.data) {
    return <ErrorState title="Account legal records unavailable" message={data.error?.message ?? "Try again."} retry={data.reload} />;
  }
  const legal = data.data;
  const currentTerms = legal.reacceptance.documents.find((item) => item.slug === "terms");
  const currentPrivacy = legal.reacceptance.documents.find((item) => item.slug === "privacy");

  async function acceptUpdatedDocuments() {
    if (!currentTerms || !currentPrivacy) return;
    setBusy("reacceptance");
    setError("");
    setNotice("");
    try {
      await api("/api/v1/account/legal/reacceptance", {
        method: "POST",
        body: {
          accept_terms: acceptUpdatedTerms,
          acknowledge_privacy: ackUpdatedPrivacy,
          terms_version: currentTerms.version,
          privacy_version: currentPrivacy.version,
        },
      });
      setNotice("Your acceptance of the updated contractual framework was recorded.");
      setAcceptUpdatedTerms(false);
      setAckUpdatedPrivacy(false);
      data.reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The updated legal acceptance could not be recorded.");
    } finally {
      setBusy("");
    }
  }

  async function createClosure() {
    setBusy("closure");
    setError("");
    setNotice("");
    try {
      await api("/api/v1/account/closure-requests", {
        method: "POST",
        body: {
          reason: closureReason,
          confirm_closure: closureConfirm,
          acknowledge_access_loss: closureConfirm,
        },
      });
      setNotice("Account closure request recorded. Coresome will review it. Active instances must be permanently terminated first.");
      setClosureConfirm(false);
      setClosureReason("");
      data.reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The Account closure request failed.");
    } finally {
      setBusy("");
    }
  }

  async function cancelClosure(id: string) {
    setBusy(id);
    setError("");
    try {
      await api(`/api/v1/account/closure-requests/${encodeURIComponent(id)}/cancel`, { method: "POST", body: {} });
      data.reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The request could not be cancelled.");
    } finally {
      setBusy("");
    }
  }

  async function requestPrivacy(type: "EXPORT" | "DELETION" | "RECTIFICATION" | "OBJECTION") {
    setBusy(type);
    setError("");
    setNotice("");
    try {
      const result = await api<{ status: string; artifact?: { download_available?: boolean } | null }>("/api/v1/privacy/requests", {
        method: "POST",
        body: {
          request_type: type,
          details: type === "DELETION" ? { description: deletionDetails } : {},
        },
      });
      setNotice(
        type === "EXPORT" && result.artifact?.download_available
          ? "Your temporary export is ready. Download it before it expires."
          : "Privacy request recorded. Coresome will review the response period and any retained legal records.",
      );
      if (type === "DELETION") {
        setDeletionConfirm(false);
        setDeletionDetails("");
      }
      data.reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The privacy request could not be created.");
    } finally {
      setBusy("");
    }
  }

  async function downloadExport(artifactId: string) {
    setError("");
    try {
      const response = await fetch(`/api/v1/privacy/exports/${encodeURIComponent(artifactId)}/download`, { credentials: "same-origin" });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload.message || "The export could not be downloaded.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `coresome-personal-data-${artifactId}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The export could not be downloaded.");
    }
  }

  return (
    <main className="app-page legal-account-page">
      <div className="container app-content legal-account-content">
        <PageHeader
          eyebrow="Account rights and records"
          title="Legal agreements & privacy"
          description="Review accepted document versions, consumer requests, account closure status and personal-data exports."
        />
        {error && <Notice tone="danger" title="Action not completed">{error}</Notice>}
        {notice && <Notice tone="success" title="Request recorded">{notice}</Notice>}
        <Notice tone="info" title="Governing account policies">
          Privacy requests follow the <a href="/legal/en/privacy">Privacy Policy</a>,
          data retention follows the <a href="/legal/en/storage-retention-deletion-policy">Storage, Retention and Deletion Policy</a>,
          and account closure follows the <a href="/legal/en/account-suspension-termination-policy">Account Suspension and Termination Policy</a>.
        </Notice>
        {legal.reacceptance.required && currentTerms && currentPrivacy ? (
          <Card className="legal-account-card legal-reacceptance-card">
            <div className="card-heading">
              <div>
                <p className="eyebrow">Updated contractual framework</p>
                <h2>Review and accept version {legal.reacceptance.package_version}</h2>
              </div>
              <ShieldCheck size={20} />
            </div>
            <p>
              This account has not yet recorded acceptance of the updated Terms of
              Service and Privacy Policy, effective {legal.reacceptance.effective_date}.
              Your earlier acceptance records remain unchanged.
            </p>
            <label className="check-field">
              <input type="checkbox" checked={acceptUpdatedTerms} onChange={(event) => setAcceptUpdatedTerms(event.target.checked)} />
              <span>
                I accept the current <a href={currentTerms.public_path} target="_blank" rel="noreferrer">{currentTerms.title}</a>{" "}
                (version <code>{currentTerms.version}</code>).
              </span>
            </label>
            <label className="check-field">
              <input type="checkbox" checked={ackUpdatedPrivacy} onChange={(event) => setAckUpdatedPrivacy(event.target.checked)} />
              <span>
                I acknowledge the current <a href={currentPrivacy.public_path} target="_blank" rel="noreferrer">{currentPrivacy.title}</a>{" "}
                (version <code>{currentPrivacy.version}</code>).
              </span>
            </label>
            <div className="legal-form-actions">
              <Button
                onClick={() => void acceptUpdatedDocuments()}
                disabled={busy === "reacceptance" || !acceptUpdatedTerms || !ackUpdatedPrivacy}
              >
                <CheckCircle2 size={16} />
                {busy === "reacceptance" ? "Recording…" : "Confirm updated documents"}
              </Button>
            </div>
          </Card>
        ) : null}
        {legal.legal_hold_active && (
          <Notice tone="warning" title="A scoped legal hold is active">
            Some records must be preserved for a documented financial, security
            or legal reason. A hold is limited to the identified records and is
            reviewed. Contact support for details about the affected category.
          </Notice>
        )}

        <section className="legal-account-grid">
          <Card className="legal-account-card">
            <div className="card-heading"><div><p className="eyebrow">Personal data</p><h2>Export or delete eligible data</h2></div><FileCheck2 size={20} /></div>
            <p>Exports cover Coresome controller records, not files inside a running Workspace. Financial, tax and security evidence required by law remains retained.</p>
            <div className="legal-account-actions">
              <Button onClick={() => void requestPrivacy("EXPORT")} disabled={Boolean(busy)}><Download size={15} /> {busy === "EXPORT" ? "Preparing…" : "Request personal-data export"}</Button>
              <Button variant="secondary" onClick={() => void requestPrivacy("RECTIFICATION")} disabled={Boolean(busy)}>Request correction</Button>
              <Button variant="secondary" onClick={() => void requestPrivacy("OBJECTION")} disabled={Boolean(busy)}>Object to processing</Button>
            </div>
            <div className="legal-danger-zone">
              <h3>Request account deletion</h3>
              <p>This records an erasure request. It does not instantly destroy data. Active instances and open support cases must be resolved first.</p>
              <Field label="Deletion scope or explanation" htmlFor="privacy-delete-details">
                <textarea id="privacy-delete-details" rows={3} maxLength={2000} value={deletionDetails} onChange={(event) => setDeletionDetails(event.target.value)} placeholder="Identify the personal data or account records you want removed." />
              </Field>
              <label className="check-field"><input type="checkbox" checked={deletionConfirm} onChange={(event) => setDeletionConfirm(event.target.checked)} /><span>I understand that active instances must be terminated and that legally required financial, tax and security records cannot be erased.</span></label>
              <Button variant="danger" disabled={!deletionConfirm || busy === "DELETION"} onClick={() => void requestPrivacy("DELETION")}><Trash2 size={15} /> {busy === "DELETION" ? "Recording…" : "Request account deletion review"}</Button>
            </div>
          </Card>

          <Card className="legal-account-card">
            <div className="card-heading"><div><p className="eyebrow">Account lifecycle</p><h2>Close your Coresome account</h2></div><LockKeyhole size={20} /></div>
            <p>Account closure disables access after review. It preserves statutory invoices and legal evidence. Terminate every instance whose workspace should be destroyed before requesting closure.</p>
            <Field label="Reason (optional)" htmlFor="closure-reason"><textarea id="closure-reason" rows={3} maxLength={1000} value={closureReason} onChange={(event) => setClosureReason(event.target.value)} /></Field>
            <label className="check-field"><input type="checkbox" checked={closureConfirm} onChange={(event) => setClosureConfirm(event.target.checked)} /><span>I request closure of this account and understand that my current sessions and SSH keys will be revoked when closure is completed.</span></label>
            <Button variant="danger" disabled={!closureConfirm || busy === "closure"} onClick={() => void createClosure()}><LockKeyhole size={15} /> {busy === "closure" ? "Recording…" : "Request account closure"}</Button>
          </Card>
        </section>

        <Card className="table-card legal-account-table-card">
          <div className="card-heading"><div><h2>Privacy requests</h2><p>Export, erasure, correction and objection records.</p></div><Button variant="ghost" size="sm" onClick={data.reload}><RefreshCw size={14} /> Refresh</Button></div>
          {legal.privacy_requests.length === 0 ? <EmptyState title="No privacy requests" description="Create an export or request above when needed." /> : (
            <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Type</th><th>Status</th><th>Received</th><th>Response due</th><th>Export</th></tr></thead><tbody>
              {legal.privacy_requests.map((item) => <tr key={item.id}><td><strong>{item.request_type}</strong><small>{item.response_summary || "Awaiting review"}</small></td><td><Badge tone={statusTone(item.status)}>{item.status.replaceAll("_", " ")}</Badge></td><td>{formatDate(item.received_at)}</td><td>{formatDate(item.due_at)}</td><td>{item.export?.download_available ? <Button size="sm" variant="secondary" onClick={() => void downloadExport(item.export!.artifact_id)}><Download size={14} /> Download JSON</Button> : item.export ? <span className="billing5-muted">Expired {formatDate(item.export.expires_at)}</span> : <span className="billing5-muted">Not applicable</span>}</td></tr>)}
            </tbody></table></div>
          )}
        </Card>

        <Card className="table-card legal-account-table-card">
          <div className="card-heading"><div><h2>Account closure requests</h2><p>No closure request deletes a workspace until terminal cleanup is confirmed.</p></div></div>
          {legal.closure_requests.length === 0 ? <EmptyState title="No closure requests" description="Your account remains active." /> : (
            <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Status</th><th>Recorded</th><th>Active resources</th><th>Decision</th><th></th></tr></thead><tbody>
              {legal.closure_requests.map((item) => <tr key={item.id}><td><Badge tone={statusTone(item.status)}>{item.status.replaceAll("_", " ")}</Badge></td><td>{formatDate(item.created_at)}</td><td>{item.active_instance_count}</td><td>{item.decision_note || "Awaiting review"}</td><td>{["REQUESTED", "UNDER_REVIEW", "BLOCKED_ACTIVE_RESOURCES", "APPROVED"].includes(item.status) && <Button size="sm" variant="ghost" disabled={busy === item.id} onClick={() => void cancelClosure(item.id)}>Cancel</Button>}</td></tr>)}
            </tbody></table></div>
          )}
        </Card>

        <section className="legal-account-grid">
          <Card className="table-card legal-account-table-card">
            <div className="card-heading"><div><h2>Accepted versions</h2><p>Immutable registration and checkout evidence.</p></div><ShieldCheck size={20} /></div>
            {legal.acceptances.length === 0 ? <EmptyState title="No legal acceptance records" description="Acceptances appear after registration or checkout." /> : <div className="legal-record-list">{legal.acceptances.slice(0, 20).map((item) => <div key={item.id}><div><strong>{item.document_slug.replaceAll("-", " ")}</strong><small>{item.acceptance_kind.replaceAll("_", " ")} · {item.context}</small></div><Badge tone="neutral">{item.version}</Badge><small>{formatDate(item.accepted_at)}</small></div>)}</div>}
          </Card>
          <Card className="table-card legal-account-table-card">
            <div className="card-heading"><div><h2>Withdrawal requests</h2><p>Receipts and review status.</p></div><Undo2 size={20} /></div>
            {legal.withdrawal_requests.length === 0 ? <EmptyState title="No withdrawal requests" description="Use the public withdrawal function when applicable." /> : <div className="legal-record-list">{legal.withdrawal_requests.map((item) => <div key={item.id}><div><strong>{item.contract_reference}</strong><small>{item.service_description}</small></div><Badge tone={statusTone(item.status)}>{item.status.replaceAll("_", " ")}</Badge><small>{item.receipt_reference || formatDate(item.received_at)}</small></div>)}</div>}
          </Card>
        </section>

        <Notice tone="info" title="Retention">
          {legal.retention.workspace} Automatic non-payment deletion is{" "}
          {legal.retention.automatic_non_payment_deletion ? " enabled" : " not active"}.
        </Notice>
      </div>
    </main>
  );
}
