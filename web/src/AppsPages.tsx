import React, { useEffect, useMemo, useState } from "react";
import {
  AppWindow,
  ArrowLeft,
  ArrowRight,
  AudioLines,
  BookOpen,
  Check,
  Code2,
  Cpu,
  GraduationCap,
  HardDrive,
  Image as ImageIcon,
  MessageSquareText,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import { api, apiErrorTitle, ApiError, formatBytes, formatUsd, newIdempotencyKey } from "./api";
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
import { useApi, useOfferTemplates } from "./hooks";
import { Link, useRouter } from "./router";
import type {
  ApplicationCatalogEntry,
  ApplicationCatalogResponse,
  ConfigurationConstraints,
  ModelCatalogEntry,
  ModelCatalogResponse,
  ModelConfiguration,
  PricingQuote,
  User,
} from "./types";

function CategoryIcon({ category }: { category: string }) {
  if (category === "image_video") return <ImageIcon size={19} />;
  if (category === "language_models") return <MessageSquareText size={19} />;
  if (category === "training") return <GraduationCap size={19} />;
  if (category === "audio") return <AudioLines size={19} />;
  if (category === "ai_development") return <Code2 size={19} />;
  return <AppWindow size={19} />;
}

export function AppsCatalogPage() {
  const catalog = useApi<ApplicationCatalogResponse>("/api/v1/public/apps");
  const [category, setCategory] = useState("all");
  useEffect(() => {
    const timer = window.setInterval(catalog.reload, 30_000);
    return () => window.clearInterval(timer);
  }, [catalog.reload]);
  const apps = catalog.data?.apps ?? [];
  const categories = catalog.data?.categories ?? {};
  const visible =
    category === "all" ? apps : apps.filter((app) => app.category === category);
  return (
    <main className="app-page apps-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Coresome Apps"
          title="Choose what you want to accomplish."
          description="Start with a qualified application and model. Coresome calculates compatible live GPU configurations from the real fleet, including pre-downloaded shared models."
          actions={
            <Button variant="secondary" onClick={catalog.reload} disabled={catalog.loading}>
              <RefreshCw size={15} /> Refresh
            </Button>
          }
        />
        <div className="apps-intro">
          <p>
            Start with the model or workload you need. We show only exact
            hardware, runtime, topology and cache combinations that currently
            qualify; advanced configurations remain visible with their blockers.
          </p>
          <div>
            <LinkButton to="/gpus" variant="secondary">
              Configure GPU-first <ArrowRight size={15} />
            </LinkButton>
            <LinkButton to="/docs" variant="quiet">
              <BookOpen size={15} /> Application guides
            </LinkButton>
          </div>
        </div>
        <div className="app-category-filter" role="group" aria-label="Filter application categories">
          <button type="button" aria-pressed={category === "all"} className={category === "all" ? "active" : ""} onClick={() => setCategory("all")}>All apps</button>
          {Object.entries(categories).map(([id, label]) => (
            <button key={id} type="button" aria-pressed={category === id} className={category === id ? "active" : ""} onClick={() => setCategory(id)}>{label}</button>
          ))}
        </div>
        {catalog.loading && !catalog.data && <LoadingBlock label="Reading application catalog" />}
        {catalog.error && <ErrorState title={apiErrorTitle(catalog.error, "Applications unavailable")} message={catalog.error.message} retry={catalog.reload} />}
        {catalog.data && visible.length === 0 && (
          <Card className="apps-empty"><h2>No applications in this category yet</h2><p>Applications appear only after their images and real GPU workflows pass qualification.</p></Card>
        )}
        {Object.entries(categories).map(([categoryId, label]) => {
          if (category !== "all" && category !== categoryId) return null;
          const members = visible.filter((app) => app.category === categoryId);
          if (!members.length) return null;
          return (
            <section key={categoryId} className="apps-category-section">
              <div className="apps-category-head"><h2>{label}</h2><span>{members.length} application{members.length === 1 ? "" : "s"}</span></div>
              <div className="apps-grid">
                {members.map((app) => <ApplicationCard key={app.id} app={app} />)}
              </div>
            </section>
          );
        })}
        <Notice tone="info" title="Owned infrastructure and published pricing">
          Every application runs on Coresome-owned physical GPUs in Bistrița or Năsăud, Romania. Compute remains invitation-only, and valid invitations activate eligible accounts after email verification. Approved shared base models are read-only and never consume the customer SSD quota.
        </Notice>
      </div>
    </main>
  );
}

function ApplicationCard({ app }: { app: ApplicationCatalogEntry }) {
  return (
    <article className={`app-card ${app.deployable ? "" : "app-card-unavailable"}`}>
      <div className="app-card-top">
        <span className="app-card-icon"><CategoryIcon category={app.category} /></span>
        <Badge tone={app.deployable ? "green" : "neutral"}>
          {app.deployable ? "Qualified" : "Not available"}
        </Badge>
      </div>
      <h3>{app.name}</h3>
      <p>{app.summary || app.description}</p>
      {app.models.length > 0 && (
        <div className="app-model-list">
          {app.models.map((model) => (
            <span key={model.id}>{model.name}{model.license ? ` · ${model.license}` : ""}</span>
          ))}
        </div>
      )}
      <div className="app-card-foot">
        <div>
          {app.deployable && app.starting_hourly_usd !== null ? (
              <><strong>{formatUsd(app.starting_hourly_usd, 4)}/h</strong><small>published quote · included standard package</small></>
          ) : (
            <small className="app-unavailable-reason">{app.disabled_reason || "Qualification is pending."}</small>
          )}
        </div>
        {app.deployable ? (
          <LinkButton to={`/apps/deploy?app=${encodeURIComponent(app.id)}`} size="sm">
            Deploy <ArrowRight size={14} />
          </LinkButton>
        ) : (
          <Button size="sm" variant="quiet" disabled>Unavailable</Button>
        )}
      </div>
    </article>
  );
}

function configurationSummary(configuration: ModelConfiguration): string {
  const benchmark = configuration.expected_performance || {};
  const preferred = benchmark.generation_seconds || benchmark.tokens_per_second || benchmark.warmed_tokens_per_second;
  const parallel = configuration.parallelism === "tensor_parallel"
    ? `TP${configuration.parallel_size || configuration.gpu_count}`
    : configuration.parallelism === "pipeline_parallel"
      ? `PP${configuration.parallel_size || configuration.gpu_count}`
      : configuration.parallelism === "data_parallel"
        ? `DP${configuration.parallel_size || configuration.gpu_count}`
        : "";
  if (preferred && parallel) return `${parallel} · ${String(preferred)}`;
  if (preferred) return String(preferred);
  return `${configuration.gpu_count} × ${configuration.gpu_model.replace("NVIDIA GeForce ", "")}`;
}

export function AppDeployPage({ user }: { user: User }) {
  const { query, navigate } = useRouter();
  const appId = query.get("app") ?? "";
  const catalog = useApi<ApplicationCatalogResponse>("/api/v1/public/apps");
  const modelCatalog = useApi<ModelCatalogResponse>("/api/v1/public/models");
  const app = catalog.data?.apps.find((item) => item.id === appId);
  const appModels = useMemo(
    () => (modelCatalog.data?.models ?? []).filter((model) => model.template_id === appId || model.configurations.some((configuration) => configuration.template_id === appId)),
    [modelCatalog.data, appId],
  );
  const availableModels = appModels.filter((model) => model.deployable);
  const [step, setStep] = useState(1);
  const [modelId, setModelId] = useState("");
  const [configId, setConfigId] = useState("");
  const [storageGb, setStorageGb] = useState(20);
  const [debouncedStorage, setDebouncedStorage] = useState(20);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(newIdempotencyKey);
  const [priceChangeQuote, setPriceChangeQuote] = useState<PricingQuote | null>(null);
  const [priceConfirmed, setPriceConfirmed] = useState(false);

  const selectedModel = appModels.find((model) => model.id === modelId) ?? null;
  const modelConfigurations = useMemo(
    () => selectedModel?.configurations ?? [],
    [selectedModel],
  );
  const selectedConfig = modelConfigurations.find((item) => item.id === configId) ?? null;
  const selectedTemplateId = selectedConfig?.template_id || appId;
  const templates = useOfferTemplates(selectedConfig?.offer_id, selectedConfig?.gpu_count ?? 1);
  const exactTemplate = templates.data?.templates.find((item) => item.id === selectedTemplateId);
  const configurationPath = selectedConfig
    ? `/api/v1/public/configuration?offer_id=${encodeURIComponent(selectedConfig.offer_id)}&template_id=${encodeURIComponent(selectedTemplateId)}&gpu_count=${selectedConfig.gpu_count}${selectedConfig.configuration_id ? `&model_configuration_id=${encodeURIComponent(selectedConfig.configuration_id)}` : ""}`
    : null;
  const constraints = useApi<ConfigurationConstraints>(configurationPath);

  useEffect(() => {
    const timer = window.setInterval(modelCatalog.reload, 30_000);
    return () => window.clearInterval(timer);
  }, [modelCatalog.reload]);

  useEffect(() => {
    if (!availableModels.length) return;
    if (!availableModels.some((model) => model.id === modelId)) {
      setModelId(availableModels[0].id);
    }
  }, [availableModels, modelId]);

  useEffect(() => {
    if (!selectedModel) {
      setConfigId("");
      return;
    }
    if (!modelConfigurations.some((item) => item.id === configId)) {
      setConfigId(
        modelConfigurations.find((item) => item.recommended)?.id ??
          modelConfigurations[0]?.id ?? "",
      );
    }
  }, [selectedModel, modelConfigurations, configId]);

  useEffect(() => {
    if (!constraints.data) return;
    const minimum = constraints.data.limits.min_storage_gb;
    const maximum = constraints.data.limits.max_storage_gb;
    setStorageGb((current) => current >= minimum && current <= maximum ? current : minimum);
  }, [constraints.data?.offer_id, constraints.data?.template_id, constraints.data?.gpu_count]);

  useEffect(() => {
    setPriceChangeQuote(null);
    setPriceConfirmed(false);
    const timer = window.setTimeout(() => setDebouncedStorage(storageGb), 150);
    return () => window.clearTimeout(timer);
  }, [storageGb, configId, modelId]);

  const storageValid = Boolean(
    constraints.data &&
      Number.isInteger(storageGb) &&
      storageGb >= constraints.data.limits.min_storage_gb &&
      storageGb <= constraints.data.limits.max_storage_gb,
  );
  const quotePath =
    selectedConfig && exactTemplate?.compatible && storageValid && debouncedStorage === storageGb
      ? `/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(selectedConfig.offer_id)}&template_id=${encodeURIComponent(selectedTemplateId)}&gpu_count=${selectedConfig.gpu_count}&storage_gb=${debouncedStorage}${selectedConfig.configuration_id ? `&model_configuration_id=${encodeURIComponent(selectedConfig.configuration_id)}` : ""}`
      : null;
  const liveQuote = useApi<PricingQuote>(quotePath);
  const quoteMatches =
    liveQuote.data?.offer_id === selectedConfig?.offer_id &&
    liveQuote.data?.template_id === selectedTemplateId &&
    (liveQuote.data?.model_configuration_id ?? "") ===
      (selectedConfig?.configuration_id ?? "") &&
    liveQuote.data?.configuration.gpu_count === selectedConfig?.gpu_count &&
    liveQuote.data?.configuration.storage_gib === storageGb;
  const activeQuote = priceChangeQuote ?? (quoteMatches ? liveQuote.data : null);

  async function deploy() {
    if (!app || !selectedModel || !selectedConfig || !constraints.data || !activeQuote || !exactTemplate?.compatible) return;
    if (!name.trim()) {
      setError("Enter an instance name.");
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
          offer_id: selectedConfig.offer_id,
          template_id: selectedTemplateId,
          model_id: selectedModel.id,
          model_configuration_id: selectedConfig.configuration_id || undefined,
          gpu_count: selectedConfig.gpu_count,
          storage_gb: storageGb,
          ssh_key_id: "",
          expected_pricing_version: activeQuote.pricing_version,
          expected_policy_version: activeQuote.policy_version,
          expected_hourly_usd: activeQuote.totals.per_hour_usd,
          confirm_price_change: Boolean(priceChangeQuote && priceConfirmed),
          env: {},
        },
      });
      navigate(`/dashboard/instances/${deployment.id}`);
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        if (caught.code === "PRICE_CHANGED") {
          const updated = caught.details.updated_quote as PricingQuote | undefined;
          if (updated) setPriceChangeQuote(updated);
          setPriceConfirmed(false);
          setIdempotencyKey(newIdempotencyKey());
        } else if (caught.status === 409 || caught.code === "OFFER_CHANGED" || caught.code === "MODEL_NOT_CACHED") {
          catalog.reload();
          modelCatalog.reload();
          templates.reload();
          constraints.reload();
          setIdempotencyKey(newIdempotencyKey());
        }
      } else {
        setError("The application could not be deployed.");
      }
    } finally {
      setBusy(false);
    }
  }

  if (!user.can_deploy) {
    return (
      <main className="app-page"><div className="app-page-container narrow">
        <PageHeader eyebrow="Coresome Apps" title="Infrastructure access is not active yet." description="Approved accounts with verified email can deploy applications." />
        <Notice tone="warning" title="Approval required">Your account must be approved and email-verified before the scheduler accepts a deployment.</Notice>
        <LinkButton to="/apps" variant="secondary"><ArrowLeft size={15} /> Back to Apps</LinkButton>
      </div></main>
    );
  }
  if ((catalog.loading && !catalog.data) || (modelCatalog.loading && !modelCatalog.data)) {
    return <main className="app-page"><div className="app-page-container"><LoadingBlock label="Calculating model-first recommendations" /></div></main>;
  }
  if (catalog.error || !app || modelCatalog.error) {
    return <main className="app-page"><div className="app-page-container narrow"><ErrorState title={apiErrorTitle(catalog.error ?? modelCatalog.error, "Application unavailable")} message={catalog.error?.message ?? modelCatalog.error?.message ?? "This application is not in the qualified catalog."} retry={() => { catalog.reload(); modelCatalog.reload(); }} /><LinkButton to="/apps" variant="secondary"><ArrowLeft size={15} /> Back to Apps</LinkButton></div></main>;
  }

  if (!availableModels.length) {
    return (
      <main className="app-page app-deploy-page"><div className="app-page-container narrow">
        <PageHeader eyebrow="Coresome Apps" title={app.name} description={app.summary} actions={<LinkButton to="/apps" variant="quiet"><ArrowLeft size={15} /> All apps</LinkButton>} />
        <Notice tone="info" title="No curated model-first profile yet">
          This environment does not have a live-qualified model profile. You can still choose its hardware directly with the GPU-first deployment flow.
        </Notice>
        <div className="wizard-nav">
          <LinkButton to={`/deploy?template=${encodeURIComponent(app.id)}`}>Continue GPU-first <ArrowRight size={15} /></LinkButton>
        </div>
      </div></main>
    );
  }

  return (
    <main className="app-page app-deploy-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Coresome Apps"
          title={`Deploy ${app.name}`}
          description="Choose a model, review its exact qualified GPU configurations, configure encrypted SSD, and deploy."
          actions={<><LinkButton to="/apps" variant="quiet"><ArrowLeft size={15} /> All apps</LinkButton><LinkButton to={`/deploy?template=${encodeURIComponent(app.id)}`} variant="secondary">GPU-first flow <ArrowRight size={15} /></LinkButton></>}
        />
        <ol className="wizard-steps" aria-label="Model-first deployment steps">
          {["Model", "Workload", "GPU", "Storage", "Review"].map((label, index) => (
            <li key={label} aria-current={step === index + 1 ? "step" : undefined} className={step === index + 1 ? "active" : step > index + 1 ? "complete" : ""}>
              <span>{step > index + 1 ? <Check size={14} /> : index + 1}</span>{label}
            </li>
          ))}
        </ol>
        <div className="app-deploy-layout">
          <div>
            {step === 1 && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 1</p><h2>Choose an AI model</h2><p>Only models with a qualified runtime profile can be selected. Pending models remain visible with their current blocker.</p></div></div>
                <div className="app-model-options">
                  {appModels.map((model) => (
                    <button key={model.id} type="button" disabled={!model.deployable} className={modelId === model.id ? "template-option selected" : "template-option"} aria-pressed={modelId === model.id} onClick={() => { setModelId(model.id); setConfigId(""); }}>
                      <span className="icon-tile"><AppWindow size={19} /></span>
                      <span>
                        <strong>{model.name}</strong>
                        <small>{model.deployable ? `${model.precision} · ${model.required_vram_gb} GB VRAM required · ${model.license}` : model.disabled_reason}</small>
                      </span>
                      <Badge tone={model.deployable ? (model.cache_availability === "pre_downloaded" ? "green" : "blue") : "neutral"}>
                        {model.deployable ? (model.cache_availability === "pre_downloaded" ? "Pre-downloaded" : "Approved") : model.qualification_state}
                      </Badge>
                    </button>
                  ))}
                </div>
                {selectedModel && (
                  <Notice tone={selectedModel.cache_availability === "pre_downloaded" ? "success" : "info"} title={selectedModel.cache_availability === "pre_downloaded" ? "Ready to use from the host cache" : "Approved model profile"}>
                    {selectedModel.cache_availability === "pre_downloaded"
                      ? "The immutable base weights are verified and pre-downloaded on the recommended host. They are mounted read-only and do not consume your SSD quota."
                      : "This profile does not yet use the shared host cache. Download time and storage usage are disclosed before deployment."}
                  </Notice>
                )}
              </Card>
            )}

            {step === 2 && selectedModel && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 2</p><h2>Workload profile</h2><p>The runtime, precision and limits below are the exact settings that passed qualification.</p></div></div>
                <div className="review-form app-review-list">
                  <div><span>Model</span><strong>{selectedModel.name} · {selectedModel.version}</strong></div>
                  <div><span>Workload</span><strong>{selectedModel.workload.replaceAll("-", " ")}</strong></div>
                  <div><span>Precision</span><strong>{selectedModel.precision}</strong></div>
                  <div><span>License</span><strong>{selectedModel.license}</strong></div>
                  <div><span>Runtime</span><strong>{selectedModel.runtime_compatibility}</strong></div>
                  <div><span>VRAM target</span><strong>{selectedModel.required_vram_gb} GB required · {selectedModel.recommended_vram_gb} GB recommended headroom</strong></div>
                  {selectedModel.context_length && <div><span>Context length</span><strong>{selectedModel.context_length.toLocaleString()} tokens</strong></div>}
                  <div><span>Artifact size</span><strong>{formatBytes(selectedModel.artifact_bytes)}</strong></div>
                </div>
                <details className="advanced-settings">
                  <summary>Advanced qualification details</summary>
                  <pre>{JSON.stringify({ limits: selectedModel.limits, benchmarks: selectedModel.benchmarks, qualification: selectedModel.qualification }, null, 2)}</pre>
                </details>
                <Notice tone="info" title="Loading is not a download">
                  Pre-downloaded removes the multi-gigabyte network transfer. Loading weights into VRAM, initializing kernels, or compiling architecture-specific kernels still takes time after the instance starts.
                </Notice>
              </Card>
            )}

            {step === 3 && selectedModel && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 3</p><h2>Recommended GPU configuration</h2><p>Every option below passed exact host, GPU count, VRAM, topology, runtime and resource qualification. GPUs are never combined across hosts.</p></div></div>
                <div className="app-gpu-options">
                  {modelConfigurations.map((configuration) => (
                    <button key={configuration.id} type="button" disabled={configuration.available === false} className={configId === configuration.id ? "app-gpu-option selected" : "app-gpu-option"} aria-pressed={configId === configuration.id} onClick={() => setConfigId(configuration.id)}>
                      <span className="app-gpu-option-icon"><Cpu size={19} /></span>
                      <span>
                        <strong>{configuration.gpu_count} × {configuration.gpu_model.replace("NVIDIA GeForce ", "")}</strong>
                        <small>{configuration.location} · {configuration.vram_per_gpu_gb} GB VRAM/GPU · {configuration.available_count} available</small>
                        <small>{configuration.included_vcpus} vCPU · {configuration.included_memory_gib} GiB RAM · {configuration.included_storage_gib} GiB SSD included</small>
                        {configuration.parallelism && <small>{configuration.parallelism.replaceAll("_", " ")} × {configuration.parallel_size} · {configuration.precision}</small>}
                      </span>
                      <span className="app-gpu-price"><strong>{formatUsd(configuration.hourly_usd, 4)}</strong><small>/ hour</small></span>
                      <span className="app-config-badges">
                        {configuration.recommended && <Badge tone="blue">Recommended</Badge>}
                        {configuration.lowest_cost && <Badge tone="green">Lowest cost</Badge>}
                        {configuration.higher_performance && <Badge tone="neutral">Higher performance</Badge>}
                        {configuration.cache_state === "pre_downloaded" && <Badge tone="green">Cache ready</Badge>}
                      </span>
                    </button>
                  ))}
                </div>
                {selectedConfig && (
                  <Notice tone="info" title="Distributed memory">
                    {selectedConfig.aggregate_vram_gb} GB aggregate VRAM is physically distributed across {selectedConfig.gpu_count} GPU{selectedConfig.gpu_count === 1 ? "" : "s"}. The application uses tensor, pipeline or data parallelism only where that exact topology passed qualification. Measured profile: {configurationSummary(selectedConfig)}.
                  </Notice>
                )}
              </Card>
            )}

            {step === 4 && selectedConfig && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 4</p><h2>Local encrypted storage</h2><p>Included SSD scales with the GPU count. Additional SSD is reserved locally and billed at the documented rate.</p></div></div>
                {constraints.loading && <LoadingBlock />}
                {constraints.error && <ErrorState title={apiErrorTitle(constraints.error, "Storage constraints unavailable")} message={constraints.error.message} retry={constraints.reload} />}
                {constraints.data && (
                  <div className="app-storage-form">
                    <div className="included-package-grid">
                      <div><Cpu size={18} /><span>CPU included</span><strong>{constraints.data.limits.included_vcpus}</strong><small>vCPU</small></div>
                      <div><Cpu size={18} /><span>System RAM</span><strong>{constraints.data.limits.included_memory_mb / 1024}</strong><small>GiB</small></div>
                      <div><HardDrive size={18} /><span>SSD included</span><strong>{constraints.data.limits.included_storage_gb}</strong><small>GiB</small></div>
                      <div><AppWindow size={18} /><span>Aggregate VRAM</span><strong>{constraints.data.aggregate_vram_gb}</strong><small>GB distributed</small></div>
                    </div>
                    <Field label="Total local encrypted SSD" htmlFor="app-storage" hint={`Included: ${constraints.data.limits.included_storage_gb} GiB · Maximum: ${constraints.data.limits.max_storage_gb} GiB`}>
                      <input id="app-storage" type="number" min={constraints.data.limits.min_storage_gb} max={constraints.data.limits.max_storage_gb} step={1} value={storageGb || ""} onChange={(event) => setStorageGb(Number(event.target.value))} />
                    </Field>
                    <input type="range" min={constraints.data.limits.min_storage_gb} max={constraints.data.limits.max_storage_gb} step={1} value={Math.min(Math.max(storageGb, constraints.data.limits.min_storage_gb), constraints.data.limits.max_storage_gb)} onChange={(event) => setStorageGb(Number(event.target.value))} aria-label="Total local encrypted SSD slider" />
                    {activeQuote && (
                      <div className="additional-storage-callout"><span>Running: {formatUsd(activeQuote.totals.per_hour_usd, 4)}/hr</span><strong>Stopped: {formatUsd(activeQuote.stopped_totals.per_hour_usd, 6)}/hr</strong></div>
                    )}
                    {!storageValid && <p className="form-error" role="alert">Enter a whole number between {constraints.data.limits.min_storage_gb} and {constraints.data.limits.max_storage_gb} GiB.</p>}
                    <Notice tone="warning" title="Stop keeps files · Terminate deletes them">
                      Stopping releases every GPU, CPU/RAM reservation and compute port. GPU rental stops and the entire reserved SSD continues at the storage-only rate. Files remain manageable without a GPU. Permanent Terminate destroys the encrypted volume.
                    </Notice>
                  </div>
                )}
              </Card>
            )}

            {step === 5 && selectedModel && selectedConfig && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 5</p><h2>Review and deploy</h2><p>Nothing is reserved until the scheduler accepts this exact configuration and revalidates live capacity.</p></div></div>
                <div className="review-form">
                  <Field label="Instance name" htmlFor="app-instance-name"><input id="app-instance-name" maxLength={80} value={name} placeholder={`${selectedModel.name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`} onChange={(event) => setName(event.target.value)} /></Field>
                  <Notice tone="success" title="Browser access included">No personal SSH key is required. After health checks pass, open the unified application workspace from the instance page.</Notice>
                  <div className="app-review-list">
                    <div><span>Application</span><strong>{app.name}</strong></div>
                    <div><span>Model</span><strong>{selectedModel.name} · {selectedModel.precision}</strong></div>
                    <div><span>Cache</span><strong>{selectedModel.cache_availability === "pre_downloaded" ? "Pre-downloaded · read-only" : "Customer download"}</strong></div>
                    <div><span>GPU</span><strong>{selectedConfig.gpu_count} × {selectedConfig.gpu_model.replace("NVIDIA GeForce ", "")}</strong></div>
                    <div><span>Location</span><strong>{selectedConfig.location}</strong></div>
                    <div><span>Included package</span><strong>{selectedConfig.included_vcpus} vCPU · {selectedConfig.included_memory_gib} GiB RAM · {selectedConfig.included_storage_gib} GiB SSD</strong></div>
                    <div><span>Encrypted SSD</span><strong>{storageGb} GiB</strong></div>
                    <div><span>Runtime qualification</span><strong>{exactTemplate?.compatible ? `Qualified · ${exactTemplate.template_version}` : "Revalidating"}</strong></div>
                  </div>
                  {priceChangeQuote && <Notice tone="warning" title="Price changed before deployment">Review the updated authoritative quote and confirm below.<label className="confirm-check price-confirm"><input type="checkbox" checked={priceConfirmed} onChange={(event) => setPriceConfirmed(event.target.checked)} /> I reviewed and accept the updated price.</label></Notice>}
                  {error && <p className="form-error" role="alert">{error}</p>}
                </div>
              </Card>
            )}

            {templates.error && <ErrorState title={apiErrorTitle(templates.error, "Template qualification unavailable")} message={templates.error.message} retry={templates.reload} />}
            {templates.data && exactTemplate && !exactTemplate.compatible && <Notice tone="danger" title="Configuration changed">{exactTemplate.disabled_reason || "This application is no longer qualified for the selected GPU configuration."}</Notice>}
            <div className="wizard-nav">
              <Button variant="secondary" disabled={step === 1 || busy} onClick={() => setStep(step - 1)}><ArrowLeft size={15} /> Back</Button>
              {step < 5 ? (
                <Button disabled={(step === 1 && !selectedModel?.deployable) || (step === 3 && !selectedConfig) || (step === 4 && (!constraints.data || !storageValid))} onClick={() => setStep(step + 1)}>Continue <ArrowRight size={15} /></Button>
              ) : (
                <Button disabled={busy || !activeQuote || !exactTemplate?.compatible || !constraints.data || !name.trim() || Boolean(priceChangeQuote && !priceConfirmed)} onClick={deploy}><AppWindow size={16} /> {busy ? "Reserving resources…" : "Deploy application"}</Button>
              )}
            </div>
          </div>
          <aside className="deploy-summary">
            <Card>
              <p className="eyebrow">Model-first summary</p>
              <h2>{selectedModel?.name ?? app.name}</h2>
              <p>{selectedModel ? `${selectedModel.family} · ${selectedModel.precision} · ${selectedModel.license}` : app.summary}</p>
              <dl>
                <div><dt>Application</dt><dd>{app.name}</dd></div>
                <div><dt>Model</dt><dd>{selectedModel?.name ?? "Not selected"}</dd></div>
                <div><dt>GPU</dt><dd>{selectedConfig ? `${selectedConfig.gpu_count} × ${selectedConfig.gpu_model.replace("NVIDIA GeForce ", "")}` : "Recommended next"}</dd></div>
                <div><dt>Location</dt><dd>{selectedConfig?.location ?? "—"}</dd></div>
                <div><dt>Storage</dt><dd>{storageGb} GiB encrypted SSD</dd></div>
              </dl>
              {activeQuote ? (
                <div className="pricing-calculator">
                  <div className="pricing-calculator-head"><div><span>Exact price</span><small>Pricing version {activeQuote.pricing_version}</small></div><Badge tone="blue">Signed quote</Badge></div>
                  <div className="pricing-totals">
                    <div><span>Per minute</span><strong>{formatUsd(activeQuote.totals.per_minute_usd, 5)}</strong></div>
                    <div><span>Per hour</span><strong>{formatUsd(activeQuote.totals.per_hour_usd, 4)}</strong></div>
                    <div><span>24 hours</span><strong>{formatUsd(activeQuote.totals.per_24h_usd, 2)}</strong></div>
                    <div><span>30 days</span><strong>{formatUsd(activeQuote.totals.per_30d_usd, 2)}</strong></div>
                  </div>
                  <div className="pricing-breakdown">
                    {activeQuote.components.filter((item) => !item.included).map((item) => <div key={item.id} className="pricing-line"><div><strong>{item.label}</strong><small>{item.quantity} {item.quantity_unit}</small></div><div><span>{formatUsd(item.unit_rate_usd, 4)} / {item.rate_unit}</span><small>{formatUsd(item.cost_per_hour_usd, 4)}/hour</small></div></div>)}
                  </div>
                  <div className="stopped-reservation-summary"><span>If stopped</span><strong>{formatUsd(activeQuote.stopped_totals.per_hour_usd, 6)}/hour</strong><small>GPU released · entire {activeQuote.configuration.storage_gib} GiB SSD billed at the storage-only rate · {formatUsd(activeQuote.stopped_totals.per_30d_usd, 2)} per 30 days.</small></div>
                </div>
              ) : <p className="rate">Waiting for authoritative quote…</p>}
            </Card>
          </aside>
        </div>
      </div>
    </main>
  );
}
