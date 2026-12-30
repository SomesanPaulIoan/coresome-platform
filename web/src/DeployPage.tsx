import { useEffect, useState } from "react";
import {
  ArrowLeft, ArrowRight, AudioLines, BrainCircuit, Check, ChevronDown,
  CircuitBoard, Film, Image, MapPin, Rocket, SlidersHorizontal, TerminalSquare,
} from "lucide-react";
import { ApiError, formatUsd, newIdempotencyKey } from "./api";
import { Button, ErrorState, Field, LinkButton, LoadingBlock, PageHeader } from "./components";
import { useApi, useAutomaticInstanceName, useOfferTemplates } from "./hooks";
import { Link, useRouter } from "./router";
import type {
  ModelCatalogResponse, Offer, OffersResponse, PricingQuote, SshKey, User,
} from "./types";
import "./deployment.css";
import { submitQuotedDeployment } from "./deploymentRequest";

const categories = [
  { title: "Developer environments", icon: TerminalSquare },
  { title: "Large language models", icon: BrainCircuit },
  { title: "Image generation", icon: Image },
  { title: "Video generation", icon: Film },
  { title: "Fine-tuning", icon: SlidersHorizontal },
  { title: "Audio and transcription", icon: AudioLines },
];

function categoryFor(label: string) {
  if (/fine.tun|training|lora/i.test(label)) return 4;
  if (/audio|speech|whisper|transcri|tts/i.test(label)) return 5;
  if (/video|wan2|hunyuan/i.test(label)) return 3;
  if (/image|diffusion|comfy|flux|sdxl/i.test(label)) return 2;
  if (/vllm|ollama|llm|language|text.generation/i.test(label)) return 1;
  return 0;
}

type Environment = {
  id: string;
  template: string;
  name: string;
  product?: string;
  description: string;
  category: number;
  compatible: boolean;
  available: boolean;
  alternatives?: number[];
  reason?: string;
  model?: string;
  configuration?: string;
};

function gpuName(offer: Offer) {
  return offer.model.replace(/^NVIDIA GeForce /, "");
}

function hardwareRate(offer: Offer, count: number) {
  return offer.hourly_price_by_gpu_count?.[String(count)] ?? {
    hourly_usd: offer.price.gpu_hour_usd * count,
    from: offer.pricing_mode === "mixed_rates",
  };
}

export function DeployPage({ user }: { user: User }) {
  const { query, navigate } = useRouter();
  const [offerId, setOfferId] = useState(query.get("offer") ?? "");
  const [count, setCount] = useState(Number(query.get("count")) || 1);
  const [step, setStep] = useState(1);
  const [environmentId, setEnvironmentId] = useState("");
  const [modelPreference, setModelPreference] = useState(() => {
    const model = query.get("model");
    const offer = query.get("offer");
    return model && offer ? { model, offer, count, configuration: query.get("configuration") } : null;
  });
  const [search, setSearch] = useState("");
  const [sshKey, setSshKey] = useState("");
  const [environmentVariables, setEnvironmentVariables] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [submissionKey, setSubmissionKey] = useState(newIdempotencyKey);

  const offers = useApi<OffersResponse>(user.can_deploy ? "/api/v1/public/offers" : null);
  const offer = offers.data?.offers.find((item) => item.id === offerId);
  const countAvailable = Boolean(offer?.deployable && offer.supported_gpu_counts.includes(count));
  const templates = useOfferTemplates(step > 1 && countAvailable ? offerId : undefined, count);
  const models = useApi<ModelCatalogResponse>(
    step > 1 && countAvailable ? "/api/v1/public/models" : null,
  );
  const keys = useApi<{ ssh_keys: SshKey[] }>(step === 3 ? "/api/v1/account/ssh-keys" : null);
  const groups = new Map<string, Offer[]>();
  for (const item of offers.data?.offers ?? []) {
    const group = groups.get(item.model) ?? [];
    group.push(item);
    groups.set(item.model, group);
  }

  const environments: Environment[] = (templates.data?.templates ?? []).map((item) => ({
    id: item.id,
    template: item.id,
    name: item.name,
    description: item.description,
    category: categoryFor(item.id),
    compatible: item.compatible,
    available: item.compatible && item.available !== false,
    alternatives: item.available_gpu_counts,
    reason: item.disabled_reason,
  }));

  for (const model of models.data?.models ?? []) {
    const matches = model.configurations.filter((item) => item.offer_id === offerId);
    const matchesCount = matches.filter((item) => item.gpu_count === count);
    const requestedConfiguration = modelPreference?.model === model.id &&
      modelPreference.offer === offerId && modelPreference.count === count
      ? modelPreference.configuration : null;
    const configuration = requestedConfiguration
      ? matchesCount.find((item) => item.configuration_id === requestedConfiguration)
      : matchesCount.find((item) => item.available === true) ?? matchesCount[0];
    const template = configuration?.template_id ?? model.template_id;
    const templateAvailable = environments.some((item) => item.id === template && item.available);
    environments.push({
      id: `model:${model.id}`,
      template,
      name: model.name,
      product: configuration?.creative_workspace || configuration?.limits?.creator_studio === true || model.limits?.creator_studio === true
        ? "Coresome Creator Studio"
        : ["comfyui-image", "comfyui-video"].includes(template) ? "ComfyUI · " + model.name : undefined,
      description: model.precision || model.family,
      category: categoryFor(`${model.workload} ${model.template_id}`),
      compatible: Boolean(configuration),
      reason: configuration?.availability_reason,
      available: Boolean(configuration?.available && (configuration.configuration_id || templateAvailable)),
      alternatives: [...new Set(matches.filter((item) => item.available).map((item) => item.gpu_count))].sort((a, b) => a - b),
      model: model.id,
      configuration: configuration?.configuration_id,
    });
  }

  const chosen = environments.find((item) => item.id === environmentId);
  const filtered = environments.filter((item) =>
    `${item.name} ${categories[item.category].title} ${item.description}`
      .toLowerCase().includes(search.trim().toLowerCase()),
  );
  const incompatible = filtered.filter((item) => !item.available);
  const requestedEnvironment = modelPreference?.offer === offerId && modelPreference.count === count
    ? `model:${modelPreference.model}` : query.get("template") ?? query.get("app");
  const availableRequestedEnvironment = environments.find((item) => item.id === requestedEnvironment && item.available)?.id;
  const automaticName = useAutomaticInstanceName(chosen?.template ?? "", step === 3 && Boolean(chosen?.available));
  const [cpuChoice, setCpuChoice] = useState<{ scope: string; total: number }>();
  const cpuScope = JSON.stringify([offerId, count, environmentId, chosen?.configuration]);
  const cpu = cpuChoice?.scope === cpuScope ? cpuChoice.total : undefined;
  const quoteQuery = new URLSearchParams({
    offer_id: offerId,
    template_id: chosen?.template ?? "",
    gpu_count: String(count),
    storage_gb: String((offer?.standard_package.included_storage_gib_per_gpu ?? 0) * count),
  });
  if (cpu !== undefined) quoteQuery.set("vcpus", String(cpu));
  if (chosen?.configuration) quoteQuery.set("model_configuration_id", chosen.configuration);
  const quote = useApi<PricingQuote>(
    step === 3 && chosen?.available && countAvailable ? `/api/v1/public/pricing/quote?${quoteQuery}` : null,
  );
  const currentQuote = quote.data?.offer_id === offerId &&
    quote.data?.template_id === chosen?.template &&
    (quote.data?.model_configuration_id || "") === (chosen?.configuration || "") &&
    (cpu === undefined || quote.data?.configuration.vcpus === cpu) &&
    quote.data?.configuration.gpu_count === count ? quote.data : null;
  const cpuRange = currentQuote?.resource_limits;

  useEffect(() => {
    if (offer || !offers.data) return;
    const best = offers.data.offers.find((item) => item.deployable);
    if (best) {
      setOfferId(best.id);
      if (!best.supported_gpu_counts.includes(count)) setCount(best.supported_gpu_counts[0]);
    }
  }, [offer, offers.data, count]);

  useEffect(() => {
    if (step === 2 && !environmentId && availableRequestedEnvironment) {
      setEnvironmentId(availableRequestedEnvironment);
    }
  }, [step, environmentId, availableRequestedEnvironment]);

  useEffect(() => {
    if (!user.can_deploy) return;
    const timer = window.setInterval(offers.reload, 30_000);
    return () => window.clearInterval(timer);
  }, [user.can_deploy, offers.reload]);

  useEffect(() => {
    document.getElementById("deployment-step-heading")?.focus({ preventScroll: true });
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [step]);

  function selectHardware(id: string, quantity: number) {
    if (id !== offerId || quantity !== count) setModelPreference(null);
    setOfferId(id);
    setCount(quantity);
    setEnvironmentId("");
    setSearch("");
    setError("");
  }

  function goTo(next: number) {
    setError("");
    setStep(next);
  }

  async function deploy() {
    if (!currentQuote || !chosen?.available || busy || quote.loading) return;
    const name = automaticName.name.trim();
    if (!name) return;
    const env: Record<string, string> = {};
    for (const row of environmentVariables.split("\n").filter((line) => line.trim())) {
      const match = row.match(/^([A-Za-z_][A-Za-z0-9_]*)=(.*)$/);
      if (!match) {
        setError("Enter each environment variable as NAME=value on its own line.");
        return;
      }
      env[match[1]] = match[2];
    }
    setBusy(true);
    setError("");
    try {
      const result = await submitQuotedDeployment({
        quote: currentQuote, offerId, template: chosen.template, count,
        model: chosen.model, configuration: chosen.configuration, automaticName,
        idempotencyKey: submissionKey, sshKey, env,
      });
      navigate(`/dashboard/instances/${result.id}`);
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Deployment could not be submitted. Try again.");
      if (caught instanceof ApiError && caught.status === 409) {
        setSubmissionKey(newIdempotencyKey());
        offers.reload();
        templates.reload();
        models.reload();
        quote.reload();
      }
    } finally {
      setBusy(false);
    }
  }

  if (!user.can_deploy) {
    return <main className="page"><div className="container narrow">
      <PageHeader title={!user.email_verified ? "Verify your email to deploy" : "Compute access is pending"}
        description={!user.email_verified ? "Open the verification link in your email to finish setting up access." : "Your account needs approval before you can deploy an instance."} />
      <LinkButton to="/dashboard" variant="secondary">Return to dashboard</LinkButton>
    </div></main>;
  }

  const labels = ["Hardware", "Environment", "Review"];
  const nominal = offer?.standard_package.nominal_vram_gib_per_gpu ?? 0;
  const fixed = currentQuote?.configuration;
  const previewRate = offer ? hardwareRate(offer, count) : null;
  const price = currentQuote?.totals.per_hour_usd ?? previewRate?.hourly_usd ?? null;
  const stats = [
    ["VRAM per GPU", `${nominal} GiB`],
    ...(count > 1 ? [["Aggregate VRAM", `${nominal * count} GiB · separate devices`]] : []),
    ["Included vCPU", fixed?.vcpus ?? (offer?.standard_package.vcpus_per_gpu ?? 0) * count],
    ["Included system RAM", `${fixed?.memory_gib ?? (offer?.standard_package.ram_gib_per_gpu ?? 0) * count} GiB`],
    ["Included SSD", `${fixed?.storage_gib ?? (offer?.standard_package.included_storage_gib_per_gpu ?? 0) * count} GiB`],
  ];

  return <main className="deployment">
    <div className="container">
      <div className="deployment-heading">
        <h1>Create instance</h1>
        <Link to="/dashboard/instances"><ArrowLeft size={15} /> Instances</Link>
      </div>
      <ol className="deployment-steps" aria-label="Deployment steps">
        {labels.map((label, index) => <li key={label} aria-current={step === index + 1 ? "step" : undefined}>
          <button type="button" disabled={index + 1 >= step || busy} onClick={() => goTo(index + 1)}>
            <span>{step > index + 1 ? <Check size={14} /> : index + 1}</span>{label}
          </button>
        </li>)}
      </ol>
      <div className="deployment-layout">
        <section className="deployment-main" aria-labelledby="deployment-step-heading">
          {step === 1 && <>
            <h2 id="deployment-step-heading" tabIndex={-1}>Choose hardware</h2>
            {offers.loading && !offers.data && <LoadingBlock label="Checking GPU availability" />}
            {offers.error && <ErrorState title="GPU availability unavailable" message={offers.error.message} retry={offers.reload} />}
            <div className="deployment-gpu-grid">
              {[...groups.values()].map((items) => {
                const active = items.find((item) => item.id === offerId);
                const candidate = active ?? items.find((item) => item.deployable) ?? items[0];
                const displayedCount = active ? count : candidate.supported_gpu_counts[0] ?? 1;
                const displayedRate = hardwareRate(candidate, displayedCount);
                return <article className={`deployment-gpu${active ? " is-selected" : ""}`} key={candidate.model}>
                  <button type="button" className="deployment-gpu-select" aria-pressed={Boolean(active)}
                    disabled={!candidate.deployable}
                    onClick={() => selectHardware(candidate.id, candidate.supported_gpu_counts.includes(count) ? count : candidate.supported_gpu_counts[0])}>
                    <span className="deployment-icon"><CircuitBoard size={20} /></span>
                    <span><strong>{gpuName(candidate)}</strong><small>{candidate.standard_package.nominal_vram_gib_per_gpu} GiB VRAM per GPU</small></span>
                    <span className="deployment-radio">{active && <Check size={13} />}</span>
                  </button>
                  <div className="deployment-gpu-location">
                    <MapPin size={14} />
                    {items.length > 1 ? <select aria-label={`Location for ${gpuName(candidate)}`} value={candidate.id}
                      onChange={(event) => {
                        const next = items.find((item) => item.id === event.target.value);
                        if (next) selectHardware(next.id, next.supported_gpu_counts.includes(count) ? count : next.supported_gpu_counts[0]);
                      }}>
                      {items.map((item) => <option key={item.id} value={item.id} disabled={!item.deployable}>
                        {item.location} · up to {item.available_count} available
                      </option>)}
                    </select> : <span>{candidate.location}</span>}
                    {items.length === 1 && <span className={candidate.deployable ? "deployment-available" : ""}>
                      {candidate.deployable ? `${candidate.available_count} available` : "Unavailable"}
                    </span>}
                  </div>
                  {candidate.capacity_note && <p className="deployment-card-message">{candidate.capacity_note}</p>}
                  {!candidate.deployable && candidate.availability_reasons?.[0] &&
                    <p className="deployment-card-message">{candidate.availability_reasons[0]}</p>}
                  <div className="deployment-gpu-footer">
                    <label>GPUs
                      <select aria-label={`GPU count for ${gpuName(candidate)}`} disabled={!candidate.deployable}
                        value={displayedCount} onChange={(event) => selectHardware(candidate.id, Number(event.target.value))}>
                        {!candidate.supported_gpu_counts.includes(displayedCount) && <option value={displayedCount} disabled>{displayedCount}</option>}
                        {candidate.supported_gpu_counts.map((quantity) => <option key={quantity} value={quantity}>{quantity}</option>)}
                      </select>
                    </label>
                    <span>{candidate.deployable ? <>
                      <strong>{displayedRate.from ? "From " : ""}{formatUsd(displayedRate.hourly_usd, 2)}</strong><small> / hr</small>
                    </> : "—"}</span>
                  </div>
                </article>;
              })}
            </div>
            {offer && !countAvailable && <p className="form-error" role="status">This selection is unavailable. Try a smaller GPU count or choose another location.</p>}
            {countAvailable && <details className="deployment-details"><summary>About multi-GPU memory</summary>
              <p>Each GPU has its own VRAM. Select an environment that supports distributing your workload across the chosen GPUs.</p>
            </details>}
          </>}
          {step === 2 && <>
            <h2 id="deployment-step-heading" tabIndex={-1}>Choose environment</h2>
            <input className="deployment-search" type="search" aria-label="Search environments" placeholder="Search environments and models" value={search} onChange={(event) => setSearch(event.target.value)} />
            {templates.loading && !templates.data && <LoadingBlock label="Checking environment compatibility" />}
            {templates.error && <ErrorState title="Environments unavailable" message={templates.error.message} retry={templates.reload} />}
            {models.error && <ErrorState title="Models unavailable" message={models.error.message} retry={models.reload} />}
            {categories.map(({ title, icon: Icon }, index) => {
              const rows = filtered.filter((item) => item.available && item.category === index);
              if (!rows.length) return null;
              return <section className="deployment-category" key={title}>
                <h3>{title}</h3>
                <div className="deployment-environments">
                  {rows.map((item) => <button key={item.id} type="button"
                    className={`deployment-environment${item.id === environmentId ? " is-selected" : ""}`}
                    aria-pressed={item.id === environmentId}
                    onClick={() => { setEnvironmentId(item.id); setError(""); }}>
                    <span className="deployment-icon"><Icon size={18} /></span>
                    <span><strong>{item.name}</strong><small>{item.description}</small></span>
                    {item.id === environmentId && <Check size={16} />}
                  </button>)}
                </div>
              </section>;
            })}
            {!filtered.some((item) => item.available) && !templates.loading && <p className="deployment-muted">No available environments match. Try another search or GPU selection.</p>}
            {incompatible.length > 0 && <details className="deployment-details">
              <summary>Incompatible or unavailable environments ({incompatible.length}) <ChevronDown size={16} /></summary>
              <ul>{incompatible.map((item) => <li key={item.id}>
                <strong>{item.name}</strong>
                <span>{item.reason || (item.alternatives?.filter((quantity) => quantity !== count).length
                  ? `Try ${item.alternatives.filter((quantity) => quantity !== count).join(" or ")} GPUs.`
                  : item.compatible ? "Temporarily unavailable. Try another location." : "Unavailable on this hardware. Try another GPU or an available environment.")}</span>
              </li>)}</ul>
            </details>}
          </>}
          {step === 3 && <>
            <h2 id="deployment-step-heading" tabIndex={-1}>Review and deploy</h2>
            <div className="deployment-review">
              <Field htmlFor="deployment-name" label="Instance name" error={automaticName.error || undefined}>
                <input id="deployment-name" maxLength={80} aria-busy={automaticName.loading}
                  value={automaticName.name} placeholder={automaticName.loading ? "Suggesting a name…" : "Instance name"}
                  onChange={(event) => automaticName.setName(event.target.value)} />
              </Field>
              {automaticName.error && <Button variant="secondary" size="sm" onClick={automaticName.retry}>Retry name suggestion</Button>}
              {cpuRange?.cpu_policy_version === 2 && cpuRange.maximum_vcpus_total > cpuRange.minimum_vcpus_total &&
                <Field htmlFor="deployment-cpu" label="Total vCPUs" hint="Included in the GPU price. Balanced leaves room for other GPUs.">
                  <select id="deployment-cpu" disabled={busy || quote.loading} value={currentQuote?.configuration.vcpus}
                    onChange={event => { setError(""); setCpuChoice({ scope: cpuScope, total: Number(event.target.value) }); }}>
                    {Array.from({ length: cpuRange.maximum_vcpus_total - cpuRange.minimum_vcpus_total + 1 },
                      (_, i) => cpuRange.minimum_vcpus_total + i).map(n =>
                      <option key={n} value={n}>{n} vCPUs{n === cpuRange.recommended_vcpus_total ? " · Balanced" : ""}</option>)}
                  </select>
                </Field>}
              {cpu !== undefined && quote.error && <Button variant="secondary" size="sm"
                onClick={() => setCpuChoice(undefined)}>Use current balanced allocation</Button>}
              <Field htmlFor="deployment-ssh" label="Access">
                <select id="deployment-ssh" value={sshKey} onChange={(event) => setSshKey(event.target.value)}>
                  <option value="">Browser workspace</option>
                  {keys.data?.ssh_keys.map((key) => <option key={key.id} value={key.id}>Browser and SSH · {key.name}</option>)}
                </select>
              </Field>
              {keys.error && <p className="deployment-muted">Saved SSH keys could not be loaded. <button type="button" className="deployment-inline-button" onClick={keys.reload}>Retry</button></p>}
              <details className="deployment-details"><summary>Advanced settings</summary>
                <Field htmlFor="deployment-env" label="Environment variables" hint="One NAME=value pair per line.">
                  <textarea id="deployment-env" rows={3} value={environmentVariables} onChange={(event) => setEnvironmentVariables(event.target.value)} />
                </Field>
                <Link to="/dashboard/ssh-keys">Manage SSH keys</Link>
              </details>
              <p className="deployment-muted">Resources are reserved after you deploy and the request is accepted. Compute charges start only when your instance is ready.</p>
              {quote.loading && <LoadingBlock label="Checking the current quote" />}
              {quote.error && <ErrorState title="Current quote unavailable" message={quote.error.message} retry={quote.reload} />}
              {!chosen?.available && <p className="form-error">This environment is no longer available for the selected hardware.</p>}
              {error && <p className="form-error" role="alert">{error}</p>}
            </div>
          </>}
          <div className="deployment-actions">
            {step > 1 && <Button variant="secondary" disabled={busy} onClick={() => goTo(step - 1)}><ArrowLeft size={16} /> Back</Button>}
            {step < 3
              ? <Button disabled={!countAvailable || (step === 2 && !chosen?.available)} onClick={() => goTo(step + 1)}>
                  {step === 1 ? "Choose environment" : "Review deployment"} <ArrowRight size={16} />
                </Button>
              : <Button disabled={busy || quote.loading || !currentQuote || !automaticName.name.trim()} onClick={deploy}>
                  <Rocket size={16} /> {busy ? "Submitting…" : "Deploy instance"}
                </Button>}
          </div>
        </section>
        <aside className="deployment-summary" aria-label="Configuration summary">
          <h2>{step === 3 ? "Deployment summary" : "Configuration"}</h2>
          {offer && !currentQuote && <p className="deployment-muted">Package preview · exact resources confirmed at review</p>}
          {offer && countAvailable ? <>
            <div className="deployment-summary-hardware">
              <strong>{count} × {gpuName(offer)}</strong>
              <span><MapPin size={14} /> {offer.location}</span>
            </div>
            {chosen && <div className="deployment-summary-environment">{chosen.product ?? chosen.name}</div>}
            <dl>{stats.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
            {price !== null && <div className="deployment-price">
              <span>{currentQuote ? "Signed quote" : "Estimated total"}</span><strong>{!currentQuote && previewRate?.from ? "From " : ""}{formatUsd(price, 2)}<small> / hr</small></strong>
            </div>}
            {step === 3 && currentQuote && <p className="deployment-muted">
              {currentQuote.stopped_totals.per_hour_usd === 0 ? "$0 ongoing charge when stopped. Workspace retention policy applies." : `${formatUsd(currentQuote.stopped_totals.per_hour_usd, 6)}/hr when stopped.`}
            </p>}
          </> : <p className="deployment-muted">Select available hardware to see the included resources and hourly rate.</p>}
        </aside>
      </div>
    </div>
  </main>;
}
