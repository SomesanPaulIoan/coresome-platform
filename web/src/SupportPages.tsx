import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CircleDot,
  Clock3,
  Filter,
  LifeBuoy,
  Mail,
  MessageSquare,
  Paperclip,
  Plus,
  RefreshCw,
  Send,
  Server,
  ShieldCheck,
  UserRound,
} from "lucide-react";
import { api, apiErrorTitle, ApiError, formatDate } from "./api";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorState,
  Field,
  LinkButton,
  LoadingBlock,
  Modal,
  Notice,
  PageHeader,
  StatusBadge,
} from "./components";
import { formatGpuModels } from "./gpu";
import { useApi } from "./hooks";
import { Link, useRouter } from "./router";
import type {
  Deployment,
  EmailEnquiriesResponse,
  EmailEnquiryDetail,
  EmailEnquirySummary,
  SupportCategory,
  SupportMessage,
  SupportStatus,
  SupportTicketDetail,
  SupportTicketsResponse,
  User,
} from "./types";

const CATEGORY_OPTIONS: Array<{ value: SupportCategory; label: string }> = [
  { value: "technical_issue", label: "Technical issue" },
  { value: "deployment_issue", label: "Deployment issue" },
  { value: "billing", label: "Billing" },
  { value: "account_security", label: "Account and security" },
  { value: "general_inquiry", label: "General inquiry" },
];

const STATUS_OPTIONS: Array<{ value: SupportStatus; label: string }> = [
  { value: "OPEN", label: "Open" },
  { value: "WAITING_FOR_SUPPORT", label: "Waiting for support" },
  { value: "WAITING_FOR_CUSTOMER", label: "Waiting for customer" },
  { value: "RESOLVED", label: "Resolved" },
  { value: "CLOSED", label: "Closed" },
];

export function SupportStatusBadge({ status }: { status: SupportStatus }) {
  const tone =
    status === "RESOLVED"
      ? "green"
      : status === "CLOSED"
        ? "neutral"
        : status === "WAITING_FOR_CUSTOMER"
          ? "cyan"
          : status === "WAITING_FOR_SUPPORT"
            ? "amber"
            : "blue";
  const label = STATUS_OPTIONS.find((item) => item.value === status)?.label ?? status;
  return <Badge tone={tone}>{label}</Badge>;
}

function notifySupportRead() {
  window.dispatchEvent(new Event("coresome:notifications"));
}

export function SupportConversation({
  messages,
  attachmentBase = "/api/v1/support/attachments",
}: {
  messages: SupportMessage[];
  attachmentBase?: string;
}) {
  if (!messages.length) {
    return <EmptyState title="No messages" description="This ticket has no conversation history yet." />;
  }
  return (
    <div className="support-conversation" aria-label="Ticket conversation">
      {messages.map((message) => (
        <article
          key={message.id}
          className={`support-message support-message-${message.author_role}`}
        >
          <div className="support-message-meta">
            <span className="support-message-avatar" aria-hidden="true">
              {message.author_role === "system" ? (
                <CheckCircle2 size={15} />
              ) : message.author_role === "admin" ? (
                <ShieldCheck size={15} />
              ) : (
                <UserRound size={15} />
              )}
            </span>
            <strong>{message.author_name}</strong>
            {message.source === "email" && (
              <span className="support-channel-label">Email</span>
            )}
            <time dateTime={message.created_at ? String(message.created_at) : undefined}>
              {formatDate(message.created_at)}
            </time>
          </div>
          <p>{message.body}</p>
          {(message.attachments?.length ?? 0) > 0 && (
            <div className="support-attachments">
              {message.attachments?.map((attachment) => (
                <a
                  key={attachment.id}
                  href={`${attachmentBase}/${encodeURIComponent(attachment.id)}`}
                  className="support-attachment"
                >
                  <Paperclip size={13} />
                  <span>{attachment.filename}</span>
                  <small>{Math.max(1, Math.round(attachment.size_bytes / 1024))} KiB</small>
                </a>
              ))}
            </div>
          )}
        </article>
      ))}
    </div>
  );
}

export function SupportListPage({ user }: { user: User }) {
  const { navigate, query: routeQuery } = useRouter();
  const context = routeQuery.get("feedback");
  const feedbackContext = context === "dashboard" || context === "deployment" ? context : null;
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [offset, setOffset] = useState(0);
  const [createOpen, setCreateOpen] = useState(false);
  const limit = 25;
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (status) query.set("status", status);
  if (category) query.set("category", category);
  const tickets = useApi<SupportTicketsResponse>(`/api/v1/support/tickets?${query}`);
  const instances = useApi<{ instances: Deployment[] }>(
    createOpen && user.can_deploy && !feedbackContext ? "/api/v1/instances" : null,
  );
  const [subject, setSubject] = useState("");
  const [newCategory, setNewCategory] = useState<SupportCategory>("technical_issue");
  const [description, setDescription] = useState("");
  const [deploymentId, setDeploymentId] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const timer = window.setInterval(tickets.reload, 30_000);
    return () => window.clearInterval(timer);
  }, [tickets.reload]);

  function closeForm() {
    if (busy) return;
    if (feedbackContext) {
      setDescription("");
      setError("");
      navigate("/dashboard/support", { replace: true });
    } else {
      setCreateOpen(false);
    }
  }

  async function createTicket(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const created = await api<SupportTicketDetail>("/api/v1/support/tickets", {
        method: "POST",
        body: feedbackContext ? { feedback_context: feedbackContext, description } : {
          subject,
          category: newCategory,
          description,
          deployment_id: deploymentId || null,
        },
      });
      setCreateOpen(false);
      setSubject("");
      setDescription("");
      setDeploymentId("");
      navigate(`/dashboard/support/${created.id}`, { replace: Boolean(feedbackContext) });
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Your message could not be sent.");
    } finally {
      setBusy(false);
    }
  }

  const activeFilters = Boolean(status || category);
  return (
    <main className="app-page support-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Help"
          title="Support"
          description="Create a private ticket, associate an owned instance, and continue the conversation here."
          actions={
            <Button onClick={() => setCreateOpen(true)}>
              <Plus size={16} /> New ticket
            </Button>
          }
        />
        <Notice tone="info" title="Workspace and email support">
          Replies appear in this conversation and in the notification bell.
          Support messages and replies are also delivered through{" "}
          <strong>support@coresome.eu</strong> when you reply by email.
        </Notice>
        <div className="support-toolbar">
          <div className="support-filters">
            <label>
              Status
              <select
                value={status}
                onChange={(event) => {
                  setStatus(event.target.value);
                  setOffset(0);
                }}
              >
                <option value="">All statuses</option>
                {STATUS_OPTIONS.map((item) => (
                  <option key={item.value} value={item.value}>{item.label}</option>
                ))}
              </select>
            </label>
            <label>
              Category
              <select
                value={category}
                onChange={(event) => {
                  setCategory(event.target.value);
                  setOffset(0);
                }}
              >
                <option value="">All categories</option>
                {CATEGORY_OPTIONS.map((item) => (
                  <option key={item.value} value={item.value}>{item.label}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="support-toolbar-actions">
            {activeFilters && (
              <Button
                variant="quiet"
                size="sm"
                onClick={() => {
                  setStatus("");
                  setCategory("");
                  setOffset(0);
                }}
              >
                Clear filters
              </Button>
            )}
            <Button variant="secondary" size="sm" onClick={tickets.reload} disabled={tickets.loading}>
              <RefreshCw size={14} /> Refresh
            </Button>
          </div>
        </div>
        <Card className="support-list-card">
          {tickets.loading && !tickets.data && <LoadingBlock label="Loading support tickets" />}
          {tickets.error && <ErrorState title={apiErrorTitle(tickets.error, "Support tickets unavailable")} message={tickets.error.message} retry={tickets.reload} />}
          {tickets.data && !tickets.loading && tickets.data.tickets.length === 0 && (
            <EmptyState
              icon={<LifeBuoy size={27} />}
              title={activeFilters ? "No tickets match these filters" : "No support tickets yet"}
              description={
                activeFilters
                  ? "Clear the filters to review all tickets on your account."
                  : "Open a ticket when you need help with an instance, deployment, billing, or account access."
              }
              action={
                activeFilters ? (
                  <Button variant="secondary" onClick={() => { setStatus(""); setCategory(""); }}>
                    Clear filters
                  </Button>
                ) : (
                  <Button onClick={() => setCreateOpen(true)}><Plus size={15} /> New ticket</Button>
                )
              }
            />
          )}
          {tickets.data && tickets.data.tickets.length > 0 && (
            <div className="support-ticket-list">
              {tickets.data.tickets.map((ticket) => (
                <Link
                  key={ticket.id}
                  to={`/dashboard/support/${ticket.id}`}
                  className={`support-ticket-row ${ticket.unread ? "unread" : ""}`}
                >
                  <span className="support-ticket-icon">
                    {ticket.unread ? <CircleDot size={17} /> : <MessageSquare size={17} />}
                  </span>
                  <span className="support-ticket-main">
                    <strong>{ticket.subject}</strong>
                    <small>
                      {ticket.category_label} · {ticket.message_count} message
                      {ticket.message_count === 1 ? "" : "s"}
                      {ticket.deployment ? ` · ${ticket.deployment.name}` : ""}
                    </small>
                  </span>
                  <span className="support-ticket-status">
                    {ticket.unread && <span className="support-unread-label">Unread reply</span>}
                    <SupportStatusBadge status={ticket.status} />
                  </span>
                  <span className="support-ticket-date">
                    <small>Updated</small>
                    {formatDate(ticket.updated_at)}
                  </span>
                  <ChevronRight size={17} aria-hidden="true" />
                </Link>
              ))}
            </div>
          )}
          {tickets.data && (offset > 0 || tickets.data.has_more) && (
            <div className="pagination-bar">
              <span>{tickets.data.total} ticket{tickets.data.total === 1 ? "" : "s"}</span>
              <div>
                <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>
                  <ChevronLeft size={14} /> Previous
                </Button>
                <Button variant="secondary" size="sm" disabled={!tickets.data.has_more} onClick={() => setOffset(offset + limit)}>
                  Next <ChevronRight size={14} />
                </Button>
              </div>
            </div>
          )}
        </Card>
      </div>

      <Modal
        open={createOpen || Boolean(feedbackContext)}
        title={feedbackContext ? "Share Founding Beta feedback" : "Create a support ticket"}
        description={feedbackContext
          ? "Tell the Coresome team what worked and what was difficult."
          : "Share the information needed to investigate. Never include passwords, tokens, or private keys."}
        onClose={closeForm}
        footer={
          <>
            <Button variant="secondary" disabled={busy} onClick={closeForm}>Cancel</Button>
            <Button form="create-support-ticket" type="submit" disabled={busy || (!feedbackContext && subject.trim().length < 4) || description.trim().length < 10}>
              {busy ? "Sending…" : feedbackContext ? "Send feedback" : "Create ticket"}
            </Button>
          </>
        }
      >
        <form id="create-support-ticket" className="stack-form" onSubmit={createTicket}>
          {!feedbackContext && <>
          <Field label="Subject" htmlFor="support-subject">
            <input
              id="support-subject"
              data-autofocus
              value={subject}
              maxLength={140}
              required
              placeholder="A concise summary of the issue"
              onChange={(event) => setSubject(event.target.value)}
            />
          </Field>
          <Field label="Category" htmlFor="support-category">
            <select
              id="support-category"
              value={newCategory}
              onChange={(event) => setNewCategory(event.target.value as SupportCategory)}
            >
              {CATEGORY_OPTIONS.map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
          </Field>
          {user.can_deploy && (
            <Field
              label="Related instance (optional)"
              htmlFor="support-instance"
              hint="Only instances owned by this account can be associated."
            >
              <select
                id="support-instance"
                value={deploymentId}
                onChange={(event) => setDeploymentId(event.target.value)}
              >
                <option value="">No instance</option>
                {instances.data?.instances.map((instance) => (
                  <option key={instance.id} value={instance.id}>
                    {instance.name} · {instance.status} · {formatGpuModels(instance.gpu.models, instance.gpu.model, instance.gpu.count)}
                  </option>
                ))}
              </select>
            </Field>
          )}
          </>}
          <Field
            label={feedbackContext ? "Feedback" : "Description"}
            htmlFor="support-description"
            hint={feedbackContext
              ? "Leave out model prompts, workspace files, and credentials."
              : "Include what you expected, what happened, and the approximate UTC time."}
          >
            <textarea
              id="support-description"
              rows={7}
              maxLength={10000}
              required
              value={description}
              data-autofocus={feedbackContext ? true : undefined}
              onChange={(event) => setDescription(event.target.value)}
            />
          </Field>
          {error && <p className="form-error" role="alert">{error}</p>}
        </form>
      </Modal>
    </main>
  );
}

export function SupportTicketPage({ ticketId }: { ticketId: string }) {
  const ticket = useApi<SupportTicketDetail>(
    `/api/v1/support/tickets/${encodeURIComponent(ticketId)}`,
  );
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [closeOpen, setCloseOpen] = useState(false);

  useEffect(() => {
    const timer = window.setInterval(ticket.reload, 20_000);
    return () => window.clearInterval(timer);
  }, [ticket.reload]);

  useEffect(() => {
    if (ticket.data?.id === ticketId && ticket.data.unread === false) {
      notifySupportRead();
    }
  }, [ticket.data?.id, ticket.data?.unread, ticketId]);

  async function sendReply(event: React.FormEvent) {
    event.preventDefault();
    if (!reply.trim()) return;
    setBusy(true);
    setError("");
    try {
      await api(`/api/v1/support/tickets/${encodeURIComponent(ticketId)}/messages`, {
        method: "POST",
        body: { body: reply },
      });
      setReply("");
      ticket.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Reply could not be sent.");
    } finally {
      setBusy(false);
    }
  }

  async function closeTicket() {
    setBusy(true);
    setError("");
    try {
      await api(`/api/v1/support/tickets/${encodeURIComponent(ticketId)}/close`, {
        method: "POST",
        body: {},
      });
      setCloseOpen(false);
      ticket.reload();
      notifySupportRead();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Ticket could not be closed.");
    } finally {
      setBusy(false);
    }
  }

  if (ticket.loading && !ticket.data) {
    return (
      <main className="app-page"><div className="app-page-container"><LoadingBlock label="Loading ticket" /></div></main>
    );
  }
  if (ticket.error || !ticket.data) {
    return (
      <main className="app-page"><div className="app-page-container narrow">
        <ErrorState title="Ticket unavailable" message={ticket.error?.message ?? "This ticket could not be found."} retry={ticket.reload} />
        <LinkButton to="/dashboard/support" variant="secondary"><ArrowLeft size={15} /> Back to support</LinkButton>
      </div></main>
    );
  }
  const current = ticket.data;
  return (
    <main className="app-page support-detail-page">
      <div className="app-page-container narrow">
        <div className="instance-breadcrumb">
          <Link to="/dashboard/support"><ArrowLeft size={15} /> Support tickets</Link>
        </div>
        <header className="support-ticket-head">
          <div>
            <div className="support-title-row">
              <h1>{current.subject}</h1>
              <SupportStatusBadge status={current.status} />
            </div>
            <p>
              {current.category_label} · Opened {formatDate(current.created_at)} · {current.id}
            </p>
          </div>
          {current.can_close && (
            <Button variant="secondary" onClick={() => setCloseOpen(true)}>
              <CheckCircle2 size={16} /> Close ticket
            </Button>
          )}
        </header>
        {current.deployment && (
          <Card className="support-related-instance">
            <span className="icon-tile"><Server size={18} /></span>
            <div>
              <small>Related instance</small>
              <strong>{current.deployment.name}</strong>
            </div>
            <StatusBadge status={current.deployment.status} />
            <LinkButton to={`/dashboard/instances/${current.deployment.id}`} size="sm" variant="quiet">
              View instance <ChevronRight size={14} />
            </LinkButton>
          </Card>
        )}
        {current.status === "CLOSED" && (
          <Notice tone="info" title="Ticket closed">
            This conversation is read-only. Create a new ticket if you need further help.
          </Notice>
        )}
        <Card className="support-conversation-card">
          <SupportConversation messages={current.messages} />
        </Card>
        {current.can_reply ? (
          <Card className="support-reply-card">
            <form onSubmit={sendReply} className="stack-form">
              <Field label="Reply to support" htmlFor="support-reply" hint="Do not include passwords, tokens, private keys, or unrelated customer data.">
                <textarea
                  id="support-reply"
                  rows={4}
                  maxLength={10000}
                  value={reply}
                  placeholder="Add an update or answer the support team…"
                  onChange={(event) => setReply(event.target.value)}
                />
              </Field>
              {error && <p className="form-error" role="alert">{error}</p>}
              <div className="support-reply-actions">
                <small>Replying moves this ticket to “Waiting for support”.</small>
                <Button type="submit" disabled={busy || !reply.trim()}>
                  <Send size={15} /> {busy ? "Sending…" : "Send reply"}
                </Button>
              </div>
            </form>
          </Card>
        ) : null}
      </div>
      <Modal
        open={closeOpen}
        title="Close this ticket?"
        description="You will not be able to reply after closing it. You can create a new ticket later."
        onClose={() => !busy && setCloseOpen(false)}
        footer={
          <>
            <Button variant="secondary" disabled={busy} onClick={() => setCloseOpen(false)}>Cancel</Button>
            <Button disabled={busy} onClick={closeTicket}>{busy ? "Closing…" : "Close ticket"}</Button>
          </>
        }
      />
    </main>
  );
}

const ENQUIRY_STATUS_OPTIONS: Array<{
  value: EmailEnquirySummary["status"];
  label: string;
}> = [
  { value: "OPEN", label: "Open" },
  { value: "WAITING_FOR_ADMIN", label: "Waiting for Coresome" },
  { value: "WAITING_FOR_CUSTOMER", label: "Waiting for customer" },
  { value: "CLOSED", label: "Closed" },
];

export function AdminEmailInboxPanel({ adminId }: { adminId: string }) {
  const [identity, setIdentity] = useState("");
  const [status, setStatus] = useState("");
  const [offset, setOffset] = useState(0);
  const [selectedId, setSelectedId] = useState("");
  const [reply, setReply] = useState("");
  const [draftStatus, setDraftStatus] = useState<EmailEnquirySummary["status"] | "">("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const limit = 25;
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (identity) query.set("identity", identity);
  if (status) query.set("status", status);
  const enquiries = useApi<EmailEnquiriesResponse>(`/api/v1/admin/email/enquiries?${query}`);
  const detail = useApi<EmailEnquiryDetail>(
    selectedId ? `/api/v1/admin/email/enquiries/${encodeURIComponent(selectedId)}` : null,
  );

  useEffect(() => {
    if (!selectedId && enquiries.data?.enquiries.length) {
      setSelectedId(enquiries.data.enquiries[0].id);
    }
  }, [selectedId, enquiries.data]);

  useEffect(() => {
    if (!detail.data) return;
    setDraftStatus(detail.data.status);
    setReply("");
    enquiries.reload();
    // Reload the queue only when a different enquiry is opened.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail.data?.id]);

  async function sendReply(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedId || !reply.trim()) return;
    setBusy("reply");
    setError("");
    setNotice("");
    try {
      await api(`/api/v1/admin/email/enquiries/${encodeURIComponent(selectedId)}/messages`, {
        method: "POST",
        body: { body: reply },
      });
      setReply("");
      setNotice("Reply queued through the Purelymail identity.");
      detail.reload();
      enquiries.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Reply could not be queued.");
    } finally {
      setBusy("");
    }
  }

  async function updateEnquiry(body: Record<string, unknown>, label: string) {
    if (!selectedId) return;
    setBusy(label);
    setError("");
    setNotice("");
    try {
      await api(`/api/v1/admin/email/enquiries/${encodeURIComponent(selectedId)}`, {
        method: "PUT",
        body,
      });
      detail.reload();
      enquiries.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Enquiry could not be updated.");
    } finally {
      setBusy("");
    }
  }

  async function syncMailboxes() {
    setBusy("sync");
    setError("");
    setNotice("");
    try {
      await api("/api/v1/admin/email/sync", { method: "POST", body: {} });
      setNotice("Mailbox synchronization completed.");
      enquiries.reload();
      if (selectedId) detail.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Mailbox synchronization failed.");
    } finally {
      setBusy("");
    }
  }

  const current = detail.data;
  return (
    <div className="admin-email-inbox">
      {error && <Notice tone="danger" title="Inbox operation failed">{error}</Notice>}
      {notice && <Notice tone="success" title="Email inbox">{notice}</Notice>}
      <Card className="admin-support-filters">
        <div className="card-heading">
          <div>
            <h2><Mail size={17} /> Support and commercial email</h2>
            <p>
              support@coresome.eu creates or continues customer tickets for registered
              accounts. Email-only support and contact@coresome.eu enquiries remain in this
              private commercial inbox.
            </p>
          </div>
          <div className="admin-email-actions">
            <Button
              variant="secondary"
              size="sm"
              onClick={() => void syncMailboxes()}
              disabled={Boolean(busy)}
            >
              <RefreshCw size={14} /> {busy === "sync" ? "Syncing…" : "Sync IMAP"}
            </Button>
            <Button variant="quiet" size="sm" onClick={enquiries.reload} disabled={enquiries.loading}>
              Refresh list
            </Button>
          </div>
        </div>
        <div className="admin-support-filter-grid">
          <label>Mailbox
            <select value={identity} onChange={(event) => { setIdentity(event.target.value); setOffset(0); }}>
              <option value="">All email</option>
              <option value="support">Support</option>
              <option value="contact">Commercial contact</option>
            </select>
          </label>
          <label>Status
            <select value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}>
              <option value="">All statuses</option>
              {ENQUIRY_STATUS_OPTIONS.map((item) => (
                <option key={item.value} value={item.value}>{item.label}</option>
              ))}
            </select>
          </label>
        </div>
      </Card>
      <div className="admin-support-layout">
        <Card className="admin-support-queue">
          {enquiries.loading && !enquiries.data && <LoadingBlock label="Loading email enquiries" />}
          {enquiries.error && (
            <ErrorState
              title={apiErrorTitle(enquiries.error, "Email enquiries unavailable")}
              message={enquiries.error.message}
              retry={enquiries.reload}
            />
          )}
          {enquiries.data && enquiries.data.enquiries.length === 0 && (
            <EmptyState
              icon={<Mail size={27} />}
              title="No email enquiries"
              description="New support and commercial email threads will appear here."
            />
          )}
          {enquiries.data && enquiries.data.enquiries.length > 0 && (
            <div className="admin-support-ticket-list">
              {enquiries.data.enquiries.map((enquiry) => (
                <button
                  key={enquiry.id}
                  type="button"
                  className={`admin-support-ticket ${selectedId === enquiry.id ? "selected" : ""} ${enquiry.unread ? "unread" : ""}`}
                  onClick={() => setSelectedId(enquiry.id)}
                >
                  <span className="admin-support-ticket-top">
                    <strong>{enquiry.subject}</strong>
                    <Badge tone={enquiry.status === "CLOSED" ? "green" : enquiry.status === "WAITING_FOR_CUSTOMER" ? "blue" : "amber"}>
                      {enquiry.status.replaceAll("_", " ").toLowerCase()}
                    </Badge>
                  </span>
                  <span className="admin-support-ticket-meta">
                    {enquiry.unread && <span className="support-unread-label">Unread</span>}
                    {enquiry.identity === "contact" ? "Commercial" : "Support"} · {enquiry.name}
                    {" "}· {formatDate(enquiry.updated_at)}
                  </span>
                </button>
              ))}
            </div>
          )}
          {enquiries.data && (offset > 0 || enquiries.data.has_more) && (
            <div className="pagination-bar">
              <span>{enquiries.data.total} email enquiries</span>
              <div>
                <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}>
                  <ChevronLeft size={14} /> Previous
                </Button>
                <Button variant="secondary" size="sm" disabled={!enquiries.data.has_more} onClick={() => setOffset(offset + limit)}>
                  Next <ChevronRight size={14} />
                </Button>
              </div>
            </div>
          )}
        </Card>
        <Card className="admin-support-detail">
          {!selectedId && (
            <EmptyState icon={<Mail size={27} />} title="Select an email enquiry" description="Open a thread to view the full conversation and reply." />
          )}
          {detail.loading && !current && <LoadingBlock label="Loading email enquiry" />}
          {detail.error && (
            <ErrorState
              title={apiErrorTitle(detail.error, "Email enquiry unavailable")}
              message={detail.error.message}
              retry={detail.reload}
            />
          )}
          {current && (
            <>
              <div className="admin-support-detail-head">
                <div>
                  <p className="eyebrow">{current.identity === "contact" ? "Commercial contact" : "Support email"}</p>
                  <h2>{current.subject}</h2>
                  <p>
                    {current.name} · {current.email}
                    {current.company ? ` · ${current.company}` : ""} · Opened {formatDate(current.created_at)}
                  </p>
                </div>
                <Badge tone={current.status === "CLOSED" ? "green" : "amber"}>
                  {current.status.replaceAll("_", " ").toLowerCase()}
                </Badge>
              </div>
              <div className="support-conversation" aria-label="Email enquiry conversation">
                {current.messages.map((message) => (
                  <article key={message.id} className={`support-message support-message-${message.author_role}`}>
                    <div className="support-message-meta">
                      <span className="support-message-avatar" aria-hidden="true">
                        {message.author_role === "admin" ? <ShieldCheck size={15} /> : <UserRound size={15} />}
                      </span>
                      <strong>{message.author_name}</strong>
                      <time>{formatDate(message.created_at)}</time>
                    </div>
                    <p>{message.body}</p>
                    {message.attachments.length > 0 && (
                      <div className="support-attachments">
                        {message.attachments.map((attachment) => (
                          <a
                            key={attachment.id}
                            href={`/api/v1/admin/email/attachments/${encodeURIComponent(attachment.id)}`}
                            className="support-attachment"
                          >
                            <Paperclip size={13} />
                            <span>{attachment.filename}</span>
                            <small>{Math.max(1, Math.round(attachment.size_bytes / 1024))} KiB</small>
                          </a>
                        ))}
                      </div>
                    )}
                  </article>
                ))}
              </div>
              {current.status !== "CLOSED" && (
                <form className="admin-support-reply" onSubmit={(event) => void sendReply(event)}>
                  <Field
                    label="Reply by email"
                    htmlFor="admin-email-enquiry-reply"
                    hint={`Sends from ${current.identity}@coresome.eu and preserves the email thread.`}
                  >
                    <textarea
                      id="admin-email-enquiry-reply"
                      rows={4}
                      maxLength={10000}
                      value={reply}
                      onChange={(event) => setReply(event.target.value)}
                      placeholder="Write a clear response…"
                    />
                  </Field>
                  <Button type="submit" disabled={Boolean(busy) || !reply.trim()}>
                    <Send size={15} /> {busy === "reply" ? "Queueing…" : "Send reply"}
                  </Button>
                </form>
              )}
              <div className="admin-support-controls">
                <label>Status
                  <select
                    value={draftStatus}
                    onChange={(event) => setDraftStatus(event.target.value as EmailEnquirySummary["status"])}
                  >
                    {ENQUIRY_STATUS_OPTIONS.map((item) => (
                      <option key={item.value} value={item.value}>{item.label}</option>
                    ))}
                  </select>
                </label>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={Boolean(busy) || !draftStatus || draftStatus === current.status}
                  onClick={() => void updateEnquiry({ status: draftStatus }, "status")}
                >
                  {busy === "status" ? "Saving…" : "Save status"}
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={Boolean(busy) || current.assigned_to?.id === adminId}
                  onClick={() => void updateEnquiry({ assigned_to_user_id: adminId }, "assign")}
                >
                  <UserRound size={14} /> {busy === "assign" ? "Assigning…" : current.assigned_to?.id === adminId ? "Assigned to you" : "Assign to me"}
                </Button>
              </div>
            </>
          )}
        </Card>
      </div>
    </div>
  );
}

export function AdminSupportPanel({ adminId }: { adminId: string }) {
  const [view, setView] = useState<"tickets" | "email">("tickets");
  const [status, setStatus] = useState("");
  const [category, setCategory] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [offset, setOffset] = useState(0);
  const [selectedId, setSelectedId] = useState("");
  const limit = 25;
  const query = new URLSearchParams({ limit: String(limit), offset: String(offset) });
  if (status) query.set("status", status);
  if (category) query.set("category", category);
  if (dateFrom) query.set("date_from", dateFrom);
  if (dateTo) query.set("date_to", dateTo);
  const tickets = useApi<SupportTicketsResponse>(
    `/api/v1/admin/support/tickets?${query}`,
  );
  const detail = useApi<SupportTicketDetail>(
    selectedId
      ? `/api/v1/admin/support/tickets/${encodeURIComponent(selectedId)}`
      : null,
  );
  const [reply, setReply] = useState("");
  const [draftStatus, setDraftStatus] = useState<SupportStatus | "">("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!selectedId && tickets.data?.tickets.length) {
      setSelectedId(tickets.data.tickets[0].id);
    }
  }, [selectedId, tickets.data]);

  useEffect(() => {
    if (!detail.data) return;
    setDraftStatus(detail.data.status);
    setReply("");
    tickets.reload();
    // Reload the queue only when a different ticket is opened.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [detail.data?.id]);

  async function sendReply(event: React.FormEvent) {
    event.preventDefault();
    if (!selectedId || !reply.trim()) return;
    setBusy("reply");
    setError("");
    try {
      await api(`/api/v1/admin/support/tickets/${encodeURIComponent(selectedId)}/messages`, {
        method: "POST",
        body: { body: reply },
      });
      setReply("");
      detail.reload();
      tickets.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Reply could not be sent.");
    } finally {
      setBusy("");
    }
  }

  async function updateTicket(body: Record<string, unknown>, label: string) {
    if (!selectedId) return;
    setBusy(label);
    setError("");
    try {
      await api(`/api/v1/admin/support/tickets/${encodeURIComponent(selectedId)}`, {
        method: "PUT",
        body,
      });
      detail.reload();
      tickets.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Ticket could not be updated.");
    } finally {
      setBusy("");
    }
  }

  const current = detail.data;
  const filtered = Boolean(status || category || dateFrom || dateTo);
  const viewSwitch = (
    <div className="admin-support-view-toggle" role="tablist" aria-label="Support views">
      <Button
        role="tab"
        aria-selected={view === "tickets"}
        variant={view === "tickets" ? "primary" : "secondary"}
        size="sm"
        onClick={() => setView("tickets")}
      >
        <LifeBuoy size={14} /> Support tickets
      </Button>
      <Button
        role="tab"
        aria-selected={view === "email"}
        variant={view === "email" ? "primary" : "secondary"}
        size="sm"
        onClick={() => setView("email")}
      >
        <Mail size={14} /> Email & enquiries
      </Button>
    </div>
  );
  if (view === "email") {
    return (
      <div className="admin-support">
        {viewSwitch}
        <AdminEmailInboxPanel adminId={adminId} />
      </div>
    );
  }
  return (
    <div className="admin-support">
      {viewSwitch}
      <Card className="admin-support-filters">
        <div className="card-heading">
          <div>
            <h2><Filter size={17} /> Ticket queue</h2>
            <p>Filter by status, category, or creation date. Opening a ticket marks it read.</p>
          </div>
          <Button variant="secondary" size="sm" onClick={tickets.reload} disabled={tickets.loading}>
            <RefreshCw size={14} /> Refresh
          </Button>
        </div>
        <div className="admin-support-filter-grid">
          <label>Status
            <select value={status} onChange={(event) => { setStatus(event.target.value); setOffset(0); }}>
              <option value="">All statuses</option>
              {STATUS_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </label>
          <label>Category
            <select value={category} onChange={(event) => { setCategory(event.target.value); setOffset(0); }}>
              <option value="">All categories</option>
              <option value="beta_feedback">Founding Beta feedback</option>
              {CATEGORY_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select>
          </label>
          <label>Created from
            <input type="date" value={dateFrom} onChange={(event) => { setDateFrom(event.target.value); setOffset(0); }} />
          </label>
          <label>Created to
            <input type="date" value={dateTo} onChange={(event) => { setDateTo(event.target.value); setOffset(0); }} />
          </label>
          {filtered && (
            <Button variant="quiet" size="sm" onClick={() => { setStatus(""); setCategory(""); setDateFrom(""); setDateTo(""); setOffset(0); }}>
              Clear filters
            </Button>
          )}
        </div>
      </Card>
      <div className="admin-support-layout">
        <Card className="admin-support-queue">
          {tickets.loading && !tickets.data && <LoadingBlock label="Loading support queue" />}
          {tickets.error && <ErrorState title={apiErrorTitle(tickets.error, "Support queue unavailable")} message={tickets.error.message} retry={tickets.reload} />}
          {tickets.data && tickets.data.tickets.length === 0 && (
            <EmptyState title="No tickets match" description="Adjust the filters to review other support tickets." />
          )}
          {tickets.data && tickets.data.tickets.length > 0 && (
            <div className="admin-support-ticket-list">
              {tickets.data.tickets.map((ticket) => (
                <button
                  key={ticket.id}
                  type="button"
                  className={`admin-support-ticket ${selectedId === ticket.id ? "selected" : ""} ${ticket.unread ? "unread" : ""}`}
                  onClick={() => setSelectedId(ticket.id)}
                >
                  <span className="admin-support-ticket-top">
                    <strong>{ticket.subject}</strong>
                    <SupportStatusBadge status={ticket.status} />
                  </span>
                  <span className="admin-support-ticket-meta">
                    {ticket.unread && <span className="support-unread-label">Unread</span>}
                    {ticket.customer?.display_name} · {ticket.category_label} · {formatDate(ticket.updated_at)}
                  </span>
                </button>
              ))}
            </div>
          )}
          {tickets.data && (offset > 0 || tickets.data.has_more) && (
            <div className="pagination-bar">
              <span>{tickets.data.total} tickets</span>
              <div>
                <Button variant="secondary" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - limit))}><ChevronLeft size={14} /> Previous</Button>
                <Button variant="secondary" size="sm" disabled={!tickets.data.has_more} onClick={() => setOffset(offset + limit)}>Next <ChevronRight size={14} /></Button>
              </div>
            </div>
          )}
        </Card>
        <Card className="admin-support-detail">
          {!selectedId && <EmptyState icon={<LifeBuoy size={27} />} title="Select a ticket" description="Choose a support ticket from the queue to read and respond." />}
          {detail.loading && !current && <LoadingBlock label="Loading ticket" />}
          {detail.error && <ErrorState title={apiErrorTitle(detail.error, "Ticket unavailable")} message={detail.error.message} retry={detail.reload} />}
          {current && (
            <>
              <div className="admin-support-detail-head">
                <div>
                  <p className="eyebrow">{current.category_label}</p>
                  <h2>{current.subject}</h2>
                  <p>
                    {current.customer?.display_name} · {current.customer?.email} · Opened {formatDate(current.created_at)}
                  </p>
                </div>
                <SupportStatusBadge status={current.status} />
              </div>
              {current.deployment && (
                <div className="admin-support-instance">
                  <Server size={15} /> <span>{current.deployment.name}</span> <StatusBadge status={current.deployment.status} />
                </div>
              )}
              <SupportConversation
                messages={current.messages}
                attachmentBase="/api/v1/admin/email/attachments"
              />
              {current.can_reply && (
                <form className="admin-support-reply" onSubmit={sendReply}>
                  <Field
                    label="Reply to customer"
                    htmlFor="admin-support-reply"
                    hint="The reply appears in the workspace and is emailed from support@coresome.eu when delivery is enabled."
                  >
                    <textarea
                      id="admin-support-reply"
                      rows={4}
                      maxLength={10000}
                      value={reply}
                      onChange={(event) => setReply(event.target.value)}
                      placeholder="Write a clear response…"
                    />
                  </Field>
                  <Button type="submit" disabled={Boolean(busy) || !reply.trim()}>
                    <Send size={15} /> {busy === "reply" ? "Sending…" : "Send reply"}
                  </Button>
                </form>
              )}
              <div className="admin-support-controls">
                <label>Status
                  <select value={draftStatus} onChange={(event) => setDraftStatus(event.target.value as SupportStatus)}>
                    {STATUS_OPTIONS.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
                  </select>
                </label>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={Boolean(busy) || !draftStatus || draftStatus === current.status}
                  onClick={() => updateTicket({ status: draftStatus }, "status")}
                >
                  {busy === "status" ? "Saving…" : "Save status"}
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={Boolean(busy) || current.assigned_to?.id === adminId}
                  onClick={() => updateTicket({ assigned_to_user_id: adminId }, "assign")}
                >
                  <UserRound size={14} /> {busy === "assign" ? "Assigning…" : current.assigned_to?.id === adminId ? "Assigned to you" : "Assign to me"}
                </Button>
                {current.assigned_to && current.assigned_to.id !== adminId && (
                  <Badge>Assigned to {current.assigned_to.display_name}</Badge>
                )}
                {current.assigned_to && (
                  <Button variant="quiet" size="sm" disabled={Boolean(busy)} onClick={() => updateTicket({ assigned_to_user_id: null }, "unassign")}>
                    Unassign
                  </Button>
                )}
              </div>
              {error && <p className="form-error" role="alert">{error}</p>}
            </>
          )}
        </Card>
      </div>
    </div>
  );
}
