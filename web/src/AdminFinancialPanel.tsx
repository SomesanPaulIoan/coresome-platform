import React, { useState } from "react";
import {
  AlertTriangle,
  BadgeDollarSign,
  Ban,
  CheckCircle2,
  Download,
  FileText,
  Landmark,
  RefreshCw,
  ReceiptText,
  Wallet,
} from "lucide-react";
import {
  api,
  apiErrorTitle,
  ApiError,
  formatDate,
  formatUsd,
  newIdempotencyKey,
} from "./api";
import {
  Badge, SectionLinks,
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


type FinancialOrder = {
  id: string;
  customer_email: string | null;
  customer_name: string | null;
  merchant_reference: string;
  status: string;
  requested_credit_usd: string;
  checkout_currency: string;
  checkout_total: string;
  checkout_total_minor?: number;
  tax_amount: string;
  exchange_rate: string | null;
  created_at: string;
};

type FinancialInvoice = {
  id: string;
  payment_order_id: string;
  customer_email?: string;
  series: string;
  number: string | null;
  status: string;
  currency: string;
  total: string;
  tax: string;
  attempt_count: number;
  last_error: string | null;
  pdf_status: string;
  pdf_attempt_count?: number;
  pdf_last_error?: string | null;
  email_delivery?: {
    status: string;
    attempt_count: number;
    sent_at: string | null;
    accepted_by_smtp: boolean;
    delivery_confirmed: boolean;
  };
  email_delivery_count?: number;
  efactura_status?: string;
  efactura_note?: string;
  efactura_evidence_ref?: string;
  efactura_updated_by?: string | null;
  efactura_updated_at?: string | null;
  collection?: {
    status: string;
    provider_reference: string | null;
    attempt_count: number;
    recorded_at: string | null;
    last_error: string | null;
  };
  created_at: string;
  issued_at: string | null;
};

type BalanceNotificationSettings = {
  settings: {
    low_balance_threshold_usd: string;
    early_warning_hours: number;
    critical_warning_hours: number;
  };
  active_usage_accounts: number;
  states_by_level: Record<string, number>;
  sender: string;
};

type CheckoutTaxPolicy = {
  id: string;
  version: number;
  country_code: string;
  customer_type: string;
  vat_registered: string;
  treatment: string;
  tax_rate_percent: string;
  tax_inclusive: boolean;
  reverse_charge: boolean;
  vies_required: boolean;
  fiscal_group_id?: string | null;
  country_codes?: string[];
  region_codes?: string[];
  turnover_policy_id?: string | null;
  seller_declaration_id?: string | null;
  invoice_note: string;
  reporting_note: string;
  smartbill_tax_name: string;
  revolut_currency_ready: boolean;
  smartbill_currency_ready: boolean;
  status: string;
  approved_by: string | null;
  approved_at: string | null;
  evidence_ref: string | null;
};

type CheckoutTaxOverview = {
  groups: Array<{
    id: string;
    name: string;
    region_scope: string;
    customer_type: string;
    vat_registered: string;
    checkout_currency: string;
    status: string;
    prerequisite_code: string;
    prerequisite_detail: string;
    evidence_ref: string;
    policies: CheckoutTaxPolicy[];
  }>;
  policies: CheckoutTaxPolicy[];
  checkout_contexts: Array<{
    country_code: string;
    account_type: string;
    vat_registered: string;
  }>;
};

type FiscalThresholdPolicy = {
  id: string;
  version: number;
  name: string;
  scope_type: string;
  scope_value: string;
  threshold_amount_minor: number | null;
  threshold_amount: string;
  threshold_currency: "RON" | "EUR" | "USD";
  current_external_turnover_minor?: number | null;
  current_external_turnover?: string;
  measurement_complete?: boolean;
  prior_external_turnover_minor?: number | null;
  prior_external_turnover?: string;
  warning_percentages: number[];
  enabled: boolean;
  legal_basis: string;
  resolution_requirement: string;
  evidence_ref: string;
  state: {
    measured_by_currency: Record<string, { amount_minor: number; amount: string }>;
    measured_amount: string;
    converted_amount: string | null;
    projected_period_end_amount: string | null;
    utilization_percent: string | null;
    highest_crossed_band: number | null;
    last_notified_band: number | null;
    conversion: Record<string, unknown>;
    conversion_rate_date: string | null;
    conversion_source: string | null;
    conversion_response_sha256: string | null;
    last_evaluated_at: number | null;
    last_error: string | null;
  };
};

type FiscalThresholdOverview = {
  period_key: string;
  owner_alert_recipient_configured: boolean;
  sender: string;
  policies: FiscalThresholdPolicy[];
};

type CustomerBalance = {
  user_id: string;
  email: string;
  display_name: string;
  status: string;
  balance_usd: number;
  balance_exact: string;
  promotional_balance_usd: number;
  promotional_balance_exact: string;
  spendable_balance_usd: number;
};

type FinancialOverview = {
  generated_at: string;
  revenue: {
    funds_collected_by_currency: Record<string, { orders: number; amount: string; amount_minor: number }>;
    outstanding_customer_credits_usd: number;
    outstanding_customer_credits_exact: string;
    gpu_consumed_usd: number;
    storage_consumed_usd: number;
    refunds_usd: number;
    chargebacks_usd: number;
    payment_processing_fees: { available: boolean; reason?: string };
  };
  payment_statuses: Array<{ status: string; count: number; amount_minor: number }>;
  orders: FinancialOrder[];
  pending_payments: FinancialOrder[];
  failed_payments: FinancialOrder[];
  refunds: Array<Record<string, unknown>>;
  disputes: Array<Record<string, unknown>>;
  webhooks: Array<{
    provider_event_type: string;
    provider_order_id: string | null;
    merchant_reference: string | null;
    outcome: string;
    failure_reason: string | null;
    duplicate_count: number;
    received_at: string;
    processed_at: string | null;
  }>;
  payment_events: Array<{
    order_id: string;
    merchant_reference: string;
    event_type: string;
    actor: string;
    provider_event_type: string | null;
    outcome: string;
    detail: Record<string, unknown>;
    created_at: string;
  }>;
  invoices: FinancialInvoice[];
  customer_balances: CustomerBalance[];
  adjustments: Array<Record<string, unknown>>;
  revenue_by_rig: Record<string, { gpu_rental_revenue_usd: number; storage_revenue_usd: number }>;
  revenue_by_gpu: Array<{ gpu_uuid: string; host_id: string | null; model: string | null; state: string | null; gpu_rental_revenue_usd: number }>;
  exchange_rates: Array<{ publication_date: string; currency: string; rate: string; retrieved_at: string; sha256: string }>;
  reconciliation: {
    ok: boolean;
    issues: string[];
    completed_orders_missing_credit: Array<Record<string, unknown>>;
    completed_orders_missing_invoice: Array<Record<string, unknown>>;
    pending_webhooks: Array<Record<string, unknown>>;
    negative_wallets: Array<Record<string, unknown>>;
  };
  integration_health: Record<string, unknown>;
  gpu_utilization: {
    summary: { gpus_total: number; gpus_available: number; gpus_mining: number; gpus_rented: number };
    gpus: Array<{ gpu_uuid: string | null; host_id: string | null; model: string | null; state: string | null; utilization_percent: number | null; utilization_quality: string | null; power_draw_w: number | null; temperature_c: number | null }>;
  };
};


function tone(status: string): "green" | "amber" | "red" | "blue" | "neutral" {
  if (["COMPLETED", "ISSUED"].includes(status)) return "green";
  if (["PENDING", "CREATING", "QUEUED", "SUBMITTING", "PENDING_FISCAL_REVIEW", "REQUESTED"].includes(status)) return "blue";
  if (["FAILED", "CANCELLED", "EXPIRED", "CHARGEBACK"].includes(status)) return "red";
  if (["REFUNDED", "PARTIALLY_REFUNDED", "AMBIGUOUS", "DISPUTED"].includes(status)) return "amber";
  return "neutral";
}


export function AdminFinancialPanel() {
  const overview = useApi<FinancialOverview>("/api/v1/admin/financial/overview");
  const balanceSettings = useApi<BalanceNotificationSettings>("/api/v1/admin/financial/balance-notifications");
  const checkoutPolicies = useApi<CheckoutTaxOverview>("/api/v1/admin/financial/checkout-policies");
  const fiscalThresholds = useApi<FiscalThresholdOverview>("/api/v1/admin/financial/fiscal-thresholds");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [refundOrder, setRefundOrder] = useState<FinancialOrder | null>(null);
  const [refundAmount, setRefundAmount] = useState("");
  const [refundReason, setRefundReason] = useState("");
  const [refundConfirm, setRefundConfirm] = useState("");
  const [adjustAccount, setAdjustAccount] = useState<CustomerBalance | null>(null);
  const [adjustAmount, setAdjustAmount] = useState("");
  const [adjustType, setAdjustType] = useState("ADMIN_ADJUSTMENT");
  const [adjustReason, setAdjustReason] = useState("");
  const [adjustConfirm, setAdjustConfirm] = useState(false);
  const [adjustError, setAdjustError] = useState("");
  const [adjustReceipt, setAdjustReceipt] = useState("");
  const pendingAdjustment = React.useRef(new Map<string, {
    amount: string; type: string; reason: string; key: string;
  }>());
  const postingAdjustment = React.useRef(false);
  const retrying = !!adjustAccount && pendingAdjustment.current.has(adjustAccount.user_id);
  const amountValid = /^[+-]?(?:\d+(?:\.\d{0,8})?|\.\d{1,8})$/.test(adjustAmount.trim())
    && /[1-9]/.test(adjustAmount);
  const [resolveInvoice, setResolveInvoice] = useState<FinancialInvoice | null>(null);
  const [resolveNumber, setResolveNumber] = useState("");
  const [resolveEvidence, setResolveEvidence] = useState("");
  const [resendInvoice, setResendInvoice] = useState<FinancialInvoice | null>(null);
  const [resendReason, setResendReason] = useState("");
  const [resendConfirm, setResendConfirm] = useState(false);
  const [lowThreshold, setLowThreshold] = useState("");
  const [earlyHours, setEarlyHours] = useState("");
  const [criticalHours, setCriticalHours] = useState("");
  const [policyModalOpen, setPolicyModalOpen] = useState(false);
  const [policyCountry, setPolicyCountry] = useState("");
  const [policyType, setPolicyType] = useState("INDIVIDUAL");
  const [policyVat, setPolicyVat] = useState("NO");
  const [policyTreatment, setPolicyTreatment] = useState("");
  const [policyRate, setPolicyRate] = useState("");
  const [policyInclusive, setPolicyInclusive] = useState(false);
  const [policyReverse, setPolicyReverse] = useState(false);
  const [policyVies, setPolicyVies] = useState(false);
  const [policyNote, setPolicyNote] = useState("");
  const [policyReporting, setPolicyReporting] = useState("");
  const [policySmartbillTax, setPolicySmartbillTax] = useState("");
  const [policyEvidence, setPolicyEvidence] = useState("");
  const [policyRevolutReady, setPolicyRevolutReady] = useState(false);
  const [policySmartbillReady, setPolicySmartbillReady] = useState(false);
  const [policyError, setPolicyError] = useState("");
  const [thresholdPolicy, setThresholdPolicy] = useState<FiscalThresholdPolicy | null>(null);
  const [thresholdAmount, setThresholdAmount] = useState("");
  const [thresholdCurrentExternal, setThresholdCurrentExternal] = useState("");
  const [thresholdPriorExternal, setThresholdPriorExternal] = useState("");
  const [thresholdCurrency, setThresholdCurrency] = useState<"RON" | "EUR" | "USD">("RON");
  const [thresholdBands, setThresholdBands] = useState("70,85,95,100");
  const [thresholdEvidence, setThresholdEvidence] = useState("");
  const [thresholdEnabled, setThresholdEnabled] = useState(false);
  const [thresholdConfirm, setThresholdConfirm] = useState(false);
  const [thresholdError, setThresholdError] = useState("");
  const [efacturaInvoice, setEfacturaInvoice] = useState<FinancialInvoice | null>(null);
  const [efacturaStatus, setEfacturaStatus] = useState("REVIEW_REQUIRED");
  const [efacturaNote, setEfacturaNote] = useState("");
  const [efacturaEvidence, setEfacturaEvidence] = useState("");
  const [efacturaConfirm, setEfacturaConfirm] = useState(false);
  const [efacturaError, setEfacturaError] = useState("");

  React.useEffect(() => {
    if (!balanceSettings.data) return;
    setLowThreshold(balanceSettings.data.settings.low_balance_threshold_usd);
    setEarlyHours(String(balanceSettings.data.settings.early_warning_hours));
    setCriticalHours(String(balanceSettings.data.settings.critical_warning_hours));
  }, [balanceSettings.data]);

  const data = overview.data;
  const thresholdData = fiscalThresholds.data && Array.isArray(fiscalThresholds.data.policies)
    ? fiscalThresholds.data
    : null;
  const currencyCollected = data?.revenue.funds_collected_by_currency ?? {};
  const primaryCollected = Object.entries(currencyCollected);

  async function submitRefund() {
    if (!refundOrder || refundConfirm !== "REFUND") return;
    const amount = Number(refundAmount);
    if (!Number.isFinite(amount) || amount <= 0) {
      setError("Enter a valid refund amount.");
      return;
    }
    setBusy("refund");
    setError("");
    try {
      await api(`/api/v1/admin/financial/orders/${encodeURIComponent(refundOrder.id)}/refund`, {
        method: "POST",
        idempotencyKey: newIdempotencyKey(),
        body: {
          amount_minor: Math.round(amount * 100),
          reason: refundReason,
          confirm_refund: true,
        },
      });
      setRefundOrder(null);
      setRefundAmount("");
      setRefundReason("");
      setRefundConfirm("");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Refund could not be requested.");
    } finally {
      setBusy("");
    }
  }

  function openAdjustment(customer: CustomerBalance) {
    const pending = pendingAdjustment.current.get(customer.user_id);
    setAdjustAccount(customer);
    setAdjustAmount(pending?.amount ?? "");
    setAdjustReason(pending?.reason ?? "");
    setAdjustType(pending?.type ?? "ADMIN_ADJUSTMENT");
    setAdjustError("");
    setAdjustReceipt("");
    setAdjustConfirm(false);
  }

  async function submitAdjustment() {
    if (!adjustAccount || postingAdjustment.current || !amountValid || !adjustConfirm || adjustReason.trim().length < 8) return;
    const customer = adjustAccount;
    const previous = pendingAdjustment.current.get(customer.user_id);
    const attempt = previous ?? {
      amount: adjustAmount.trim(), type: adjustType, reason: adjustReason.trim(), key: newIdempotencyKey(),
    };
    postingAdjustment.current = true;
    setBusy("adjust");
    setAdjustError("");
    try {
      const result = await api<{ entry_id: string; created: boolean; balance_usd: string }>(
        '/api/v1/admin/financial/accounts/' + encodeURIComponent(customer.user_id) + '/adjust', {
          method: "POST",
          idempotencyKey: attempt.key,
          body: {
            amount_usd: attempt.amount,
            entry_type: attempt.type,
            reason: attempt.reason,
            confirm_adjustment: true,
          },
        },
      );
      if (!result?.entry_id || typeof result.created !== "boolean" || typeof result.balance_usd !== "string") {
        throw new Error("Missing ledger receipt");
      }
      pendingAdjustment.current.delete(customer.user_id);
      setAdjustReceipt([customer.display_name, result.created ? "Adjustment posted" : "Already posted, no duplicate",
        "Balance " + result.balance_usd + " USD", "Entry " + result.entry_id].join(" · "));
      setAdjustAccount(null);
      setAdjustAmount("");
      setAdjustReason("");
      setAdjustConfirm(false);
      overview.reload();
    } catch (caught) {
      // A server or transport failure may follow a committed ledger entry.
      // Keep that exact request in memory for an idempotent retry, including across modal closes.
      if (previous || !(caught instanceof ApiError) || !caught.status || caught.status >= 500) {
        pendingAdjustment.current.set(customer.user_id, attempt);
      }
      setAdjustError(caught instanceof ApiError ? caught.message : "The server did not confirm a ledger entry.");
      setAdjustConfirm(false);
    } finally {
      postingAdjustment.current = false;
      setBusy("");
    }
  }

  async function retryInvoice(invoice: FinancialInvoice) {
    if (!window.confirm(`Retry invoice ${invoice.number ?? invoice.id}? Ambiguous submissions are never retried automatically.`)) return;
    setBusy(`invoice:${invoice.id}`);
    setError("");
    try {
      await api(`/api/v1/admin/financial/invoices/${encodeURIComponent(invoice.id)}/retry`, {
        method: "POST",
        body: { confirm_retry: true },
      });
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Invoice retry failed.");
    } finally {
      setBusy("");
    }
  }

  async function submitInvoiceResolution() {
    if (!resolveInvoice || !resolveNumber.trim() || resolveEvidence.trim().length < 12) return;
    setBusy(`resolve:${resolveInvoice.id}`);
    setError("");
    try {
      await api(`/api/v1/admin/financial/invoices/${encodeURIComponent(resolveInvoice.id)}/resolve`, {
        method: "POST",
        body: {
          external_number: resolveNumber.trim(),
          evidence: resolveEvidence.trim(),
          confirm_resolve: true,
        },
      });
      setResolveInvoice(null);
      setResolveNumber("");
      setResolveEvidence("");
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Invoice reconciliation failed.");
    } finally {
      setBusy("");
    }
  }

  async function downloadInvoicePdf(invoice: FinancialInvoice) {
    setError("");
    try {
      const response = await fetch(`/api/v1/admin/financial/invoices/${encodeURIComponent(invoice.id)}/pdf`, { credentials: "same-origin" });
      if (!response.ok) {
        const payload = await response.json().catch(() => ({}));
        throw new Error(payload?.message || "Invoice PDF is unavailable.");
      }
      const blob = await response.blob();
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${invoice.number ?? invoice.id}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Invoice PDF could not be downloaded.");
    }
  }

  async function submitInvoiceResend() {
    if (!resendInvoice || !resendConfirm || resendReason.trim().length < 8) return;
    setBusy(`resend:${resendInvoice.id}`);
    setError("");
    try {
      await api(`/api/v1/admin/financial/invoices/${encodeURIComponent(resendInvoice.id)}/resend`, {
        method: "POST",
        body: { confirmed: true, reason: resendReason.trim() },
      });
      setResendInvoice(null);
      setResendReason("");
      setResendConfirm(false);
      overview.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Invoice resend could not be queued.");
    } finally {
      setBusy("");
    }
  }

  async function saveBalanceSettings() {
    setBusy("balance-settings");
    setError("");
    try {
      await api("/api/v1/admin/financial/balance-notifications", {
        method: "PUT",
        body: {
          low_balance_threshold_usd: lowThreshold,
          early_warning_hours: Number(earlyHours),
          critical_warning_hours: Number(criticalHours),
        },
      });
      balanceSettings.reload();
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Balance notification settings could not be saved.");
    } finally {
      setBusy("");
    }
  }

  async function activateCheckoutPolicy() {
    if (
      !policyCountry.trim() ||
      !policyTreatment.trim() ||
      policyEvidence.trim().length < 8 ||
      policyNote.trim().length < 8 ||
      policyReporting.trim().length < 8 ||
      !policyRevolutReady ||
      !policySmartbillReady
    ) {
      return;
    }
    setBusy("checkout-policy");
    setPolicyError("");
    try {
      await api("/api/v1/admin/financial/checkout-policies", {
        method: "POST",
        body: {
          country_code: policyCountry.trim().toUpperCase(),
          customer_type: policyType,
          vat_registered: policyType === "INDIVIDUAL" ? "NO" : policyVat,
          treatment: policyTreatment.trim().toUpperCase(),
          tax_rate_percent: policyRate,
          tax_inclusive: policyInclusive,
          reverse_charge: policyReverse,
          vies_required: policyVies,
          invoice_note: policyNote.trim(),
          reporting_note: policyReporting.trim(),
          smartbill_tax_name: policySmartbillTax.trim(),
          evidence_ref: policyEvidence.trim(),
          revolut_currency_ready: policyRevolutReady,
          smartbill_currency_ready: policySmartbillReady,
        },
      });
      setPolicyModalOpen(false);
      setPolicyVies(false);
      setPolicyCountry("");
      setPolicyTreatment("");
      setPolicyRate("");
      setPolicyNote("");
      setPolicyReporting("");
      setPolicySmartbillTax("");
      setPolicyEvidence("");
      setPolicyRevolutReady(false);
      setPolicySmartbillReady(false);
      checkoutPolicies.reload();
      overview.reload();
    } catch (caught) {
      setPolicyError(
        caught instanceof ApiError
          ? caught.message
          : "The checkout policy could not be activated.",
      );
    } finally {
      setBusy("");
    }
  }

  async function saveFiscalThreshold() {
    if (!thresholdPolicy || !thresholdConfirm || thresholdEvidence.trim().length < 8) return;
    const bands = thresholdBands
      .split(",")
      .map((value) => Number(value.trim()))
      .filter((value) => Number.isInteger(value) && value > 0 && value <= 200);
    if (!bands.length) {
      setThresholdError("Enter at least one whole warning percentage between 1 and 200.");
      return;
    }
    setBusy("fiscal-threshold");
    setThresholdError("");
    try {
      await api(`/api/v1/admin/financial/fiscal-thresholds/${encodeURIComponent(thresholdPolicy.id)}`, {
        method: "PUT",
        body: {
          threshold_amount: thresholdAmount.trim(),
          threshold_currency: thresholdCurrency,
          current_external_turnover: thresholdCurrentExternal.trim(),
          prior_external_turnover: thresholdPriorExternal.trim(),
          warning_percentages: bands,
          enabled: thresholdEnabled,
          evidence_ref: thresholdEvidence.trim(),
          confirm: true,
        },
      });
      setThresholdPolicy(null);
      fiscalThresholds.reload();
    } catch (caught) {
      setThresholdError(caught instanceof ApiError ? caught.message : "Fiscal threshold settings could not be saved.");
    } finally {
      setBusy("");
    }
  }

  async function saveEfacturaStatus() {
    if (!efacturaInvoice || !efacturaConfirm || efacturaNote.trim().length < 8 || efacturaEvidence.trim().length < 8) return;
    setBusy("efactura");
    setEfacturaError("");
    try {
      await api(`/api/v1/admin/financial/invoices/${encodeURIComponent(efacturaInvoice.id)}/efactura`, {
        method: "PUT",
        body: {
          status: efacturaStatus,
          note: efacturaNote.trim(),
          evidence_ref: efacturaEvidence.trim(),
          confirm: true,
        },
      });
      setEfacturaInvoice(null);
      setEfacturaConfirm(false);
      overview.reload();
    } catch (caught) {
      setEfacturaError(caught instanceof ApiError ? caught.message : "e-Factura status could not be recorded.");
    } finally {
      setBusy("");
    }
  }

  if (overview.loading && !data) return <LoadingBlock label="Loading financial reconciliation" />;
  if (overview.error || !data) {
    return <ErrorState title={apiErrorTitle(overview.error, "Financial administration unavailable")} message={overview.error?.message ?? "Administrator MFA enrollment is required."} retry={overview.reload} />;
  }

  return (
    <div className="admin-financial5">
      {error && <Notice tone="danger" title="Financial action failed">{error}</Notice>}
      <Notice tone={data.reconciliation.ok ? "info" : "warning"} title={data.reconciliation.ok ? "Ledger reconciliation passed" : "Reconciliation requires review"}>
        {data.reconciliation.ok
          ? "Completed payments, credit ledger entries and invoice records are internally consistent in this database snapshot."
          : data.reconciliation.issues.join(" · ")}
      </Notice>

      <div className="stat-grid four">
        <Stat
          label="Funds collected"
          value={primaryCollected.length ? primaryCollected.map(([currency, item]) => `${item.amount} ${currency}`).join(" · ") : "$0.00"}
          detail={`${data.orders.filter((order) => order.status === "COMPLETED").length} completed payment orders`}
          icon={<BadgeDollarSign size={17} />}
        />
        <Stat label="Outstanding credits" value={formatUsd(data.revenue.outstanding_customer_credits_usd, 4)} detail="Unconsumed customer service credits; not revenue yet" icon={<Wallet size={17} />} />
        <Stat label="Compute and legacy storage" value={formatUsd(data.revenue.gpu_consumed_usd + data.revenue.storage_consumed_usd, 4)} detail={`${formatUsd(data.revenue.gpu_consumed_usd, 4)} GPU · ${formatUsd(data.revenue.storage_consumed_usd, 4)} storage`} icon={<Landmark size={17} />} />
        <Stat label="Refunds + chargebacks" value={formatUsd(data.revenue.refunds_usd + data.revenue.chargebacks_usd, 2)} detail={`${formatUsd(data.revenue.refunds_usd, 2)} refunds · ${formatUsd(data.revenue.chargebacks_usd, 2)} chargebacks`} icon={<Ban size={17} />} />
      </div>

      <Notice tone="warning" title="Payment processing fees unavailable">
        {data.revenue.payment_processing_fees.reason}. Fees are not deduced or estimated until a reconciled Revolut statement is imported.
      </Notice>

            <SectionLinks label="Financial operations" sections={{"section-notifications": "Notifications", "section-tax": "Tax", "section-exports": "Exports", "section-payments": "Payments", "section-invoices": "Invoices", "section-balances": "Balances", "section-revenue": "Revenue", "section-health": "Health"}}/>
      <Card className="admin-financial-card">
        <div className="card-heading">
          <div>
            <h2 id="section-notifications">Usage-aware balance notifications</h2>
            <p>Warnings are sent only during billable usage. Sender: {balanceSettings.data?.sender ?? "Coresome Billing <billing@coresome.eu>"}.</p>
          </div>
        </div>
        {!balanceSettings.data && <LoadingBlock label="Loading balance notification settings" />}
        {balanceSettings.data && (
          <div className="admin-financial-settings">
            <Field label="Low-balance threshold (USD)" htmlFor="admin-low-threshold">
              <input id="admin-low-threshold" inputMode="decimal" value={lowThreshold} onChange={(event) => setLowThreshold(event.target.value)} />
            </Field>
            <Field label="Early warning (hours remaining)" htmlFor="admin-early-hours">
              <input id="admin-early-hours" inputMode="decimal" value={earlyHours} onChange={(event) => setEarlyHours(event.target.value)} />
            </Field>
            <Field label="Critical warning (hours remaining)" htmlFor="admin-critical-hours">
              <input id="admin-critical-hours" inputMode="decimal" value={criticalHours} onChange={(event) => setCriticalHours(event.target.value)} />
            </Field>
            <Button disabled={busy === "balance-settings"} onClick={() => void saveBalanceSettings()}>
              {busy === "balance-settings" ? "Saving…" : "Save thresholds"}
            </Button>
            <p className="billing5-muted">Active usage accounts: {balanceSettings.data.active_usage_accounts}. Idle balances never receive low-credit alerts.</p>
          </div>
        )}
      </Card>

      <Card className="table-card admin-financial-card">
        <div className="card-heading">
          <div>
            <h2 id="section-tax">Fiscal threshold monitoring</h2>
            <p>Proactive alerts combine completed Coresome sales, optional company-wide turnover from other activities and official BNR conversion where needed. Monitoring never changes checkout eligibility.</p>
          </div>
          <Button variant="quiet" onClick={fiscalThresholds.reload} disabled={fiscalThresholds.loading}><RefreshCw size={14} /> Refresh</Button>
        </div>
        {!thresholdData ? (
          fiscalThresholds.error ? <ErrorState title="Fiscal thresholds unavailable" message={fiscalThresholds.error.message} retry={fiscalThresholds.reload} /> : <LoadingBlock label="Loading fiscal thresholds" />
        ) : (
          <>
            <Notice tone={thresholdData.owner_alert_recipient_configured ? "info" : "warning"} title={`${thresholdData.period_key} calendar-period monitoring`}>
              Alerts are queued through {thresholdData.sender}. {thresholdData.owner_alert_recipient_configured ? "The private owner recipient is configured." : "No private owner alert recipient is configured."}
            </Notice>
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead><tr><th>Threshold</th><th>Measured</th><th>Projection</th><th>Alert state</th><th>Legal action</th><th></th></tr></thead>
                <tbody>
                  {thresholdData.policies.map((policy) => (
                    <tr key={policy.id}>
                      <td><strong>{policy.name}</strong><small>{policy.scope_type.replaceAll("_", " ")} · v{policy.version}</small></td>
                      <td>
                        <strong>{policy.enabled ? (policy.state.converted_amount ?? "Not calculated") : "Monitoring disabled"}</strong>
                        <small>{policy.state.measured_by_currency && Object.keys(policy.state.measured_by_currency).length ? Object.entries(policy.state.measured_by_currency).map(([currency, item]) => `${item.amount} ${currency}`).join(" · ") : "No matching completed sales"}</small>
                        <small>Other company turnover: {policy.current_external_turnover ?? "Not entered"}{policy.measurement_complete === false ? " · lower bound" : ""}</small>
                        <small>Threshold {policy.threshold_amount} {policy.enabled ? "" : "· disabled"}</small>
                      </td>
                      <td>{policy.state.projected_period_end_amount ?? "—"}<small>{policy.state.utilization_percent ? `${policy.state.utilization_percent}% of threshold` : "—"}</small></td>
                      <td><Badge tone={policy.state.highest_crossed_band !== null && policy.state.highest_crossed_band >= 100 ? "red" : policy.state.highest_crossed_band ? "amber" : policy.enabled ? "green" : "neutral"}>{policy.state.highest_crossed_band ? `${policy.state.highest_crossed_band}% band crossed` : policy.enabled ? "Within bands" : "Disabled"}</Badge><small>{policy.state.last_notified_band ? `Last alert ${policy.state.last_notified_band}%` : "No alert sent this period"}</small>{policy.state.last_error && <small className="field-error">{policy.state.last_error}</small>}</td>
                      <td>{policy.resolution_requirement}<small>Basis: {policy.legal_basis}</small></td>
                      <td><Button variant="secondary" size="sm" onClick={() => {
                        setThresholdPolicy(policy);
                        setThresholdAmount(policy.threshold_amount_minor !== null ? (policy.threshold_amount_minor / 100).toFixed(2) : "");
                        setThresholdCurrentExternal(policy.current_external_turnover_minor !== null && policy.current_external_turnover_minor !== undefined ? (policy.current_external_turnover_minor / 100).toFixed(2) : "");
                        setThresholdPriorExternal(policy.prior_external_turnover_minor !== null && policy.prior_external_turnover_minor !== undefined ? (policy.prior_external_turnover_minor / 100).toFixed(2) : "");
                        setThresholdCurrency(policy.threshold_currency);
                        setThresholdBands(policy.warning_percentages.join(","));
                        setThresholdEvidence(policy.evidence_ref);
                        setThresholdEnabled(policy.enabled);
                        setThresholdConfirm(false);
                        setThresholdError("");
                      }}>Configure</Button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Card>

      <Card className="table-card admin-financial-card">
        <div className="card-heading">
          <div>
            <h2>Commercial fiscal groups</h2>
            <p>Shared rules cover every country and customer category by default. Exact-country policies are audited tax overrides and cannot create a geographic allowlist.</p>
          </div>
          <Button variant="secondary" size="sm" onClick={() => { setPolicyModalOpen(true); setPolicyError(""); }}>
            Add policy override
          </Button>
        </div>
        {!checkoutPolicies.data ? (
          <LoadingBlock label="Loading checkout policies" />
        ) : (checkoutPolicies.data.groups ?? []).length === 0 ? (
          <EmptyState title="No commercial groups" description="No billing category can quote until an active commercial group is recorded." />
        ) : (
          <div className="responsive-table" tabIndex={0}>
            <table>
              <thead><tr><th>Group</th><th>Scope</th><th>Currency</th><th>Availability</th><th>Policy</th><th>Prerequisite or exception</th></tr></thead>
              <tbody>
                {(checkoutPolicies.data.groups ?? []).map((group) => {
                  const active = group.policies.filter((policy) => policy.status === "APPROVED");
                  return (
                    <tr key={group.id}>
                      <td><strong>{group.name}</strong><small>{group.customer_type.replaceAll("_", " ")}</small></td>
                      <td>{group.region_scope.replaceAll("_", " ")}<small>{group.vat_registered === "ANY" ? "All VAT statuses" : group.vat_registered === "YES" ? "VAT registered" : "VAT classification not required"}</small></td>
                      <td><Badge tone="blue">{group.checkout_currency}</Badge></td>
                      <td><Badge tone={group.status === "ACTIVE" ? "green" : group.status === "ACTIVE_LIMITED" ? "amber" : "red"}>{group.status.replaceAll("_", " ")}</Badge></td>
                      <td>{active.length === 0 ? "No active checkout policy" : active.map((policy) => <small key={policy.id}><code>{policy.treatment}</code> · {policy.tax_rate_percent}%{policy.reverse_charge ? " · reverse charge" : ""}</small>)}</td>
                      <td>{group.prerequisite_detail || "Ready for eligible profiles."}<small>{group.evidence_ref}</small></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="table-card admin-financial-card">
        <div className="card-heading">
          <div><h2 id="section-exports">Accounting exports</h2><p>Authenticated private CSV downloads. Every export is written to the administrator audit log.</p></div>
          <Button variant="quiet" onClick={overview.reload}><RefreshCw size={15} /> Refresh</Button>
        </div>
        <div className="admin-export-grid">
          {[
            ["ledger", "Financial ledger"],
            ["payment_orders", "Payment orders"],
            ["invoices", "Invoices"],
            ["balances", "Customer balances"],
            ["exchange_rates", "BNR exchange rates"],
            ["adjustments", "Adjustments & corrections"],
          ].map(([dataset, label]) => (
            <a key={dataset} className="button button-secondary button-sm" href={`/api/v1/admin/financial/export?dataset=${dataset}`} download>
              <Download size={14} /> {label}
            </a>
          ))}
        </div>
      </Card>

      <div className="admin-financial-grid">
        <Card className="table-card admin-financial-card">
          <div className="card-heading"><div><h2 id="section-payments">Payment orders</h2><p>Revolut lifecycle, pending payments and failures. Refunds require explicit confirmation.</p></div></div>
          {data.orders.length === 0 ? <EmptyState icon={<ReceiptText size={26} />} title="No payment orders" description="Verified and pending Revolut orders will appear here." /> : (
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead><tr><th>Customer</th><th>Credits</th><th>Payment</th><th>Status</th><th>Created</th><th></th></tr></thead>
                <tbody>
                  {data.orders.slice(0, 100).map((order) => (
                    <tr key={order.id}>
                      <td><strong>{order.customer_name ?? order.customer_email}</strong><small>{order.customer_email}</small></td>
                      <td>${order.requested_credit_usd} USD<small>{order.exchange_rate ? `BNR ${order.exchange_rate}` : "USD checkout"}</small></td>
                      <td>{order.checkout_total} {order.checkout_currency}<small>Tax {order.tax_amount}</small></td>
                      <td><Badge tone={tone(order.status)}>{order.status.replaceAll("_", " ")}</Badge></td>
                      <td>{formatDate(order.created_at)}</td>
                      <td>{["COMPLETED", "PARTIALLY_REFUNDED"].includes(order.status) && <Button variant="secondary" size="sm" onClick={() => { setRefundOrder(order); setRefundAmount(order.checkout_total); }}>Refund</Button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="table-card admin-financial-card">
          <div className="card-heading"><div><h2>Revolut webhook delivery</h2><p>Verified signed deliveries, retry state and exact duplicate suppression. Secret material and raw callback bodies are never exposed.</p></div></div>
          {data.webhooks.length === 0 ? <EmptyState icon={<RefreshCw size={26} />} title="No webhook deliveries" description="Real signed Revolut events will appear here after production activation." /> : (
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead><tr><th>Received</th><th>Event</th><th>Order / reference</th><th>Outcome</th><th>Duplicates</th><th>Processing note</th></tr></thead>
                <tbody>
                  {data.webhooks.slice(0, 100).map((webhook, index) => (
                    <tr key={`${webhook.provider_event_type}:${webhook.received_at}:${index}`}>
                      <td>{formatDate(webhook.received_at)}</td>
                      <td><Badge tone="blue">{webhook.provider_event_type.replaceAll("_", " ")}</Badge></td>
                      <td><code>{webhook.provider_order_id ?? "—"}</code><small>{webhook.merchant_reference ?? "Unmatched reference"}</small></td>
                      <td><Badge tone={webhook.outcome === "PROCESSED" ? "green" : webhook.outcome === "RETRY_PENDING" ? "red" : "amber"}>{webhook.outcome.replaceAll("_", " ")}</Badge></td>
                      <td>{webhook.duplicate_count}</td>
                      <td>{webhook.failure_reason ?? (webhook.processed_at ? "Authoritative state reconciled" : "Awaiting processing")}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="table-card admin-financial-card">
          <div className="card-heading"><div><h2>Payment lifecycle audit</h2><p>Server-side order transitions, webhook reconciliation, refunds and disputes without customer payment credentials.</p></div></div>
          {data.payment_events.length === 0 ? <EmptyState icon={<ReceiptText size={26} />} title="No payment lifecycle events" description="Order creation and verified provider transitions appear here." /> : (
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead><tr><th>Time</th><th>Reference</th><th>Event</th><th>Actor</th><th>Outcome</th><th>Detail</th></tr></thead>
                <tbody>
                  {data.payment_events.slice(0, 100).map((event, index) => (
                    <tr key={`${event.order_id}:${event.event_type}:${event.created_at}:${index}`}>
                      <td>{formatDate(event.created_at)}</td>
                      <td><code>{event.merchant_reference}</code></td>
                      <td><Badge tone="blue">{event.event_type.replaceAll(".", " ")}</Badge></td>
                      <td>{event.actor}</td>
                      <td><Badge tone={event.outcome === "success" ? "green" : "amber"}>{event.outcome}</Badge></td>
                      <td><code>{JSON.stringify(event.detail).slice(0, 180)}</code></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="table-card admin-financial-card admin-financial-invoice-card">
          <div className="card-heading"><div><h2 id="section-invoices">Invoice management</h2><p>Durable fiscal queue. Ambiguous provider outcomes cannot be blindly retried.</p></div></div>
          {data.invoices.length === 0 ? <EmptyState icon={<FileText size={26} />} title="No invoices" description="Invoice records appear after verified payments." /> : (
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead><tr><th>Invoice</th><th>Customer</th><th>Total</th><th>Status</th><th>PDF / email</th><th></th></tr></thead>
                <tbody>
                  {data.invoices.slice(0, 100).map((invoice) => (
                    <tr key={invoice.id}>
                      <td><strong>{invoice.number ?? invoice.series}</strong><small>{invoice.payment_order_id}</small></td>
                      <td>{invoice.customer_email ?? invoice.payment_order_id}</td>
                      <td>{invoice.total} {invoice.currency}<small>Tax {invoice.tax}</small></td>
                      <td><Badge tone={tone(invoice.status)}>{invoice.status.replaceAll("_", " ")}</Badge>{invoice.last_error && <small>{invoice.last_error}</small>}</td>
                      <td>
                        <Badge tone={invoice.pdf_status === "AVAILABLE" ? "green" : invoice.pdf_status === "FAILED" ? "red" : "blue"}>PDF {invoice.pdf_status}</Badge>
                        {invoice.pdf_last_error && <small>{invoice.pdf_last_error}</small>}
                        <small>Email {invoice.email_delivery?.status ?? "NOT_QUEUED"} · {invoice.email_delivery_count ?? 0} queued</small>
                        <small>Collection {invoice.collection?.status ?? "NOT_CONFIGURED"}{invoice.collection?.provider_reference ? ` · ${invoice.collection.provider_reference}` : ""}</small>
                        {invoice.collection?.last_error && <small>{invoice.collection.last_error}</small>}
                        <small>e-Factura {invoice.efactura_status ?? "REVIEW_REQUIRED"}{invoice.efactura_evidence_ref ? ` · ${invoice.efactura_evidence_ref}` : ""}</small>
                      </td>
                      <td>
                        <div className="row-actions">
                          {invoice.status === "FAILED" && <Button variant="secondary" size="sm" disabled={busy === `invoice:${invoice.id}`} onClick={() => void retryInvoice(invoice)}>Retry</Button>}
                          {invoice.status === "AMBIGUOUS" && <Button variant="secondary" size="sm" onClick={() => { setResolveInvoice(invoice); setResolveNumber(""); setResolveEvidence(""); }}>Reconcile</Button>}
                          {invoice.pdf_status === "AVAILABLE" && <Button variant="secondary" size="sm" onClick={() => void downloadInvoicePdf(invoice)}><Download size={14} /> PDF</Button>}
                          {invoice.status === "ISSUED" && <Button variant="secondary" size="sm" onClick={() => { setResendInvoice(invoice); setResendReason(""); setResendConfirm(false); }}>Resend</Button>}
                          {invoice.status === "ISSUED" && <Button variant="quiet" size="sm" onClick={() => {
                            setEfacturaInvoice(invoice);
                            setEfacturaStatus(invoice.efactura_status ?? "REVIEW_REQUIRED");
                            setEfacturaNote(invoice.efactura_note ?? "");
                            setEfacturaEvidence(invoice.efactura_evidence_ref ?? "");
                            setEfacturaConfirm(false);
                            setEfacturaError("");
                          }}>e-Factura</Button>}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="table-card admin-financial-card">
          <div className="card-heading"><div><h2 id="section-balances">Customer credit balances</h2><p>Paid credits and expiring promotional credits come from separate append-only ledgers.</p></div></div>
          {adjustReceipt && <Notice tone="success" title="Ledger receipt" onDismiss={() => setAdjustReceipt("")}>{adjustReceipt}</Notice>}
          {data.customer_balances.length === 0 ? <EmptyState title="No customer wallets" description="No customer real-credit balances exist yet." /> : (
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead><tr><th>Customer</th><th>Paid</th><th>Promotional</th><th>Spendable</th><th>Account</th><th></th></tr></thead>
                <tbody>
                  {data.customer_balances.map((customer) => (
                    <tr key={customer.user_id}>
                      <td><strong>{customer.display_name}</strong><small>{customer.email}</small></td>
                      <td className={customer.balance_usd < 0 ? "amount-minus" : "amount-plus"}>{customer.balance_exact} USD</td>
                      <td>{customer.promotional_balance_exact} USD</td>
                      <td><strong>{formatUsd(customer.spendable_balance_usd, 2)}</strong></td>
                      <td><Badge tone={customer.status === "APPROVED" ? "green" : "amber"}>{customer.status}</Badge></td>
                      <td><Button variant="secondary" size="sm" onClick={() => openAdjustment(customer)}>{pendingAdjustment.current.has(customer.user_id) ? "Review pending" : "Adjust"}</Button></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="table-card admin-financial-card">
          <div className="card-heading"><div><h2 id="section-revenue">Revenue per rig</h2><p>Finalized GPU usage and any storage billed under historical pricing, by physical host.</p></div></div>
          {Object.keys(data.revenue_by_rig).length === 0 ? <EmptyState title="No real service revenue yet" description="Real GPU and storage consumption will be grouped by rig." /> : (
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead><tr><th>Rig</th><th>GPU rental</th><th>Storage</th><th>Total consumed</th></tr></thead>
                <tbody>
                  {Object.entries(data.revenue_by_rig).map(([rig, item]) => (
                    <tr key={rig}><td><strong>{rig}</strong></td><td>{formatUsd(item.gpu_rental_revenue_usd, 4)}</td><td>{formatUsd(item.storage_revenue_usd, 4)}</td><td>{formatUsd(item.gpu_rental_revenue_usd + item.storage_revenue_usd, 4)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card className="table-card admin-financial-card">
          <div className="card-heading"><div><h2>GPU utilization and revenue</h2><p>Current state from scheduler telemetry plus real GPU rental consumption attributed by GPU UUID.</p></div></div>
          <div className="responsive-table" tabIndex={0}>
            <table>
              <thead><tr><th>GPU UUID</th><th>Rig</th><th>State</th><th>Utilization</th><th>Power / temp</th><th>GPU revenue</th></tr></thead>
              <tbody>
                {data.gpu_utilization.gpus.map((gpu) => {
                  const financial = data.revenue_by_gpu.find((item) => item.gpu_uuid === gpu.gpu_uuid);
                  return (
                    <tr key={gpu.gpu_uuid ?? gpu.host_id}>
                      <td><code>{gpu.gpu_uuid}</code><small>{gpu.model}</small></td>
                      <td>{gpu.host_id}</td>
                      <td><Badge tone={gpu.state === "RENTED" ? "blue" : gpu.state === "MINING" ? "green" : "neutral"}>{gpu.state}</Badge></td>
                      <td>{gpu.utilization_percent === null ? "Unavailable" : `${gpu.utilization_percent}%`}<small>{gpu.utilization_quality}</small></td>
                      <td>{gpu.power_draw_w ?? "—"} W<small>{gpu.temperature_c ?? "—"} °C</small></td>
                      <td>{formatUsd(financial?.gpu_rental_revenue_usd ?? 0, 4)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </Card>

        <Card className="table-card admin-financial-card">
          <div className="card-heading"><div><h2>Exchange-rate history</h2><p>Verified official BNR USD/RON publications stored with retrieval timestamps and response hashes.</p></div></div>
          {data.exchange_rates.length === 0 ? <EmptyState icon={<Landmark size={26} />} title="No BNR rates stored" description="Romanian checkout quotes will disable until a valid official rate is available." /> : (
            <div className="responsive-table" tabIndex={0}>
              <table>
                <thead><tr><th>Publication</th><th>Rate</th><th>Retrieved</th><th>Source hash</th></tr></thead>
                <tbody>
                  {data.exchange_rates.slice(0, 50).map((rate, index) => (
                    <tr key={`${rate.publication_date}:${index}`}><td>{rate.publication_date}</td><td>{rate.rate} RON/USD</td><td>{formatDate(rate.retrieved_at)}</td><td><code>{rate.sha256.slice(0, 16)}…</code></td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      <Card className="admin-financial-health">
        <div className="card-heading"><div><h2 id="section-health">Payment integration health</h2><p>Feature flags, secret availability and invoice provider readiness. Secret values are never included.</p></div></div>
        <div className="admin-health-grid">
          <div><span>Payments enabled</span><Badge tone={data.integration_health.payments_enabled ? "green" : "amber"}>{String(data.integration_health.payments_enabled)}</Badge></div>
          <div><span>Checkout enabled</span><Badge tone={data.integration_health.checkout_enabled ? "green" : "amber"}>{String(data.integration_health.checkout_enabled)}</Badge></div>
          <div><span>Revolut API version</span><code>{String(data.integration_health.revolut_api_version ?? "—")}</code></div>
          <div><span>Revolut secret file</span><Badge tone={data.integration_health.revolut_secret_configured ? "green" : "red"}>{data.integration_health.revolut_secret_configured ? "Configured" : "Missing"}</Badge></div>
          <div><span>Webhook secret file</span><Badge tone={data.integration_health.revolut_webhook_secret_configured ? "green" : "red"}>{data.integration_health.revolut_webhook_secret_configured ? "Configured" : "Missing"}</Badge></div>
          <div><span>Invoicing enabled</span><Badge tone={data.integration_health.invoicing_enabled ? "green" : "amber"}>{String(data.integration_health.invoicing_enabled)}</Badge></div>
          <div><span>Invoice series</span><code>{String(data.integration_health.invoice_series ?? "—")}</code></div>
        </div>
      </Card>

      <Modal
        open={policyModalOpen}
        title="Add an exact-country policy override"
        description="Use this only when a country requires a different lawful tax treatment. The change is audited and applies immediately."
        onClose={() => { if (!busy) setPolicyModalOpen(false); }}
      >
        <div className="admin-financial-modal">
          {policyError && <Notice tone="danger" title="Policy activation failed">{policyError}</Notice>}
          <Notice tone="info" title="Scope the override">
            Record the official basis, company facts and any required customer verification for this narrow destination.
          </Notice>
          <div className="admin-financial-settings">
            <Field label="Country code (ISO)" htmlFor="admin-policy-country">
              <input id="admin-policy-country" value={policyCountry} maxLength={2} onChange={(event) => setPolicyCountry(event.target.value.toUpperCase())} placeholder="AE" />
            </Field>
            <Field label="Customer type" htmlFor="admin-policy-type">
              <select id="admin-policy-type" value={policyType} onChange={(event) => { const next = event.target.value; setPolicyType(next); if (next === "INDIVIDUAL") setPolicyVat("NO"); }}>
                <option value="INDIVIDUAL">Individual</option>
                <option value="BUSINESS">Business</option>
              </select>
            </Field>
            <Field label="VAT registered" htmlFor="admin-policy-vat">
              <select id="admin-policy-vat" value={policyType === "INDIVIDUAL" ? "NO" : policyVat} disabled={policyType === "INDIVIDUAL"} onChange={(event) => setPolicyVat(event.target.value)}>
                <option value="NO">No</option>
                <option value="YES">Yes</option>
              </select>
            </Field>
          </div>
          <label className="billing5-save-check"><input type="checkbox" checked={policyVies} onChange={(event) => { setPolicyVies(event.target.checked); if (event.target.checked) { setPolicyType("BUSINESS"); setPolicyVat("YES"); setPolicyReverse(true); setPolicyRate("0"); } }} /><span>Require live VIES validation of the customer VAT ID before a quote or order (EU business reverse charge only)</span></label>
          <Field label="Treatment code" htmlFor="admin-policy-treatment">
            <input id="admin-policy-treatment" value={policyTreatment} onChange={(event) => setPolicyTreatment(event.target.value.toUpperCase().replace(/[^A-Z0-9_]/g, "_"))} placeholder="AE_VAT_5" />
          </Field>
          <div className="admin-financial-settings">
            <Field label="Tax rate percent" htmlFor="admin-policy-rate">
              <input id="admin-policy-rate" inputMode="decimal" value={policyRate} onChange={(event) => setPolicyRate(event.target.value.replace(/[^0-9.]/g, ""))} placeholder="5.00" />
            </Field>
            <label className="billing5-save-check"><input type="checkbox" checked={policyReverse} onChange={(event) => { setPolicyReverse(event.target.checked); if (event.target.checked) setPolicyRate("0"); }} /><span>Customer accounts for VAT (reverse charge)</span></label>
            <label className="billing5-save-check"><input type="checkbox" checked={policyInclusive} onChange={(event) => setPolicyInclusive(event.target.checked)} /><span>Tax inclusive</span></label>
          </div>
          <Field label="Customer invoice wording" htmlFor="admin-policy-note">
            <textarea id="admin-policy-note" rows={2} value={policyNote} onChange={(event) => setPolicyNote(event.target.value)} placeholder="Approved wording shown to the customer and used for SmartBill." />
          </Field>
          <Field label="Reporting obligations" htmlFor="admin-policy-reporting">
            <textarea id="admin-policy-reporting" rows={2} value={policyReporting} onChange={(event) => setPolicyReporting(event.target.value)} placeholder="VAT return, OSS, EC Sales List, local reverse-charge reporting or confirmed none." />
          </Field>
          <Field label="SmartBill tax name" hint="Required when the approved tax rate is above zero." htmlFor="admin-policy-smartbill-tax">
            <input id="admin-policy-smartbill-tax" value={policySmartbillTax} onChange={(event) => setPolicySmartbillTax(event.target.value)} placeholder="Exact tax-rate name configured in SmartBill" />
          </Field>
          <Field label="Legal and registration evidence" htmlFor="admin-policy-evidence">
            <input id="admin-policy-evidence" value={policyEvidence} onChange={(event) => setPolicyEvidence(event.target.value)} placeholder="Official rule URL, company registration reference or decision record" />
          </Field>
          <label className="billing5-save-check"><input type="checkbox" checked={policyRevolutReady} onChange={(event) => setPolicyRevolutReady(event.target.checked)} /><span>I verified production Revolut checkout support for the approved payment currency.</span></label>
          <label className="billing5-save-check"><input type="checkbox" checked={policySmartbillReady} onChange={(event) => setPolicySmartbillReady(event.target.checked)} /><span>I verified SmartBill can issue the approved invoice currency and tax-rate configuration.</span></label>
          <div className="billing5-modal-actions">
            <Button variant="ghost" onClick={() => setPolicyModalOpen(false)} disabled={busy === "checkout-policy"}>Cancel</Button>
            <Button onClick={() => void activateCheckoutPolicy()} disabled={busy === "checkout-policy" || !policyRevolutReady || !policySmartbillReady || policyCountry.length !== 2 || !policyTreatment.trim() || policyRate === "" || policyNote.trim().length < 8 || policyReporting.trim().length < 8 || policyEvidence.trim().length < 8 || (Number(policyRate) > 0 && policySmartbillTax.trim().length < 2)}>{busy === "checkout-policy" ? "Saving…" : "Save override"}</Button>
          </div>
        </div>
      </Modal>

      <Modal
        open={Boolean(thresholdPolicy)}
        title="Configure fiscal threshold monitoring"
        description="This changes alert calculations only. It does not approve a tax treatment or enable checkout for a customer category."
        onClose={() => { if (!busy) setThresholdPolicy(null); }}
      >
        {thresholdPolicy && (
          <div className="admin-financial-modal">
            {thresholdError && <Notice tone="danger" title="Threshold update failed">{thresholdError}</Notice>}
            <p><strong>{thresholdPolicy.name}</strong></p>
            <Notice tone="info" title="Threshold scope">{thresholdPolicy.legal_basis}</Notice>
            <div className="admin-financial-settings">
              <Field label={`Threshold amount (${thresholdCurrency})`} htmlFor="admin-fiscal-threshold-amount">
                <input id="admin-fiscal-threshold-amount" inputMode="decimal" value={thresholdAmount} onChange={(event) => setThresholdAmount(event.target.value.replace(/[^0-9.]/g, ""))} placeholder="Enter verified statutory threshold" />
              </Field>
              <Field label="Threshold currency" htmlFor="admin-fiscal-threshold-currency">
                <select id="admin-fiscal-threshold-currency" value={thresholdCurrency} onChange={(event) => setThresholdCurrency(event.target.value as "RON" | "EUR" | "USD")}>
                  <option value="RON">RON</option>
                  <option value="EUR">EUR</option>
                  <option value="USD">USD</option>
                </select>
              </Field>
            </div>
            <div className="admin-financial-settings">
              <Field label={`Other company turnover this calendar year (${thresholdCurrency})`} htmlFor="admin-current-external-turnover">
                <input id="admin-current-external-turnover" inputMode="decimal" value={thresholdCurrentExternal} onChange={(event) => setThresholdCurrentExternal(event.target.value.replace(/[^0-9.]/g, ""))} placeholder="Qualifying revenue outside Coresome" />
              </Field>
              <Field label={`Other company turnover prior calendar year (${thresholdCurrency})`} htmlFor="admin-prior-external-turnover">
                <input id="admin-prior-external-turnover" inputMode="decimal" value={thresholdPriorExternal} onChange={(event) => setThresholdPriorExternal(event.target.value.replace(/[^0-9.]/g, ""))} placeholder="Prior-year qualifying revenue" />
              </Field>
            </div>
            <Field label="Warning bands (whole percentages, comma separated)" htmlFor="admin-fiscal-threshold-bands">
              <input id="admin-fiscal-threshold-bands" value={thresholdBands} onChange={(event) => setThresholdBands(event.target.value.replace(/[^0-9,]/g, ""))} placeholder="70,85,95,100" />
            </Field>
            <Field label="Legal source or administrator evidence" htmlFor="admin-fiscal-threshold-evidence">
              <textarea id="admin-fiscal-threshold-evidence" rows={2} value={thresholdEvidence} onChange={(event) => setThresholdEvidence(event.target.value)} placeholder="Official rule, administrator decision and turnover import reference" />
            </Field>
            <p className="billing5-muted">{thresholdPolicy.resolution_requirement}</p>
            <label className="billing5-save-check"><input type="checkbox" checked={thresholdEnabled} onChange={(event) => setThresholdEnabled(event.target.checked)} /><span>Enable proactive alert evaluation for this threshold</span></label>
            <label className="billing5-save-check"><input type="checkbox" checked={thresholdConfirm} onChange={(event) => setThresholdConfirm(event.target.checked)} /><span>I confirm the amount, currency, scope and warning bands are accurate for the stated legal basis.</span></label>
            <div className="billing5-modal-actions">
              <Button variant="ghost" onClick={() => setThresholdPolicy(null)} disabled={busy === "fiscal-threshold"}>Cancel</Button>
              <Button disabled={busy === "fiscal-threshold" || !thresholdConfirm || thresholdEvidence.trim().length < 8 || (thresholdEnabled && !thresholdAmount.trim())} onClick={() => void saveFiscalThreshold()}>{busy === "fiscal-threshold" ? "Saving..." : "Save threshold monitoring"}</Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(efacturaInvoice)}
        title="Record verified e-Factura status"
        description="SmartBill’s documented V1 API has no e-Factura submission endpoint. Record only status verified in SmartBill/SPV; do not treat invoice email or PDF delivery as submission proof."
        onClose={() => { if (!busy) setEfacturaInvoice(null); }}
      >
        {efacturaInvoice && (
          <div className="admin-financial-modal">
            {efacturaError && <Notice tone="danger" title="e-Factura status update failed">{efacturaError}</Notice>}
            <p><strong>{efacturaInvoice.number ?? efacturaInvoice.id}</strong> · {efacturaInvoice.customer_email}</p>
            <Field label="Verified status" htmlFor="admin-efactura-status">
              <select id="admin-efactura-status" value={efacturaStatus} onChange={(event) => setEfacturaStatus(event.target.value)}>
                <option value="REVIEW_REQUIRED">Review required — no conclusion recorded</option>
                <option value="NOT_REQUIRED">Not required — accountant/operator confirmed</option>
                <option value="MANUAL_SUBMISSION_REQUIRED">Manual submission required</option>
                <option value="SUBMITTED">Manually submitted to SmartBill/SPV</option>
                <option value="ACCEPTED">Accepted — verified in SmartBill/SPV</option>
                <option value="REJECTED">Rejected — correction required</option>
              </select>
            </Field>
            <Field label="Verification note" htmlFor="admin-efactura-note">
              <textarea id="admin-efactura-note" rows={3} value={efacturaNote} onChange={(event) => setEfacturaNote(event.target.value)} placeholder="State exactly what was checked in SmartBill or SPV and who confirmed it." />
            </Field>
            <Field label="Evidence reference" htmlFor="admin-efactura-evidence">
              <input id="admin-efactura-evidence" value={efacturaEvidence} onChange={(event) => setEfacturaEvidence(event.target.value)} placeholder="SmartBill/SPV reference, upload ID or signed accountant decision" />
            </Field>
            <Notice tone="warning" title="Manual evidence only">A PDF, customer email or payment collection does not prove e-Factura acceptance. Record ACCEPTED only with an external SmartBill/SPV reference.</Notice>
            <label className="billing5-save-check"><input type="checkbox" checked={efacturaConfirm} onChange={(event) => setEfacturaConfirm(event.target.checked)} /><span>I verified this e-Factura state externally and confirm this audit entry is accurate.</span></label>
            <div className="billing5-modal-actions">
              <Button variant="ghost" onClick={() => setEfacturaInvoice(null)} disabled={busy === "efactura"}>Cancel</Button>
              <Button disabled={busy === "efactura" || !efacturaConfirm || efacturaNote.trim().length < 8 || efacturaEvidence.trim().length < (efacturaStatus === "ACCEPTED" ? 12 : 8)} onClick={() => void saveEfacturaStatus()}>{busy === "efactura" ? "Recording..." : "Record verified status"}</Button>
            </div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(resendInvoice)}
        title="Resend original invoice"
        description="Queue the original cached SmartBill PDF to the customer through the billing identity. Duplicate requests are rate limited and audited."
        onClose={() => { if (!busy) setResendInvoice(null); }}
      >
        {resendInvoice && (
          <div className="admin-financial-modal">
            <p><strong>{resendInvoice.number}</strong> · {resendInvoice.customer_email}</p>
            <p>The email is queued only when the original PDF is available. Existing delivery attempts remain visible in the audit trail.</p>
            <Field label="Reason for this resend" htmlFor="admin-invoice-resend-reason">
              <textarea id="admin-invoice-resend-reason" rows={3} value={resendReason} onChange={(event) => setResendReason(event.target.value)} placeholder="Customer did not receive the original invoice email." />
            </Field>
            <label className="billing5-save-check"><input type="checkbox" checked={resendConfirm} onChange={(event) => setResendConfirm(event.target.checked)} /><span>I authorize one additional copy of this invoice to the listed customer.</span></label>
            <div className="billing5-modal-actions"><Button variant="ghost" onClick={() => setResendInvoice(null)}>Cancel</Button><Button disabled={busy === `resend:${resendInvoice.id}` || !resendConfirm || resendReason.trim().length < 8} onClick={() => void submitInvoiceResend()}>{busy === `resend:${resendInvoice.id}` ? "Queueing…" : "Resend original invoice"}</Button></div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(resolveInvoice)}
        title="Reconcile ambiguous SmartBill invoice"
        description="Confirm the existing CORE invoice in SmartBill. Coresome verifies its exact total and PDF before associating it; no new invoice is created."
        onClose={() => { if (!busy) setResolveInvoice(null); }}
      >
        {resolveInvoice && (
          <div className="admin-financial-modal">
            <p><strong>{resolveInvoice.customer_email ?? resolveInvoice.payment_order_id}</strong> · expected {resolveInvoice.total} {resolveInvoice.currency}</p>
            <Field label="Existing SmartBill number (for example CORE-0042)" htmlFor="admin-invoice-resolve-number"><input id="admin-invoice-resolve-number" value={resolveNumber} onChange={(event) => setResolveNumber(event.target.value.toUpperCase())} autoComplete="off" /></Field>
            <Field label="Manual reconciliation evidence" htmlFor="admin-invoice-resolve-evidence"><textarea id="admin-invoice-resolve-evidence" rows={3} value={resolveEvidence} onChange={(event) => setResolveEvidence(event.target.value)} placeholder="Record the SmartBill screen, operator check and matching payment reference." /></Field>
            <Notice tone="warning" title="No automatic retry">Confirm only after checking SmartBill that this document matches the listed Coresome payment reference. A mismatch is rejected.</Notice>
            <div className="billing5-modal-actions"><Button variant="ghost" onClick={() => setResolveInvoice(null)}>Cancel</Button><Button disabled={busy === `resolve:${resolveInvoice.id}` || !resolveNumber.trim() || resolveEvidence.trim().length < 12} onClick={() => void submitInvoiceResolution()}>{busy === `resolve:${resolveInvoice.id}` ? "Verifying..." : "Verify and associate"}</Button></div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(refundOrder)}
        title="Confirm Revolut refund"
        description="This creates a provider refund with an idempotency key. Credits are debited only after the refund is verified as completed."
        onClose={() => { if (!busy) setRefundOrder(null); }}
      >
        {refundOrder && (
          <div className="admin-financial-modal">
            <p><strong>{refundOrder.customer_email}</strong> · {refundOrder.merchant_reference}</p>
            <Field label={`Refund amount (${refundOrder.checkout_currency})`} htmlFor="admin-refund-amount"><input id="admin-refund-amount" inputMode="decimal" value={refundAmount} onChange={(event) => setRefundAmount(event.target.value.replace(/[^0-9.]/g, ""))} /></Field>
            <Field label="Audit reason" htmlFor="admin-refund-reason"><textarea id="admin-refund-reason" rows={3} value={refundReason} onChange={(event) => setRefundReason(event.target.value)} /></Field>
            <Field label="Type REFUND to confirm" htmlFor="admin-refund-confirm"><input id="admin-refund-confirm" value={refundConfirm} onChange={(event) => setRefundConfirm(event.target.value)} autoComplete="off" /></Field>
            <div className="billing5-modal-actions"><Button variant="ghost" onClick={() => setRefundOrder(null)}>Cancel</Button><Button variant="danger" disabled={busy === "refund" || refundConfirm !== "REFUND" || refundReason.trim().length < 8} onClick={() => void submitRefund()}>{busy === "refund" ? "Requesting..." : "Submit refund"}</Button></div>
          </div>
        )}
      </Modal>

      <Modal
        open={Boolean(adjustAccount)}
        title="Apply real-credit adjustment"
        description="Every adjustment is append-only, attributed to the authenticated administrator and requires explicit confirmation."
        onClose={() => { if (!busy) setAdjustAccount(null); }}
      >
        {adjustAccount && (
          <div className="admin-financial-modal">
            <p><strong>{adjustAccount.display_name}</strong> · {adjustAccount.email} · current {adjustAccount.balance_exact} USD</p>
            {adjustError && <Notice tone="danger" title="Adjustment not confirmed">{adjustError}</Notice>}
            {retrying && <Notice tone="warning" title="Check the ledger before continuing">The previous request may have posted. Retrying here uses the same reference and cannot add a second entry. Do not start a new adjustment after refreshing until you reconcile the original.</Notice>}
            <Field label="Amount in USD (negative debits, positive credits)" htmlFor="admin-adjust-amount">
              <input id="admin-adjust-amount" inputMode="decimal" value={adjustAmount} disabled={retrying || !!busy}
                aria-invalid={!!adjustAmount && !amountValid} aria-describedby="admin-adjust-format"
                onChange={(event) => { setAdjustAmount(event.target.value); setAdjustConfirm(false); }} />
            </Field>
            <small id="admin-adjust-format">Enter a nonzero amount with a decimal point and up to eight decimal places, for example 3.00.</small>
            <Field label="Entry type" htmlFor="admin-adjust-type">
              <select id="admin-adjust-type" value={adjustType} disabled={retrying || !!busy}
                onChange={(event) => { setAdjustType(event.target.value); setAdjustConfirm(false); }}>
                <option value="ADMIN_ADJUSTMENT">Administrative adjustment</option><option value="CORRECTION">Correction</option>
              </select>
            </Field>
            <Field label="Audit reason" htmlFor="admin-adjust-reason">
              <textarea id="admin-adjust-reason" rows={3} value={adjustReason} disabled={retrying || !!busy}
                onChange={(event) => { setAdjustReason(event.target.value); setAdjustConfirm(false); }} />
            </Field>
            <label className="billing5-save-check"><input type="checkbox" checked={adjustConfirm} disabled={!!busy}
              onChange={(event) => setAdjustConfirm(event.target.checked)} /><span>I reviewed the balance impact and authorize this append-only ledger adjustment.</span></label>
            <div className="billing5-modal-actions">
              <Button variant="ghost" disabled={!!busy} onClick={() => setAdjustAccount(null)}>Cancel</Button>
              <Button disabled={!!busy || !amountValid || !adjustConfirm || adjustReason.trim().length < 8}
                onClick={() => void submitAdjustment()}>{busy === "adjust" ? "Applying…" : retrying ? "Retry same adjustment" : "Apply adjustment"}</Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}
