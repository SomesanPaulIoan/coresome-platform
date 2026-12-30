import React, { useState } from "react";
import {
  Archive,
  Ban,
  CheckCircle2,
  Copy,
  Download,
  Gift,
  History,
  Link2,
  MessageSquareText,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Search,
  Settings2,
  ShieldAlert,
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
  recipient_label?: string;
  expires_at: string;
  status?: string;
  note?: string;
  used_by_email?: string | null;
  used_at?: string | null;
  redemption?: {
    grant_id: string;
    initial_credit_usd: number;
    remaining_credit_usd: number;
    expires_at: string;
  } | null;
};

type IssuedBatch = {
  batch_id: string;
  campaign_id: string;
  label: string;
  count: number;
  face_value_usd: number;
  invitation_expires_days: number;
  invitation_message_template: string;
  created_at: string;
  invitations: IssuedInvitation[];
  notice: string;
};

type InvitationHistory = {
  campaign_id: string;
  invitations: IssuedInvitation[];
  total_for_campaign: number;
  total_matching: number;
  limit: number;
  offset: number;
  has_more: boolean;
};

type ControlKey = "redemptions_enabled" | "beta_provisioning_enabled";

function campaignTone(status: PromotionCampaign["status"]): "green" | "amber" | "neutral" {
  if (status === "ACTIVE") return "green";
  if (status === "DISABLED") return "amber";
  return "neutral";
}

function limitValue(value: string): number | null {
  return value.trim() === "" ? null : Number(value);
}

function csvCell(value: unknown): string {
  const text = String(value ?? "");
  return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
}

function renderInvitationMessage(template: string, invitationLink: string): string {
  return template.replaceAll("[Invitation Link]", invitationLink);
}

function downloadIssuedCsv(batch: IssuedBatch) {
  const headers = ["invitation_code", "invitation_link", "recipient_email", "recipient_label", "expires_at"];
  const rows = batch.invitations.map((invitation) => [
    invitation.invite_code ?? "",
    invitation.share_url ?? "",
    invitation.email ?? "",
    invitation.recipient_label ?? invitation.note ?? "",
    invitation.expires_at,
  ]);
  const csv = [headers, ...rows]
    .map((row) => row.map(csvCell).join(","))
    .join("\r\n") + "\r\n";
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = `coresome-invitations-${batch.batch_id}.csv`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  window.setTimeout(() => URL.revokeObjectURL(url), 0);
}

export function AdminPromotionsPanel() {
  const overview = useApi<PromotionOverview>("/api/v1/admin/promotions");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState("");

  const [createOpen, setCreateOpen] = useState(false);
  const [identifier, setIdentifier] = useState("");
  const [name, setName] = useState("Coresome Founding Beta");
  const [notes, setNotes] = useState("");
  const [invitationDays, setInvitationDays] = useState(30);
  const [creditDays, setCreditDays] = useState(30);
  const [invitationLimit, setInvitationLimit] = useState("");
  const [redemptionLimit, setRedemptionLimit] = useState("");
  const [faceValueLimit, setFaceValueLimit] = useState("");

  const [settingsCampaign, setSettingsCampaign] = useState<PromotionCampaign | null>(null);
  const [settingsName, setSettingsName] = useState("");
  const [settingsNotes, setSettingsNotes] = useState("");
  const [settingsInvitationLimit, setSettingsInvitationLimit] = useState("");
  const [settingsRedemptionLimit, setSettingsRedemptionLimit] = useState("");
  const [settingsFaceValueLimit, setSettingsFaceValueLimit] = useState("");

  const [activationCampaign, setActivationCampaign] = useState<PromotionCampaign | null>(null);
  const [acknowledgeLimitations, setAcknowledgeLimitations] = useState(false);
  const [confirmCredentialHygiene, setConfirmCredentialHygiene] = useState(false);

  const [batchCampaign, setBatchCampaign] = useState<PromotionCampaign | null>(null);
  const [batchMode, setBatchMode] = useState<"single" | "multiple">("single");
  const [batchLabel, setBatchLabel] = useState("Founding Beta invitation");
  const [batchInvitationDays, setBatchInvitationDays] = useState(30);
  const [batchCount, setBatchCount] = useState(1);
  const [batchEmail, setBatchEmail] = useState("");
  const [batchEmails, setBatchEmails] = useState("");
  const [batchNote, setBatchNote] = useState("");
  const [issued, setIssued] = useState<IssuedBatch | null>(null);
  const [issuedShown, setIssuedShown] = useState(100);

  const [templateCampaign, setTemplateCampaign] = useState<PromotionCampaign | null>(null);
  const [templateText, setTemplateText] = useState("");
  const [templateBusy, setTemplateBusy] = useState("");
  const [copyNotice, setCopyNotice] = useState("");
  const [messagePreview, setMessagePreview] = useState<{
    invitation: IssuedInvitation;
    message: string;
  } | null>(null);

  const [invitationCampaign, setInvitationCampaign] = useState<PromotionCampaign | null>(null);
  const [history, setHistory] = useState<InvitationHistory | null>(null);
  const [historySearch, setHistorySearch] = useState("");
  const [historyStatus, setHistoryStatus] = useState("ALL");

  const [controlDialog, setControlDialog] = useState<{
    key: ControlKey;
    enabled: boolean;
  } | null>(null);
  const [controlReason, setControlReason] = useState("");

  function clearMessages() {
    setError("");
    setNotice("");
    setCopyNotice("");
  }

  function openCreate() {
    clearMessages();
    setIdentifier("");
    setName("Coresome Founding Beta");
    setNotes("");
    setInvitationDays(30);
    setCreditDays(30);
    setInvitationLimit("");
    setRedemptionLimit("");
    setFaceValueLimit("");
    setCreateOpen(true);
  }

  function openSettings(campaign: PromotionCampaign) {
    clearMessages();
    setSettingsCampaign(campaign);
    setSettingsName(campaign.name);
    setSettingsNotes(campaign.notes);
    setSettingsInvitationLimit(campaign.invitation_limit?.toString() ?? "");
    setSettingsRedemptionLimit(campaign.redemption_limit?.toString() ?? "");
    setSettingsFaceValueLimit(campaign.face_value_limit_usd != null ? campaign.face_value_limit_usd.toFixed(2) : "");
  }

  const settingsOpened = React.useRef(false);
  React.useEffect(() => {
    const target = new URLSearchParams(location.search).get("settings");
    const campaign = overview.data?.campaigns.find(item=>item.id===target);
    if (!settingsOpened.current && campaign) {
      settingsOpened.current = true;
      openSettings(campaign);
    }
  }, [overview.data]);

  function openActivation(campaign: PromotionCampaign) {
    clearMessages();
    setActivationCampaign(campaign);
    setAcknowledgeLimitations(false);
    setConfirmCredentialHygiene(false);
  }

  function openBatch(campaign: PromotionCampaign, mode: "single" | "multiple") {
    clearMessages();
    setBatchCampaign(campaign);
    setBatchMode(mode);
    setBatchLabel(mode === "single" ? "Founding Beta invitation" : "Founding Beta outreach");
    setBatchInvitationDays(campaign.invitation_expires_days);
    setBatchCount(mode === "single" ? 1 : 10);
    setBatchEmail("");
    setBatchEmails("");
    setBatchNote("");
    setIssued(null);
    setIssuedShown(100);
    setCopyNotice("");
  }

  function openTemplate(campaign: PromotionCampaign) {
    clearMessages();
    setTemplateCampaign(campaign);
    setTemplateText(campaign.invitation_message_template);
  }

  async function saveInvitationTemplate() {
    if (!templateCampaign) return;
    setTemplateBusy("save");
    setError("");
    setNotice("");
    try {
      await api(`/api/v1/admin/promotions/campaigns/${encodeURIComponent(templateCampaign.id)}`, {
        method: "PUT",
        body: { invitation_message_template: templateText },
      });
      setTemplateCampaign(null);
      setNotice("Invitation message template saved for future invitations. Existing raw codes and rendered messages are not stored.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The invitation message template could not be saved.");
    } finally {
      setTemplateBusy("");
    }
  }

  async function resetInvitationTemplate() {
    if (!templateCampaign || !overview.data) return;
    const fallback = overview.data.policy.default_invitation_message_template;
    setTemplateText(fallback);
    setTemplateBusy("reset");
    setError("");
    setNotice("");
    try {
      await api(`/api/v1/admin/promotions/campaigns/${encodeURIComponent(templateCampaign.id)}`, {
        method: "PUT",
        body: { invitation_message_template: fallback },
      });
      setNotice("Invitation message template reset to the owner-approved default.");
      setTemplateCampaign(null);
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The invitation message template could not be reset.");
    } finally {
      setTemplateBusy("");
    }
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
          credit_amount_usd: "10.00",
          invitation_expires_days: invitationDays,
          credit_expires_days: creditDays,
          invitation_limit: limitValue(invitationLimit),
          redemption_limit: limitValue(redemptionLimit),
          face_value_limit_usd: faceValueLimit.trim() ? faceValueLimit : null,
          enabled: false,
        },
      });
      setCreateOpen(false);
      setNotice("Campaign created disabled. Review it, then complete the owner activation acknowledgement.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The campaign could not be created.");
    } finally {
      setBusy("");
    }
  }

  async function saveSettings(event: React.FormEvent) {
    event.preventDefault();
    if (!settingsCampaign) return;
    clearMessages();
    setBusy(`${settingsCampaign.id}:settings`);
    try {
      await api<PromotionCampaign>(`/api/v1/admin/promotions/campaigns/${encodeURIComponent(settingsCampaign.id)}`, {
        method: "PUT",
        body: {
          name: settingsName,
          notes: settingsNotes,
          invitation_limit: limitValue(settingsInvitationLimit),
          redemption_limit: limitValue(settingsRedemptionLimit),
          face_value_limit_usd: settingsFaceValueLimit.trim() ? settingsFaceValueLimit : null,
        },
      });
      setSettingsCampaign(null);
      setNotice("Campaign settings saved. Optional limits remain administrator-controlled.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The campaign settings could not be saved.");
    } finally {
      setBusy("");
    }
  }

  async function activateCampaign() {
    if (!activationCampaign) return;
    clearMessages();
    setBusy(`${activationCampaign.id}:activate`);
    try {
      await api<PromotionCampaign>(`/api/v1/admin/promotions/campaigns/${encodeURIComponent(activationCampaign.id)}`, {
        method: "PUT",
        body: {
          enabled: true,
          activation_scope: "RESTRICTED_BETA",
          confirm_activation: true,
          acknowledge_beta_limitations: true,
          confirm_credential_hygiene: true,
        },
      });
      setActivationCampaign(null);
      setNotice("Coresome Founding Beta is active for manually distributed invitations. Unrestricted public launch remains blocked.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The campaign could not be activated.");
    } finally {
      setBusy("");
    }
  }

  async function pauseCampaign(campaign: PromotionCampaign) {
    clearMessages();
    setBusy(`${campaign.id}:pause`);
    try {
      await api<PromotionCampaign>(`/api/v1/admin/promotions/campaigns/${encodeURIComponent(campaign.id)}`, {
        method: "PUT",
        body: { enabled: false },
      });
      setNotice("Campaign paused. Existing invitations cannot be redeemed and no new codes can be generated.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The campaign could not be paused.");
    } finally {
      setBusy("");
    }
  }

  async function archiveCampaign(campaign: PromotionCampaign) {
    if (!window.confirm("Archive this campaign? Existing grants and ledger history remain intact.")) return;
    clearMessages();
    setBusy(`${campaign.id}:archive`);
    try {
      await api(`/api/v1/admin/promotions/campaigns/${encodeURIComponent(campaign.id)}`, {
        method: "PUT",
        body: { enabled: false, archived: true },
      });
      setNotice("Campaign archived. Existing invitation and credit history remains auditable.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The campaign could not be archived.");
    } finally {
      setBusy("");
    }
  }

  async function issueBatch(event: React.FormEvent) {
    event.preventDefault();
    if (!batchCampaign) return;
    clearMessages();
    const emailList = batchMode === "single"
      ? (batchEmail.trim() ? [batchEmail.trim()] : [])
      : batchEmails.split(/[\n,]+/).map((value) => value.trim()).filter(Boolean);
    const count = batchMode === "single" ? 1 : (emailList.length || Number(batchCount));
    const requestCap = overview.data?.policy.max_codes_per_generation_request ?? 5000;
    if (!Number.isInteger(count) || count < 1) {
      setError("Enter a valid invitation count.");
      return;
    }
    if (count > requestCap) {
      setError(`Generate up to ${requestCap.toLocaleString()} codes per request. Repeat the action for a larger total.`);
      return;
    }
    setBusy("batch");
    try {
      const result = await api<IssuedBatch>("/api/v1/admin/promotions/batches", {
        method: "POST",
        body: {
          campaign_id: batchCampaign.id,
          label: batchLabel,
          count,
          emails: emailList.length ? emailList : undefined,
          invitation_expires_days: batchInvitationDays,
          note: batchNote,
        },
      });
      setIssued(result);
      setIssuedShown(Math.min(100, result.invitations.length));
      setNotice("Invitation batch created. Raw codes are available only in this open dialog and the requested CSV download.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The invitation batch could not be created.");
    } finally {
      setBusy("");
    }
  }

  async function loadHistory(
    campaign: PromotionCampaign,
    options: { append?: boolean; status?: string; search?: string; silent?: boolean } = {},
  ) {
    if (!options.silent) clearMessages();
    setInvitationCampaign(campaign);
    const nextStatus = options.status ?? historyStatus;
    const nextSearch = options.search ?? historySearch;
    const offset = options.append ? (history?.invitations.length ?? 0) : 0;
    setBusy("history");
    try {
      const parameters = new URLSearchParams({
        campaign_id: campaign.id,
        limit: "200",
        offset: String(offset),
      });
      if (nextStatus !== "ALL") parameters.set("status", nextStatus);
      if (nextSearch.trim()) parameters.set("search", nextSearch.trim());
      const result = await api<InvitationHistory>(`/api/v1/admin/promotions/invitations?${parameters.toString()}`);
      setHistory((current) => options.append && current
        ? { ...result, invitations: [...current.invitations, ...result.invitations] }
        : result);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Invitation history could not be loaded.");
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
      await loadHistory(invitationCampaign, { status: historyStatus, search: historySearch, silent: true });
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The invitation could not be revoked.");
    } finally {
      setBusy("");
    }
  }

  async function updateControl() {
    if (!controlDialog) return;
    clearMessages();
    setBusy(`control:${controlDialog.key}`);
    try {
      await api("/api/v1/admin/promotions/controls", {
        method: "PUT",
        body: {
          [controlDialog.key]: controlDialog.enabled,
          reason: controlReason,
          confirm_emergency_change: !controlDialog.enabled,
        },
      });
      setControlDialog(null);
      setControlReason("");
      setNotice(controlDialog.enabled ? "Emergency control restored." : "Emergency suspension recorded and active.");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The promotion control could not be updated.");
    } finally {
      setBusy("");
    }
  }

  async function copyText(value: string, label: string) {
    try {
      await navigator.clipboard.writeText(value);
      setNotice(`${label} copied to clipboard.`);
      setCopyNotice(`${label} copied to clipboard.`);
    } catch {
      setError(`Clipboard access is unavailable. Select and copy the ${label.toLowerCase()} manually.`);
    }
  }

  function batchTemplate(): string {
    return issued?.invitation_message_template
      || batchCampaign?.invitation_message_template
      || overview.data?.policy.default_invitation_message_template
      || "";
  }

  const data = overview.data;
  const batchEmailCount = batchEmails.split(/[\n,]+/).map((value) => value.trim()).filter(Boolean).length;
  const batchRequestedCount = batchMode === "single" ? 1 : (batchEmailCount || batchCount);
  const batchFaceValue = Math.max(0, Number(batchRequestedCount) || 0) * (overview.data?.policy.fixed_credit_usd ?? 10);
  const activeMessageTemplate = batchTemplate();

  return (
    <div className="promotion-admin">
      {error && <Notice tone="danger" title="Invitation action failed">{error}</Notice>}
      {notice && <Notice tone="success" title="Invitation status">{notice}</Notice>}
      <Notice tone="info" title="Coresome Founding Beta">
        Invitation-only access. Each redeemed code grants exactly $10.00 in promotional service credit. Independent external security review is scheduled before unrestricted public launch and has not been completed. Sanitization-sensitive workloads remain prohibited.
      </Notice>

      {data && (
        <Card className="promotion-controls-card">
          <div className="promotion-campaign-head">
            <div>
              <h2><ShieldAlert size={17} /> Emergency controls</h2>
              <p>These controls stop new redemption or new invited-account provisioning without changing existing workloads, balances or paid credit.</p>
            </div>
            <Badge tone={data.controls.redemptions_enabled && data.controls.beta_provisioning_enabled ? "green" : "amber"}>
              {data.controls.redemptions_enabled && data.controls.beta_provisioning_enabled ? "OPERATIONAL" : "SUSPENDED"}
            </Badge>
          </div>
          <div className="promotion-actions">
            <Button
              size="sm"
              variant={data.controls.redemptions_enabled ? "secondary" : "primary"}
              onClick={() => { setControlDialog({ key: "redemptions_enabled", enabled: !data.controls.redemptions_enabled }); setControlReason(""); }}
            >
              {data.controls.redemptions_enabled ? <Pause size={14} /> : <Play size={14} />}
              {data.controls.redemptions_enabled ? "Suspend new redemptions" : "Resume redemptions"}
            </Button>
            <Button
              size="sm"
              variant={data.controls.beta_provisioning_enabled ? "secondary" : "primary"}
              onClick={() => { setControlDialog({ key: "beta_provisioning_enabled", enabled: !data.controls.beta_provisioning_enabled }); setControlReason(""); }}
            >
              {data.controls.beta_provisioning_enabled ? <Pause size={14} /> : <Play size={14} />}
              {data.controls.beta_provisioning_enabled ? "Suspend beta provisioning" : "Resume beta provisioning"}
            </Button>
            {data.controls.reason && <small>Last control note: {data.controls.reason}</small>}
          </div>
        </Card>
      )}

      <div className="promotion-toolbar">
        <Button onClick={openCreate}><Plus size={16} /> New campaign</Button>
        <Button variant="secondary" onClick={() => overview.reload()}><RefreshCw size={16} /> Refresh</Button>
      </div>

      {overview.loading && !data && <LoadingBlock label="Loading invitation campaigns" />}
      {overview.error && (
        <ErrorState title="Promotion data unavailable" message={overview.error.message} retry={overview.reload} />
      )}
      {data && (
        <>
          <div className="stat-grid four">
            <Stat label="Invitations generated" value={data.totals.invitations.toLocaleString()} detail={`${data.totals.redeemed.toLocaleString()} redeemed`} icon={<Ticket size={17} />} />
            <Stat label="Available invitations" value={data.totals.invitations_available.toLocaleString()} detail={`${data.totals.invitations_expired.toLocaleString()} expired · ${data.totals.invitations_revoked.toLocaleString()} revoked`} icon={<Gift size={17} />} />
            <Stat label="Redemption rate" value={`${(data.totals.redemption_rate * 100).toFixed(1)}%`} detail={`${data.totals.grants.toLocaleString()} grants issued`} icon={<CheckCircle2 size={17} />} />
            <Stat label="Face value issued" value={formatUsd(data.totals.face_value_issued_usd, 2)} detail={`${formatUsd(data.totals.outstanding_promotional_exposure_usd, 2)} outstanding exposure`} icon={<History size={17} />} />
          </div>
          <div className="stat-grid four">
            <Stat label="Promotional credit granted" value={formatUsd(data.totals.initial_credit_usd, 2)} detail="Redeemed value retained in the promotional ledger" icon={<Gift size={17} />} />
            <Stat label="Promotional credit consumed" value={formatUsd(data.totals.consumed_credit_usd, 2)} detail={`${formatUsd(data.totals.expired_credit_usd, 2)} expired`} icon={<Archive size={17} />} />
            <Stat label="Remaining promotional balances" value={formatUsd(data.totals.remaining_credit_usd, 2)} detail="Unexpired credit available to customers" icon={<Ticket size={17} />} />
            <Stat label="Paying invited customers" value={data.totals.paying_customers_acquired.toLocaleString()} detail="Accounts with a provider-confirmed credit purchase" icon={<CheckCircle2 size={17} />} />
          </div>
          <Notice tone="info" title="Real net paid sales from invited customers">
            {formatUsd(data.totals.real_revenue_usd, 2)} from provider-confirmed paid service-credit purchases, net of refunds and chargebacks. Promotional grants and promotional consumption are excluded from this figure.
          </Notice>

          {data.campaigns.length === 0 ? (
            <Card><EmptyState icon={<Gift size={28} />} title="No campaigns yet" description="Create the Coresome Founding Beta campaign, review its terms, then activate it with MFA and explicit owner acknowledgement." /></Card>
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
                      <small>Identifier: {campaign.id} · One grant per eligible account</small>
                    </div>
                    <div className="promotion-grant">
                      <strong>{formatUsd(campaign.credit_amount_usd, 2)}</strong>
                      <small>fixed per code · credit expires after {campaign.credit_expires_days} days</small>
                    </div>
                  </div>
                  <div className="promotion-metrics promotion-metrics-wide">
                    <span><strong>{campaign.invitations_total.toLocaleString()}</strong><small>Generated</small></span>
                    <span><strong>{campaign.invitations_unused.toLocaleString()}</strong><small>Available</small></span>
                    <span><strong>{campaign.invitations_redeemed.toLocaleString()}</strong><small>Redeemed</small></span>
                    <span><strong>{campaign.invitations_expired.toLocaleString()}</strong><small>Expired</small></span>
                    <span><strong>{campaign.invitations_revoked.toLocaleString()}</strong><small>Revoked</small></span>
                    <span><strong>{(campaign.redemption_rate * 100).toFixed(1)}%</strong><small>Redemption rate</small></span>
                  </div>
                  <div className="promotion-metrics promotion-metrics-wide">
                    <span><strong>{formatUsd(campaign.face_value_issued_usd, 2)}</strong><small>Face value issued</small></span>
                    <span><strong>{formatUsd(campaign.outstanding_promotional_exposure_usd, 2)}</strong><small>Outstanding exposure</small></span>
                    <span><strong>{formatUsd(campaign.initial_credit_usd, 2)}</strong><small>Credit granted</small></span>
                    <span><strong>{formatUsd(campaign.consumed_credit_usd, 2)}</strong><small>Credit consumed</small></span>
                    <span><strong>{formatUsd(campaign.remaining_credit_usd, 2)}</strong><small>Remaining balances</small></span>
                    <span><strong>{campaign.paying_customers_acquired.toLocaleString()}</strong><small>Paying customers</small></span>
                  </div>
                  <div className="promotion-ledger-line">
                    <span>Real net paid sales <strong>{formatUsd(campaign.real_revenue_usd, 2)}</strong></span>
                    <span>Face-value limit <strong>{campaign.face_value_limit_usd == null ? "Unset" : formatUsd(campaign.face_value_limit_usd, 2)}</strong></span>
                    <span>Awaiting verification <strong>{campaign.pending_activations ?? 0}</strong></span>
                    <span>Invitation limit <strong>{campaign.invitation_limit == null ? "Unlimited" : campaign.invitation_limit.toLocaleString()}</strong></span>
                    <span>Redemption limit <strong>{campaign.redemption_limit == null ? "Unlimited" : campaign.redemption_limit.toLocaleString()}</strong></span>
                  </div>
                  <div className="promotion-actions">
                    {campaign.status === "DISABLED" && (
                      <Button size="sm" onClick={() => openActivation(campaign)}><Play size={14} /> Reactivate campaign</Button>
                    )}
                    {campaign.status === "ACTIVE" && (
                      <>
                        <Button size="sm" onClick={() => openBatch(campaign, "single")}><Plus size={14} /> Generate invitation</Button>
                        <Button size="sm" variant="secondary" onClick={() => openBatch(campaign, "multiple")}><Ticket size={14} /> Generate multiple</Button>
                      </>
                    )}
                    <Button variant="secondary" size="sm" onClick={() => { setHistory(null); setHistorySearch(""); setHistoryStatus("ALL"); void loadHistory(campaign, { search: "", status: "ALL" }); }}>
                      <Search size={14} /> Invitations &amp; history
                    </Button>
                    <a className="button button-secondary button-sm" href={`/api/v1/admin/promotions/export?campaign_id=${encodeURIComponent(campaign.id)}`} download>
                      <Download size={14} /> Campaign CSV
                    </a>
                    {campaign.status !== "ARCHIVED" && (
                      <Button variant="secondary" size="sm" onClick={() => openSettings(campaign)}><Settings2 size={14} /> Settings</Button>
                    )}
                    {campaign.status !== "ARCHIVED" && (
                      <Button variant="secondary" size="sm" onClick={() => openTemplate(campaign)}><MessageSquareText size={14} /> Message template</Button>
                    )}
                    {campaign.status === "ACTIVE" && (
                      <Button variant="secondary" size="sm" disabled={Boolean(busy)} onClick={() => pauseCampaign(campaign)}><Pause size={14} /> Pause campaign</Button>
                    )}
                    {campaign.status !== "ARCHIVED" && (
                      <Button variant="quiet" size="sm" disabled={Boolean(busy)} onClick={() => archiveCampaign(campaign)}>Archive</Button>
                    )}
                  </div>
                  {campaign.last_activation_acknowledgement && (
                    <small>
                      Restricted Beta acknowledged {formatDate(campaign.last_activation_acknowledgement.acknowledged_at)} · independent security audit {campaign.last_activation_acknowledgement.independent_security_audit_status.replaceAll("_", " ").toLowerCase()}
                    </small>
                  )}
                </Card>
              ))}
            </div>
          )}
        </>
      )}

      <Modal open={createOpen} title="Create promotional campaign" description="Codes always grant $10.00. Early Access requires a face-value limit. Only approved new customers can redeem welcome invitations." onClose={() => setCreateOpen(false)}>
        <form className="stack-form" onSubmit={createCampaign}>
          <Field label="Campaign identifier" htmlFor="promo-identifier" hint="Lowercase letters, numbers and hyphens. Leave blank to generate an internal identifier."><input id="promo-identifier" maxLength={64} pattern="[a-z0-9][a-z0-9-]{2,63}" value={identifier} onChange={(event) => setIdentifier(event.target.value.toLowerCase())} /></Field>
          <Field label="Campaign name" htmlFor="promo-name"><input id="promo-name" maxLength={120} required value={name} onChange={(event) => setName(event.target.value)} /></Field>
          <Field label="Internal notes" htmlFor="promo-notes"><textarea id="promo-notes" rows={3} maxLength={2000} value={notes} onChange={(event) => setNotes(event.target.value)} /></Field>
          <div className="promotion-form-row">
            <Field label="Promotional credit (fixed)" htmlFor="promo-credit"><input id="promo-credit" value="$10.00 USD" readOnly /></Field>
            <Field label="Default invitation expiry (days)" htmlFor="promo-invite-days"><input id="promo-invite-days" type="number" min={1} max={365} required value={invitationDays} onChange={(event) => setInvitationDays(Number(event.target.value))} /></Field>
            <Field label="Promotional credit validity (days)" htmlFor="promo-credit-days"><input id="promo-credit-days" type="number" min={1} max={730} required value={creditDays} onChange={(event) => setCreditDays(Number(event.target.value))} /></Field>
          </div>
          <Notice tone="info">Optional limits are blank by default. Setting any limit affects only this campaign and can be changed later by the administrator.</Notice>
          <div className="promotion-form-row">
            <Field label="Optional invitation limit" htmlFor="promo-max-invitations"><input id="promo-max-invitations" type="number" min={1} value={invitationLimit} placeholder="Unlimited" onChange={(event) => setInvitationLimit(event.target.value)} /></Field>
            <Field label="Optional redemption limit" htmlFor="promo-max-redemptions"><input id="promo-max-redemptions" type="number" min={1} value={redemptionLimit} placeholder="Unlimited" onChange={(event) => setRedemptionLimit(event.target.value)} /></Field>
            <Field label="Optional promotional face value (USD)" htmlFor="promo-max-face"><input id="promo-max-face" inputMode="decimal" value={faceValueLimit} placeholder="Unlimited" onChange={(event) => setFaceValueLimit(event.target.value)} /></Field>
          </div>
          <Button type="submit" disabled={busy === "create"}>{busy === "create" ? "Creating…" : "Create disabled campaign"}</Button>
        </form>
      </Modal>

      <Modal open={Boolean(settingsCampaign)} title={`Campaign settings — ${settingsCampaign?.name ?? ""}`} description="Credit amount and campaign expiry terms are immutable for audit. Set a USD face-value limit to fund Early Access. Allow for previous grants, open invitations and pending activations. A blank limit blocks new Early Access approvals." onClose={() => setSettingsCampaign(null)}>
        <form className="stack-form" onSubmit={saveSettings}>
          <Field label="Campaign name" htmlFor="settings-name"><input id="settings-name" maxLength={120} required value={settingsName} onChange={(event) => setSettingsName(event.target.value)} /></Field>
          <Field label="Internal notes" htmlFor="settings-notes"><textarea id="settings-notes" rows={3} maxLength={2000} value={settingsNotes} onChange={(event) => setSettingsNotes(event.target.value)} /></Field>
          <div className="promotion-form-row">
            <Field label="Invitation limit" htmlFor="settings-invitations"><input id="settings-invitations" type="number" min={1} value={settingsInvitationLimit} placeholder="Unlimited" onChange={(event) => setSettingsInvitationLimit(event.target.value)} /></Field>
            <Field label="Redemption limit" htmlFor="settings-redemptions"><input id="settings-redemptions" type="number" min={1} value={settingsRedemptionLimit} placeholder="Unlimited" onChange={(event) => setSettingsRedemptionLimit(event.target.value)} /></Field>
            <Field label="Face-value limit (USD)" htmlFor="settings-face"><input id="settings-face" inputMode="decimal" value={settingsFaceValueLimit} placeholder="Not set" onChange={(event) => setSettingsFaceValueLimit(event.target.value)} /></Field>
          </div>
          <Button type="submit" disabled={busy.endsWith(":settings")}>{busy.endsWith(":settings") ? "Saving…" : "Save campaign settings"}</Button>
        </form>
      </Modal>

      <Modal
        open={Boolean(activationCampaign)}
        title="Activate Coresome Founding Beta"
        description="This activates invitation-only access. It does not approve unrestricted public launch or sanitization-sensitive workloads."
        onClose={() => setActivationCampaign(null)}
        footer={<><Button variant="secondary" onClick={() => setActivationCampaign(null)}>Cancel</Button><Button disabled={!acknowledgeLimitations || !confirmCredentialHygiene || Boolean(busy)} onClick={activateCampaign}>{busy.endsWith(":activate") ? "Activating…" : "Activate restricted beta"}</Button></>}
      >
        {activationCampaign && (
          <div className="stack-form">
            <Notice tone="warning" title={activationCampaign.name}>
              {formatUsd(activationCampaign.credit_amount_usd, 2)} per valid single-use code. Invitations expire after the configured batch date; promotional credit expires after {activationCampaign.credit_expires_days} days.
            </Notice>
            <label className="promotion-confirm">
              <input type="checkbox" checked={acknowledgeLimitations} onChange={(event) => setAcknowledgeLimitations(event.target.checked)} />
              I acknowledge the remaining shared-kernel, rootful Docker, NVIDIA driver/CDI and unsanitized GPU handoff limitations; sanitization-sensitive workloads remain prohibited.
            </label>
            <label className="promotion-confirm">
              <input type="checkbox" checked={confirmCredentialHygiene} onChange={(event) => setConfirmCredentialHygiene(event.target.checked)} />
              I have verified that previously exposed production credentials are rotated or appropriately revoked before externally onboarding invited customers.
            </label>
            <Notice tone="info">
              The independent external security audit is scheduled before unrestricted public launch and is not completed. This action records a restricted-beta acknowledgement only.
            </Notice>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(controlDialog)}
        title={controlDialog?.enabled ? "Restore emergency control" : "Suspend beta access"}
        description="Existing workloads and balances are unaffected. The change is audited and requires a fresh administrator MFA confirmation."
        onClose={() => { setControlDialog(null); setControlReason(""); }}
        footer={<><Button variant="secondary" onClick={() => { setControlDialog(null); setControlReason(""); }}>Cancel</Button><Button disabled={(!controlDialog?.enabled && controlReason.trim().length < 3) || Boolean(busy)} onClick={updateControl}>{busy.startsWith("control:") ? "Saving…" : controlDialog?.enabled ? "Restore control" : "Suspend now"}</Button></>}
      >
        <Field label="Internal reason" htmlFor="control-reason" hint={controlDialog?.enabled ? "Optional operator note." : "Required for an emergency suspension."}><textarea id="control-reason" rows={3} maxLength={500} value={controlReason} onChange={(event) => setControlReason(event.target.value)} /></Field>
      </Modal>

      <Modal
        open={Boolean(batchCampaign)}
        size="wide"
        title={issued ? "Invitation codes created" : batchMode === "single" ? "Generate invitation" : "Generate multiple invitations"}
        description={issued ? issued.notice : "Codes are returned once. Coresome stores only cryptographic hashes and never sends invitations automatically."}
        onClose={() => { setBatchCampaign(null); setIssued(null); }}
        footer={issued ? (
          <><Button variant="secondary" onClick={() => downloadIssuedCsv(issued)}><Download size={14} /> Download codes CSV</Button><Button onClick={() => { setBatchCampaign(null); setIssued(null); }}>Done</Button></>
        ) : undefined}
      >
        {issued ? (
          <div className="stack-form">
            <Notice tone="warning" title={`${issued.count.toLocaleString()} code${issued.count === 1 ? "" : "s"} generated`}>
              Face value issued: {formatUsd(issued.face_value_usd, 2)}. Copy the codes or download the CSV before closing this dialog; raw codes cannot be recovered.
            </Notice>
            {copyNotice && <Notice tone="success" title="Copied">{copyNotice}</Notice>}
            <div className="promotion-links">
              {issued.invitations.slice(0, issuedShown).map((invitation) => (
                <div className="promotion-link-item" key={invitation.invitation_id}>
                  <div>
                    <strong>{invitation.recipient_label || invitation.email || "Generic invitation"}</strong>
                    <small>{invitation.email ? `Bound to ${invitation.email} · ` : "Not email-bound · "}Expires {formatDate(invitation.expires_at)}</small>
                  </div>
                  <code>{invitation.invite_code}</code>
                  <code>{invitation.share_url}</code>
                  <div className="promotion-actions">
                    <Button variant="secondary" size="sm" disabled={!invitation.invite_code} onClick={() => copyText(invitation.invite_code ?? "", "Invitation code")}><Copy size={14} /> Copy code</Button>
                    <Button variant="secondary" size="sm" disabled={!invitation.share_url} onClick={() => copyText(invitation.share_url ?? "", "Invitation link")}><Link2 size={14} /> Copy link</Button>
                    <Button variant="secondary" size="sm" disabled={!invitation.share_url} onClick={() => copyText(renderInvitationMessage(activeMessageTemplate, invitation.share_url ?? ""), "Invitation message")}><MessageSquareText size={14} /> Copy message</Button>
                    <Button variant="secondary" size="sm" onClick={() => { setCopyNotice(""); setMessagePreview({ invitation, message: renderInvitationMessage(activeMessageTemplate, invitation.share_url ?? "") }); }}><Search size={14} /> Preview message</Button>
                  </div>
                </div>
              ))}
            </div>
            {issuedShown < issued.invitations.length && (
              <Button variant="secondary" onClick={() => setIssuedShown((current) => Math.min(issued.invitations.length, current + 100))}>
                Show next 100 ({issued.invitations.length - issuedShown} remaining)
              </Button>
            )}
          </div>
        ) : (
          <form className="stack-form" onSubmit={issueBatch}>
            <Field label="Internal batch label" htmlFor="batch-label"><input id="batch-label" maxLength={120} required value={batchLabel} onChange={(event) => setBatchLabel(event.target.value)} /></Field>
            <div className="promotion-form-row">
              <Field label="Invitation expiry (days)" htmlFor="batch-expiry"><input id="batch-expiry" type="number" min={1} max={365} required value={batchInvitationDays} onChange={(event) => setBatchInvitationDays(Number(event.target.value))} /></Field>
              {batchMode === "multiple" && !batchEmails.trim() && (
                <Field label="Number of codes" htmlFor="batch-count" hint="No campaign ceiling is applied unless the administrator configured one."><input id="batch-count" type="number" min={1} required value={batchCount} onChange={(event) => setBatchCount(Number(event.target.value))} /></Field>
              )}
              <Field label="Internal recipient label or note" htmlFor="batch-note"><input id="batch-note" maxLength={500} value={batchNote} onChange={(event) => setBatchNote(event.target.value)} placeholder="Optional internal note" /></Field>
            </div>
            {batchMode === "single" ? (
              <Field label="Recipient email restriction (optional)" htmlFor="batch-email" hint="Leave blank for a generic code that can be shared manually."><input id="batch-email" type="email" value={batchEmail} onChange={(event) => setBatchEmail(event.target.value)} placeholder="customer@example.com" /></Field>
            ) : (
              <Field label="Recipient email restrictions (optional)" htmlFor="batch-emails" hint="One email per line. When provided, the count matches the list. Leave blank for generic codes."><textarea id="batch-emails" rows={5} value={batchEmails} onChange={(event) => setBatchEmails(event.target.value)} /></Field>
            )}
            <Notice tone="info" title="Promotional value before confirmation">
              Generate {Number.isFinite(batchRequestedCount) ? batchRequestedCount.toLocaleString() : 0} code{Number(batchRequestedCount) === 1 ? "" : "s"} representing {formatUsd(batchFaceValue, 2)} in potential promotional grants. This is informational and does not impose a campaign ceiling.
            </Notice>
            <Button type="submit" disabled={busy === "batch"}>
              <Link2 size={16} /> {busy === "batch" ? "Generating…" : `Generate ${Number.isFinite(batchRequestedCount) ? batchRequestedCount.toLocaleString() : 0} · ${formatUsd(batchFaceValue, 2)}`}
            </Button>
          </form>
        )}
      </Modal>

      <Modal
        open={Boolean(messagePreview)}
        size="wide"
        title="Invitation message preview"
        description="Rendered locally for this unique invitation. The full message with its live link is never stored by Coresome."
        onClose={() => { setMessagePreview(null); setCopyNotice(""); }}
        footer={<><Button variant="secondary" onClick={() => setMessagePreview(null)}>Close</Button><Button onClick={() => messagePreview && copyText(messagePreview.message, "Invitation message")}><Copy size={14} /> Copy complete message</Button></>}
      >
        {messagePreview && (
          <div className="stack-form">
            {copyNotice && <Notice tone="success" title="Copied">{copyNotice}</Notice>}
            <div className="promotion-message-meta">
              <strong>{messagePreview.invitation.email || messagePreview.invitation.recipient_label || "Generic invitation"}</strong>
              <small>Expires {formatDate(messagePreview.invitation.expires_at)} · unique link: {messagePreview.invitation.share_url}</small>
            </div>
            <pre className="promotion-message-preview">{messagePreview.message}</pre>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(templateCampaign)}
        size="wide"
        title={`Invitation message template — ${templateCampaign?.name ?? ""}`}
        description="Save reusable plain text with [Invitation Link] as the placeholder. Live codes and fully rendered messages are never persisted."
        onClose={() => { setTemplateCampaign(null); setCopyNotice(""); }}
        footer={(
          <>
            <Button variant="secondary" disabled={Boolean(templateBusy)} onClick={resetInvitationTemplate}><RefreshCw size={14} /> {templateBusy === "reset" ? "Resetting…" : "Reset to default"}</Button>
            <Button variant="secondary" onClick={() => setTemplateCampaign(null)}>Cancel</Button>
            <Button disabled={Boolean(templateBusy) || !templateText.includes("[Invitation Link]")} onClick={saveInvitationTemplate}><Settings2 size={14} /> {templateBusy === "save" ? "Saving…" : "Save template"}</Button>
          </>
        )}
      >
        {templateCampaign && (
          <div className="promotion-template-grid">
            <div className="stack-form">
              <Field label="Reusable message template" htmlFor="invitation-message-template" hint="Line breaks and paragraph spacing are preserved. [Invitation Link] is replaced for each generated code.">
                <textarea
                  id="invitation-message-template"
                  className="promotion-template-editor"
                  rows={20}
                  maxLength={12000}
                  value={templateText}
                  onChange={(event) => setTemplateText(event.target.value)}
                />
              </Field>
            </div>
            <div className="stack-form">
              <div className="promotion-message-meta">
                <strong>Message preview</strong>
                <small>Unique links replace [Invitation Link] automatically.</small>
              </div>
              <pre className="promotion-message-preview">
                {renderInvitationMessage(templateText, "https://coresome.eu/register#invite=preview-only")}
              </pre>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(invitationCampaign)}
        size="wide"
        title={`Invitation and redemption history — ${invitationCampaign?.name ?? ""}`}
        description="Search and filter the complete non-secret history. Raw invitation codes are never stored or displayed here."
        onClose={() => { setInvitationCampaign(null); setHistory(null); }}
      >
        <div className="stack-form">
          <form className="promotion-history-filters" onSubmit={(event) => { event.preventDefault(); if (invitationCampaign) void loadHistory(invitationCampaign, { status: historyStatus, search: historySearch }); }}>
            <Field label="Search invitations" htmlFor="history-search"><input id="history-search" type="search" value={historySearch} placeholder="Email, label, note, batch" onChange={(event) => setHistorySearch(event.target.value)} /></Field>
            <Field label="Status" htmlFor="history-status"><select id="history-status" value={historyStatus} onChange={(event) => setHistoryStatus(event.target.value)}><option value="ALL">All statuses</option><option value="UNUSED">Available</option><option value="REDEEMED">Redeemed</option><option value="EXPIRED">Expired</option><option value="REVOKED">Revoked</option></select></Field>
            <Button type="submit" variant="secondary" disabled={busy === "history"}><Search size={14} /> Apply filters</Button>
          </form>
          {busy === "history" && !history ? <LoadingBlock label="Loading invitation history" /> : !history || history.invitations.length === 0 ? (
            <EmptyState title="No matching invitations" description="Adjust the search and status filters, or generate an invitation for an active campaign." />
          ) : (
            <>
              <p className="field-hint">Showing {history.invitations.length.toLocaleString()} of {history.total_matching.toLocaleString()} matching invitations ({history.total_for_campaign.toLocaleString()} total in this campaign).</p>
              <div className="responsive-table" tabIndex={0}>
                <table>
                  <thead><tr><th>Recipient / label</th><th>Status</th><th>Expiration</th><th>Redemption</th><th /></tr></thead>
                  <tbody>
                    {history.invitations.map((invitation) => (
                      <tr key={invitation.invitation_id}>
                        <td>
                          <strong>{invitation.email || invitation.recipient_label || invitation.note || "Generic code"}</strong>
                          <small>{invitation.note || invitation.invitation_id.slice(0, 16) + "…"}</small>
                        </td>
                        <td><Badge tone={invitation.status === "REDEEMED" ? "green" : invitation.status === "REVOKED" || invitation.status === "EXPIRED" ? "amber" : "blue"}>{invitation.status}</Badge></td>
                        <td>{formatDate(invitation.expires_at)}</td>
                        <td>
                          {invitation.redemption ? (
                            <><strong>{invitation.used_by_email || "Customer account"}</strong><small>Granted {formatUsd(invitation.redemption.initial_credit_usd, 2)} · {formatUsd(invitation.redemption.remaining_credit_usd, 2)} remaining · expires {formatDate(invitation.redemption.expires_at)}</small></>
                          ) : invitation.used_at ? (
                            <><strong>{invitation.used_by_email || "Customer account"}</strong><small>{formatDate(invitation.used_at)}</small></>
                          ) : (
                            <small>Not redeemed</small>
                          )}
                        </td>
                        <td>{invitation.status === "UNUSED" && <Button size="sm" variant="secondary" disabled={busy === `revoke:${invitation.invitation_id}`} onClick={() => revokeInvitation(invitation)}><Ban size={14} /> Revoke</Button>}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {history.has_more && (
                <Button variant="secondary" disabled={busy === "history"} onClick={() => invitationCampaign && loadHistory(invitationCampaign, { append: true, status: historyStatus, search: historySearch })}>
                  {busy === "history" ? "Loading…" : "Load more history"}
                </Button>
              )}
            </>
          )}
        </div>
      </Modal>
    </div>
  );
}
