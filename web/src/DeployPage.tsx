import React, { useEffect, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CircuitBoard,
  Cpu,
  Gauge,
  HardDrive,
  MemoryStick,
  Rocket,
  ShieldCheck,
  TerminalSquare,
} from "lucide-react";
import { api, apiErrorTitle, ApiError, formatUsd, newIdempotencyKey } from "./api";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  Field,
  LinkButton,
  LoadingBlock,
  Notice,
  PageHeader,
} from "./components";
import { useApi, useAutomaticInstanceName, useOfferTemplates } from "./hooks";
import { formatQuoteGpuBreakdown } from "./gpu";
import { Link, useRouter } from "./router";
import type {
  ConfigurationConstraints,
  OffersResponse,
  PricingQuote,
  SshKey,
  User,
} from "./types";

export function DeployPage({ user }: { user: User }) {
  const { query, navigate } = useRouter();
  const offers = useApi<OffersResponse>("/api/v1/public/offers");
  const keys = useApi<{ ssh_keys: SshKey[] }>("/api/v1/account/ssh-keys");
  const [step, setStep] = useState(1);
  const [offerId, setOfferId] = useState(query.get("offer") ?? "");
  const [gpuCount, setGpuCount] = useState(() => {
    const count = Number(query.get("count"));
    return Number.isSafeInteger(count) && count > 0 && count <= 256 ? count : 1;
  });
  const [templateId, setTemplateId] = useState("");
  const [requestedTemplate, setRequestedTemplate] = useState(
    query.get("template"),
  );
  const [sshKeyId, setSshKeyId] = useState("browser-only");
  const [storageGb, setStorageGb] = useState(20);
  const [vcpusPerGpu, setVcpusPerGpu] = useState(8);
  const [memoryGibPerGpu, setMemoryGibPerGpu] = useState(16);
  const [envText, setEnvText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(newIdempotencyKey);
  const [limitNotice, setLimitNotice] = useState("");
  const [debouncedConfig, setDebouncedConfig] = useState({
    gpuCount,
    storageGb,
    vcpus: gpuCount * 8,
    memoryMb: gpuCount * 16 * 1024,
  });
  const [priceChangeQuote, setPriceChangeQuote] = useState<PricingQuote | null>(
    null,
  );
  const [priceChangedFrom, setPriceChangedFrom] = useState<number | null>(null);
  const [priceConfirmed, setPriceConfirmed] = useState(false);
  const templates = useOfferTemplates(offerId, gpuCount);
  const automaticName = useAutomaticInstanceName(templateId, step === 4);
  const name = automaticName.name;
  const automaticNameSelected = Boolean(
    automaticName.reservationToken && name === automaticName.suggestedName,
  );
  const selectedOffer = offers.data?.offers.find(
    (offer) => offer.id === offerId,
  );
  const selectedTemplate = templates.data?.templates.find(
    (template) => template.id === templateId,
  );
  const templateCatalogMatches =
    templates.data?.offer_id === offerId &&
    templates.data?.gpu_count === gpuCount;
  const constraintPath =
    offerId && templateId && gpuCount
      ? `/api/v1/public/configuration?offer_id=${encodeURIComponent(offerId)}&template_id=${encodeURIComponent(templateId)}&gpu_count=${gpuCount}`
      : null;
  const constraints = useApi<ConfigurationConstraints>(constraintPath);
  const storageValid = Boolean(
    constraints.data &&
      Number.isInteger(storageGb) &&
      storageGb >= constraints.data.limits.min_storage_gb &&
      storageGb <= constraints.data.limits.max_storage_gb,
  );
  const resourceValid = Boolean(
    constraints.data &&
      Number.isInteger(vcpusPerGpu) &&
      Number.isInteger(memoryGibPerGpu) &&
      vcpusPerGpu >= constraints.data.limits.minimum_vcpus_per_gpu &&
      vcpusPerGpu <= constraints.data.limits.maximum_vcpus_per_gpu &&
      memoryGibPerGpu >= constraints.data.limits.minimum_memory_gib_per_gpu &&
      memoryGibPerGpu <= constraints.data.limits.maximum_memory_gib_per_gpu,
  );
  const quotePath =
    offerId &&
    selectedTemplate?.compatible &&
    selectedTemplate.available !== false &&
    templateId &&
    storageValid &&
    resourceValid &&
    debouncedConfig.gpuCount === gpuCount &&
    debouncedConfig.storageGb === storageGb &&
    debouncedConfig.vcpus === vcpusPerGpu * gpuCount &&
    debouncedConfig.memoryMb === memoryGibPerGpu * gpuCount * 1024
      ? `/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(offerId)}&template_id=${encodeURIComponent(templateId)}&gpu_count=${debouncedConfig.gpuCount}&storage_gb=${debouncedConfig.storageGb}&vcpus=${debouncedConfig.vcpus}&memory_mb=${debouncedConfig.memoryMb}`
      : null;
  const liveQuote = useApi<PricingQuote>(quotePath);
  const quoteMatchesCurrent =
    liveQuote.data?.offer_id === offerId &&
    liveQuote.data?.template_id === templateId &&
    liveQuote.data?.configuration.gpu_count === gpuCount &&
    liveQuote.data?.configuration.storage_gib === storageGb &&
    liveQuote.data?.configuration.vcpus === vcpusPerGpu * gpuCount &&
    liveQuote.data?.configuration.memory_mb === memoryGibPerGpu * gpuCount * 1024;
  const activeQuote =
    storageValid && resourceValid && selectedTemplate?.compatible && selectedTemplate.available !== false
      ? (priceChangeQuote ?? (quoteMatchesCurrent ? liveQuote.data : null))
      : null;

  useEffect(() => {
    if (offers.data?.offers.length && !offerId) {
      const firstDeployable = offers.data.offers.find(
        (offer) => offer.deployable,
      );
      if (firstDeployable) setOfferId(firstDeployable.id);
    }
  }, [offers.data, offerId]);

  useEffect(() => {
    if (!selectedOffer) return;
    if (
      selectedOffer.deployable &&
      !selectedOffer.supported_gpu_counts.includes(gpuCount)
    ) {
      setLimitNotice(
        "That quantity is unavailable. Review the current selection.",
      );
      setGpuCount(selectedOffer.supported_gpu_counts[0] ?? 1);
      setTemplateId("");
    }
  }, [selectedOffer, gpuCount]);

  useEffect(() => {
    if (!requestedTemplate || !templateCatalogMatches || !selectedOffer) return;
    if (
      templates.data?.templates.some(
        (t) => t.id === requestedTemplate && t.compatible && t.available !== false,
      )
    ) {
      setTemplateId(requestedTemplate);
    } else {
      setLimitNotice(
        "Your environment is no longer available. Choose another template.",
      );
    }
    setRequestedTemplate(null);
  }, [
    requestedTemplate,
    templateCatalogMatches,
    templates.data,
    selectedOffer,
  ]);

  useEffect(() => {
    if (!constraints.data) return;
    setStorageGb((current) => {
      const minimum = constraints.data!.limits.min_storage_gb;
      const maximum = constraints.data!.limits.max_storage_gb;
      return current >= minimum && current <= maximum ? current : minimum;
    });
    setVcpusPerGpu(constraints.data.limits.recommended_vcpus_per_gpu);
    setMemoryGibPerGpu(constraints.data.limits.recommended_memory_gib_per_gpu);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    constraints.data?.offer_id,
    constraints.data?.template_id,
    constraints.data?.gpu_count,
  ]);

  useEffect(() => {
    setPriceChangeQuote(null);
    setPriceChangedFrom(null);
    setPriceConfirmed(false);
    const timer = window.setTimeout(
      () =>
        setDebouncedConfig({
          gpuCount,
          storageGb,
        vcpus: vcpusPerGpu * gpuCount,
        memoryMb: memoryGibPerGpu * gpuCount * 1024,
        }),
      140,
    );
    return () => window.clearTimeout(timer);
  }, [gpuCount, storageGb, vcpusPerGpu, memoryGibPerGpu, offerId, templateId]);

  useEffect(() => {
    if (!templateCatalogMatches) return;
    const selected = templates.data?.templates.find(
      (template) => template.id === templateId,
    );
    if (templateId && (!selected || !selected.compatible || selected.available === false)) {
      setTemplateId("");
    }
  }, [templateCatalogMatches, templates.data, templateId]);

  const availableTemplates = templateCatalogMatches
    ? (templates.data?.templates.filter(
        (template) => template.compatible && template.available !== false,
      ) ?? [])
    : [];
  const capacityTemplates = templateCatalogMatches
    ? (templates.data?.templates.filter(
        (template) => template.compatible && template.available === false,
      ) ?? [])
    : [];
  const unavailableTemplates = templateCatalogMatches
    ? (templates.data?.templates.filter((template) => !template.compatible) ??
      [])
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

  useEffect(() => {
    document
      .querySelector<HTMLElement>(".wizard-card h2")
      ?.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [step]);

  async function deploy() {
    if (
      !selectedOffer?.deployable ||
      !templateCatalogMatches ||
      !selectedTemplate?.compatible ||
      selectedTemplate.available === false ||
      !sshKeyId ||
      !constraints.data
    ) {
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
      setError(
        caught instanceof Error ? caught.message : "Invalid environment.",
      );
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
          name_source: automaticNameSelected ? "automatic" : "custom",
          name_reservation_token: automaticNameSelected
            ? automaticName.reservationToken
            : "",
          offer_id: offerId,
          template_id: templateId,
          gpu_count: gpuCount,
          storage_gb: storageGb,
          vcpus: vcpusPerGpu * gpuCount,
          memory_mb: memoryGibPerGpu * gpuCount * 1024,
          expected_vcpus: vcpusPerGpu * gpuCount,
          expected_memory_mb: memoryGibPerGpu * gpuCount * 1024,
          ssh_key_id: sshKeyId === "browser-only" ? "" : sshKeyId,
          expected_pricing_version: activeQuote.pricing_version,
          expected_policy_version: activeQuote.policy_version,
          expected_hourly_usd: activeQuote.totals.per_hour_usd,
          confirm_price_change: Boolean(priceChangeQuote && priceConfirmed),
          env,
        },
      });
      navigate(`/dashboard/instances/${deployment.id}`);
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        if (
          caught.code === "OFFER_CHANGED" ||
          caught.code === "RESOURCE_LIMIT_CHANGED" ||
          (caught.status === 409 && caught.code !== "PRICE_CHANGED")
        ) {
          setLimitNotice(caught.message);
          setStep(1);
          setTemplateId("");
          setPriceChangeQuote(null);
          templates.reload();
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
    if (user.status === "APPROVED" && !user.email_verified) {
      return (
        <main className="page">
          <div className="container narrow">
            <PageHeader
              eyebrow="Deploy"
              title="Verify your email to deploy"
              description="Your invitation activated your account. Email verification is the remaining step before compute can be launched."
            />
            <Notice tone="info" title="Email verification required">
              Open the verification link sent to <strong>{user.email}</strong>.
              Once verified, you can create and launch eligible GPU instances
              immediately. No administrator approval is required.
            </Notice>
            <LinkButton to="/dashboard" variant="secondary">
              Return to dashboard
            </LinkButton>
          </div>
        </main>
      );
    }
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
            . An administrator must approve this historical pending account
            before a request can reach the scheduler.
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
          eyebrow="Compute"
          title="Create instance"
          description="Nothing is reserved until you deploy."
          actions={
            <LinkButton to="/gpus" variant="quiet">
              <ArrowLeft size={15} /> GPU Cloud
            </LinkButton>
          }
        />
        <ol className="wizard-steps" aria-label="Deployment steps">
          {["GPU", "Template", "Resources", "Access & review"].map(
            (label, index) => (
              <li
                key={label}
                aria-current={step === index + 1 ? "step" : undefined}
                className={
                  step === index + 1
                    ? "active"
                    : step > index + 1
                      ? "complete"
                      : ""
                }
              >
                <span>
                  {step > index + 1 ? <Check size={14} /> : index + 1}
                </span>
                {label}
              </li>
            ),
          )}
        </ol>
        {limitNotice && (
          <Notice tone="warning" title="Availability changed">
            {limitNotice}
          </Notice>
        )}
        {offers.loading && <LoadingBlock />}
        {offers.error && (
          <ErrorState
            title={apiErrorTitle(offers.error, "GPU offers unavailable")}
            message={offers.error.message}
            retry={() => {
              offers.reload();
            }}
          />
        )}
        {offers.data && !offers.data.offers.some((o) => o.deployable) && (
          <Notice tone="info" title="No GPUs available right now">
            <Button variant="secondary" size="sm" onClick={offers.reload}>
              Check availability again
            </Button>
          </Notice>
        )}
        {offers.data && (
          <div className="deploy-layout">
            <div className="deploy-main">
              {step === 1 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 1</p>
                      <h2 tabIndex={-1}>Choose a GPU</h2>
                      <p>
                        Select a location and the number of GPUs to use
                        together.
                      </p>
                    </div>
                  </div>
                  <div className="wizard-offers">
                    {offers.data.offers.map((offer) => {
                      const selected = offerId === offer.id;
                      const count = selected ? gpuCount : 1;
                      const modelName = offer.model.replace("NVIDIA GeForce ", "");
                      return (
                        <button
                          key={offer.id}
                          type="button"
                          className={`wizard-offer gpu-offer-card ${selected ? "selected" : ""}`}
                          disabled={!offer.deployable}
                          aria-pressed={selected}
                          title={offer.availability_reasons?.join(" ")}
                          onClick={() => {
                            setOfferId(offer.id);
                            setTemplateId("");
                            setRequestedTemplate(null);
                          }}
                        >
                          <span className="wizard-offer-head">
                            <span className="gpu-chip"><CircuitBoard size={19} /></span>
                            <span>
                              <strong>{modelName}</strong>
                              <small>{offer.location}</small>
                            </span>
                            <Badge tone={offer.deployable ? "green" : "amber"}>
                              {offer.deployable ? `${offer.available_count} available` : "Temporarily out of capacity"}
                            </Badge>
                          </span>
                          <span className="gpu-offer-summary">
                            <strong>{count} × {modelName}</strong>
                            <small>{offer.pcie_links.length ? `Qualified link ${offer.pcie_links.join(", ")} · same-host allocation` : "Same-host qualified allocation"}</small>
                          </span>
                          <span className="gpu-offer-specs">
                            <span><small>VRAM / GPU</small><strong>{offer.vram_per_gpu_gb} GB</strong></span>
                            <span><small>Selected VRAM</small><strong>{offer.vram_per_gpu_gb * count} GB</strong></span>
                            <span><small>Allocated compute</small><strong>{offer.standard_package.vcpus_per_gpu * count} vCPU · {offer.standard_package.ram_gib_per_gpu * count} GiB RAM</strong></span>
                            <span><small>Included SSD</small><strong>{offer.standard_package.included_storage_gib_per_gpu * count} GiB</strong></span>
                          </span>
                          <span className="gpu-offer-pricing">
                            <span><small>GPU hourly price</small><strong>{offer.pricing_mode === "mixed_rates" ? "From " : ""}{formatUsd(offer.price.gpu_hour_usd, 4)}<em>/hr</em></strong></span>
                            <span><small>Total instance price</small><strong>{offer.pricing_mode === "mixed_rates" ? "From " : ""}{formatUsd(offer.price.gpu_hour_usd * count, 4)}<em>/hr</em></strong></span>
                          </span>
                          {!offer.deployable && offer.availability_reasons?.length ? (
                            <small className="gpu-offer-unavailable">{offer.availability_reasons[0]}</small>
                          ) : null}
                        </button>
                      );
                    })}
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
                            aria-pressed={gpuCount === count}
                            onClick={() => {
                              setGpuCount(count);
                              setTemplateId("");
                              setRequestedTemplate(null);
                            }}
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
                      <h2 tabIndex={-1}>Choose your environment</h2>
                      <p>
                        Compatible environments are shown first for this GPU
                        selection. Temporarily full configurations stay visible
                        below with a clear explanation.
                      </p>
                    </div>
                  </div>
                  <div className="template-options">
                    {templates.loading && <LoadingBlock />}
                    {templates.error && (
                      <ErrorState
                        title={apiErrorTitle(templates.error, "Environment compatibility unavailable")}
                        message={templates.error.message}
                        retry={templates.reload}
                      />
                    )}
                    {availableTemplates.map((template) => (
                      <button
                        key={template.id}
                        type="button"
                        className={`template-option ${templateId === template.id ? "selected" : ""}`}
                        aria-pressed={templateId === template.id}
                        onClick={() => setTemplateId(template.id)}
                      >
                        <span className="icon-tile">
                          <TerminalSquare size={19} />
                        </span>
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
                    availableTemplates.length === 0 &&
                    capacityTemplates.length === 0 && (
                      <Notice tone="warning">
                        No template is qualified for this offer and GPU count.
                      </Notice>
                    )}
                  {unavailableTemplates.length > 0 && (
                    <div className="template-options-disabled">
                      <h3>
                        Unavailable environments ({unavailableTemplates.length})
                      </h3>
                      <div className="template-options">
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
                    </div>
                  )}
                  {capacityTemplates.length > 0 && (
                    <div className="template-options-disabled">
                      <h3>Compatible — temporarily out of capacity</h3>
                      <div className="template-options">
                        {capacityTemplates.map((template) => (
                          <button
                            key={template.id}
                            type="button"
                            className="template-option"
                            disabled
                            title={template.disabled_reason}
                          >
                            <span className="icon-tile"><ShieldCheck size={19} /></span>
                            <span>
                              <strong>{template.name}</strong>
                              <small>{template.disabled_reason}</small>
                            </span>
                            <Badge tone="amber">Out of capacity</Badge>
                          </button>
                        ))}
                      </div>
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
                      <h2 tabIndex={-1}>Resources and storage</h2>
                      <p>
                        CPU and RAM scale with GPU count. Only extra SSD changes
                        the rate.
                      </p>
                    </div>
                  </div>
                  {constraints.loading && <LoadingBlock />}
                  {constraints.error && (
                    <ErrorState
                      title={apiErrorTitle(constraints.error, "Resource limits unavailable")}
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
                          <strong>
                            {vcpusPerGpu * gpuCount}
                          </strong>
                          <small>
                            vCPU · {vcpusPerGpu} per GPU · standard maximum{" "}
                            {constraints.data.limits.standard_vcpus_per_gpu}
                          </small>
                        </div>
                        <div>
                          <MemoryStick size={18} />
                          <span>RAM included</span>
                          <strong>
                            {memoryGibPerGpu * gpuCount}
                          </strong>
                          <small>
                            GiB · {memoryGibPerGpu} per GPU · standard maximum{" "}
                            {constraints.data.limits.standard_memory_gib_per_gpu}
                          </small>
                        </div>
                        <div>
                          <HardDrive size={18} />
                          <span>SSD included</span>
                          <strong>
                            {constraints.data.limits.included_storage_gb}
                          </strong>
                          <small>
                            GiB ·{" "}
                            {
                              constraints.data.standard_package
                                .included_storage_gib_per_gpu
                            }{" "}
                            per GPU
                          </small>
                        </div>
                        <div>
                          <Gauge size={18} />
                          <span>Aggregate VRAM</span>
                          <strong>
                            {constraints.data.aggregate_vram_gb}
                          </strong>
                          <small>
                            GB · distributed across {gpuCount} physical GPU
                            {gpuCount === 1 ? "" : "s"}
                          </small>
                        </div>
                      </div>
                      <ResourceSlider
                        icon={<Cpu size={18} />}
                        label="vCPU per GPU"
                        value={vcpusPerGpu}
                        min={constraints.data.limits.minimum_vcpus_per_gpu}
                        max={constraints.data.limits.maximum_vcpus_per_gpu}
                        step={1}
                        unit="vCPU"
                        onChange={setVcpusPerGpu}
                      />
                      <ResourceSlider
                        icon={<MemoryStick size={18} />}
                        label="System RAM per GPU"
                        value={memoryGibPerGpu}
                        min={constraints.data.limits.minimum_memory_gib_per_gpu}
                        max={constraints.data.limits.maximum_memory_gib_per_gpu}
                        step={1}
                        unit="GiB"
                        onChange={setMemoryGibPerGpu}
                      />
                      <Notice
                        tone={
                          vcpusPerGpu * gpuCount !== constraints.data.limits.included_vcpus ||
                          memoryGibPerGpu * gpuCount * 1024 !== constraints.data.limits.included_memory_mb
                            ? "info"
                            : "success"
                        }
                        title={
                          vcpusPerGpu * gpuCount !== constraints.data.limits.included_vcpus ||
                          memoryGibPerGpu * gpuCount * 1024 !== constraints.data.limits.included_memory_mb
                            ? "Capacity-balanced CPU and RAM package"
                            : "Standard CPU and RAM package"
                        }
                      >
                        {vcpusPerGpu * gpuCount !== constraints.data.limits.included_vcpus ||
                        memoryGibPerGpu * gpuCount * 1024 !== constraints.data.limits.included_memory_mb
                          ? `This host can safely guarantee ${vcpusPerGpu} vCPU and ${memoryGibPerGpu} GiB RAM per GPU at this count. The resources remain included in the GPU rate, and existing customer guarantees are unchanged.`
                          : `Includes up to the standard ${constraints.data.limits.standard_vcpus_per_gpu} vCPU and ${constraints.data.limits.standard_memory_gib_per_gpu} GiB RAM per GPU.`}
                      </Notice>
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
                            Included:{" "}
                            {activeQuote.configuration.included_storage_gib} GiB
                          </span>
                          <strong>
                            Additional:{" "}
                            {activeQuote.configuration.additional_storage_gib}{" "}
                            GiB
                          </strong>
                        </div>
                      )}
                      {selectedOffer && <Notice tone="info" title="How local storage is charged">
                        The included SSD is part of the GPU package. Additional
                        SSD is billed at{" "}
                        <strong>
                          {formatUsd(
                            selectedOffer.price
                              .additional_storage_gib_month_usd,
                            4,
                          )}{" "}
                          per GiB-month
                        </strong>
                        {" "}
                        (prorated over 720 hours). When you stop, GPU compute is
                        released and the entire reserved SSD, including the
                        included amount, is billed at the storage-only rate.
                        Permanent termination deletes the encrypted workspace.
                      </Notice>}
                    </div>
                  )}
                </Card>
              )}
              {step === 4 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 4</p>
                      <h2 tabIndex={-1}>Access and final review</h2>
                      <p>
                        Browser access is included. A personal SSH key is
                        optional.
                      </p>
                    </div>
                  </div>
                  {keys.loading && <LoadingBlock />}
                  {keys.error && (
                    <ErrorState
                      title={apiErrorTitle(keys.error, "SSH keys unavailable")}
                      message={keys.error.message}
                      retry={keys.reload}
                    />
                  )}
                  <div className="review-form">
                    <Field
                      label="Instance name"
                      htmlFor="instance-name"
                      hint={
                        automaticName.loading
                          ? "Suggesting a unique name for your instance…"
                          : "You can change this name to identify your instance."
                      }
                      error={automaticName.error || undefined}
                    >
                      <input
                        id="instance-name"
                        maxLength={80}
                        required
                        value={name}
                        placeholder="Instance name"
                        aria-busy={automaticName.loading}
                        onChange={(event) => automaticName.setName(event.target.value)}
                      />
                    </Field>
                    {automaticName.error && (
                      <Button variant="secondary" size="sm" onClick={automaticName.retry}>
                        Try again
                      </Button>
                    )}
                    <Field
                      label="SSH access"
                      htmlFor="instance-key"
                      hint="Browser Terminal, File Manager, and supported apps work without a personal key. Any active public key saved in SSH Keys can use public SSH, SCP, SFTP, and VS Code after the instance is READY."
                    >
                      <select
                        id="instance-key"
                        value={sshKeyId}
                        required
                        onChange={(event) => setSshKeyId(event.target.value)}
                      >
                        <option value="browser-only">
                          Browser access only — add SSH later
                        </option>
                        {keys.data?.ssh_keys.map((key) => (
                          <option key={key.id} value={key.id}>
                            {key.name} · {key.fingerprint}
                          </option>
                        ))}
                      </select>
                    </Field>
                    {sshKeyId === "browser-only" && (
                      <Notice tone="success" title="No personal SSH key required">
                        Web Terminal, File Manager, and supported JupyterLab
                        sessions use short-lived browser credentials tied to
                        your account. You can add or revoke an SSH public key
                        in{" "}
                        <Link to="/dashboard/ssh-keys">SSH Keys</Link> only if
                        you need conventional SSH; it becomes usable without
                        recreating a running instance.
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
                      The selected SSD is local to this physical host. It
                      persists across stop/start, and is permanently destroyed
                      on termination.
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
                            4,
                          )}
                          /hour
                        </strong>
                        . The updated authoritative quote is{" "}
                        <strong>
                          {formatUsd(priceChangeQuote.totals.per_hour_usd, 4)}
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
                    {error && (
                      <p className="form-error" role="alert">
                        {error}
                      </p>
                    )}
                  </div>
                </Card>
              )}
              <div className="wizard-nav">
                <a className="mobile-total" href="#quote-summary">
                  {activeQuote
                    ? formatUsd(activeQuote.totals.per_hour_usd, 4) +
                      "/h · quoted"
                    : "View summary"}
                </a>
                <Button
                  variant="secondary"
                  disabled={step === 1 || busy}
                  onClick={() => {
                    setStep(step - 1);
                    setError("");
                  }}
                >
                  <ArrowLeft size={15} /> Back
                </Button>
                {step < 4 ? (
                  <Button
                    onClick={() => {
                      setStep(step + 1);
                      setError("");
                    }}
                    disabled={
                      (step === 1 &&
                        (!selectedOffer?.deployable ||
                          !selectedOffer.supported_gpu_counts.includes(
                            gpuCount,
                          ))) ||
                      (step === 2 &&
                        (!templateCatalogMatches ||
                          !selectedTemplate?.compatible ||
                          selectedTemplate.available === false ||
                          templates.loading)) ||
                      (step === 3 &&
                        (!constraints.data ||
                          constraints.loading ||
                          !resourceValid ||
                          !activeQuote ||
                          liveQuote.loading))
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
                      !selectedTemplate?.compatible ||
                      selectedTemplate.available === false ||
                      !constraints.data ||
                      !name.trim() ||
                      liveQuote.loading ||
                      Boolean(priceChangeQuote && !priceConfirmed)
                    }
                  >
                    <Rocket size={16} />
                    {busy
                      ? "Reserving resources…"
                      : priceChangeQuote
                        ? "Confirm updated quote and deploy"
                        : "Deploy instance"}
                  </Button>
                )}
              </div>
            </div>
            <aside className="deploy-summary" id="quote-summary" tabIndex={-1}>
              <Card>
                <p className="eyebrow">Configuration summary</p>
                {selectedOffer ? (
                  <>
                    <h2 tabIndex={-1}>
                      {selectedOffer.model.replace("NVIDIA GeForce ", "")}
                    </h2>
                    <p>
                      {gpuCount} GPU{gpuCount > 1 ? "s" : ""} ·{" "}
                      {selectedOffer.location}
                    </p>
                    <dl>
                      <div>
                        <dt>Template</dt>
                        <dd>{selectedTemplate?.name ?? "Not selected"}</dd>
                      </div>
                      <div>
                        <dt>CPU</dt>
                        <dd>
                          {constraints.data
                            ? `${activeQuote?.configuration.vcpus ?? vcpusPerGpu * gpuCount} vCPU included`
                            : "Included per GPU"}
                        </dd>
                      </div>
                      <div>
                        <dt>System RAM</dt>
                        <dd>
                          {constraints.data
                            ? `${(activeQuote?.configuration.memory_mb ?? memoryGibPerGpu * gpuCount * 1024) / 1024} GiB included`
                            : "Matches GPU VRAM"}
                        </dd>
                      </div>
                      <div>
                        <dt>Local SSD</dt>
                        <dd>
                          {constraints.data
                            ? `${storageGb} GiB (${constraints.data.limits.included_storage_gb} included)`
                            : `${selectedOffer.standard_package.included_storage_gib_per_gpu} GiB / GPU`}
                        </dd>
                      </div>
                      <div>
                        <dt>Aggregate VRAM</dt>
                        <dd>
                          {constraints.data?.aggregate_vram_gb ??
                            selectedOffer.vram_per_gpu_gb * gpuCount}{" "}
                          GB
                        </dd>
                      </div>
                      {activeQuote?.gpu_breakdown?.length ? (
                        <div>
                          <dt>Allocated GPU models</dt>
                          <dd>
                            {formatQuoteGpuBreakdown(activeQuote.gpu_breakdown)}
                          </dd>
                        </div>
                      ) : null}
                    </dl>
                    {constraints.data && !storageValid ? (
                      <p className="form-error" role="alert">
                        Enter a whole number between{" "}
                        {constraints.data.limits.min_storage_gb} and{" "}
                        {constraints.data.limits.max_storage_gb} GiB.
                      </p>
                    ) : (
                      <PriceCalculator
                        quote={activeQuote}
                        loading={Boolean(
                          selectedTemplate &&
                            !activeQuote &&
                            !liveQuote.error &&
                            !constraints.error,
                        )}
                        error={constraints.error ?? liveQuote.error}
                        onRetry={
                          constraints.error
                            ? constraints.reload
                            : liveQuote.reload
                        }
                      />
                    )}
                  </>
                ) : (
                  <p>Select a GPU offer to begin.</p>
                )}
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
  onRetry,
}: {
  quote: PricingQuote | null;
  loading: boolean;
  error: ApiError | null;
  onRetry: () => void;
}) {
  if (error && !quote) {
    return (
      <div
        className="pricing-calculator pricing-calculator-loading"
        role="alert"
      >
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
        <p>Updating price…</p>
      </div>
    );
  }
  if (!quote) {
    return (
      <div className="pricing-calculator pricing-calculator-loading">
        <p>Select an environment for a signed hourly quote.</p>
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
        <Badge tone="blue">Signed quote</Badge>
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
        {quote.components.map(
          (component) =>
            !component.included && (
              <div key={component.id} className="pricing-line">
                <div>
                  <strong>{component.label}</strong>
                  <small>
                    {component.quantity} {component.quantity_unit}
                  </small>
                </div>
                <div>
                  <span>
                    {formatUsd(component.unit_rate_usd, 4)} /{" "}
                    {component.rate_unit}
                  </span>
                  <small>
                    {formatUsd(component.cost_per_hour_usd, 4)}/hr ·{" "}
                    {formatUsd(component.cost_per_30d_usd, 2)}/30d
                  </small>
                </div>
              </div>
            ),
        )}
      </div>
      <div className="stopped-reservation-summary">
        <span>If stopped</span>
        <strong>{formatUsd(quote.stopped_totals.per_hour_usd, 6)}/hour</strong>
        <small>
          GPU, CPU, RAM and compute ports are released. Only the reserved
          encrypted SSD remains billable and accessible without a GPU.
          Provisioning before READY is not charged.
        </small>
      </div>
      <p className="quote-id">Extra storage is prorated over 720 hours.</p>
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
  onChange,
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
        <div>
          <strong>{label}</strong>
          <small>
            Minimum {min} {unit} · Maximum {max} {unit}
          </small>
        </div>
        <div className="number-input">
          <input
            type="number"
            value={value || ""}
            aria-invalid={!Number.isInteger(value) || value !== safeValue}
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
