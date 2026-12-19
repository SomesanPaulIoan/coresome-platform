import React, { useEffect, useState } from "react";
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
import { api, ApiError, formatUsd, newIdempotencyKey } from "./api";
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
          description="Run ready-to-use AI applications on Coresome-owned NVIDIA GPUs. Each available app is tied to an exact host, template, and resource qualification."
          actions={
            <Button variant="secondary" onClick={catalog.reload} disabled={catalog.loading}>
              <RefreshCw size={15} /> Refresh
            </Button>
          }
        />
        <div className="apps-intro">
          <p>
            Start with an application instead of configuring an environment.
            Pick a compatible GPU, set local encrypted SSD, review the exact
            simulated price, and open the app in your authenticated browser.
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
        {catalog.error && <ErrorState message={catalog.error.message} retry={catalog.reload} />}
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
        <Notice tone="info" title="Owned infrastructure and simulated pricing">
          Every application runs on Coresome-owned physical GPUs in Bistrița or Năsăud, Romania. Compute remains invitation-only and approval-based. Model downloads and generated files stay inside the instance's encrypted local workspace.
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
            <><strong>{formatUsd(app.starting_hourly_usd, 4)}/h</strong><small>simulated · included standard package</small></>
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

export function AppDeployPage({ user }: { user: User }) {
  const { query, navigate } = useRouter();
  const catalog = useApi<ApplicationCatalogResponse>("/api/v1/public/apps");
  const selectedAppId = query.get("app") ?? "";
  const app = catalog.data?.apps.find((item) => item.id === selectedAppId);
  const [configId, setConfigId] = useState(
    app?.compatible_configurations.find((item) => item.recommended)?.offer_id ??
      app?.compatible_configurations[0]?.offer_id ?? "",
  );
  const selectedConfig = app?.compatible_configurations.find(
    (item) => item.offer_id === configId,
  );
  const templates = useOfferTemplates(
    selectedConfig?.offer_id,
    selectedConfig?.gpu_count ?? 1,
  );
  const exactTemplate = templates.data?.templates.find(
    (item) => item.id === app?.id,
  );
  const configurationPath =
    app && selectedConfig
      ? `/api/v1/public/configuration?offer_id=${encodeURIComponent(selectedConfig.offer_id)}&template_id=${encodeURIComponent(app.id)}&gpu_count=${selectedConfig.gpu_count}`
      : null;
  const constraints = useApi<ConfigurationConstraints>(configurationPath);
  const [step, setStep] = useState(1);
  const [modelId, setModelId] = useState("");
  const [storageGb, setStorageGb] = useState(20);
  const [debouncedStorage, setDebouncedStorage] = useState(20);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(newIdempotencyKey);
  const [priceChangeQuote, setPriceChangeQuote] = useState<PricingQuote | null>(null);
  const [priceConfirmed, setPriceConfirmed] = useState(false);

  useEffect(() => {
    if (!app) return;
    setConfigId((current) =>
      current ||
      app.compatible_configurations.find((item) => item.recommended)?.offer_id ||
      app.compatible_configurations[0]?.offer_id || "",
    );
    setModelId((current) => current || app.models[0]?.id || "");
  }, [app]);

  useEffect(() => {
    if (!constraints.data) return;
    const minimum = constraints.data.limits.min_storage_gb;
    const maximum = constraints.data.limits.max_storage_gb;
    setStorageGb((current) => current >= minimum && current <= maximum ? current : minimum);
  }, [constraints.data?.offer_id, constraints.data?.template_id, constraints.data?.gpu_count]);

  useEffect(() => {
    setPriceChangeQuote(null);
    setPriceConfirmed(false);
    const timer = window.setTimeout(() => setDebouncedStorage(storageGb), 160);
    return () => window.clearTimeout(timer);
  }, [storageGb, configId, app?.id]);

  const storageValid = Boolean(
    constraints.data &&
      Number.isInteger(storageGb) &&
      storageGb >= constraints.data.limits.min_storage_gb &&
      storageGb <= constraints.data.limits.max_storage_gb,
  );
  const quotePath =
    app && selectedConfig && exactTemplate?.compatible && storageValid && debouncedStorage === storageGb
      ? `/api/v1/public/pricing/quote?offer_id=${encodeURIComponent(selectedConfig.offer_id)}&template_id=${encodeURIComponent(app.id)}&gpu_count=${selectedConfig.gpu_count}&storage_gb=${debouncedStorage}`
      : null;
  const liveQuote = useApi<PricingQuote>(quotePath);
  const quoteMatches =
    liveQuote.data?.offer_id === selectedConfig?.offer_id &&
    liveQuote.data?.template_id === app?.id &&
    liveQuote.data?.configuration.gpu_count === selectedConfig?.gpu_count &&
    liveQuote.data?.configuration.storage_gib === storageGb;
  const activeQuote = priceChangeQuote ?? (quoteMatches ? liveQuote.data : null);
  const guidedModelSelection =
    app?.browser_mode === "guided" && Boolean(app.models.length);

  async function deploy() {
    if (!app || !selectedConfig || !exactTemplate?.compatible || !constraints.data || !activeQuote) return;
    if (!name.trim()) { setError("Enter an instance name."); return; }
    setBusy(true);
    setError("");
    try {
      const deployment = await api<{ id: string }>("/api/v1/instances", {
        method: "POST",
        idempotencyKey,
        body: {
          name: name.trim(),
          offer_id: selectedConfig.offer_id,
          template_id: app.id,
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
          if (updated) {
            setPriceChangeQuote(updated);
            setPriceConfirmed(false);
          }
          setIdempotencyKey(newIdempotencyKey());
        } else if (caught.status === 409 || caught.code === "OFFER_CHANGED") {
          catalog.reload();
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
  if (catalog.loading && !catalog.data) return <main className="app-page"><div className="app-page-container"><LoadingBlock label="Loading application" /></div></main>;
  if (catalog.error || !app) return <main className="app-page"><div className="app-page-container narrow"><ErrorState title="Application unavailable" message={catalog.error?.message ?? "This application is not in the qualified catalog."} retry={catalog.reload} /><LinkButton to="/apps" variant="secondary"><ArrowLeft size={15} /> Back to Apps</LinkButton></div></main>;
  if (!app.deployable) return <main className="app-page"><div className="app-page-container narrow"><PageHeader title={app.name} description={app.summary} /><Notice tone="warning" title="Application unavailable">{app.disabled_reason}</Notice><LinkButton to="/apps" variant="secondary"><ArrowLeft size={15} /> Back to Apps</LinkButton></div></main>;

  return (
    <main className="app-page app-deploy-page">
      <div className="app-page-container">
        <PageHeader
          eyebrow="Coresome Apps"
          title={`Deploy ${app.name}`}
          description="Choose a compatible GPU configuration, review the exact simulated price, and open the application in your browser."
          actions={<LinkButton to="/apps" variant="quiet"><ArrowLeft size={15} /> All apps</LinkButton>}
        />
        <ol className="wizard-steps" aria-label="Application deployment steps">
          {["GPU", "Model", "Storage", "Review"].map((label, index) => (
            <li key={label} aria-current={step === index + 1 ? "step" : undefined} className={step === index + 1 ? "active" : step > index + 1 ? "complete" : ""}>
              <span>{step > index + 1 ? <Check size={14} /> : index + 1}</span>{label}
            </li>
          ))}
        </ol>
        <div className="app-deploy-layout">
          <div>
            {step === 1 && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 1</p><h2>Choose a compatible GPU</h2><p>These configurations currently satisfy exact host, template, topology, and resource rules.</p></div></div>
                <div className="app-gpu-options">
                  {app.compatible_configurations.map((configuration, index) => (
                    <button key={`${configuration.offer_id}-${configuration.gpu_count}`} type="button" className={configId === configuration.offer_id ? "app-gpu-option selected" : "app-gpu-option"} aria-pressed={configId === configuration.offer_id} onClick={() => { setConfigId(configuration.offer_id); setStep(1); }}>
                      <span className="app-gpu-option-icon"><Cpu size={19} /></span>
                      <span><strong>{configuration.gpu_count} × {configuration.gpu_model.replace("NVIDIA GeForce ", "")}</strong><small>{configuration.location} · {configuration.vram_per_gpu_gb} GB VRAM per GPU · {configuration.available_count} available</small></span>
                      <span className="app-gpu-price"><strong>{formatUsd(configuration.hourly_usd, 4)}</strong><small>/ hour</small></span>
                      {configuration.recommended && <Badge tone="blue">Recommended</Badge>}
                    </button>
                  ))}
                </div>
                {selectedConfig && <Notice tone="info" title="Why this GPU is recommended">{selectedConfig.recommendation} Aggregate VRAM remains distributed across {selectedConfig.gpu_count} physical GPU{selectedConfig.gpu_count === 1 ? "" : "s"}.</Notice>}
              </Card>
            )}
            {step === 2 && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 2</p><h2>Choose a model or workflow</h2><p>Models are downloaded after deployment into encrypted local storage, so you only fetch what you need.</p></div></div>
                {guidedModelSelection ? (
                  <div className="app-model-options">
                    {app.models.map((model) => (
                      <button key={model.id} type="button" className={modelId === model.id ? "template-option selected" : "template-option"} aria-pressed={modelId === model.id} onClick={() => setModelId(model.id)}>
                        <span className="icon-tile"><AppWindow size={19} /></span>
                        <span><strong>{model.name}</strong><small>{model.description || model.note || "Reviewed model option."}</small></span>
                        {model.license && <Badge tone="neutral">{model.license}</Badge>}
                      </button>
                    ))}
                  </div>
                ) : (
                  <Notice tone="success" title="No automatic model download">This environment starts with its preinstalled tools. Any model or dataset you choose stays manual inside the encrypted workspace.</Notice>
                )}
                <Notice tone="warning" title="Model downloads are customer-initiated">The instance becomes billable when it reaches READY. Downloading models after READY occurs while the instance is running and consumes its reserved SSD quota.</Notice>
              </Card>
            )}
            {step === 3 && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 3</p><h2>Local encrypted storage</h2><p>Included SSD scales with GPU count. Add only the capacity needed for models, inputs, checkpoints, and outputs.</p></div></div>
                {constraints.loading && <LoadingBlock />}
                {constraints.error && <ErrorState message={constraints.error.message} retry={constraints.reload} />}
                {constraints.data && (
                  <div className="app-storage-form">
                    <div className="included-package-grid">
                      <div><Cpu size={18}/><span>CPU included</span><strong>{constraints.data.limits.included_vcpus}</strong><small>vCPU</small></div>
                      <div><Cpu size={18}/><span>System RAM</span><strong>{constraints.data.limits.included_memory_mb / 1024}</strong><small>GiB</small></div>
                      <div><HardDrive size={18}/><span>SSD included</span><strong>{constraints.data.limits.included_storage_gb}</strong><small>GiB</small></div>
                      <div><AppWindow size={18}/><span>Aggregate VRAM</span><strong>{constraints.data.aggregate_vram_gb}</strong><small>GB distributed</small></div>
                    </div>
                    <Field label="Total local encrypted SSD" htmlFor="app-storage" hint={`Included: ${constraints.data.limits.included_storage_gb} GiB · Maximum: ${constraints.data.limits.max_storage_gb} GiB`}>
                      <input id="app-storage" type="number" min={constraints.data.limits.min_storage_gb} max={constraints.data.limits.max_storage_gb} step={1} value={storageGb || ""} onChange={(event) => setStorageGb(Number(event.target.value))} />
                    </Field>
                    <input type="range" min={constraints.data.limits.min_storage_gb} max={constraints.data.limits.max_storage_gb} step={1} value={Math.min(Math.max(storageGb, constraints.data.limits.min_storage_gb), constraints.data.limits.max_storage_gb)} onChange={(event) => setStorageGb(Number(event.target.value))} aria-label="Total local encrypted SSD slider" />
                    {activeQuote && <div className="additional-storage-callout"><span>Included: {activeQuote.configuration.included_storage_gib} GiB</span><strong>Additional: {activeQuote.configuration.additional_storage_gib} GiB</strong></div>}
                    {!storageValid && <p className="form-error" role="alert">Enter a whole number between {constraints.data.limits.min_storage_gb} and {constraints.data.limits.max_storage_gb} GiB.</p>}
                    <Notice tone="warning" title="Storage lifecycle">Files and models persist across Stop/Start and Restart. Additional SSD remains charged while stopped. Permanent termination deletes the encrypted volume and all files.</Notice>
                  </div>
                )}
              </Card>
            )}
            {step === 4 && (
              <Card className="wizard-card">
                <div className="card-heading"><div><p className="eyebrow">Step 4</p><h2>Review and deploy</h2><p>Nothing is reserved until the scheduler accepts this exact configuration.</p></div></div>
                <div className="review-form">
                  <Field label="Instance name" htmlFor="app-instance-name"><input id="app-instance-name" maxLength={80} value={name} placeholder={`${app.name.toLowerCase().replace(/[^a-z0-9]+/g, "-")}`} onChange={(event) => setName(event.target.value)} /></Field>
                  <Notice tone="success" title="Browser access included">No personal SSH key is needed. After the application health check passes, use the prominent open action on the instance page.</Notice>
                  <div className="app-review-list">
                    <div><span>Application</span><strong>{app.name}</strong></div>
                    <div><span>Environment</span><strong>{exactTemplate?.compatible ? `Qualified · ${exactTemplate.template_version}` : "Revalidating compatibility"}</strong></div>
                    <div><span>GPU</span><strong>{selectedConfig?.gpu_count} × {selectedConfig?.gpu_model.replace("NVIDIA GeForce ", "")}</strong></div>
                    <div><span>Location</span><strong>{selectedConfig?.location}</strong></div>
                    <div><span>Model / workflow</span><strong>{guidedModelSelection ? app.models.find((item) => item.id === modelId)?.name : "Manual in workspace"}</strong></div>
                    <div><span>Encrypted SSD</span><strong>{storageGb} GiB</strong></div>
                  </div>
                  {priceChangeQuote && <Notice tone="warning" title="Price changed before deployment">Review the updated authoritative quote and confirm below.<label className="confirm-check price-confirm"><input type="checkbox" checked={priceConfirmed} onChange={(event) => setPriceConfirmed(event.target.checked)} /> I reviewed and accept the updated price.</label></Notice>}
                  {error && <p className="form-error" role="alert">{error}</p>}
                </div>
              </Card>
            )}
            {templates.error && <ErrorState message={templates.error.message} retry={templates.reload} />}
            {templates.data && exactTemplate && !exactTemplate.compatible && <Notice tone="danger" title="Configuration changed">{exactTemplate.disabled_reason || "This application is no longer qualified for the selected GPU configuration."}</Notice>}
            <div className="wizard-nav">
              <Button variant="secondary" disabled={step === 1 || busy} onClick={() => setStep(step - 1)}><ArrowLeft size={15}/> Back</Button>
              {step < 4 ? (
                <Button disabled={(step === 1 && !selectedConfig) || (step === 2 && guidedModelSelection && !modelId) || (step === 3 && (!constraints.data || !storageValid)) || (step === 2 && Boolean(templates.data && !exactTemplate?.compatible))} onClick={() => setStep(step + 1)}>Continue <ArrowRight size={15}/></Button>
              ) : (
                <Button disabled={busy || !activeQuote || !exactTemplate?.compatible || !constraints.data || !name.trim() || Boolean(priceChangeQuote && !priceConfirmed)} onClick={deploy}><AppWindow size={16}/> {busy ? "Reserving resources…" : "Deploy application"}</Button>
              )}
            </div>
          </div>
          <aside className="deploy-summary">
            <Card>
              <p className="eyebrow">Application summary</p>
              <h2>{app.name}</h2>
              <p>{app.summary}</p>
              <dl>
                <div><dt>GPU</dt><dd>{selectedConfig ? `${selectedConfig.gpu_count} × ${selectedConfig.gpu_model.replace("NVIDIA GeForce ", "")}` : "Not selected"}</dd></div>
                <div><dt>Location</dt><dd>{selectedConfig?.location ?? "—"}</dd></div>
                <div><dt>Model</dt><dd>{guidedModelSelection ? app.models.find((item) => item.id === modelId)?.name : "Manual"}</dd></div>
                <div><dt>Storage</dt><dd>{storageGb} GiB encrypted SSD</dd></div>
              </dl>
              {activeQuote ? (
                <div className="pricing-calculator">
                  <div className="pricing-calculator-head"><div><span>Exact price</span><small>Pricing version {activeQuote.pricing_version}</small></div><Badge tone="amber">Simulated</Badge></div>
                  <div className="pricing-totals">
                    <div><span>Per minute</span><strong>{formatUsd(activeQuote.totals.per_minute_usd, 5)}</strong></div>
                    <div><span>Per hour</span><strong>{formatUsd(activeQuote.totals.per_hour_usd, 4)}</strong></div>
                    <div><span>24 hours</span><strong>{formatUsd(activeQuote.totals.per_24h_usd, 2)}</strong></div>
                    <div><span>30 days</span><strong>{formatUsd(activeQuote.totals.per_30d_usd, 2)}</strong></div>
                  </div>
                  <div className="pricing-breakdown">
                    {activeQuote.components.filter((item) => !item.included).map((item) => <div key={item.id} className="pricing-line"><div><strong>{item.label}</strong><small>{item.quantity} {item.quantity_unit}</small></div><div><span>{formatUsd(item.unit_rate_usd, 4)} / {item.rate_unit}</span><small>{formatUsd(item.cost_per_hour_usd, 4)}/hour</small></div></div>)}
                  </div>
                  <div className="stopped-reservation-summary"><span>If stopped</span><strong>{formatUsd(activeQuote.stopped_totals.per_hour_usd, 4)}/hour</strong><small>Reserved GPU and additional SSD remain billable until termination.</small></div>
                </div>
              ) : <p className="rate">Waiting for authoritative quote…</p>}
            </Card>
          </aside>
        </div>
      </div>
    </main>
  );
}
