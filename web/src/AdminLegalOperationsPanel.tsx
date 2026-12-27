import React, { useState } from "react";
import {
  ArchiveRestore,
  CheckCircle2,
  ClipboardList,
  Database,
  FileWarning,
  Plus,
  RefreshCw,
  Scale,
  ShieldAlert,
} from "lucide-react";
import { api, formatDate, formatUsd, newIdempotencyKey } from "./api";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  LoadingBlock,
  Modal,
  Notice,
  PageHeader,
  Stat,
  Tabs,
} from "./components";
import { useApi } from "./hooks";

type LegalAction = {
  id: string;
  case_id: string;
  action_type: string;
  status: string;
  amount_units: number | null;
  amount_minor: number | null;
  currency: string | null;
  reference_type: string;
  reference_id: string;
  external_reference: string;
  reason: string;
  failure_reason: string;
  outcome: Record<string, unknown>;
  created_at: string;
};

type LegalCase = {
  id: string;
  user_id: string;
  customer_email: string;
  case_type: string;
  status: string;
  incident_reference: string;
  summary: string;
  requested_remedy: string;
  decision_basis: string;
  withdrawal_request_id: string | null;
  created_at: string;
  completed_at: string | null;
  actions: LegalAction[];
};

type LegalOverview = {
  summary: Record<string, number>;
  accounts: Array<{ id: string; email: string; display_name: string; status: string }>;
  withdrawals: Array<{
    id: string;
    customer_email: string | null;
    consumer_name: string;
    contract_reference: string;
    service_description: string;
    status: string;
    contract_matched: boolean;
    received_at: string;
    period_expires_at: string | null;
    decision_basis: string;
    receipt_reference: string | null;
  }>;
  closures: Array<{
    id: string;
    customer_email: string;
    status: string;
    active_instance_count: number;
    decision_note: string;
    created_at: string;
  }>;
  privacy_requests: Array<{
    id: string;
    customer_email: string;
    request_type: string;
    status: string;
    received_at: string;
    due_at: string;
    extended_until: string | null;
    response_summary: string;
  }>;
  legal_holds: Array<{
    id: string;
    customer_email: string | null;
    user_id: string | null;
    scope_type: string;
    data_category: string;
    classification: string;
    reason: string;
    status: string;
    created_at: string;
    review_at: string;
    release_reason: string;
  }>;
  compensation_cases: LegalCase[];
  retention_policies: Array<{
    data_class: string;
    description: string;
    retention_days: number;
    minimum_days: number;
    enabled: boolean;
    legal_basis: string;
    last_run_at: string | null;
    last_deleted_count: number;
  }>;
  retention_runs: Array<{
    id: string;
    dry_run: boolean;
    status: string;
    started_at: string;
    total_candidates: number;
    total_deleted: number;
  }>;
  vendors: Array<{
    id: string;
    vendor_name: string;
    legal_entity: string;
    role: string;
    contract_status: string;
    verification_status: string;
    processing_location: string;
    transfer_mechanism: string;
    evidence_url: string;
    evidence_reference: string;
    notes: string;
    next_review_at: string;
  }>;
};

type LegalTab = "requests" | "compensation" | "holds" | "retention" | "vendors";

function tone(status: string): "green" | "amber" | "blue" | "red" | "neutral" {
  if (["COMPLETED", "EXECUTED", "ACTIVE", "VERIFIED_EXECUTED", "VERIFIED_CORESOME_EVIDENCE"].includes(status)) return "green";
  if (["BLOCKED_ACTIVE_RESOURCES", "BLOCKED_LEGAL_HOLD", "NEEDS_INFORMATION", "PARTIALLY_COMPLETED", "FAILED"].includes(status)) return "amber";
  if (["REJECTED", "CANCELLED"].includes(status)) return "red";
  if (["UNDER_REVIEW", "IN_PROGRESS", "APPROVED", "PROPOSED", "EXTERNAL_ACTION_REQUIRED"].includes(status)) return "blue";
  return "neutral";
}

export function AdminLegalOperationsPanel() {
  const legal = useApi<LegalOverview>("/api/v1/admin/legal/overview");
  const [tab, setTab] = useState<LegalTab>("requests");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [holdOpen, setHoldOpen] = useState(false);
  const [holdForm, setHoldForm] = useState({
    user_id: "",
    scope_type: "ACCOUNT",
    data_category: "",
    classification: "SECURITY",
    reason: "",
    authority_reference: "",
    evidence_reference: "",
    review_days: "30",
  });
  const [caseOpen, setCaseOpen] = useState(false);
  const [caseForm, setCaseForm] = useState({
    user_id: "",
    case_type: "INFRASTRUCTURE_INCIDENT",
    incident_reference: "",
    summary: "",
    requested_remedy: "",
  });
  const [selectedCase, setSelectedCase] = useState<LegalCase | null>(null);
  const [actionForm, setActionForm] = useState({
    action_type: "CREDIT_RESTORE",
    amount: "",
    reference_id: "",
    external_reference: "",
    reason: "",
    evidence_reference: "",
  });
  const [vendorEdit, setVendorEdit] = useState<LegalOverview["vendors"][number] | null>(null);
  const [vendorForm, setVendorForm] = useState({
    contract_status: "",
    verification_status: "",
    processing_location: "",
    transfer_mechanism: "",
    evidence_reference: "",
    notes: "",
  });
  const [retentionEdit, setRetentionEdit] = useState<LegalOverview["retention_policies"][number] | null>(null);
  const [retentionDays, setRetentionDays] = useState("");
  const [retentionEnabled, setRetentionEnabled] = useState(false);
  const [retentionReason, setRetentionReason] = useState("");

  if (legal.loading && !legal.data) return <LoadingBlock label="Reading legal operations" />;
  if (legal.error || !legal.data) {
    return <ErrorState title="Legal operations unavailable" message={legal.error?.message ?? "Try again."} retry={legal.reload} />;
  }
  const data = legal.data;

  async function run(id: string, request: () => Promise<unknown>, success: string) {
    setBusy(id);
    setError("");
    setNotice("");
    try {
      await request();
      setNotice(success);
      legal.reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The legal operation failed.");
    } finally {
      setBusy("");
    }
  }

  function reviewWithdrawal(id: string, current: string) {
    const status = window.prompt("Decision status (UNDER_REVIEW, NEEDS_INFORMATION, APPROVED, COMPLETED, REJECTED)", current === "RECEIVED" ? "UNDER_REVIEW" : current);
    if (!status) return;
    const basis = window.prompt("Record the factual and legal basis for this decision") ?? "";
    void run(`withdrawal:${id}`, () => api(`/api/v1/admin/legal/withdrawals/${encodeURIComponent(id)}/review`, { method: "POST", body: { status: status.toUpperCase(), decision_basis: basis } }), "Withdrawal review recorded.");
  }

  function updateClosure(id: string) {
    const action = window.prompt("Closure action (REVIEW, APPROVE, REJECT, COMPLETE)", "REVIEW");
    if (!action) return;
    const note = window.prompt("Record the review or completion basis") ?? "";
    void run(`closure:${id}`, () => api(`/api/v1/admin/legal/closure-requests/${encodeURIComponent(id)}`, { method: "POST", body: { action: action.toUpperCase(), decision_note: note } }), "Account closure workflow updated.");
  }

  function updatePrivacy(id: string, requestType: string) {
    const action = window.prompt("Privacy action (START, EXTEND, COMPLETE, PARTIAL, REJECT, CANCEL, EXECUTE_ERASURE)", requestType === "DELETION" || requestType === "ERASURE" ? "EXECUTE_ERASURE" : "START");
    if (!action) return;
    const summary = window.prompt("Customer-facing response or decision summary") ?? "";
    const extension = action.toUpperCase() === "EXTEND" ? window.prompt("Extension reason") ?? "" : "";
    void run(`privacy:${id}`, () => api(`/api/v1/admin/legal/privacy-requests/${encodeURIComponent(id)}`, { method: "POST", body: { action: action.toUpperCase(), response_summary: summary, extension_reason: extension } }), "Privacy request updated.");
  }

  async function createHold(event: React.FormEvent) {
    event.preventDefault();
    const reviewAt = new Date(Date.now() + Math.max(1, Number(holdForm.review_days) || 30) * 86400000).toISOString();
    await run("hold-create", () => api("/api/v1/admin/legal/holds", {
      method: "POST",
      body: { ...holdForm, review_at: reviewAt },
    }), "Scoped legal hold created.");
    setHoldOpen(false);
  }

  async function createCase(event: React.FormEvent) {
    event.preventDefault();
    await run("case-create", () => api("/api/v1/admin/legal/cases", { method: "POST", body: caseForm }), "Compensation case created.");
    setCaseOpen(false);
  }

  async function refreshSelectedCase(caseId: string) {
    legal.reload();
    const target = data.compensation_cases.find((item) => item.id === caseId);
    if (target) setSelectedCase(target);
  }

  async function addAction(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedCase) return;
    const body: Record<string, unknown> = {
      action_type: actionForm.action_type,
      reference_id: actionForm.reference_id,
      external_reference: actionForm.external_reference,
      reason: actionForm.reason,
      evidence: { reference: actionForm.evidence_reference },
    };
    if (actionForm.action_type === "CREDIT_RESTORE") body.amount_usd = actionForm.amount;
    if (actionForm.action_type === "MONETARY_REFUND") {
      const value = Number(actionForm.amount);
      body.amount_minor = Number.isFinite(value) ? Math.round(value * 100) : null;
    }
    await run("action-add", () => api(`/api/v1/admin/legal/cases/${encodeURIComponent(selectedCase.id)}/actions`, {
      method: "POST",
      idempotencyKey: newIdempotencyKey(),
      body,
    }), "Remedy action proposed.");
    setActionForm({ action_type: "CREDIT_RESTORE", amount: "", reference_id: "", external_reference: "", reason: "", evidence_reference: "" });
    await refreshSelectedCase(selectedCase.id);
  }

  function reviewAction(actionId: string, decision: "APPROVE" | "REJECT") {
    if (!selectedCase) return;
    void run(`action:${actionId}`, () => api(`/api/v1/admin/legal/actions/${encodeURIComponent(actionId)}/review`, { method: "POST", body: { decision } }), `Action ${decision.toLowerCase()}d.`).then(() => refreshSelectedCase(selectedCase.id));
  }

  function executeAction(action: LegalAction) {
    if (!selectedCase) return;
    const providerRefund = action.action_type === "MONETARY_REFUND";
    if (providerRefund && !window.confirm("This will invoke the existing Revolut refund primitive with the action idempotency key. Continue?")) return;
    void run(`execute:${action.id}`, () => api(`/api/v1/admin/legal/actions/${encodeURIComponent(action.id)}/execute`, { method: "POST", body: { confirm_provider_refund: providerRefund } }), "Remedy action executed or recorded.").then(() => refreshSelectedCase(selectedCase.id));
  }

  function approveCase() {
    if (!selectedCase) return;
    const basis = window.prompt("Record the factual and legal approval basis") ?? "";
    void run(`case:${selectedCase.id}:approve`, () => api(`/api/v1/admin/legal/cases/${encodeURIComponent(selectedCase.id)}/approve`, { method: "POST", body: { confirm_approval: true, decision_basis: basis } }), "Compensation case approved.").then(() => refreshSelectedCase(selectedCase.id));
  }

  function completeCase() {
    if (!selectedCase) return;
    void run(`case:${selectedCase.id}:complete`, () => api(`/api/v1/admin/legal/cases/${encodeURIComponent(selectedCase.id)}/complete`, { method: "POST", body: { confirm_completion: true } }), "Compensation case completed.").then(() => refreshSelectedCase(selectedCase.id));
  }

  function rejectCase() {
    if (!selectedCase) return;
    const basis = window.prompt("Record why the case is rejected") ?? "";
    void run(`case:${selectedCase.id}:reject`, () => api(`/api/v1/admin/legal/cases/${encodeURIComponent(selectedCase.id)}/reject`, { method: "POST", body: { confirm_rejection: true, decision_basis: basis } }), "Compensation case rejected.").then(() => refreshSelectedCase(selectedCase.id));
  }

  function openVendor(vendor: LegalOverview["vendors"][number]) {
    setVendorEdit(vendor);
    setVendorForm({
      contract_status: vendor.contract_status,
      verification_status: vendor.verification_status,
      processing_location: vendor.processing_location,
      transfer_mechanism: vendor.transfer_mechanism,
      evidence_reference: vendor.evidence_reference,
      notes: vendor.notes,
    });
  }

  async function saveVendor(event: React.FormEvent) {
    event.preventDefault();
    if (!vendorEdit) return;
    await run(`vendor:${vendorEdit.id}`, () => api(`/api/v1/admin/legal/vendors/${encodeURIComponent(vendorEdit.id)}`, { method: "PUT", body: vendorForm }), "Vendor register evidence updated.");
    setVendorEdit(null);
  }

  async function saveRetention(event: React.FormEvent) {
    event.preventDefault();
    if (!retentionEdit) return;
    await run(`retention:${retentionEdit.data_class}`, () => api(`/api/v1/admin/legal/retention/policies/${encodeURIComponent(retentionEdit.data_class)}`, { method: "PUT", body: { retention_days: Number(retentionDays), enabled: retentionEnabled, change_reason: retentionReason } }), "Retention policy updated.");
    setRetentionEdit(null);
  }

  return (
    <main className="app-page admin-page legal-admin-page">
      <div className="container app-content legal-admin-content">
        <PageHeader
          eyebrow="Operations · Legal"
          title="Legal operations"
          description="Versioned acceptances, consumer withdrawal, privacy and closure requests, scoped holds, compensation and vendor evidence."
          actions={<Button variant="secondary" size="sm" onClick={legal.reload}><RefreshCw size={14} /> Refresh</Button>}
        />
        {error && <Notice tone="danger" title="Legal operation failed">{error}</Notice>}
        {notice && <Notice tone="success" title="Recorded">{notice}</Notice>}
        <div className="admin-stat-grid legal-admin-stats">
          <Stat label="Open withdrawals" value={String(data.summary.withdrawals_open ?? 0)} detail="Consumer receipt and review" />
          <Stat label="Open closures" value={String(data.summary.closure_requests_open ?? 0)} detail="Account lifecycle" />
          <Stat label="Open privacy" value={String(data.summary.privacy_requests_open ?? 0)} detail="Response-period control" />
          <Stat label="Compensation" value={String(data.summary.open_compensation_cases ?? 0)} detail="Linked remedy cases" />
          <Stat label="Active holds" value={String(data.summary.active_legal_holds ?? 0)} detail="Scoped retention" />
          <Stat label="Vendor gaps" value={String(data.summary.vendor_contract_confirmations_required ?? 0)} detail="Contract evidence required" />
        </div>
        <Tabs
          tabs={[
            { id: "requests", label: "Requests" },
            { id: "compensation", label: "Compensation" },
            { id: "holds", label: "Legal holds" },
            { id: "retention", label: "Retention" },
            { id: "vendors", label: "Vendor register" },
          ]}
          active={tab}
          onChange={(value) => setTab(value as LegalTab)}
        />

        {tab === "requests" && (
          <>
            <Card className="table-card legal-admin-table">
              <div className="card-heading"><div><h2>Consumer withdrawals</h2><p>Every request has an immutable receipt. A matched approval creates a linked compensation case.</p></div><UndoIcon /></div>
              {data.withdrawals.length === 0 ? <EmptyState title="No withdrawal requests" description="The public and authenticated functions are available." /> : <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Consumer</th><th>Contract</th><th>Received</th><th>Period</th><th>Status</th><th></th></tr></thead><tbody>{data.withdrawals.map((item) => <tr key={item.id}><td><strong>{item.consumer_name}</strong><small>{item.customer_email || "Unmatched contact"}</small></td><td><code>{item.contract_reference}</code><small>{item.service_description}</small></td><td>{formatDate(item.received_at)}<small>{item.receipt_reference}</small></td><td>{item.period_expires_at ? formatDate(item.period_expires_at) : "Review required"}</td><td><Badge tone={tone(item.status)}>{item.status}</Badge><small>{item.decision_basis}</small></td><td><Button size="sm" variant="secondary" disabled={Boolean(busy)} onClick={() => reviewWithdrawal(item.id, item.status)}>Review</Button></td></tr>)}</tbody></table></div>}
            </Card>
            <Card className="table-card legal-admin-table">
              <div className="card-heading"><div><h2>Account closure requests</h2><p>Completion revokes access but retains statutory financial and audit records.</p></div><ArchiveRestore size={20} /></div>
              {data.closures.length === 0 ? <EmptyState title="No closure requests" description="No customer has requested account closure." /> : <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Account</th><th>Status</th><th>Active instances</th><th>Created</th><th>Decision</th><th></th></tr></thead><tbody>{data.closures.map((item) => <tr key={item.id}><td>{item.customer_email}</td><td><Badge tone={tone(item.status)}>{item.status}</Badge></td><td>{item.active_instance_count}</td><td>{formatDate(item.created_at)}</td><td>{item.decision_note || "Pending"}</td><td><Button size="sm" variant="secondary" disabled={Boolean(busy)} onClick={() => updateClosure(item.id)}>Update</Button></td></tr>)}</tbody></table></div>}
            </Card>
            <Card className="table-card legal-admin-table">
              <div className="card-heading"><div><h2>Privacy requests</h2><p>Controller export, correction, objection, deletion and statutory period tracking.</p></div><ClipboardList size={20} /></div>
              {data.privacy_requests.length === 0 ? <EmptyState title="No privacy requests" description="New requests appear here immediately." /> : <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Account</th><th>Type</th><th>Received</th><th>Due</th><th>Status</th><th></th></tr></thead><tbody>{data.privacy_requests.map((item) => <tr key={item.id}><td>{item.customer_email}</td><td><strong>{item.request_type}</strong></td><td>{formatDate(item.received_at)}</td><td>{formatDate(item.extended_until || item.due_at)}</td><td><Badge tone={tone(item.status)}>{item.status}</Badge><small>{item.response_summary}</small></td><td><Button size="sm" variant="secondary" disabled={Boolean(busy)} onClick={() => updatePrivacy(item.id, item.request_type)}>Update</Button></td></tr>)}</tbody></table></div>}
            </Card>
          </>
        )}

        {tab === "compensation" && (
          <Card className="table-card legal-admin-table">
            <div className="card-heading"><div><h2>Compensation and billing correction cases</h2><p>Actions link to the existing ledger, refund and invoice records. One case never duplicates an executed remedy.</p></div><Button size="sm" onClick={() => setCaseOpen(true)}><Plus size={14} /> New case</Button></div>
            {data.compensation_cases.length === 0 ? <EmptyState title="No compensation cases" description="Create a case for a verified infrastructure incident, billing error or approved voluntary remedy." /> : <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Account</th><th>Type</th><th>Status</th><th>Actions</th><th>Updated</th><th></th></tr></thead><tbody>{data.compensation_cases.map((item) => <tr key={item.id}><td>{item.customer_email}<small>{item.summary}</small></td><td>{item.case_type.replaceAll("_", " ")}</td><td><Badge tone={tone(item.status)}>{item.status}</Badge></td><td>{item.actions.length}</td><td>{formatDate(item.completed_at || item.created_at)}</td><td><Button size="sm" variant="secondary" onClick={() => setSelectedCase(item)}>Open</Button></td></tr>)}</tbody></table></div>}
          </Card>
        )}

        {tab === "holds" && (
          <Card className="table-card legal-admin-table">
            <div className="card-heading"><div><h2>Scoped legal holds</h2><p>Holds block only the identified account or records and must be reviewed within 90 days.</p></div><Button size="sm" onClick={() => setHoldOpen(true)}><Plus size={14} /> Create hold</Button></div>
            {data.legal_holds.length === 0 ? <EmptyState title="No legal holds" description="No records are under an administrative preservation hold." /> : <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Account</th><th>Scope</th><th>Classification</th><th>Reason</th><th>Review</th><th>Status</th><th></th></tr></thead><tbody>{data.legal_holds.map((item) => <tr key={item.id}><td>{item.customer_email || "Unassigned"}</td><td><strong>{item.scope_type}</strong><small>{item.data_category}</small></td><td>{item.classification}</td><td>{item.reason}</td><td>{formatDate(item.review_at)}</td><td><Badge tone={tone(item.status)}>{item.status}</Badge><small>{item.release_reason}</small></td><td>{item.status === "ACTIVE" && <Button size="sm" variant="danger" onClick={() => { const reason = window.prompt("Record why the hold may be released") ?? ""; if (reason) void run(`hold:${item.id}`, () => api(`/api/v1/admin/legal/holds/${encodeURIComponent(item.id)}/release`, { method: "POST", body: { release_reason: reason } }), "Legal hold released."); }}>Release</Button>}</td></tr>)}</tbody></table></div>}
          </Card>
        )}

        {tab === "retention" && (
          <>
            <Card className="table-card legal-admin-table">
              <div className="card-heading"><div><h2>Retention policies</h2><p>Preserve-only finance and tax policies cannot be enabled for disposal. Active holds are always excluded.</p></div><div className="legal-inline-actions"><Button size="sm" variant="secondary" disabled={Boolean(busy)} onClick={() => void run("retention-dry", () => api("/api/v1/admin/legal/retention/run", { method: "POST", body: { dry_run: true } }), "Retention dry run completed.")}>Dry run</Button></div></div>
              <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Data class</th><th>Days</th><th>Automatic</th><th>Legal basis</th><th>Last run</th><th></th></tr></thead><tbody>{data.retention_policies.map((item) => <tr key={item.data_class}><td><strong>{item.data_class.replaceAll("_", " ")}</strong><small>{item.description}</small></td><td>{item.retention_days} <small>min {item.minimum_days}</small></td><td><Badge tone={item.enabled ? "green" : "neutral"}>{item.enabled ? "Enabled" : "Disabled"}</Badge></td><td>{item.legal_basis}</td><td>{item.last_run_at ? formatDate(item.last_run_at) : "Never"}</td><td><Button size="sm" variant="secondary" onClick={() => { setRetentionEdit(item); setRetentionDays(String(item.retention_days)); setRetentionEnabled(item.enabled); setRetentionReason(""); }}>Configure</Button></td></tr>)}</tbody></table></div>
            </Card>
            <Card className="table-card legal-admin-table">
              <div className="card-heading"><div><h2>Recent retention runs</h2><p>Dry runs never delete data. Apply runs include policy snapshots and held-record exclusions.</p></div><Database size={20} /></div>
              {data.retention_runs.length === 0 ? <EmptyState title="No retention runs" description="Run a dry run before enabling automatic disposal." /> : <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Started</th><th>Mode</th><th>Candidates</th><th>Deleted</th><th>Status</th></tr></thead><tbody>{data.retention_runs.map((item) => <tr key={item.id}><td>{formatDate(item.started_at)}</td><td><Badge tone={item.dry_run ? "blue" : "amber"}>{item.dry_run ? "Dry run" : "Apply"}</Badge></td><td>{item.total_candidates}</td><td>{item.total_deleted}</td><td><Badge tone={tone(item.status)}>{item.status}</Badge></td></tr>)}</tbody></table></div>}
            </Card>
          </>
        )}

        {tab === "vendors" && (
          <Card className="table-card legal-admin-table">
            <div className="card-heading"><div><h2>Vendor and data-processing register</h2><p>Public roles are verified from provider sources. Contract confirmation and transfer evidence remain explicit gates.</p></div><Scale size={20} /></div>
            <div className="responsive-table" tabIndex={0}><table><thead><tr><th>Vendor</th><th>Role</th><th>Location / transfer</th><th>Contract</th><th>Verification</th><th>Review</th><th></th></tr></thead><tbody>{data.vendors.map((item) => <tr key={item.id}><td><strong>{item.vendor_name}</strong><small>{item.legal_entity}</small></td><td>{item.role.replaceAll("_", " ")}</td><td>{item.processing_location}<small>{item.transfer_mechanism}</small></td><td><Badge tone={tone(item.contract_status)}>{item.contract_status.replaceAll("_", " ")}</Badge></td><td><Badge tone={tone(item.verification_status)}>{item.verification_status.replaceAll("_", " ")}</Badge></td><td>{formatDate(item.next_review_at)}</td><td><Button size="sm" variant="secondary" onClick={() => openVendor(item)}>Review</Button></td></tr>)}</tbody></table></div>
          </Card>
        )}
      </div>

      <Modal open={holdOpen} title="Create scoped legal hold" description="Limit the hold to an account or named data category and schedule review within 90 days." onClose={() => setHoldOpen(false)} size="wide">
        <form className="legal-admin-modal" onSubmit={(event) => void createHold(event)}>
          <Field label="Account" htmlFor="hold-user"><select id="hold-user" required value={holdForm.user_id} onChange={(event) => setHoldForm({ ...holdForm, user_id: event.target.value })}><option value="">Select account</option>{data.accounts.map((item) => <option key={item.id} value={item.id}>{item.email}</option>)}</select></Field>
          <div className="legal-form-grid"><Field label="Scope" htmlFor="hold-scope"><select id="hold-scope" value={holdForm.scope_type} onChange={(event) => setHoldForm({ ...holdForm, scope_type: event.target.value })}><option value="ACCOUNT">Account</option><option value="DATA_CATEGORY">Data category</option></select></Field><Field label="Classification" htmlFor="hold-class"><select id="hold-class" value={holdForm.classification} onChange={(event) => setHoldForm({ ...holdForm, classification: event.target.value })}>{["FINANCIAL", "SECURITY", "LITIGATION", "AUTHORITY", "TAX", "LEGAL_CLAIM"].map((item) => <option key={item}>{item}</option>)}</select></Field></div>
          {holdForm.scope_type === "DATA_CATEGORY" && <Field label="Data category" htmlFor="hold-category"><input id="hold-category" required value={holdForm.data_category} onChange={(event) => setHoldForm({ ...holdForm, data_category: event.target.value })} /></Field>}
          <Field label="Specific reason" htmlFor="hold-reason"><textarea id="hold-reason" required rows={3} value={holdForm.reason} onChange={(event) => setHoldForm({ ...holdForm, reason: event.target.value })} /></Field>
          <div className="legal-form-grid"><Field label="Authority reference" htmlFor="hold-authority"><input id="hold-authority" value={holdForm.authority_reference} onChange={(event) => setHoldForm({ ...holdForm, authority_reference: event.target.value })} /></Field><Field label="Evidence reference" htmlFor="hold-evidence"><input id="hold-evidence" value={holdForm.evidence_reference} onChange={(event) => setHoldForm({ ...holdForm, evidence_reference: event.target.value })} /></Field><Field label="Review in days" htmlFor="hold-days"><input id="hold-days" type="number" min="1" max="90" value={holdForm.review_days} onChange={(event) => setHoldForm({ ...holdForm, review_days: event.target.value })} /></Field></div>
          <div className="billing5-modal-actions"><Button type="button" variant="ghost" onClick={() => setHoldOpen(false)}>Cancel</Button><Button type="submit" disabled={busy === "hold-create"}>Create hold</Button></div>
        </form>
      </Modal>

      <Modal open={caseOpen} title="Create compensation case" description="Record facts before proposing a financial action. This never creates a real payment by itself." onClose={() => setCaseOpen(false)} size="wide">
        <form className="legal-admin-modal" onSubmit={(event) => void createCase(event)}>
          <div className="legal-form-grid"><Field label="Customer account" htmlFor="case-user"><select id="case-user" required value={caseForm.user_id} onChange={(event) => setCaseForm({ ...caseForm, user_id: event.target.value })}><option value="">Select account</option>{data.accounts.map((item) => <option key={item.id} value={item.id}>{item.email}</option>)}</select></Field><Field label="Case type" htmlFor="case-type"><select id="case-type" value={caseForm.case_type} onChange={(event) => setCaseForm({ ...caseForm, case_type: event.target.value })}>{["INFRASTRUCTURE_INCIDENT", "BILLING_ERROR", "DUPLICATE_CHARGE", "SERVICE_DISCONTINUATION", "WITHDRAWAL", "OTHER"].map((item) => <option key={item}>{item}</option>)}</select></Field></div>
          <Field label="Incident or internal reference" htmlFor="case-reference"><input id="case-reference" value={caseForm.incident_reference} onChange={(event) => setCaseForm({ ...caseForm, incident_reference: event.target.value })} /></Field>
          <Field label="Factual summary" htmlFor="case-summary"><textarea id="case-summary" required minLength={8} rows={3} value={caseForm.summary} onChange={(event) => setCaseForm({ ...caseForm, summary: event.target.value })} /></Field>
          <Field label="Requested remedy" htmlFor="case-remedy"><input id="case-remedy" value={caseForm.requested_remedy} onChange={(event) => setCaseForm({ ...caseForm, requested_remedy: event.target.value })} /></Field>
          <div className="billing5-modal-actions"><Button type="button" variant="ghost" onClick={() => setCaseOpen(false)}>Cancel</Button><Button type="submit" disabled={busy === "case-create"}>Create case</Button></div>
        </form>
      </Modal>

      <Modal open={Boolean(selectedCase)} title={selectedCase ? `Case ${selectedCase.id.slice(0, 14)}` : "Compensation case"} description={selectedCase?.summary} onClose={() => setSelectedCase(null)} size="wide">
        {selectedCase && <div className="legal-case-modal">
          <div className="legal-case-summary"><Badge tone={tone(selectedCase.status)}>{selectedCase.status}</Badge><span>{selectedCase.customer_email}</span><span>{selectedCase.case_type.replaceAll("_", " ")}</span></div>
          <div className="legal-case-actions">
            {selectedCase.actions.length === 0 ? <EmptyState title="No remedy actions" description="Propose a ledger correction, provider refund, invoice correction or no-action decision." /> : selectedCase.actions.map((action) => (
              <div className="legal-case-action" key={action.id}>
                <div><strong>{action.action_type.replaceAll("_", " ")}</strong><small>{action.reason}</small><small>{action.reference_id} {action.external_reference}</small><small>{action.failure_reason}</small></div>
                <div><Badge tone={tone(action.status)}>{action.status}</Badge>{action.amount_units !== null && <code>{formatUsd(action.amount_units / 100000000, 2)}</code>}{action.amount_minor !== null && <code>{(action.amount_minor / 100).toFixed(2)} {action.currency}</code>}</div>
                <div className="legal-inline-actions">
                  {action.status === "PROPOSED" && <><Button size="sm" variant="secondary" disabled={Boolean(busy)} onClick={() => reviewAction(action.id, "APPROVE")}>Approve</Button><Button size="sm" variant="ghost" disabled={Boolean(busy)} onClick={() => reviewAction(action.id, "REJECT")}>Reject</Button></>}
                  {action.status === "APPROVED" && <Button size="sm" disabled={Boolean(busy)} onClick={() => executeAction(action)}>Execute</Button>}
                  {action.status === "FAILED" && <Button size="sm" variant="secondary" disabled={Boolean(busy)} onClick={() => { if (!selectedCase) return; void run(`retry:${action.id}`, () => api(`/api/v1/admin/legal/actions/${encodeURIComponent(action.id)}/review`, { method: "POST", body: { decision: "RETRY" } }), "Failed action returned to approved for idempotent retry.").then(() => refreshSelectedCase(selectedCase.id)); }}>Retry</Button>}
                </div>
              </div>
            ))}
          </div>
          {!["COMPLETED", "REJECTED", "WITHDRAWN"].includes(selectedCase.status) && (
            <form className="legal-action-form" onSubmit={(event) => void addAction(event)}>
              <h3>Propose remedy action</h3>
              <div className="legal-form-grid"><Field label="Action" htmlFor="action-type"><select id="action-type" value={actionForm.action_type} onChange={(event) => setActionForm({ ...actionForm, action_type: event.target.value })}>{["CREDIT_RESTORE", "MONETARY_REFUND", "INVOICE_CORRECTION", "NO_ACTION"].map((item) => <option key={item}>{item}</option>)}</select></Field><Field label="Amount" htmlFor="action-amount" hint="USD for credit; major currency units for provider refund"><input id="action-amount" inputMode="decimal" disabled={actionForm.action_type === "INVOICE_CORRECTION" || actionForm.action_type === "NO_ACTION"} value={actionForm.amount} onChange={(event) => setActionForm({ ...actionForm, amount: event.target.value.replace(/[^0-9.-]/g, "") })} /></Field><Field label="Payment or invoice ID" htmlFor="action-reference"><input id="action-reference" disabled={actionForm.action_type === "CREDIT_RESTORE" || actionForm.action_type === "NO_ACTION"} value={actionForm.reference_id} onChange={(event) => setActionForm({ ...actionForm, reference_id: event.target.value })} /></Field></div>
              {actionForm.action_type === "INVOICE_CORRECTION" && <Field label="Verified storno or credit-note reference" htmlFor="action-external"><input id="action-external" required value={actionForm.external_reference} onChange={(event) => setActionForm({ ...actionForm, external_reference: event.target.value })} /></Field>}
              <Field label="Action reason" htmlFor="action-reason"><textarea id="action-reason" required rows={2} value={actionForm.reason} onChange={(event) => setActionForm({ ...actionForm, reason: event.target.value })} /></Field>
              <Field label="Evidence reference" htmlFor="action-evidence"><input id="action-evidence" value={actionForm.evidence_reference} onChange={(event) => setActionForm({ ...actionForm, evidence_reference: event.target.value })} /></Field>
              <Button type="submit" disabled={busy === "action-add"}>Propose action</Button>
            </form>
          )}
          <div className="billing5-modal-actions billing5-modal-actions-split">
            <div>{selectedCase.status === "OPEN" && <Button variant="ghost" onClick={rejectCase}>Reject case</Button>}</div>
            <div>
              {selectedCase.status !== "APPROVED" && selectedCase.status !== "COMPLETED" && <Button variant="secondary" onClick={approveCase}>Approve case</Button>}
              {selectedCase.status === "APPROVED" && <Button onClick={completeCase}>Complete case</Button>}
            </div>
          </div>
        </div>}
      </Modal>

      <Modal open={Boolean(retentionEdit)} title="Configure retention policy" description={retentionEdit?.description} onClose={() => setRetentionEdit(null)}>
        {retentionEdit && <form className="legal-admin-modal" onSubmit={(event) => void saveRetention(event)}>
          <Notice tone="warning" title="Conservative disposal only">Financial and tax records stay preserve-only. Active legal holds always skip matching user records.</Notice>
          <Field label={`Retention days (minimum ${retentionEdit.minimum_days})`} htmlFor="retention-days"><input id="retention-days" type="number" min={retentionEdit.minimum_days} max="36500" required value={retentionDays} onChange={(event) => setRetentionDays(event.target.value)} /></Field>
          <label className="check-field"><input type="checkbox" checked={retentionEnabled} disabled={retentionEdit.data_class === "FINANCIAL_AND_TAX_RECORDS"} onChange={(event) => setRetentionEnabled(event.target.checked)} /><span>Enable automatic disposal for this data class</span></label>
          <Field label="Change reason" htmlFor="retention-change-reason"><textarea id="retention-change-reason" rows={2} required minLength={8} value={retentionReason} onChange={(event) => setRetentionReason(event.target.value)} /></Field>
          <div className="billing5-modal-actions"><Button type="button" variant="ghost" onClick={() => setRetentionEdit(null)}>Cancel</Button><Button type="submit" disabled={busy.startsWith("retention:")}>Save policy</Button></div>
        </form>}
      </Modal>

      <Modal open={Boolean(vendorEdit)} title={vendorEdit ? `Review ${vendorEdit.vendor_name}` : "Vendor"} description="Record verified contract and transfer evidence. Never paste credentials or secret values." onClose={() => setVendorEdit(null)} size="wide">
        {vendorEdit && <form className="legal-admin-modal" onSubmit={(event) => void saveVendor(event)}>
          <div className="legal-form-grid"><Field label="Contract status" htmlFor="vendor-contract"><select id="vendor-contract" value={vendorForm.contract_status} onChange={(event) => setVendorForm({ ...vendorForm, contract_status: event.target.value })}>{["VERIFIED_EXECUTED", "PUBLIC_TERMS_ONLY", "CONTRACT_CONFIRMATION_REQUIRED", "NOT_A_SUBPROCESSOR"].map((item) => <option key={item}>{item}</option>)}</select></Field><Field label="Verification" htmlFor="vendor-verification"><select id="vendor-verification" value={vendorForm.verification_status} onChange={(event) => setVendorForm({ ...vendorForm, verification_status: event.target.value })}>{["VERIFIED_PUBLIC", "VERIFIED_CORESOME_EVIDENCE", "EXTERNAL_ACTION_REQUIRED"].map((item) => <option key={item}>{item}</option>)}</select></Field></div>
          <Field label="Processing location" htmlFor="vendor-location"><textarea id="vendor-location" rows={2} required value={vendorForm.processing_location} onChange={(event) => setVendorForm({ ...vendorForm, processing_location: event.target.value })} /></Field>
          <Field label="Transfer mechanism" htmlFor="vendor-transfer"><textarea id="vendor-transfer" rows={2} required value={vendorForm.transfer_mechanism} onChange={(event) => setVendorForm({ ...vendorForm, transfer_mechanism: event.target.value })} /></Field>
          <Field label="Protected evidence reference" htmlFor="vendor-evidence"><input id="vendor-evidence" value={vendorForm.evidence_reference} onChange={(event) => setVendorForm({ ...vendorForm, evidence_reference: event.target.value })} placeholder="Approved upload ID or owner-controlled contract record; never a secret" /></Field>
          <Field label="Review notes" htmlFor="vendor-notes"><textarea id="vendor-notes" rows={3} value={vendorForm.notes} onChange={(event) => setVendorForm({ ...vendorForm, notes: event.target.value })} /></Field>
          <div className="billing5-modal-actions"><Button type="button" variant="ghost" onClick={() => setVendorEdit(null)}>Cancel</Button><Button type="submit" disabled={busy.startsWith("vendor:")}>Save review</Button></div>
        </form>}
      </Modal>
    </main>
  );
}

function UndoIcon() {
  return <FileWarning size={20} aria-hidden="true" />;
}
