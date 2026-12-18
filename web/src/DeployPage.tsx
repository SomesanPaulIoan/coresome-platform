import React, { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CircuitBoard,
  Cpu,
  HardDrive,
  KeyRound,
  MemoryStick,
  Rocket,
  Server,
  ShieldCheck,
  TerminalSquare
} from "lucide-react";
import {
  api,
  ApiError,
  formatUsd,
  newIdempotencyKey
} from "./api";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  Field,
  LinkButton,
  LoadingBlock,
  Notice,
  PageHeader
} from "./components";
import { useApi } from "./hooks";
import { Link, useRouter } from "./router";
import type {
  ConfigurationConstraints,
  OffersResponse,
  PricingQuote,
  SshKey,
  TemplateCatalogResponse,
  User
} from "./types";

export function DeployPage({ user }: { user: User }) {
  const { query, navigate } = useRouter();
  const offers = useApi<OffersResponse>("/api/v1/public/offers");
  const keys = useApi<{ ssh_keys: SshKey[] }>("/api/v1/account/ssh-keys");
  const [step, setStep] = useState(1);
  const [offerId, setOfferId] = useState(query.get("offer") ?? "");
  const [gpuCount, setGpuCount] = useState(1);
  const [templateId, setTemplateId] = useState("");
  const [name, setName] = useState("");
  const [sshKeyId, setSshKeyId] = useState("browser-only");
  const [storageGb, setStorageGb] = useState(20);
  const [envText, setEnvText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(newIdempotencyKey);
  const [limitNotice, setLimitNotice] = useState("");
  const [debouncedConfig, setDebouncedConfig] = useState({
    gpuCount: 1,
    storageGb: 20
  });
  const [priceChangeQuote, setPriceChangeQuote] =
    useState<PricingQuote | null>(null);
  const [priceChangedFrom, setPriceChangedFrom] = useState<number | null>(null);
  const [priceConfirmed, setPriceConfirmed] = useState(false);
  const templates = useApi<TemplateCatalogResponse>(
    offerId
      ? `/api/v1/public/templates?offer_id=${encodeURIComponent(offerId)}&gpu_count=${gpuCount}`
      : null
  );
  const selectedOffer = offers.data?.offers.find((offer) => offer.id === offerId);
  const selectedTemplate = templates.data?.templates.find(
    (template) => template.id === templateId
  );
  const templateCatalogMatches =
    templates.data?.offer_id === offerId &&
    templates.data?.gpu_count === gpuCount;
  const constraintPath =
    offerId && templateId && gpuCount
      ? `/api/v1/public/configuration?offer_id=${encodeURIComponent(offerId)}&template_id=${encodeURIComponent(templateId)}&gpu_count=${gpuCount}`
      : null;
  const constraints = useApi<ConfigurationConstraints>(constraintPath);
  const quotePath =
    offerId && templateId
      ? `/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(offerId)}&template_id=${encodeURIComponent(templateId)}&gpu_count=${debouncedConfig.gpuCount}&storage_gb=${debouncedConfig.storageGb}`
      : null;
  const liveQuote = useApi<PricingQuote>(quotePath);
  const quoteMatchesCurrent =
    liveQuote.data?.offer_id === offerId &&
    liveQuote.data?.template_id === templateId &&
    liveQuote.data?.configuration.gpu_count === gpuCount &&
    liveQuote.data?.configuration.storage_gib === storageGb;
  const activeQuote =
    priceChangeQuote ?? (quoteMatchesCurrent ? liveQuote.data : null);

  useEffect(() => {
    if (offers.data?.offers.length && !offerId) {
      const firstDeployable = offers.data.offers.find((offer) => offer.deployable);
      if (firstDeployable) setOfferId(firstDeployable.id);
    }
  }, [offers.data, offerId]);

  useEffect(() => {
    if (!selectedOffer) return;
    if (gpuCount > selectedOffer.max_gpu_count) {
      setGpuCount(selectedOffer.max_gpu_count);
    }
    setTemplateId("");
    constraints.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offerId]);

  useEffect(() => {
    if (!constraints.data) return;
    setStorageGb((current) => {
      const minimum = constraints.data!.limits.min_storage_gb;
      const maximum = constraints.data!.limits.max_storage_gb;
      return current >= minimum && current <= maximum
        ? current
        : minimum;
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    constraints.data?.offer_id,
    constraints.data?.template_id,
    constraints.data?.gpu_count
  ]);

  useEffect(() => {
    setPriceChangeQuote(null);
    setPriceChangedFrom(null);
    setPriceConfirmed(false);
    const timer = window.setTimeout(
      () =>
        setDebouncedConfig({
          gpuCount,
          storageGb
        }),
      140
    );
    return () => window.clearTimeout(timer);
  }, [gpuCount, storageGb]);

  useEffect(() => {
    if (!templateCatalogMatches) return;
    const selected = templates.data?.templates.find(
      (template) => template.id === templateId
    );
    if (templateId && (!selected || !selected.compatible)) {
      setTemplateId("");
    }
  }, [templateCatalogMatches, templates.data, templateId]);

  const availableTemplates =
    templateCatalogMatches
      ? templates.data?.templates.filter((template) => template.compatible) ?? []
      : [];
  const unavailableTemplates =
    templateCatalogMatches
      ? templates.data?.templates.filter((template) => !template.compatible) ?? []
      : [];

  function parseEnv(): Record<string, string> {
    const result: Record<string, string> = {};
    for (const [index, raw] of envText.split("\n").entries()) {
      const line = raw.trim();
      if (!line || line.startsWith("#")) continue;
      const separator = line.indexOf("=");
      if (separator < 1) {
        throw new Error(`Environment line ${index + 1} must use KEY=value`);
      }
      const key = line.slice(0, separator).trim();
      const value = line.slice(separator + 1);
      if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) {
        throw new Error(`Environment line ${index + 1} has an invalid name`);
      }
      result[key] = value;
    }
    return result;
  }

  async function deploy() {
    if (!selectedOffer || !selectedTemplate?.compatible || !sshKeyId) {
      setError("Complete the offer and template selections first.");
      return;
    }
    if (!name.trim()) {
      setError("Enter an instance name.");
      return;
    }
    if (!activeQuote) {
      setError("Wait for the authoritative price quote before deploying.");
      return;
    }
    if (priceChangeQuote && !priceConfirmed) {
      setError("Review and confirm the updated price before deploying.");
      return;
    }
    let env: Record<string, string>;
    try {
      env = parseEnv();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Invalid environment.");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const deployment = await api<{ id: string }>("/api/v1/instances", {
        method: "POST",
        idempotencyKey,
        body: {
          name: name.trim(),
          offer_id: offerId,
          template_id: templateId,
          gpu_count: gpuCount,
          storage_gb: storageGb,
          ssh_key_id: sshKeyId === "browser-only" ? "" : sshKeyId,
          expected_pricing_version: activeQuote.pricing_version,
          expected_policy_version: activeQuote.policy_version,
          expected_hourly_usd: activeQuote.totals.per_hour_usd,
          confirm_price_change: Boolean(priceChangeQuote && priceConfirmed),
          env
        }
      });
      navigate(`/dashboard/instances/${deployment.id}`);
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        if (
          caught.code === "OFFER_CHANGED" ||
          caught.code === "RESOURCE_LIMIT_CHANGED"
        ) {
          setLimitNotice(caught.message);
          setIdempotencyKey(newIdempotencyKey());
          offers.reload();
          constraints.reload();
        }
        if (caught.code === "PRICE_CHANGED") {
          const updated = caught.details.updated_quote as
            | PricingQuote
            | undefined;
          if (updated) {
            setPriceChangedFrom(activeQuote.totals.per_hour_usd);
            setPriceChangeQuote(updated);
            setPriceConfirmed(false);
          }
          setIdempotencyKey(newIdempotencyKey());
        }
      } else {
        setError("Deployment could not be submitted.");
      }
    } finally {
      setBusy(false);
    }
  }

  if (!user.can_deploy) {
    return (
      <main className="page">
        <div className="container narrow">
          <PageHeader
            eyebrow="Deploy"
            title="Infrastructure access is not active yet."
            description="Approved internal accounts with verified email may deploy compute."
          />
          <Notice tone="warning" title="Account approval required">
            This account is <strong>{user.status}</strong>
            {user.email_verified ? "" : " and email verification is incomplete"}.
            An administrator must approve the account before a request can reach
            the scheduler.
          </Notice>
          <LinkButton to="/dashboard" variant="secondary">
            Return to dashboard
          </LinkButton>
        </div>
      </main>
    );
  }

  return (
    <main className="deploy-page">
      <div className="container">
        <PageHeader
          eyebrow="Instance wizard"
          title="Configure your GPU instance."
          description="Every choice is validated again inside the scheduler's atomic reservation transaction."
          actions={
            <LinkButton to="/gpus" variant="quiet">
              <ArrowLeft size={15} /> GPU marketplace
            </LinkButton>
          }
        />
        <ol className="wizard-steps" aria-label="Deployment steps">
          {[
            "GPU",
            "Template",
            "Resources",
            "Access & review"
          ].map((label, index) => (
            <li
              key={label}
              className={step === index + 1 ? "active" : step > index + 1 ? "complete" : ""}
            >
              <span>{step > index + 1 ? <Check size={14} /> : index + 1}</span>
              {label}
            </li>
          ))}
        </ol>
        {limitNotice && (
          <Notice tone="warning" title="Availability changed">
            {limitNotice}
          </Notice>
        )}
        {offers.loading && <LoadingBlock />}
        {offers.error && (
          <ErrorState
            message={offers.error.message}
            retry={() => {
              offers.reload();
            }}
          />
        )}
        {offers.data && templates.data && (
          <div className="deploy-layout">
            <div className="deploy-main">
              {step === 1 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 1</p>
                      <h2>Choose a live GPU offer</h2>
                      <p>Each offer is one physical host and one GPU model.</p>
                    </div>
                  </div>
                  <div className="wizard-offers">
                    {offers.data.offers.map((offer) => (
                      <button
                        key={offer.id}
                        type="button"
                        className={`wizard-offer ${offerId === offer.id ? "selected" : ""}`}
                        disabled={!offer.deployable}
                        onClick={() => setOfferId(offer.id)}
                      >
                        <span className="gpu-chip"><CircuitBoard size={19} /></span>
                        <span>
                          <strong>{offer.model.replace("NVIDIA GeForce ", "")}</strong>
                          <small>{offer.location}</small>
                        </span>
                        <span className="wizard-offer-price">
                          <strong>{formatUsd(offer.price.gpu_hour_usd)}</strong>
                          <small>GPU/hour</small>
                        </span>
                        <Badge tone={offer.deployable ? "green" : "amber"}>
                          {offer.available_count} available
                        </Badge>
                      </button>
                    ))}
                  </div>
                  {selectedOffer && (
                    <div className="quantity-picker">
                      <div>
                        <h3>GPU quantity</h3>
                        <p>
                          Select up to {selectedOffer.max_gpu_count} compatible
                          GPUs on the same host.
                        </p>
                      </div>
                      <div className="segmented">
                        {selectedOffer.supported_gpu_counts.map((count) => (
                          <button
                            key={count}
                            type="button"
                            className={gpuCount === count ? "active" : ""}
                            onClick={() => setGpuCount(count)}
                          >
                            {count}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </Card>
              )}
              {step === 2 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 2</p>
                      <h2>Select a qualified template</h2>
                      <p>
                        Only internally qualified templates appear here. Commercial
                        signature enforcement still blocks public launch.
                      </p>
                    </div>
                  </div>
                  <div className="template-options">
                    {templates.loading && <LoadingBlock />}
                    {templates.error && (
                      <ErrorState
                        message={templates.error.message}
                        retry={templates.reload}
                      />
                    )}
                    {availableTemplates.map((template) => (
                      <button
                        key={template.id}
                        type="button"
                        className={`template-option ${templateId === template.id ? "selected" : ""}`}
                        onClick={() => setTemplateId(template.id)}
                      >
                        <span className="icon-tile"><TerminalSquare size={19} /></span>
                        <span>
                          <strong>{template.name}</strong>
                          <small>{template.description}</small>
                        </span>
                        <Badge tone="green">
                          Qualified · v{template.template_version}
                        </Badge>
                      </button>
                    ))}
                  </div>
                  {!templates.loading &&
                    !templates.error &&
                    availableTemplates.length === 0 && (
                    <Notice tone="warning">
                      No template is qualified for this offer and GPU count.
                    </Notice>
                  )}
                  {unavailableTemplates.length > 0 && (
                    <div className="template-options template-options-disabled">
                      {unavailableTemplates.map((template) => (
                        <button
                          key={template.id}
                          type="button"
                          className="template-option"
                          disabled
                          title={template.disabled_reason}
                        >
                          <span className="icon-tile">
                            <ShieldCheck size={19} />
                          </span>
                          <span>
                            <strong>{template.name}</strong>
                            <small>{template.disabled_reason}</small>
                          </span>
                          <Badge tone="amber">Unavailable</Badge>
                        </button>
                      ))}
                    </div>
                  )}
                  {selectedTemplate && (
                    <Notice tone="info" title="Qualification scope">
                      {selectedTemplate.qualification_note}
                    </Notice>
                  )}
                </Card>
              )}
              {step === 3 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 3</p>
                      <h2>Review included resources and choose SSD</h2>
                      <p>
                        Every rented GPU includes CPU, RAM equal to nominal
                        VRAM, and its configured included SSD allowance in the
                        GPU price.
                      </p>
                    </div>
                  </div>
                  {constraints.loading && <LoadingBlock />}
                  {constraints.error && (
                    <ErrorState
                      message={constraints.error.message}
                      retry={constraints.reload}
                    />
                  )}
                  {constraints.data && (
                    <div className="resource-form">
                      <div className="included-package-grid">
                        <div>
                          <Cpu size={18} />
                          <span>CPU included</span>
                          <strong>{constraints.data.limits.included_vcpus}</strong>
                          <small>vCPU · {constraints.data.standard_package.vcpus_per_gpu} per GPU</small>
                        </div>
                        <div>
                          <MemoryStick size={18} />
                          <span>RAM included</span>
                          <strong>{constraints.data.limits.included_memory_mb / 1024}</strong>
                          <small>GiB · equal to nominal VRAM</small>
                        </div>
                        <div>
                          <HardDrive size={18} />
                          <span>SSD included</span>
                          <strong>{constraints.data.limits.included_storage_gb}</strong>
                          <small>GiB · {constraints.data.standard_package.included_storage_gib_per_gpu} per GPU</small>
                        </div>
                      </div>
                      <ResourceSlider
                        icon={<HardDrive size={18} />}
                        label="Total local encrypted SSD"
                        value={storageGb}
                        min={constraints.data.limits.min_storage_gb}
                        max={constraints.data.limits.max_storage_gb}
                        step={1}
                        unit="GiB"
                        onChange={setStorageGb}
                      />
                      {activeQuote && (
                        <div className="additional-storage-callout">
                          <span>
                            Included: {activeQuote.configuration.included_storage_gib} GiB
                          </span>
                          <strong>
                            Additional: {activeQuote.configuration.additional_storage_gib} GiB
                          </strong>
                        </div>
                      )}
                    </div>
                  )}
                </Card>
              )}
              {step === 4 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 4</p>
                      <h2>Access and final review</h2>
                      <p>The SSH key and public key remain tied to your account.</p>
                    </div>
                  </div>
                  {keys.loading && <LoadingBlock />}
                  {keys.error && (
                    <ErrorState message={keys.error.message} retry={keys.reload} />
                  )}
                  <div className="review-form">
                    <Field label="Instance name" htmlFor="instance-name">
                      <input
                        id="instance-name"
                        maxLength={80}
                        required
                        value={name}
                        placeholder="training-run-01"
                        onChange={(event) => setName(event.target.value)}
                      />
                    </Field>
                    <Field
                      label="SSH access"
                      htmlFor="instance-key"
                      hint="Browser Terminal, File Manager, and JupyterLab work without a personal key. Select one only if you also need conventional SSH, SCP, or SFTP."
                    >
                      <select
                        id="instance-key"
                        value={sshKeyId}
                        required
                        onChange={(event) => setSshKeyId(event.target.value)}
                      >
                        <option value="browser-only">
                          Browser workspace only (no personal SSH key)
                        </option>
                        {keys.data?.ssh_keys.map((key) => (
                          <option key={key.id} value={key.id}>
                            {key.name} · {key.fingerprint}
                          </option>
                        ))}
                      </select>
                    </Field>
                    {!keys.loading && keys.data?.ssh_keys.length === 0 && (
                      <Notice tone="info">
                        No personal SSH key is needed. You can still add one
                        later in{" "}
                        <Link to="/dashboard/ssh-keys">Account settings</Link>{" "}
                        for a future deployment.
                      </Notice>
                    )}
                    <Field
                      label="Optional non-secret environment variables"
                      htmlFor="instance-env"
                      hint="One KEY=value per line. Do not place passwords, tokens, or private keys here."
                    >
                      <textarea
                        id="instance-env"
                        rows={4}
                        value={envText}
                        placeholder="HF_HOME=/workspace/huggingface&#10;OMP_NUM_THREADS=8"
                        onChange={(event) => setEnvText(event.target.value)}
                      />
                    </Field>
                    <Notice tone="warning" title="Local storage is ephemeral">
                      The selected SSD is local to this physical host. It persists
                      across stop/start, and is permanently destroyed on
                      termination.
                    </Notice>
                    {priceChangeQuote && (
                      <Notice
                        tone="warning"
                        title="The price or standard package changed before deployment"
                      >
                        The previous quote was{" "}
                        <strong>
                          {formatUsd(
                            priceChangedFrom ??
                              priceChangeQuote.totals.per_hour_usd,
                            4
                          )}
                          /hour
                        </strong>
                        . The updated authoritative quote is{" "}
                        <strong>
                          {formatUsd(
                            priceChangeQuote.totals.per_hour_usd,
                            4
                          )}
                          /hour
                        </strong>
                        . Review the updated breakdown and confirm below.
                        <label className="confirm-check price-confirm">
                          <input
                            id="price-change-confirm"
                            type="checkbox"
                            checked={priceConfirmed}
                            onChange={(event) =>
                              setPriceConfirmed(event.target.checked)
                            }
                          />
                          I reviewed and accept the updated price.
                        </label>
                      </Notice>
                    )}
                    {error && <p className="form-error" role="alert">{error}</p>}
                  </div>
                </Card>
              )}
              <div className="wizard-nav">
                <Button
                  variant="secondary"
                  disabled={step === 1}
                  onClick={() => setStep(step - 1)}
                >
                  <ArrowLeft size={15} /> Back
                </Button>
                {step < 4 ? (
                  <Button
                    onClick={() => setStep(step + 1)}
                    disabled={
                      (step === 1 && !selectedOffer) ||
                      (step === 2 && !selectedTemplate) ||
                      (step === 3 && (!constraints.data || constraints.loading))
                    }
                  >
                    Continue <ArrowRight size={15} />
                  </Button>
                ) : (
                  <Button
                    size="lg"
                    onClick={deploy}
                    disabled={
                      busy ||
                      !activeQuote ||
                      liveQuote.loading ||
                      Boolean(priceChangeQuote && !priceConfirmed)
                    }
                  >
                    <Rocket size={16} />
                    {busy
                      ? "Reserving resources…"
                      : priceChangeQuote
                        ? "Confirm updated quote and deploy"
                        : "Deploy through scheduler"}
                  </Button>
                )}
              </div>
            </div>
            <aside className="deploy-summary">
              <Card>
                <p className="eyebrow">Configuration summary</p>
                {selectedOffer ? (
                  <>
                    <h2>{selectedOffer.model.replace("NVIDIA GeForce ", "")}</h2>
                    <p>{gpuCount} GPU{gpuCount > 1 ? "s" : ""} · {selectedOffer.location}</p>
                    <dl>
                      <div><dt>Template</dt><dd>{selectedTemplate?.name ?? "Not selected"}</dd></div>
                      <div><dt>CPU</dt><dd>{constraints.data ? `${constraints.data.limits.included_vcpus} vCPU included` : "Calculated from package"}</dd></div>
                      <div><dt>System RAM</dt><dd>{constraints.data ? `${constraints.data.limits.included_memory_mb / 1024} GiB included` : "Calculated from GPU VRAM"}</dd></div>
                      <div><dt>Local SSD</dt><dd>{constraints.data ? `${storageGb} GiB (${constraints.data.limits.included_storage_gb} included)` : `${storageGb} GiB`}</dd></div>
                      <div><dt>Aggregate VRAM</dt><dd>{constraints.data?.aggregate_vram_gb ?? selectedOffer.vram_per_gpu_gb * gpuCount} GB</dd></div>
                    </dl>
                    <PriceCalculator
                      quote={activeQuote}
                      loading={liveQuote.loading && !activeQuote}
                      error={liveQuote.error}
                      onRetry={liveQuote.reload}
                    />
                    <p className="summary-note">
                      <ShieldCheck size={15} /> Pricing and resource limits are
                      revalidated atomically at deploy time.
                    </p>
                  </>
                ) : (
                  <p>Select a GPU offer to begin.</p>
                )}
              </Card>
              <Card className="summary-help">
                <h3><Server size={17} /> What gets reserved</h3>
                <p>
                  Exact GPU UUIDs, CPU, RAM, encrypted local storage, and one SSH
                  port are claimed together in the authoritative scheduler.
                </p>
              </Card>
            </aside>
          </div>
        )}
      </div>
    </main>
  );
}

function PriceCalculator({
  quote,
  loading,
  error,
  onRetry
}: {
  quote: PricingQuote | null;
  loading: boolean;
  error: ApiError | null;
  onRetry: () => void;
}) {
  if (error && !quote) {
    return (
      <div className="pricing-calculator pricing-calculator-loading" role="alert">
        <p>Pricing or template qualification is unavailable.</p>
        <small>{error.message}</small>
        <Button variant="secondary" onClick={onRetry}>
          Refresh quote
        </Button>
      </div>
    );
  }
  if (loading) {
    return (
      <div className="pricing-calculator pricing-calculator-loading">
        <p>Updating the authoritative price quote…</p>
      </div>
    );
  }
  if (!quote) {
    return (
      <div className="pricing-calculator pricing-calculator-loading">
        <p>Select a compatible template to calculate the authoritative quote.</p>
      </div>
    );
  }
  return (
    <div className="pricing-calculator">
      <div className="pricing-calculator-head">
        <div>
          <span>Live price calculator</span>
          <small>Pricing version {quote.pricing_version}</small>
        </div>
        <Badge tone="amber">Simulated test</Badge>
      </div>
      <div className="pricing-totals">
        <div>
          <span>Per minute</span>
          <strong>{formatUsd(quote.totals.per_minute_usd, 5)}</strong>
        </div>
        <div>
          <span>Per hour</span>
          <strong>{formatUsd(quote.totals.per_hour_usd, 4)}</strong>
        </div>
        <div>
          <span>24 hours</span>
          <strong>{formatUsd(quote.totals.per_24h_usd, 2)}</strong>
        </div>
        <div>
          <span>30 days continuous</span>
          <strong>{formatUsd(quote.totals.per_30d_usd, 2)}</strong>
        </div>
      </div>
      <div className="pricing-breakdown" aria-label="Itemized resource pricing">
        {quote.components.map((component) => (
          <div key={component.id} className="pricing-line">
            <div>
              <strong>{component.label}</strong>
              <small>
                {component.quantity} {component.quantity_unit}
              </small>
            </div>
            <div>
              <span>
                {component.included
                  ? "Included"
                  : `${formatUsd(component.unit_rate_usd, 4)} / ${component.rate_unit}`}
              </span>
              <small>
                {formatUsd(component.cost_per_hour_usd, 4)}/hr ·{" "}
                {formatUsd(component.cost_per_30d_usd, 2)}/30d
              </small>
            </div>
          </div>
        ))}
      </div>
      <div className="stopped-reservation-summary">
        <span>If stopped</span>
        <strong>{formatUsd(quote.stopped_totals.per_hour_usd, 4)}/hour</strong>
        <small>
          The reserved GPU package and any additional SSD continue to accrue
          their configured charges until permanent termination. Provisioning
          before READY is not charged.
        </small>
      </div>
      <p className="quote-id">
        Quote {quote.quote_id.slice(0, 12)} · storage billed as GiB-month
        prorated over a 30-day month (720 hours)
      </p>
    </div>
  );
}

function ResourceSlider({
  icon,
  label,
  value,
  min,
  max,
  step,
  unit,
  onChange
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit: string;
  onChange: (value: number) => void;
}) {
  const safeValue = Math.min(Math.max(value, min), max);
  return (
    <div className="resource-slider">
      <div className="resource-slider-head">
        <span className="metric-icon">{icon}</span>
        <div><strong>{label}</strong><small>Minimum {min} {unit} · Maximum {max} {unit}</small></div>
        <div className="number-input">
          <input
            type="number"
            value={Math.round(safeValue)}
            min={min}
            max={max}
            step={step}
            aria-label={`${label} value`}
            onChange={(event) => onChange(Number(event.target.value))}
          />
          <span>{unit}</span>
        </div>
      </div>
      <input
        type="range"
        value={safeValue}
        min={min}
        max={max}
        step={step}
        aria-label={`${label} slider`}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </div>
  );
}
