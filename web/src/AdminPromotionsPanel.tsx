import React, { useState } from "react";
import {
  Archive,
  Ban,
  CheckCircle2,
  Copy,
  Download,
  Gift,
  Link2,
  Plus,
  RefreshCw,
  Send,
  Ticket,
} from "lucide-react";
import { api, ApiError, formatDate, formatUsd } from "./api";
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
  Stat,
} from "./components";
import { useApi } from "./hooks";
import type { PromotionCampaign, PromotionOverview } from "./types";

type IssuedInvitation = {
  invitation_id: string;
  invite_code?: string;
  share_url?: string;
  email: string | null;
  expires_at: string;
  status?: string;
};

type IssuedBatch = {
  batch_id: string;
  campaign_id: string;
  label: string;
  count: number;
  created_at: string;
  invitations: IssuedInvitation[];
  notice: string;
};

function campaignTone(status: PromotionCampaign["status"]): "green" | "amber" | "neutral" {
  if (status === "ACTIVE") return "green";
  if (status === "DISABLED") return "amber";
  return "neutral";
}

export function AdminPromotionsPanel() {
  const overview = useApi<PromotionOverview>("/api/v1/admin/promotions");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [identifier, setIdentifier] = useState("");
  const [name, setName] = useState("Selected early users");
  const [notes, setNotes] = useState("");
  const [credit, setCredit] = useState("10.00");
  const [invitationDays, setInvitationDays] = useState(14);
  const [creditDays, setCreditDays] = useState(60);
  const [maxInvitations, setMaxInvitations] = useState(20);
  const [maxRedemptions, setMaxRedemptions] = useState(20);
  const [maxFaceValue, setMaxFaceValue] = useState("200.00");
  const [busy, setBusy] = useState("");
  const [batchCampaign, setBatchCampaign] = useState<PromotionCampaign | null>(null);
  const [batchLabel, setBatchLabel] = useState("Personal outreach");
  const [batchCount, setBatchCount] = useState(1);
  const [batchEmails, setBatchEmails] = useState("");
  const [batchNote, setBatchNote] = useState("");
  const [issued, setIssued] = useState<IssuedBatch | null>(null);
  const [activationCampaign, setActivationCampaign] = useState<PromotionCampaign | null>(null);
  const [activationConfirmed, setActivationConfirmed] = useState(false);
  const [invitationCampaign, setInvitationCampaign] = useState<PromotionCampaign | null>(null);
  const [invitations, setInvitations] = useState<IssuedInvitation[]>([]);

  function clearMessages() {
    setError("");
    setNotice("");
  }

  async function createCampaign(event: React.FormEvent) {
    event.preventDefault();
    clearMessages();
    setBusy("create");
    try {
      await api<PromotionCampaign>("/api/v1/admin/promotions/campaigns", {
        method: "POST",
        body: {
          identifier,
          name,
          notes,
          credit_amount_usd: credit,
          invitation_expires_days: invitationDays,
          credit_expires_days: creditDays,
          max_invitations: maxInvitations,
          max_redemptions: maxRedemptions,
          max_face_value_usd: maxFaceValue,
          enabled: false,
        },
      });
      setCreateOpen(false);
      setNotice("Campaign created disabled. Review it, then enable it with a separate confirmation.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The campaign could not be created.");
    } finally {
      setBusy("");
    }
  }

  async function updateCampaign(campaign: PromotionCampaign, enabled: boolean, archived = false) {
    clearMessages();
    setBusy(`${campaign.id}:${enabled ? "enable" : archived ? "archive" : "disable"}`);
    try {
      await api<PromotionCampaign>(`/api/v1/admin/promotions/campaigns/${encodeURIComponent(campaign.id)}`, {
        method: "PUT",
        body: { enabled, archived, confirm_activation: enabled },
      });
      setNotice(
        archived
          ? "Campaign archived. Existing grants and ledger history remain auditable."
          : enabled
            ? "Campaign enabled. Generate invitation batches only when the approved list is final."
            : "Campaign disabled. Existing invitation links cannot be redeemed and no new batches can be issued.",
      );
      setActivationCampaign(null);
      setActivationConfirmed(false);
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The campaign could not be updated.");
    } finally {
      setBusy("");
    }
  }

  function openBatch(campaign: PromotionCampaign) {
    clearMessages();
    setBatchCampaign(campaign);
    setIssued(null);
  }

  async function issueBatch(event: React.FormEvent) {
    event.preventDefault();
    if (!batchCampaign) return;
    clearMessages();
    setBusy("batch");
    const emails = batchEmails
      .split(/[\n,]+/)
      .map((value) => value.trim())
      .filter(Boolean);
    const remaining = batchCampaign.invitations_remaining;
    if ((emails.length || batchCount) > remaining) {
      setError(`This campaign permits ${remaining} more invitation${remaining === 1 ? "" : "s"}.`);
      return;
    }
    try {
      const result = await api<IssuedBatch>("/api/v1/admin/promotions/batches", {
        method: "POST",
        body: {
          campaign_id: batchCampaign.id,
          label: batchLabel,
          count: emails.length ? emails.length : batchCount,
          emails: emails.length ? emails : undefined,
          note: batchNote,
        },
      });
      setIssued(result);
      setNotice("Batch created. Copy the one-time links now; codes are stored only as hashes.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The invitation batch could not be created.");
    } finally {
      setBusy("");
    }
  }

  async function loadInvitations(campaign: PromotionCampaign) {
    clearMessages();
    setInvitationCampaign(campaign);
    setInvitations([]);
    setBusy(`${campaign.id}:list`);
    try {
      const result = await api<{ invitations: IssuedInvitation[] }>(
        `/api/v1/admin/promotions/invitations?campaign_id=${encodeURIComponent(campaign.id)}`,
      );
      setInvitations(result.invitations);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Invitation status could not be loaded.");
    } finally {
      setBusy("");
    }
  }

  async function revokeInvitation(invitation: IssuedInvitation) {
    if (!invitationCampaign) return;
    clearMessages();
    setBusy(`revoke:${invitation.invitation_id}`);
    try {
      await api(`/api/v1/admin/promotions/invitations/${encodeURIComponent(invitation.invitation_id)}/revoke`, {
        method: "POST",
        body: {},
      });
      setNotice("Unused invitation revoked. The audit record remains available.");
      await loadInvitations(invitationCampaign);
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The invitation could not be revoked.");
    } finally {
      setBusy("");
    }
  }

  async function copyText(value: string) {
    try {
      await navigator.clipboard.writeText(value);
      setNotice("Copied to clipboard.");
    } catch {
      setError("Clipboard access is unavailable. Select and copy the link manually.");
    }
  }

  const data = overview.data;
  return (
    <div className="promotion-admin">
      {error && <Notice tone="danger" title="Promotion action failed">{error}</Notice>}
      {notice && <Notice tone="success" title="Promotion status">{notice}</Notice>}
      <Notice tone="info" title="Invitation campaign controls">
        New campaigns start disabled. Every credit uses a separate append-only ledger, expires on its configured date, and is consumed before paid service credit. Promotional credit is never withdrawable, transferable, convertible to paid credit or refundable as cash.
      </Notice>

      <div className="promotion-toolbar">
        <Button onClick={() => { clearMessages(); setCreateOpen(true); }}>
          <Plus size={16} /> New campaign
        </Button>
        <Button variant="secondary" onClick={() => overview.reload()}>
          <RefreshCw size={16} /> Refresh
        </Button>
      </div>

      {overview.loading && !data && <LoadingBlock label="Loading invitation campaigns" />}
      {overview.error && (
        <ErrorState title="Promotion data unavailable" message={overview.error.message} retry={overview.reload} />
      )}
      {data && (
        <>
          <div className="stat-grid four">
            <Stat label="Invitations issued" value={data.totals.invitations} detail={`${data.totals.redeemed} redeemed`} icon={<Ticket size={17} />} />
            <Stat label="Approved customers" value={data.totals.approved_redemptions} detail="Converted from invitation campaigns" icon={<CheckCircle2 size={17} />} />
            <Stat label="Promotional credit granted" value={formatUsd(data.totals.initial_credit_usd, 2)} detail={`${formatUsd(data.totals.remaining_credit_usd, 2)} remains unexpired`} icon={<Gift size={17} />} />
            <Stat label="Promotional credit consumed" value={formatUsd(data.totals.consumed_credit_usd, 2)} detail={`${formatUsd(data.totals.expired_credit_usd, 2)} expired`} icon={<Archive size={17} />} />
          </div>
          {data.campaigns.length === 0 ? (
            <Card><EmptyState icon={<Gift size={28} />} title="No campaigns yet" description="Create a disabled campaign with a $10 default grant, review its terms, and activate it only for an approved cohort." /></Card>
          ) : (
            <div className="promotion-campaign-grid">
              {data.campaigns.map((campaign) => (
                <Card className="promotion-campaign-card" key={campaign.id}>
                  <div className="promotion-campaign-head">
                    <div>
                      <div className="promotion-title-line">
                        <h2>{campaign.name}</h2>
                        <Badge tone={campaignTone(campaign.status)}>{campaign.status}</Badge>
                      </div>
                      <p>{campaign.notes || "No internal campaign notes recorded."}</p>
                      <small>Identifier: {campaign.id}</small>
                    </div>
                    <div className="promotion-grant">
                      <strong>{formatUsd(campaign.credit_amount_usd, 2)}</strong>
                      <small>expires after {campaign.credit_expires_days} days</small>
                    </div>
                  </div>
                  <div className="promotion-metrics">
                    <span><strong>{campaign.invitations_total} / {campaign.max_invitations}</strong><small>Issued</small></span>
                    <span><strong>{campaign.grants} / {campaign.max_redemptions}</strong><small>Redeemed</small></span>
                    <span><strong>{campaign.invitations_unused}</strong><small>Available</small></span>
                    <span><strong>{(campaign.conversion_rate * 100).toFixed(1)}%</strong><small>Approved</small></span>
                  </div>
                  <div className="promotion-ledger-line">
                    <span>Granted <strong>{formatUsd(campaign.initial_credit_usd, 2)}</strong></span>
                    <span>Consumed <strong>{formatUsd(campaign.consumed_credit_usd, 2)}</strong></span>
                    <span>Remaining <strong>{formatUsd(campaign.remaining_credit_usd, 2)}</strong></span>
                    <span>Budget <strong>{formatUsd(campaign.initial_credit_usd, 2)} / {formatUsd(campaign.max_face_value_usd, 2)}</strong></span>
                  </div>
                  <div className="promotion-actions">
                    {campaign.status === "DISABLED" && (
                      <Button size="sm" onClick={() => { setActivationCampaign(campaign); setActivationConfirmed(false); }}>Enable campaign</Button>
                    )}
                    {campaign.status === "ACTIVE" && (
                      <Button size="sm" onClick={() => openBatch(campaign)}><Send size={14} /> Invite batch</Button>
                    )}
                    <Button variant="secondary" size="sm" onClick={() => loadInvitations(campaign)}>Invitations</Button>
                    <a className="button button-secondary button-sm" href={`/api/v1/admin/promotions/export?campaign_id=${encodeURIComponent(campaign.id)}`} download>
                      <Download size={14} /> CSV
                    </a>
                    {campaign.status === "ACTIVE" && (
                      <Button variant="secondary" size="sm" disabled={Boolean(busy)} onClick={() => updateCampaign(campaign, false)}>Disable</Button>
                    )}
                    {campaign.status !== "ARCHIVED" && (
                      <Button variant="quiet" size="sm" disabled={Boolean(busy)} onClick={() => { if (window.confirm("Archive this campaign? Existing grants and ledger entries remain intact.")) updateCampaign(campaign, false, true); }}>
                        Archive
                      </Button>
                    )}
                  </div>
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      <Modal open={createOpen} title="Create promotional campaign" description="The campaign is created disabled. Activation is a separate confirmed action." onClose={() => setCreateOpen(false)}>
        <form className="stack-form" onSubmit={createCampaign}>
          <Field label="Campaign identifier" htmlFor="promo-identifier" hint="Lowercase letters, numbers and hyphens. Leave blank to generate an internal identifier."><input id="promo-identifier" maxLength={64} pattern="[a-z0-9][a-z0-9-]{2,63}" value={identifier} onChange={(event) => setIdentifier(event.target.value.toLowerCase())} /></Field>
          <Field label="Campaign name" htmlFor="promo-name"><input id="promo-name" maxLength={120} required value={name} onChange={(event) => setName(event.target.value)} /></Field>
          <Field label="Internal notes" htmlFor="promo-notes" hint="Visible only in the private administration interface."><textarea id="promo-notes" rows={3} maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} /></Field>
          <div className="promotion-form-row">
            <Field label="Promotional credit (USD)" htmlFor="promo-credit"><input id="promo-credit" inputMode="decimal" required value={credit} onChange={(event) => setCredit(event.target.value)} /></Field>
            <Field label="Invitation expiry (days)" htmlFor="promo-invite-days"><input id="promo-invite-days" type="number" min={1} max={365} required value={invitationDays} onChange={(event) => setInvitationDays(Number(event.target.value))} /></Field>
            <Field label="Credit expiry (days)" htmlFor="promo-credit-days"><input id="promo-credit-days" type="number" min={1} max={730} required value={creditDays} onChange={(event) => setCreditDays(Number(event.target.value))} /></Field>
          </div>
          <div className="promotion-form-row">
            <Field label="Maximum invitations" htmlFor="promo-max-invitations"><input id="promo-max-invitations" type="number" min={1} max={200} required value={maxInvitations} onChange={(event) => setMaxInvitations(Number(event.target.value))} /></Field>
            <Field label="Maximum redemptions" htmlFor="promo-max-redemptions"><input id="promo-max-redemptions" type="number" min={1} max={maxInvitations} required value={maxRedemptions} onChange={(event) => setMaxRedemptions(Number(event.target.value))} /></Field>
            <Field label="Maximum promotional face value (USD)" htmlFor="promo-max-face"><input id="promo-max-face" inputMode="decimal" required value={maxFaceValue} onChange={(event) => setMaxFaceValue(event.target.value)} /></Field>
          </div>
          <Button type="submit" disabled={busy === "create"}>{busy === "create" ? "Creating…" : "Create disabled campaign"}</Button>
        </form>
      </Modal>

      <Modal
        open={Boolean(activationCampaign)}
        title="Activate promotional campaign"
        description="Activation permits new invitation batches and redemption of existing links. Public customer onboarding remains controlled separately."
        onClose={() => setActivationCampaign(null)}
        footer={<><Button variant="secondary" onClick={() => setActivationCampaign(null)}>Cancel</Button><Button disabled={!activationConfirmed || Boolean(busy)} onClick={() => activationCampaign && updateCampaign(activationCampaign, true)}>Activate campaign</Button></>}
      >
        {activationCampaign && (
          <div className="stack-form">
            <Notice tone="warning" title={activationCampaign.name}>{formatUsd(activationCampaign.credit_amount_usd, 2)} per account, one initial grant per account, expiring after {activationCampaign.credit_expires_days} days.</Notice>
            <label className="promotion-confirm"><input type="checkbox" checked={activationConfirmed} onChange={(event) => setActivationConfirmed(event.target.checked)} /> I confirm this campaign is approved for the named cohort and no invitation has been distributed automatically.</label>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(batchCampaign)}
        title={issued ? "Invitation batch created" : "Generate invitation batch"}
        description={issued ? issued.notice : "Codes are returned once. Coresome stores only their hashes and does not email or distribute them automatically."}
        onClose={() => { setBatchCampaign(null); setIssued(null); }}
        footer={issued ? <Button onClick={() => { setBatchCampaign(null); setIssued(null); }}>Done</Button> : undefined}
      >
        {issued ? (
          <div className="promotion-links">
            {issued.invitations.map((invitation) => (
              <div className="promotion-link-item" key={invitation.invitation_id}>
                <div><strong>{invitation.email || "Personalized outreach link"}</strong><small>Expires {formatDate(invitation.expires_at)}</small></div>
                <code>{invitation.share_url}</code>
                <Button variant="secondary" size="sm" onClick={() => copyText(invitation.share_url || "")}><Copy size={14} /> Copy link</Button>
              </div>
            ))}
          </div>
        ) : (
          <form className="stack-form" onSubmit={issueBatch}>
            <Field label="Batch label" htmlFor="batch-label"><input id="batch-label" maxLength={120} required value={batchLabel} onChange={(event) => setBatchLabel(event.target.value)} /></Field>
            <Notice tone="info">{batchCampaign?.invitations_remaining ?? 0} invitation{batchCampaign?.invitations_remaining === 1 ? "" : "s"} remain for this campaign.</Notice>
            <Field label="Email restrictions (optional)" htmlFor="batch-emails" hint="One email per line. Leave blank for generic personalized links."><textarea id="batch-emails" rows={5} value={batchEmails} onChange={(event) => setBatchEmails(event.target.value)} /></Field>
            {!batchEmails.trim() && <Field label="Number of links" htmlFor="batch-count"><input id="batch-count" type="number" min={1} max={Math.max(1, batchCampaign?.invitations_remaining ?? 0)} required value={batchCount} onChange={(event) => setBatchCount(Number(event.target.value))} /></Field>}
            <Field label="Invitation note (optional)" htmlFor="batch-note"><input id="batch-note" maxLength={500} value={batchNote} onChange={(event) => setBatchNote(event.target.value)} /></Field>
            <Button type="submit" disabled={busy === "batch" || (batchCampaign?.invitations_remaining ?? 0) === 0}><Link2 size={16} /> {busy === "batch" ? "Generating…" : "Generate one-time links"}</Button>
          </form>
        )}
      </Modal>

      <Modal
        open={Boolean(invitationCampaign)}
        title={`Invitations — ${invitationCampaign?.name ?? ""}`}
        description="Invitation codes cannot be recovered. Only status and non-secret hashed identifiers are shown."
        onClose={() => { setInvitationCampaign(null); setInvitations([]); }}
      >
        {busy.endsWith(":list") ? <LoadingBlock label="Loading invitation status" /> : invitations.length === 0 ? (
          <EmptyState title="No invitations" description="Generate an invitation batch for an enabled campaign." />
        ) : (
          <div className="responsive-table">
            <table>
              <thead><tr><th>Recipient</th><th>Status</th><th>Expires</th><th /></tr></thead>
              <tbody>
                {invitations.map((invitation) => (
                  <tr key={invitation.invitation_id}>
                    <td><strong>{invitation.email || "Generic link"}</strong><small>{invitation.invitation_id.slice(0, 16)}…</small></td>
                    <td><Badge tone={invitation.status === "REDEEMED" ? "green" : invitation.status === "REVOKED" || invitation.status === "EXPIRED" ? "amber" : "blue"}>{invitation.status}</Badge></td>
                    <td>{formatDate(invitation.expires_at)}</td>
                    <td>{invitation.status === "UNUSED" && <Button size="sm" variant="secondary" disabled={busy === `revoke:${invitation.invitation_id}`} onClick={() => revokeInvitation(invitation)}><Ban size={14} /> Revoke</Button>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Modal>
    </div>
  );
}
