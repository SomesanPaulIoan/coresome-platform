import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  Download,
  FileText,
  Landmark,
  Plus,
  ReceiptText,
  RefreshCw,
  Save,
  Search,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import {
  api,
  apiErrorTitle,
  ApiError,
  formatDuration,
  formatUsd,
  newIdempotencyKey,
} from "./api";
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
} from "./components";
import { useApi } from "./hooks";
import { Link, useRouter } from "./router";
import type {
  BillingProfile,
  BillingQuote,
  BillingSummary,
  InvoiceRecord,
  PaymentOptions,
  PaymentOrder,
  RealBillingSummary,
  User,
} from "./types";


type BillingForm = {
  id: string;
  account_type: "INDIVIDUAL" | "BUSINESS";
  full_name: string;
  legal_company_name: string;
  billing_email: string;
  country_code: string;
  region: string;
  city: string;
  postal_code: string;
  address_line1: string;
  address_line2: string;
  tax_id: string;
  vat_id: string;
  trade_registry_number: string;
  is_default: boolean;
};

function emptyBillingForm(user: User): BillingForm {
  return {
    id: "",
    account_type: "INDIVIDUAL",
    full_name: user.display_name,
    legal_company_name: "",
    billing_email: user.email,
    country_code: "",
    region: "",
    city: "",
    postal_code: "",
    address_line1: "",
    address_line2: "",
    tax_id: "",
    vat_id: "",
    trade_registry_number: "",
    is_default: true,
  };
}

function formFromProfile(profile: BillingProfile): BillingForm {
  return {
    id: profile.id,
    account_type: profile.account_type,
    full_name: profile.full_name,
    legal_company_name: profile.legal_company_name,
    billing_email: profile.billing_email,
    country_code: profile.country_code,
    region: profile.region,
    city: profile.city,
    postal_code: profile.postal_code,
    address_line1: profile.address_line1,
    address_line2: profile.address_line2,
    tax_id: profile.tax_id,
    vat_id: profile.vat_id,
    trade_registry_number: profile.trade_registry_number,
    is_default: profile.is_default,
  };
}

function moneyText(value: string, currency: string): string {
  const amount = Number(value);
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency,
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  }).format(Number.isFinite(amount) ? amount : 0);
}

function entryLabel(value: string): string {
  return (
    {
      CREDIT_PURCHASE: "Credit purchase",
      GPU_USAGE: "GPU usage",
      STORAGE_USAGE: "Storage usage",
      GRANT: "Promotional grant",
      PROMO_USAGE: "Promotional usage",
      PROMO_USAGE_REVERSAL: "Usage correction",
      PROMO_EXPIRY: "Promotional expiry",
      ADMIN_REVERSAL: "Promotional reversal",
      ADMIN_ADJUSTMENT: "Administrative adjustment",
      REFUND: "Refund",
      CHARGEBACK: "Chargeback",
      CORRECTION: "Correction",
      REVERSAL: "Reversal",
    }[value] ?? value.replaceAll("_", " ").toLowerCase()
  );
}

function statusTone(status: string): "green" | "amber" | "red" | "blue" | "neutral" {
  if (["COMPLETED", "ISSUED", "CREDITED"].includes(status)) return "green";
  if (["PENDING", "CREATING", "QUEUED", "SUBMITTING", "PENDING_FISCAL_REVIEW"].includes(status)) return "blue";
  if (["FAILED", "CANCELLED", "EXPIRED", "CHARGEBACK"].includes(status)) return "red";
  if (["REFUNDED", "PARTIALLY_REFUNDED", "AMBIGUOUS", "DISPUTED"].includes(status)) return "amber";
  return "neutral";
}

function formatBillingDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return new Intl.DateTimeFormat(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  }).format(date);
}

function localDateKey(value: string | null | undefined): string {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const offset = date.getTimezoneOffset();
  return new Date(date.getTime() - offset * 60_000).toISOString().slice(0, 10);
}

function RealLedgerSection({ real }: { real: RealBillingSummary }) {
  const chart = real.usage_chart;
  const maxValue = Math.max(
    1,
    ...chart.map((item) => Math.max(item.purchases_usd, item.gpu_usage_usd + item.storage_usage_usd)),
  );
  return (
    <>
      <div className="billing5-chart-card card">
        <div className="billing5-section-head">
          <div>
            <p className="eyebrow">Real metered activity</p>
            <h2>Purchases and service consumption</h2>
            <p>Last 30 days in USD. Usage bars show confirmed paid and promotional credit consumption.</p>
          </div>
          <div className="billing5-chart-legend" aria-label="Chart legend">
            <span><i className="legend-dot legend-purchase" /> Credits purchased</span>
            <span><i className="legend-dot legend-usage" /> GPU and storage consumed</span>
          </div>
        </div>
        {chart.length === 0 ? (
          <EmptyState
            icon={<BarChart3 size={28} />}
            title="No financial activity yet"
            description="Verified purchases and finalized GPU or storage usage will appear here."
          />
        ) : (
          <div className="billing5-chart" role="img" aria-label="Daily purchases and usage over the last 30 days">
            {chart.map((item) => {
              const purchaseHeight = Math.max(2, (item.purchases_usd / maxValue) * 100);
              const usage = item.gpu_usage_usd + item.storage_usage_usd;
              const usageHeight = Math.max(usage > 0 ? 2 : 0, (usage / maxValue) * 100);
              return (
                <div className="billing5-chart-day" key={item.date} title={`${item.date}: purchased ${formatUsd(item.purchases_usd, 2)}, consumed ${formatUsd(usage, 4)}`}>
                  <div className="billing5-chart-stack">
                    {purchaseHeight > 0 && <span className="bar-purchase" style={{ height: `${purchaseHeight}%` }} />}
                    {usageHeight > 0 && <span className="bar-usage" style={{ height: `${usageHeight}%` }} />}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      <div className="billing5-grid-two">
        <Card className="billing5-breakdown-card">
          <div className="billing5-card-title">
            <span className="billing5-icon-box"><BarChart3 size={18} /></span>
            <div><h2>30-day service spending</h2><p>Finalized consumption from paid and promotional credit.</p></div>
          </div>
          <div className="billing5-breakdown-rows">
            <div><span><i className="legend-dot legend-usage" /> GPU compute</span><strong>{formatUsd(real.gpu_spending_30d_usd, 4)}</strong></div>
            <div><span><i className="legend-dot legend-storage" /> Retained and additional SSD</span><strong>{formatUsd(real.storage_spending_30d_usd, 4)}</strong></div>
          </div>
        </Card>
        <Card className="billing5-breakdown-card">
          <div className="billing5-card-title">
            <span className="billing5-icon-box"><Landmark size={18} /></span>
            <div><h2>How credits are protected</h2><p>Your balance is based on confirmed purchases and metered usage.</p></div>
          </div>
          <ul className="billing5-check-list">
            <li><CheckCircle2 size={15} /> Paid and promotional credits are accounted for separately.</li>
            <li><CheckCircle2 size={15} /> Verified Revolut payments are credited exactly once.</li>
            <li><CheckCircle2 size={15} /> At zero, compute stops automatically while encrypted files remain retained.</li>
          </ul>
        </Card>
      </div>
    </>
  );
}

function InvoiceTable({
  invoices,
  onDownload,
  onResend,
  resendBusy,
}: {
  invoices: InvoiceRecord[];
  onDownload: (invoice: InvoiceRecord) => void;
  onResend: (invoice: InvoiceRecord) => void;
  resendBusy: string;
}) {
  return (
    <Card className="table-card billing5-history-card">
      <div className="card-heading">
        <div><h2>Invoices</h2><p>Invoices are issued by ZECE LA GRILE S.R.L. after Coresome confirms your payment.</p></div>
      </div>
      {invoices.length === 0 ? (
        <EmptyState
          icon={<ReceiptText size={28} />}
          title="No invoices yet"
          description="Your invoice will appear here after a verified credit purchase."
        />
      ) : (
        <div className="responsive-table">
          <table>
            <thead><tr><th>Invoice</th><th>Status</th><th>Issued</th><th>Total</th><th>PDF</th></tr></thead>
            <tbody>
              {invoices.map((invoice) => (
                <tr key={invoice.id}>
                  <td><strong>{invoice.number ?? `${invoice.series} — pending`}</strong><small>{invoice.tax_treatment}</small></td>
                  <td><Badge tone={statusTone(invoice.status)}>{invoice.status.replaceAll("_", " ")}</Badge></td>
                  <td>{formatBillingDate(invoice.issued_at)}</td>
                  <td>{moneyText(invoice.total, invoice.currency)}</td>
                  <td>
                    <div className="billing5-invoice-actions">
                      {invoice.download_available ? (
                        <>
                          <Button variant="secondary" size="sm" onClick={() => onDownload(invoice)}>
                            <Download size={14} /> Download PDF
                          </Button>
                          <Button
                            variant="secondary"
                            size="sm"
                            disabled={resendBusy === invoice.id}
                            onClick={() => onResend(invoice)}
                          >
                            <ReceiptText size={14} /> {resendBusy === invoice.id ? "Sending…" : "Resend invoice"}
                          </Button>
                        </>
                      ) : invoice.pdf_preparing ? (
                        <span className="billing5-muted">Your invoice is being prepared.</span>
                      ) : (
                        <span className="billing5-muted">Not issued</span>
                      )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  );
}

export function BillingPanel({ user }: { user: User }) {
  const router = useRouter();
  const billing = useApi<BillingSummary>("/api/v1/billing/summary");
  const options = useApi<PaymentOptions>("/api/v1/billing/options");
  const profiles = useApi<{ profiles: BillingProfile[] }>("/api/v1/billing/profiles");
  const [modalOpen, setModalOpen] = useState(false);
  const [step, setStep] = useState<1 | 2 | 3>(1);
  const [selectedAmount, setSelectedAmount] = useState("50.00");
  const [customAmount, setCustomAmount] = useState("");
  const [form, setForm] = useState<BillingForm>(() => emptyBillingForm(user));
  const [quote, setQuote] = useState<BillingQuote | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [acceptTerms, setAcceptTerms] = useState(false);
  const [ackPrivacy, setAckPrivacy] = useState(false);
  const [saveProfile, setSaveProfile] = useState(true);
  const [returnState, setReturnState] = useState<"idle" | "checking" | "done" | "cancelled" | "error">("idle");
  const [returnMessage, setReturnMessage] = useState("");
  const [returnDismissed, setReturnDismissed] = useState(false);
  const [resendBusy, setResendBusy] = useState("");
  const [historySearch, setHistorySearch] = useState("");
  const [historyType, setHistoryType] = useState("all");
  const [historyFrom, setHistoryFrom] = useState("");
  const [historyTo, setHistoryTo] = useState("");
  const data = billing.data;

  useEffect(() => {
    const timer = window.setInterval(billing.reload, 20_000);
    return () => window.clearInterval(timer);
  }, [billing.reload]);

  useEffect(() => {
    const orderId = router.query.get("order");
    const paymentState = router.query.get("payment");
    if ((paymentState === "cancel" || paymentState === "cancelled") && returnState === "idle") {
      setReturnState("cancelled");
      setReturnMessage("Checkout was cancelled. No USD service credit was added.");
      router.navigate("/dashboard/billing", { replace: true });
      return;
    }
    if (paymentState !== "return" || !orderId || returnState !== "idle") return;
    setReturnState("checking");
    setReturnMessage("Verifying the payment directly with Revolut...");
    api<PaymentOrder>(`/api/v1/billing/payments/${encodeURIComponent(orderId)}/reconcile`, {
      method: "POST",
      body: {},
    })
      .then((order) => {
        setReturnState("done");
        setReturnMessage(
          order.status === "COMPLETED"
            ? `Payment successful! ${formatUsd(Number(order.requested_credit_usd), 2)} has been added to your balance.`
            : `Payment is ${order.status.toLowerCase()}. No credit is added until Revolut confirms completion.`,
        );
        router.navigate("/dashboard/billing", { replace: true });
        billing.reload();
        profiles.reload();
      })
      .catch((caught: unknown) => {
        setReturnState("error");
        setReturnMessage(caught instanceof ApiError ? caught.message : "Payment verification is temporarily unavailable.");
      });
  }, [billing.reload, profiles.reload, returnState, router]);

  const real = useMemo<RealBillingSummary | null>(() => {
    const value = billing.data?.real;
    return value && "balance_usd" in value ? value : null;
  }, [billing.data]);
  const savedProfiles = profiles.data?.profiles ?? real?.billing_profiles ?? [];
  const historyFilterActive = Boolean(historySearch.trim() || historyType !== "all" || historyFrom || historyTo);
  const historyMatches = (timestamp: string | null | undefined, text: string, type = "") => {
    const day = localDateKey(timestamp);
    if (historyFrom && day && day < historyFrom) return false;
    if (historyTo && day && day > historyTo) return false;
    if (historyFrom && !day) return false;
    if (historyTo && !day) return false;
    if (historyType !== "all" && type !== historyType) return false;
    const needle = historySearch.trim().toLowerCase();
    return !needle || text.toLowerCase().includes(needle);
  };
  const filteredTransactions = (real?.transactions ?? []).filter((entry) =>
    historyMatches(entry.created_at, `${entry.entry_type} ${entry.description} ${entry.reference_id ?? ""}`, entry.entry_type),
  );
  const filteredOrders = (real?.payment_orders ?? []).filter((order) =>
    historyMatches(order.created_at, `${order.status} ${order.merchant_reference} ${order.id}`, order.status),
  );
  const filteredInvoices = (real?.invoices ?? []).filter((invoice) =>
    historyMatches(invoice.created_at, `${invoice.status} ${invoice.number ?? ""} ${invoice.series}`, invoice.status),
  );
  const filteredUsage = (data?.usage ?? []).filter((usage) =>
    historyMatches(usage.started_at, `${usage.deployment_name} ${usage.charge_kind} ${usage.deployment_id}`, usage.charge_kind),
  );
  const openUsage = (data?.usage ?? []).filter((usage) => usage.open);

  function openCredits(nextStep: 1 | 2 = 1, profile?: BillingProfile) {
    setError("");
    setNotice("");
    setQuote(null);
    setAcceptTerms(false);
    setAckPrivacy(false);
    setStep(nextStep);
    if (profile) setForm(formFromProfile(profile));
    else if (savedProfiles.length && !form.id && !form.country_code) {
      const preferred = savedProfiles.find((item) => item.is_default) ?? savedProfiles[0];
      setForm(formFromProfile(preferred));
    }
    setModalOpen(true);
  }

  function openNewProfile() {
    setForm(emptyBillingForm(user));
    setQuote(null);
    setError("");
    setStep(2);
    setModalOpen(true);
  }

  function updateForm<K extends keyof BillingForm>(key: K, value: BillingForm[K]) {
    setForm((current) => ({ ...current, [key]: value }));
    setQuote(null);
    setError("");
  }

  const effectiveAmount = customAmount.trim() || selectedAmount;

  async function saveCurrentProfile(): Promise<BillingProfile> {
    return api<BillingProfile>("/api/v1/billing/profiles", {
      method: "PUT",
      body: { ...form, is_default: saveProfile || form.is_default },
    });
  }

  async function saveProfileOnly() {
    setBusy(true);
    setError("");
    try {
      const saved = await saveCurrentProfile();
      setForm(formFromProfile(saved));
      profiles.reload();
      setNotice("Billing profile saved. You can reuse it for future credit purchases.");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The billing profile could not be saved.");
    } finally {
      setBusy(false);
    }
  }

  async function requestQuote() {
    if (!options.data?.payments_enabled) {
      setError("Real credit purchases are not enabled yet.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const result = await api<BillingQuote>("/api/v1/billing/quote", {
        method: "POST",
        body: { credit_amount_usd: effectiveAmount, billing_profile: form },
      });
      setQuote(result);
      setStep(3);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The final payment quote could not be calculated.");
    } finally {
      setBusy(false);
    }
  }

  async function startCheckout() {
    if (!quote) {
      setError("Request a fresh payment quote before continuing.");
      return;
    }
    if (!acceptTerms || !ackPrivacy) {
      setError("Accept the Terms and Conditions and acknowledge the Privacy Policy before continuing.");
      return;
    }
    if (!options.data) {
      setError("Billing configuration is still loading.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const order = await api<PaymentOrder>("/api/v1/billing/payments", {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          credit_amount_usd: effectiveAmount,
          billing_profile: form,
          billing_profile_id: form.id || undefined,
          quote_token: quote.quote_token,
          accept_terms: acceptTerms,
          acknowledge_privacy: ackPrivacy,
          terms_version: options.data.terms_version,
          privacy_version: options.data.privacy_version,
        },
      });
      if (!order.checkout_url) throw new ApiError(503, "CHECKOUT_UNAVAILABLE", "Revolut checkout is not available right now.");
      window.location.assign(order.checkout_url);
    } catch (caught) {
      if (caught instanceof ApiError && caught.code.startsWith("QUOTE_")) {
        setQuote(null);
        setStep(2);
      }
      setError(caught instanceof ApiError ? caught.message : "Checkout could not be started.");
    } finally {
      setBusy(false);
    }
  }

  async function downloadInvoice(invoice: InvoiceRecord) {
    setError("");
    try {
      const response = await fetch(`/api/v1/billing/invoices/${encodeURIComponent(invoice.id)}/pdf`, { credentials: "same-origin" });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(
          payload?.message || (response.status === 409 ? "Your invoice is being prepared." : "Invoice PDF could not be downloaded."),
        );
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${invoice.number ?? "coresome-invoice"}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Invoice PDF could not be downloaded.");
    }
  }

  async function resendInvoice(invoice: InvoiceRecord) {
    setResendBusy(invoice.id);
    setError("");
    setNotice("");
    try {
      await api(`/api/v1/billing/invoices/${encodeURIComponent(invoice.id)}/resend`, {
        method: "POST",
        body: {},
      });
      setNotice(`Invoice ${invoice.number ?? ""} will be emailed to your account address.`);
      billing.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "The invoice could not be resent.");
    } finally {
      setResendBusy("");
    }
  }

  const checkoutEnabled = Boolean(options.data?.checkout_enabled && real?.checkout_allowed);
  const displayBalance = real ? real.spendable_balance_usd : data?.balance_usd ?? 0;
  const displayPending = real ? real.pending_usage_usd : data?.open_usage_usd ?? 0;
  const displayAvailable = real ? real.available_after_open_usage_usd : data?.available_after_open_usage_usd ?? 0;

  return (
    <main className="app-page billing-page billing5-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Wallet & commercial billing"
          title="Usage & billing"
          description="Buy prepaid USD service credits, review real metered consumption, download invoices, and manage billing profiles."
          actions={
            <div className="billing5-header-actions">
              <Badge tone="green">
                Paid &amp; promotional credit
              </Badge>
              {checkoutEnabled ? (
                <Button onClick={() => openCredits(1)}>
                  <Plus size={16} /> Add credits
                </Button>
              ) : (
                <Button variant="secondary" disabled>
                  Credit purchases paused
                </Button>
              )}
            </div>
          }
        />

        {(billing.loading && !data) && <LoadingBlock label="Loading billing and wallet" />}
        {billing.error && <ErrorState title={apiErrorTitle(billing.error, "Billing unavailable")} message={billing.error.message} retry={billing.reload} />}
        {returnState === "checking" && <Notice tone="info" title="Confirming your payment">{returnMessage}</Notice>}
        {returnState === "done" && !returnDismissed && <Notice tone="success" title="Payment confirmed" onDismiss={() => setReturnDismissed(true)}>{returnMessage}</Notice>}
        {returnState === "cancelled" && !returnDismissed && <Notice tone="warning" title="Checkout cancelled" onDismiss={() => setReturnDismissed(true)}>{returnMessage}</Notice>}
        {returnState === "error" && <Notice tone="danger" title="Verification pending">{returnMessage}</Notice>}
        {notice && <Notice tone="success" title="Billing updated" onDismiss={() => setNotice("")}>{notice}</Notice>}
        {error && <Notice tone="danger" title="Billing action could not be completed">{error}</Notice>}

        {data && (
          <>
            {real?.low_balance && (
              <Notice tone={real.available_after_open_usage_usd <= 0 ? "danger" : "warning"} title={real.available_after_open_usage_usd <= 0 ? "USD service credit exhausted" : "Low USD service-credit balance"}>
                {real.available_after_open_usage_usd <= 0
                  ? "Running compute is stopped automatically. Encrypted files remain retained and storage charges continue until you add credits or terminate."
                  : `Your current workloads are consuming ${formatUsd(data?.current_spending_rate_usd ?? 0, 2)}/hour. You have ${formatUsd(real.available_after_open_usage_usd, 2)} available${data?.estimated_remaining_seconds != null ? `, enough for about ${formatDuration(data.estimated_remaining_seconds)}` : ""}. Add credits before the balance runs out.`}
              </Notice>
            )}
            <div className="stat-grid four billing5-stats">
              <Stat
                label="Spendable USD credit"
                value={formatUsd(displayBalance, 2)}
                detail={real ? `${formatUsd(real.balance_usd, 2)} paid · ${formatUsd(real.promotional_balance_usd, 2)} promotional` : "Paid and promotional credit"}
                icon={<Wallet size={17} />}
              />
              <Stat label="Pending usage" value={formatUsd(displayPending, 2)} detail={displayPending > 0 ? `${formatUsd(displayPending, 4)} estimated for open usage` : "No estimated charges awaiting confirmation"} icon={<CreditCard size={17} />} />
              <Stat label="Current hourly spending" value={`${formatUsd(data.current_spending_rate_usd, 2)}/h`} detail={`${data.billable_reservation_count} billable resource${data.billable_reservation_count === 1 ? "" : "s"}`} icon={<BarChart3 size={17} />} />
              <Stat label="Available after pending" value={formatUsd(displayAvailable, 2)} detail={data.estimated_remaining_seconds != null ? `About ${formatDuration(data.estimated_remaining_seconds)} at the current rate` : "No active spending rate"} icon={<ShieldCheck size={17} />} />
            </div>

            {real ? <RealLedgerSection real={real} /> : (
              <Notice tone="warning" title="Balance temporarily unavailable">
                Your confirmed balance and current charges cannot be displayed right now. Checkout and new deployments remain disabled until billing is available.
              </Notice>
            )}

            {real && (
              <Card className="table-card billing5-history-card">
                <div className="card-heading"><div><h2>Promotional credit</h2><p>Promotional grants, expiry dates and usage are shown separately from paid credit. Promotional credit is used first and cannot be converted to cash.</p></div></div>
                {real.promotional_transactions.length === 0 ? (
                  <EmptyState icon={<CreditCard size={28} />} title="No promotional activity" description="Promotional grants and expirations appear here separately from paid USD credits." />
                ) : (
                  <div className="responsive-table">
                    <table>
                      <thead><tr><th>Date</th><th>Type</th><th>Description</th><th>Amount</th><th>Balance after</th></tr></thead>
                      <tbody>
                        {real.promotional_transactions.map((entry) => (
                          <tr key={entry.id}>
                            <td>{formatBillingDate(entry.created_at)}</td>
                            <td><Badge tone={entry.entry_type === "GRANT" || entry.amount_usd > 0 ? "green" : "blue"}>{entryLabel(entry.entry_type)}</Badge></td>
                            <td>{entry.description}</td>
                            <td className={entry.amount_usd >= 0 ? "amount-plus" : "amount-minus"}>{entry.amount_usd >= 0 ? "+" : ""}{formatUsd(entry.amount_usd, 8)}</td>
                            <td>{formatUsd(entry.balance_after_usd, 8)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </Card>
            )}

            {openUsage.length > 0 && (
            <Card className="table-card billing5-history-card">
                <div className="card-heading"><div><h2>Active charges and retained storage</h2><p>Open usage appears as an estimate for a short time until it is finalized. Stopped workspaces continue billing the entire reserved SSD.</p></div></div>
                <div className="responsive-table">
                  <table>
                    <thead><tr><th>Instance</th><th>Charge</th><th>Started</th><th>Current estimate</th></tr></thead>
                    <tbody>
                      {openUsage.map((usage) => (
                        <tr key={usage.id}>
                          <td><Link to={`/dashboard/instances/${usage.deployment_id}`}><strong>{usage.deployment_name}</strong></Link></td>
                          <td><Badge tone={usage.charge_kind.includes("STORAGE") ? "cyan" : "blue"}>{usage.charge_kind.replaceAll("_", " ")}</Badge></td>
                          <td>{formatBillingDate(usage.started_at)}</td>
                          <td>{formatUsd(usage.cost_usd, 6)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            )}

            <div className="billing5-grid-two">
              <Card className="billing5-breakdown-card">
                <div className="billing5-card-title">
                  <span className="billing5-icon-box"><CreditCard size={18} /></span>
                  <div><h2>Estimated remaining runtime</h2><p>Based on pending usage and current reservations.</p></div>
                </div>
                <strong className="billing5-big-value">{data.estimated_remaining_seconds === null ? "No active compute" : data.estimated_remaining_seconds <= 0 ? "Stopped at zero" : formatDuration(data.estimated_remaining_seconds)}</strong>
                <div className="billing5-rate-row"><span>Per hour <strong>{formatUsd(data.current_spending_totals.per_hour_usd, 4)}</strong></span><span>Per 24h <strong>{formatUsd(data.current_spending_totals.per_24h_usd, 2)}</strong></span><span>Per 30d <strong>{formatUsd(data.current_spending_totals.per_30d_usd, 2)}</strong></span></div>
              </Card>
              <Card className="billing5-breakdown-card">
                <div className="billing5-card-title">
                  <span className="billing5-icon-box"><Landmark size={18} /></span>
                  <div><h2>Local encrypted SSD</h2><p>20 GiB included per allocated GPU while running.</p></div>
                </div>
                <strong className="billing5-big-value">{formatUsd(data.additional_storage_rates.per_gib_month_usd, 2)} <small>/ GiB / 30 days</small></strong>
                <p className="billing5-copy">When an instance is stopped, GPU, CPU and RAM are released and the entire reserved SSD is billed at {formatUsd(data.additional_storage_rates.per_gib_hour_usd, 8)} per GiB-hour. Files remain accessible without a GPU.</p>
              </Card>
            </div>

            <Notice tone="info" title="Stopping preserves files; termination deletes them">
              Stop confirms workload shutdown, returns the GPU to its independent miner, and keeps the encrypted workspace on its original host. Termination requires explicit confirmation and permanently deletes that instance&apos;s workspace.
            </Notice>

            <Card className="billing5-history-card billing5-filter-card">
              <div className="card-heading">
                <div><h2>Filter billing history</h2><p>Search payment, invoice and usage records. Date filters use your local calendar date; timestamps include your timezone.</p></div>
                {historyFilterActive && <Button variant="ghost" size="sm" onClick={() => { setHistorySearch(""); setHistoryType("all"); setHistoryFrom(""); setHistoryTo(""); }}>Clear filters</Button>}
              </div>
              <div className="billing5-filter-grid">
                <Field label="Search" htmlFor="billing-history-search">
                  <div className="billing5-search-input"><Search size={15} /><input id="billing-history-search" type="search" value={historySearch} onChange={(event) => setHistorySearch(event.target.value)} placeholder="Reference, description, status" /></div>
                </Field>
                <Field label="Record type or status" htmlFor="billing-history-type">
                  <select id="billing-history-type" value={historyType} onChange={(event) => setHistoryType(event.target.value)}>
                    <option value="all">All records</option>
                    <option value="CREDIT_PURCHASE">Credit purchase</option>
                    <option value="GPU_USAGE">GPU usage</option>
                    <option value="STORAGE_USAGE">Storage usage</option>
                    <option value="REFUND">Refund</option>
                    <option value="CHARGEBACK">Chargeback</option>
                    <option value="COMPLETED">Completed payment</option>
                    <option value="PENDING">Pending payment</option>
                    <option value="FAILED">Failed</option>
                    <option value="ISSUED">Issued invoice</option>
                    <option value="AMBIGUOUS">Ambiguous invoice</option>
                  </select>
                </Field>
                <Field label="From date" htmlFor="billing-history-from"><input id="billing-history-from" type="date" value={historyFrom} max={historyTo || undefined} onChange={(event) => setHistoryFrom(event.target.value)} /></Field>
                <Field label="To date" htmlFor="billing-history-to"><input id="billing-history-to" type="date" value={historyTo} min={historyFrom || undefined} onChange={(event) => setHistoryTo(event.target.value)} /></Field>
              </div>
            </Card>

            <div className="billing5-grid-two billing5-profiles">
              <Card className="billing5-breakdown-card">
                <div className="billing5-section-head">
                  <div><p className="eyebrow">Billing profile</p><h2>Saved billing details</h2><p>Reuse legal and address information for faster checkout.</p></div>
                  <Button variant="secondary" size="sm" onClick={openNewProfile}><Plus size={14} /> New profile</Button>
                </div>
                {savedProfiles.length === 0 ? (
                  <EmptyState icon={<FileText size={26} />} title="No billing profile saved" description="Add one before purchasing credits. Coresome never infers billing country or tax residency from your IP address." action={<Button variant="secondary" size="sm" onClick={openNewProfile}>Add billing profile</Button>} />
                ) : (
                  <div className="billing5-profile-list">
                    {savedProfiles.map((profile) => (
                      <div className="billing5-profile-row" key={profile.id}>
                        <div>
                          <strong>{profile.account_type === "BUSINESS" ? profile.legal_company_name : profile.full_name}</strong>
                          <small>{profile.address_line1}, {profile.city}, {profile.region} {profile.postal_code}, {profile.country_name ?? profile.country_code}</small>
                        </div>
                        <div className="billing5-profile-actions">
                          {profile.is_default && <Badge tone="green">Default</Badge>}
                          <Button variant="ghost" size="sm" onClick={() => openCredits(2, profile)}>Edit</Button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </Card>

              <Card className="billing5-breakdown-card">
                <div className="billing5-card-title">
                  <span className="billing5-icon-box"><ReceiptText size={18} /></span>
                  <div><h2>Payment and tax controls</h2><p>Transparent amounts before leaving Coresome.</p></div>
                </div>
                <ul className="billing5-check-list">
                  <li><CheckCircle2 size={15} /> Romanian checkouts use the official BNR USD/RON rate and pay in RON.</li>
                  <li><CheckCircle2 size={15} /> Customers outside Romania pay directly in USD.</li>
                  <li><CheckCircle2 size={15} /> Every quote fixes the amount, tax treatment and exchange-rate snapshot.</li>
                  <li><CheckCircle2 size={15} /> Card details are entered only on Revolut&apos;s hosted checkout.</li>
                </ul>
                {!options.data?.invoicing_enabled && (
                  <Notice tone="info" title="Automatic invoicing is temporarily unavailable">
                    You can still save billing details. An invoice will be issued after online invoicing is enabled.
                  </Notice>
                )}
              </Card>
            </div>

            <Card className="table-card billing5-history-card">
              <div className="card-heading"><div><h2>Payment history</h2><p>Confirmed purchases, the actual amount paid, and the matching invoice.</p></div></div>
              {filteredOrders.length === 0 ? (
                <EmptyState icon={<CreditCard size={28} />} title={historyFilterActive ? "No matching payments" : "No payments yet"} description={historyFilterActive ? "Change or clear the billing history filters." : checkoutEnabled ? "Add credits to continue to Revolut hosted checkout." : "Online checkout is currently unavailable."} />
              ) : (
                <div className="responsive-table">
                  <table>
                    <thead><tr><th>Date</th><th>Credits</th><th>Paid</th><th>Status</th><th>Invoice</th><th></th></tr></thead>
                    <tbody>
                      {filteredOrders.map((order) => {
                        const invoice = filteredInvoices.find((item) => item.payment_order_id === order.id);
                        return <tr key={order.id}>
                          <td>{formatBillingDate(order.created_at)}</td>
                          <td><strong>${order.requested_credit_usd} USD</strong><small>{order.exchange_rate ? `BNR ${order.exchange_rate} · ${order.exchange_rate_publication_date}` : "Direct USD checkout"}</small></td>
                          <td>{moneyText(order.checkout_total, order.checkout_currency)}<small>Tax {moneyText(order.tax_amount, order.checkout_currency)}</small></td>
                          <td><Badge tone={statusTone(order.status)}>{order.status.replaceAll("_", " ")}</Badge></td>
                          <td>{invoice?.number ? <Button variant="ghost" size="sm" disabled={!invoice.download_available} onClick={() => downloadInvoice(invoice)}>{invoice.download_available ? <Download size={14} /> : <FileText size={14} />}{invoice.number}</Button> : <span className="billing5-muted">Pending</span>}</td>
                          <td>{order.status === "PENDING" && order.checkout_url && <Button variant="secondary" size="sm" onClick={() => window.location.assign(order.checkout_url!)}>Continue <ArrowRight size={14} /></Button>}</td>
                        </tr>;
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <InvoiceTable invoices={filteredInvoices} onDownload={downloadInvoice} onResend={resendInvoice} resendBusy={resendBusy} />

            <Card className={`table-card billing5-history-card ${!real || (real.refunds.length === 0 && real.disputes.length === 0) ? "billing5-compact-empty" : ""}`}>
              <div className="card-heading"><div><h2>Refunds and disputes</h2><p>Confirmed refunds and payment disputes appear here.</p></div></div>
              {!real || (real.refunds.length === 0 && real.disputes.length === 0) ? (
                <EmptyState icon={<RefreshCw size={24} />} title="No refunds or disputes" description="There are no refunds or disputes on your account." />
              ) : (
                <div className="responsive-table">
                  <table>
                    <thead><tr><th>Recorded</th><th>Type</th><th>Payment order</th><th>Amount</th><th>Status</th><th>Reason</th></tr></thead>
                    <tbody>
                      {real.refunds.map((refund) => (
                        <tr key={refund.id}><td>{formatBillingDate(refund.created_at)}</td><td><Badge tone="amber">Refund</Badge></td><td><code>{refund.payment_order_id}</code></td><td>{moneyText(refund.amount, refund.currency)}</td><td><Badge tone={statusTone(refund.status)}>{refund.status.replaceAll("_", " ")}</Badge></td><td>{refund.reason}</td></tr>
                      ))}
                      {real.disputes.map((dispute) => (
                        <tr key={dispute.id}><td>{formatBillingDate(dispute.created_at)}</td><td><Badge tone="red">Dispute</Badge></td><td><code>{dispute.payment_order_id}</code></td><td>{moneyText(dispute.amount, dispute.currency)}</td><td><Badge tone={statusTone(dispute.status)}>{dispute.status.replaceAll("_", " ")}</Badge></td><td>{dispute.reason || "Payment dispute"}</td></tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card className="table-card billing5-history-card">
              <div className="card-heading"><div><h2>Account activity</h2><p>Credit purchases, usage charges, refunds, credits and corrections in USD.</p></div></div>
              {filteredTransactions.length === 0 ? (
                <EmptyState icon={<Wallet size={28} />} title={historyFilterActive ? "No matching activity" : "No account activity yet"} description={historyFilterActive ? "Change or clear the billing history filters." : "Confirmed credit purchases and metered charges appear here."} />
              ) : (
                <div className="responsive-table">
                  <table>
                    <thead><tr><th>Date</th><th>Type</th><th>Description</th><th>Amount</th><th>Balance after</th></tr></thead>
                    <tbody>
                      {filteredTransactions.map((entry) => (
                        <tr key={entry.id}>
                          <td>{formatBillingDate(entry.created_at)}</td>
                          <td><Badge tone={entry.amount_usd >= 0 ? "green" : "blue"}>{entryLabel(entry.entry_type)}</Badge></td>
                          <td>{entry.description}</td>
                          <td className={entry.amount_usd >= 0 ? "amount-plus" : "amount-minus"}>{entry.amount_usd >= 0 ? "+" : ""}{formatUsd(entry.amount_usd, 8)}</td>
                          <td>{formatUsd(entry.balance_after_usd, 8)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card className="table-card billing5-history-card">
              <div className="card-heading"><div><h2>Metered usage</h2><p>GPU rental, additional SSD and retained storage intervals.</p></div></div>
              {filteredUsage.length === 0 ? (
                <EmptyState title={historyFilterActive ? "No matching metered usage" : "No metered usage yet"} description={historyFilterActive ? "Change or clear the billing history filters." : "Usage begins only after an instance reaches READY."} />
              ) : (
                <div className="responsive-table">
                  <table>
                    <thead><tr><th>Instance</th><th>Charge</th><th>Started</th><th>Duration</th><th>GPU seconds</th><th>Cost</th><th>State</th></tr></thead>
                    <tbody>
                      {filteredUsage.map((usage) => (
                        <tr key={usage.id}>
                          <td><Link to={`/dashboard/instances/${usage.deployment_id}`}><strong>{usage.deployment_name}</strong></Link><small>{usage.gpu_count} × {usage.gpu_models.map((model) => model.replace("NVIDIA GeForce ", "")).join(", ")}</small></td>
                          <td><Badge tone={usage.charge_kind.includes("STORAGE") ? "cyan" : "blue"}>{usage.charge_kind.replaceAll("_", " ")}</Badge></td>
                          <td>{formatBillingDate(usage.started_at)}</td>
                          <td>{formatDuration(usage.billable_seconds)}</td>
                          <td>{usage.gpu_seconds.toFixed(2)}</td>
                          <td>{formatUsd(usage.cost_usd, 6)}<small>Service credit</small></td>
                          <td><Badge tone={usage.open ? "blue" : "neutral"}>{usage.open ? "Open estimate" : "Closed"}</Badge></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

          </>
        )}
      </div>

      <Modal
        open={modalOpen}
        size="wide"
        title={step === 1 ? "Add USD service credits" : step === 2 ? "Billing details" : "Review and pay"}
        description={step === 1 ? "Choose a prepaid Coresome amount. You will see the final currency and tax treatment before Revolut checkout." : step === 2 ? "Enter the details for the invoice and receipt. Country and tax residency are never inferred from your IP address." : "Check the final amount, currency and tax treatment before leaving Coresome."}
        onClose={() => { if (!busy) setModalOpen(false); }}
      >
        <div className="billing5-steps" aria-label="Checkout progress">
          <span className={step >= 1 ? "active" : ""}>1 Amount</span>
          <span className={step >= 2 ? "active" : ""}>2 Billing details</span>
          <span className={step >= 3 ? "active" : ""}>3 Review</span>
        </div>

        {!options.data && <LoadingBlock label="Loading checkout options" />}
        {options.error && <ErrorState title="Checkout unavailable" message={options.error.message} retry={options.reload} />}
        {options.data && !options.data.payments_enabled && (
          <Notice tone="warning" title="Online checkout is unavailable">
            You can save billing details now. Credit purchases will be available when online checkout is enabled.
          </Notice>
        )}
        {error && <Notice tone="danger" title="Checkout needs attention">{error}</Notice>}

        {step === 1 && options.data && (
          <div className="billing5-step-content">
            <div className="billing5-amount-grid">
              {options.data.suggested_credit_usd.map((amount) => (
                <button
                  type="button"
                  key={amount}
                  className={`billing5-amount ${selectedAmount === amount && !customAmount ? "selected" : ""}`}
                  onClick={() => { setSelectedAmount(amount); setCustomAmount(""); }}
                >
                  <strong>${Number(amount).toLocaleString("en-US", { minimumFractionDigits: 0, maximumFractionDigits: 2 })}</strong>
                  <span>USD service credit</span>
                </button>
              ))}
            </div>
            <Field label="Custom USD amount" hint={`Minimum $${options.data.minimum_credit_usd} · maximum $${options.data.maximum_credit_usd} · up to two decimal places`} htmlFor="billing-custom-amount">
              <div className="billing5-custom-amount"><span>$</span><input id="billing-custom-amount" inputMode="decimal" value={customAmount} onChange={(event) => setCustomAmount(event.target.value.replace(/[^0-9.]/g, ""))} placeholder="Enter another amount" /></div>
            </Field>
            <Notice tone="info" title="Service credit only">
              Credits are non-transferable Coresome USD service credits for GPU compute, AI applications, additional SSD and retained encrypted storage. They are not a general-purpose payment account.
            </Notice>
            <div className="billing5-modal-actions">
              <Button variant="ghost" onClick={() => setModalOpen(false)}>Cancel</Button>
              <Button onClick={() => { setError(""); setStep(2); }} disabled={!effectiveAmount || Number(effectiveAmount) <= 0}>Continue <ChevronRight size={16} /></Button>
            </div>
          </div>
        )}

        {step === 2 && options.data && (
          <div className="billing5-step-content">
            {savedProfiles.length > 0 && (
              <div className="billing5-profile-picker">
                <label htmlFor="billing-saved-profile">Reuse a saved profile</label>
                <select id="billing-saved-profile" value={form.id} onChange={(event) => { const selected = savedProfiles.find((item) => item.id === event.target.value); if (selected) setForm(formFromProfile(selected)); }}>
                  <option value="">Enter new billing details</option>
                  {savedProfiles.map((profile) => <option key={profile.id} value={profile.id}>{profile.account_type === "BUSINESS" ? profile.legal_company_name : profile.full_name} · {profile.country_name ?? profile.country_code}</option>)}
                </select>
              </div>
            )}
            <div className="billing5-account-type" role="radiogroup" aria-label="Account type">
              <label><input type="radio" name="account-type" checked={form.account_type === "INDIVIDUAL"} onChange={() => updateForm("account_type", "INDIVIDUAL")} /><span><strong>Individual</strong><small>Personal billing details</small></span></label>
              <label><input type="radio" name="account-type" checked={form.account_type === "BUSINESS"} onChange={() => updateForm("account_type", "BUSINESS")} /><span><strong>Business</strong><small>Company invoice details</small></span></label>
            </div>
            <div className="billing5-form-grid">
              <Field label="Full name" htmlFor="billing-full-name"><input id="billing-full-name" value={form.full_name} onChange={(event) => updateForm("full_name", event.target.value)} autoComplete="name" required /></Field>
              {form.account_type === "BUSINESS" && <Field label="Legal company name" htmlFor="billing-company-name"><input id="billing-company-name" value={form.legal_company_name} onChange={(event) => updateForm("legal_company_name", event.target.value)} autoComplete="organization" required /></Field>}
              <Field label="Billing email" htmlFor="billing-email"><input id="billing-email" type="email" value={form.billing_email} onChange={(event) => updateForm("billing_email", event.target.value)} autoComplete="email" required /></Field>
              <Field label="Country" hint="Select the billing country explicitly." htmlFor="billing-country"><select id="billing-country" value={form.country_code} onChange={(event) => { updateForm("country_code", event.target.value); updateForm("region", ""); }} required><option value="">Select country</option>{options.data.countries.map((country) => <option key={country.code} value={country.code}>{country.name} ({country.code})</option>)}</select></Field>
              <Field label={form.country_code === "RO" ? "County / Bucharest" : "County / State / Province / Region"} hint={form.country_code === "RO" ? "Start typing to search the Romanian county list." : undefined} htmlFor="billing-region">
                {form.country_code === "RO" ? (
                  <>
                    <input id="billing-region" list="billing-romanian-counties" value={form.region} onChange={(event) => updateForm("region", event.target.value)} placeholder="Search Romanian county" autoComplete="address-level1" required />
                    <datalist id="billing-romanian-counties">{options.data.romanian_counties.map((county) => <option key={county} value={county} />)}</datalist>
                  </>
                ) : (
                  <input id="billing-region" value={form.region} onChange={(event) => updateForm("region", event.target.value)} autoComplete="address-level1" />
                )}
              </Field>
              <Field label="City" htmlFor="billing-city"><input id="billing-city" value={form.city} onChange={(event) => updateForm("city", event.target.value)} autoComplete="address-level2" required /></Field>
              <Field label="Postal code" htmlFor="billing-postal"><input id="billing-postal" value={form.postal_code} onChange={(event) => updateForm("postal_code", event.target.value)} autoComplete="postal-code" required /></Field>
              <Field label="Address line 1" htmlFor="billing-address1"><input id="billing-address1" value={form.address_line1} onChange={(event) => updateForm("address_line1", event.target.value)} autoComplete="address-line1" required /></Field>
              <Field label="Address line 2 (optional)" htmlFor="billing-address2"><input id="billing-address2" value={form.address_line2} onChange={(event) => updateForm("address_line2", event.target.value)} autoComplete="address-line2" /></Field>
              {form.account_type === "BUSINESS" && (
                <>
                  <Field label="Tax identification number" htmlFor="billing-tax-id"><input id="billing-tax-id" value={form.tax_id} onChange={(event) => updateForm("tax_id", event.target.value)} required /></Field>
                  <Field label="VAT identification number (if applicable)" htmlFor="billing-vat-id"><input id="billing-vat-id" value={form.vat_id} onChange={(event) => updateForm("vat_id", event.target.value)} /></Field>
                  <Field label="Trade Registry number (where applicable)" htmlFor="billing-reg-com"><input id="billing-reg-com" value={form.trade_registry_number} onChange={(event) => updateForm("trade_registry_number", event.target.value)} /></Field>
                </>
              )}
            </div>
            <label className="billing5-save-check"><input type="checkbox" checked={saveProfile} onChange={(event) => setSaveProfile(event.target.checked)} /><span>Save or update this billing profile for future credit purchases</span></label>
            <div className="billing5-modal-actions billing5-modal-actions-split">
              <Button variant="ghost" onClick={() => setStep(1)} disabled={busy}><ChevronLeft size={16} /> Back</Button>
              <div>
                <Button variant="secondary" onClick={() => void saveProfileOnly()} disabled={busy}><Save size={15} /> Save profile</Button>
                <Button onClick={() => void requestQuote()} disabled={busy || !options.data.checkout_enabled}>{busy ? "Calculating..." : "Review final amount"} <ChevronRight size={16} /></Button>
              </div>
            </div>
          </div>
        )}

        {step === 3 && options.data && quote && (
          <div className="billing5-step-content">
            <div className="billing5-review-box">
              <div><span>Service credits</span><strong>${quote.requested_credit_usd} USD</strong></div>
              <div><span>Checkout subtotal</span><strong>{moneyText(quote.checkout_subtotal, quote.checkout_currency)}</strong></div>
              {quote.exchange_rate && <div><span>Official BNR USD/RON rate</span><strong>{quote.exchange_rate} <small>{quote.exchange_rate_publication_date}</small></strong></div>}
              <div><span>Tax treatment</span><strong>{quote.tax_treatment} · {moneyText(quote.tax_amount, quote.checkout_currency)}</strong></div>
              <div className="billing5-review-total"><span>Final payment amount</span><strong>{moneyText(quote.checkout_total, quote.checkout_currency)}</strong></div>
            </div>
            <p className="billing5-quote-note">This quote is fixed until {formatBillingDate(quote.quote_expires_at)}. A later BNR update cannot change this payment order. {quote.country_code === "RO" ? "You will pay in RON through Revolut and receive the requested USD service-credit amount." : "You will pay directly in USD through Revolut."}</p>
            <label className="billing5-legal-check"><input type="checkbox" checked={acceptTerms} onChange={(event) => setAcceptTerms(event.target.checked)} /><span>I accept the <a href="/terms" target="_blank" rel="noreferrer">Terms and Conditions</a>.</span></label>
            <label className="billing5-legal-check"><input type="checkbox" checked={ackPrivacy} onChange={(event) => setAckPrivacy(event.target.checked)} /><span>I acknowledge the <a href="/privacy" target="_blank" rel="noreferrer">Privacy Policy</a>.</span></label>
            <Notice tone="info" title="Hosted checkout">
              Coresome does not collect or store card details. You will be redirected to Revolut hosted checkout. Returning to Coresome does not credit your balance until the server independently verifies the completed payment.
            </Notice>
            <div className="billing5-modal-actions billing5-modal-actions-split">
              <Button variant="ghost" onClick={() => { setStep(2); setQuote(null); }} disabled={busy}><ChevronLeft size={16} /> Edit billing details</Button>
              <Button onClick={() => void startCheckout()} disabled={busy || !acceptTerms || !ackPrivacy || !options.data.checkout_enabled}><CreditCard size={16} /> {busy ? "Opening Revolut..." : `Pay ${moneyText(quote.checkout_total, quote.checkout_currency)}`}</Button>
            </div>
          </div>
        )}
      </Modal>
    </main>
  );
}
