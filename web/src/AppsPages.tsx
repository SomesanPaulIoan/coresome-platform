import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft, ArrowRight, AudioLines, BrainCircuit, Code2, Film,
  GraduationCap, Image, MapPin, RefreshCw, Rocket,
} from "lucide-react";
import { ApiError, formatUsd, newIdempotencyKey } from "./api";
import { Badge, Button, Card, ErrorState, LinkButton, LoadingBlock, PageHeader } from "./components";
import { submitQuotedDeployment } from "./deploymentRequest";
import { useApi, useAutomaticInstanceName } from "./hooks";
import { Link, useRouter } from "./router";
import type {
  ApplicationCatalogEntry, ApplicationCatalogResponse, ApplicationConfiguration,
  ModelCatalogEntry, ModelCatalogResponse, ModelConfiguration, PricingQuote, User,
} from "./types";
import "./apps.css";

const categories = [
  { id: "image", title: "Image Generation", icon: Image, preview: "/docs/benchmarks/flux-klein-observatory.jpg", description: "Create or edit images from a prompt.", templates: ["comfyui-image"] },
  { id: "video", title: "Video Generation", icon: Film, preview: "/docs/benchmarks/wan-tram-frame.jpg", description: "Animate a reference image or create a video from a story.", templates: ["comfyui-video"] },
  { id: "llm", title: "LLM Inference", icon: BrainCircuit, description: "Chat with a model or serve it through an API.", templates: ["ollama", "vllm-cuda"] },
  { id: "training", title: "AI Fine-Tuning", icon: GraduationCap, description: "Adapt a model to your own data.", templates: ["pytorch-finetune", "jupyter-finetune"] },
  { id: "audio", title: "Audio & Transcription", icon: AudioLines, description: "Turn recorded speech into text.", templates: ["audio-transcribe"] },
  { id: "development", title: "AI Development", icon: Code2, description: "Build and test CUDA workloads in a notebook or terminal.", templates: ["jupyterlab", "pytorch-cuda", "ubuntu-cuda"] },
];

type Configuration = {
  key: string;
  hardware: ModelConfiguration | ApplicationConfiguration;
  model?: ModelConfiguration;
};

type Option = {
  id: string;
  category: typeof categories[number];
  app: ApplicationCatalogEntry;
  model?: ModelCatalogEntry;
  configurations: Configuration[];
  status: "available" | "temporarily_unavailable" | "not_qualified";
};

function buildOptions(apps: ApplicationCatalogEntry[], models: ModelCatalogEntry[]): Option[] {
  return categories.flatMap((category) => category.templates.flatMap<Option>((template) => {
    const app = apps.find((item) => item.id === template);
    if (!app) return [];
    if (category.id === "development") {
      return [{
        id: app.id, category, app,
        status: app.deployable ? "available" as const : app.compatible ? "temporarily_unavailable" as const : "not_qualified" as const,
        configurations: app.compatible_configurations.map((hardware) => ({
          key: `${hardware.offer_id}:${hardware.gpu_count}`, hardware,
        })),
      }];
    }
    return models.filter((model) => model.template_id === template).map((model) => ({
      id: model.id, category, app, model,
      status: model.compatibility_status ?? (model.deployable ? "available" as const : model.compatible ? "temporarily_unavailable" as const : "not_qualified" as const),
      configurations: model.configurations.map((item) => ({ key: item.id, hardware: item, model: item })),
    }));
  }));
}

function optionName(option: Option) {
  return option.model?.name ?? option.app.name;
}

function interfaceName(option: Option) {
  if (option.model?.limits?.creator_studio === true || option.model?.id === "comfyui-video-wan22-ti2v-5b") return "Creator Studio";
  if (option.app.browser_mode === "guided") return "Browser app";
  if (option.app.browser_mode === "jupyter") return "JupyterLab";
  return option.app.id === "vllm-cuda" ? "API server · terminal setup" : "Browser terminal";
}

function modelNotes(option: Option) {
  switch (option.model?.id) {
    case "comfyui-image-flux2-klein-4b":
      return "Fast text-to-image and reference editing. The measured 1024 × 1024 run used four steps.";
    case "comfyui-video-wan22-ti2v-5b":
      return "Create short text-to-video or image-to-video clips. Creator Studio assembles clips into longer MP4s and supports vertical export.";
    case "comfyui-video-wan22-t2v-a14b-fp8":
      return "Generate landscape video from text on four GPUs. Each native clip is 832 × 480 with 49 frames at 16 fps (3.06 seconds). Studio can assemble independently generated clips.";
    default:
      return option.app.summary || option.app.description;
  }
}

function creativeProfile(option: Option) {
  const profile = option.model?.limits?.creative_profile;
  if (profile === "premium") return "Premium text-to-video";
  if (option.id === "comfyui-image-flux2-klein-4b" || option.id === "comfyui-video-wan22-ti2v-5b") return "Fast";
  return "";
}

function hardwareName(configuration: Configuration) {
  return `${configuration.hardware.gpu_count} × ${configuration.hardware.gpu_model.replace(/^NVIDIA GeForce /, "")}`;
}

function measured(configuration: Configuration) {
  const metrics = configuration.model?.configuration_id && configuration.model.expected_performance;
  if (!metrics) return null;
  if (typeof metrics.generation_seconds === "number" && typeof metrics.width === "number" && typeof metrics.height === "number") {
    const frames = typeof metrics.frames === "number" ? ` · ${metrics.frames} frames` : "";
    const steps = typeof metrics.steps === "number" ? ` · ${metrics.steps} steps` : "";
    return `${Number(metrics.generation_seconds.toFixed(2))} s generation · ${metrics.width} × ${metrics.height}${frames}${steps}`;
  }
  if (typeof metrics.tokens_per_second === "number") return `${metrics.tokens_per_second} tokens/s measured`;
  return null;
}

function optionsUrl(option: Option) {
  return "/apps?" + new URLSearchParams({ category: option.category.id, model: option.id });
}

function reviewUrl(option: Option, configuration: Configuration) {
  return "/apps/deploy?" + new URLSearchParams({
    app: option.app.id, model: option.id, selection: configuration.key,
  });
}

function useAppsCatalog() {
  const apps = useApi<ApplicationCatalogResponse>("/api/v1/public/apps");
  const models = useApi<ModelCatalogResponse>("/api/v1/public/models");
  const reload = () => { apps.reload(); models.reload(); };
  useEffect(() => {
    const timer = window.setInterval(() => { apps.reload(); models.reload(); }, 30_000);
    return () => window.clearInterval(timer);
  }, [apps.reload, models.reload]);
  return {
    options: buildOptions(apps.data?.apps ?? [], models.data?.models ?? []),
    ready: Boolean(apps.data && models.data),
    error: apps.error ?? models.error, reload,
  };
}

function HardwareDetails({ configuration, quote }: { configuration: Configuration; quote?: PricingQuote }) {
  const { hardware, model } = configuration;
  const stats = [
    ["VRAM per GPU", `${hardware.vram_per_gpu_gb} GiB`],
    ["Aggregate VRAM", `${hardware.aggregate_vram_gb} GiB`],
  ];
  if (quote || model) {
    stats.push(
      ["Included vCPU", String(quote?.configuration.vcpus ?? model?.included_vcpus)],
      ["Included RAM", `${quote?.configuration.memory_gib ?? model?.included_memory_gib} GiB`],
      ["Included SSD", `${quote?.configuration.storage_gib ?? model?.included_storage_gib} GiB`],
    );
  }
  return <>
    <p className="apps-location"><MapPin size={15} />{hardware.location}</p>
    <dl className="apps-specs">
      {stats.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}
    </dl>
    {measured(configuration) && <p className="apps-measured">{measured(configuration)} <Link to="/docs/compute-benchmarks">Benchmark details</Link></p>}
    {model?.parallelism && model.gpu_count > 1 && <details className="deployment-details">
      <summary>Model distribution</summary>
      <p>{typeof model.expected_performance?.distribution === "string" ? model.expected_performance.distribution : model.parallelism.replaceAll("_", " ")} · {model.precision}</p>
    </details>}
  </>;
}

export function AppsCatalogPage() {
  const { query } = useRouter();
  const catalog = useAppsCatalog();
  const visibleCategories = categories.filter((category) =>
    catalog.options.some((option) => option.category === category && option.status !== "not_qualified"),
  );
  const selected = catalog.options.find((option) => option.id === query.get("model"));
  const linkedApp = catalog.options.find((item) => item.app.id === query.get("app"));
  const category = visibleCategories.find((item) =>
    item.id === (selected?.category.id ?? query.get("category") ?? linkedApp?.category.id),
  );
  const options = catalog.options.filter((option) => option.category === category);
  const available = selected?.configurations.filter((item) => item.hardware.available === true) ?? [];
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => { if (selected) heading.current?.focus(); }, [selected?.id]);
  return <main className="app-page apps-page app-journey">
    <div className="app-page-container">
      <PageHeader title="What do you want to create?" description="Choose an application and model. See which GPUs can run it today."
        actions={<LinkButton to="/gpus" variant="secondary">GPU Cloud <ArrowRight size={16} /></LinkButton>} />
      {catalog.error && <ErrorState title="Applications unavailable" message={catalog.error.message} retry={catalog.reload} />}
      {!catalog.ready && !catalog.error && <LoadingBlock label="Checking applications and GPU availability" />}
      {catalog.ready && <>
        <nav className="apps-jobs" aria-label="Applications">
          {visibleCategories.map((item) => <Link key={item.id} to={`/apps?category=${item.id}`} aria-current={category === item ? "page" : undefined}>
            <div className="apps-job-visual">
              <span className="app-card-icon"><item.icon size={22} /></span>
              {item.preview && <img src={item.preview} alt="" decoding="async" />}
            </div>
            <strong>{item.title}</strong><span>{item.description}</span>
          </Link>)}
        </nav>
        {category && <section className="apps-stage" aria-labelledby="apps-models">
          <h2 id="apps-models">{category.id === "development" ? "Choose an environment" : "Choose a model"}</h2>
          <div className="apps-models">
            {options.map((option) => <Link key={option.id} to={optionsUrl(option)} aria-current={selected?.id === option.id ? "page" : undefined}>
              <strong>{optionName(option)}</strong>
              <span>{[creativeProfile(option), interfaceName(option)].filter(Boolean).join(" · ")}</span>
              <small>{option.status === "available" ? "Available" : option.status === "temporarily_unavailable" ? "Temporarily out of capacity" : "Not currently supported"}</small>
            </Link>)}
          </div>
        </section>}
        {selected && <section className="apps-stage" aria-labelledby="apps-configs">
          <div className="apps-section-heading">
            <div><h2 id="apps-configs" ref={heading} tabIndex={-1}>{optionName(selected)}</h2>
              <p>{selected.category.title} · {interfaceName(selected)}</p></div>
            <Button variant="secondary" onClick={catalog.reload}><RefreshCw size={15} /> Check availability</Button>
          </div>
          <p>{modelNotes(selected)}</p>
          {selected.model && <p>{[selected.model.version, selected.model.license].filter(Boolean).join(" · ")}</p>}
          {selected.model?.precision && <details className="deployment-details">
            <summary>Model precision</summary><p>{selected.model.precision}</p>
          </details>}
          {selected.status === "not_qualified" || !available.length ? <Card className="apps-empty">
            <h3 aria-live="polite">{selected.status === "not_qualified" ? "Not currently supported." : "Temporarily out of capacity."}</h3>
            <p>{selected.status === "not_qualified" ? "Choose another model to see available configurations." : "This model can deploy when a compatible group of GPUs and its included resources become available."}</p>
            {options.filter((option) => option.id !== selected.id && option.status === "available").map((option) =>
              <LinkButton key={option.id} to={optionsUrl(option)} variant="secondary">{optionName(option)} <ArrowRight size={15} /></LinkButton>,
            )}
          </Card> : <div className="apps-grid">
            {available.map((configuration) => <Card key={configuration.key} className="apps-hardware">
              <div className="apps-badges">
                {configuration.hardware.recommended && <Badge tone="blue">Recommended</Badge>}
                {configuration.model?.lowest_cost && <Badge tone="green">Lowest cost</Badge>}
                {configuration.model?.higher_performance && <Badge tone="cyan">Highest performance</Badge>}
              </div>
              <h3>{hardwareName(configuration)}</h3>
              <HardwareDetails configuration={configuration} />
              <div className="app-card-foot">
                <strong>{formatUsd(configuration.hardware.hourly_usd, 4)}/hr</strong>
                <LinkButton to={reviewUrl(selected, configuration)}>Review <ArrowRight size={16} /></LinkButton>
              </div>
            </Card>)}
          </div>}
        </section>}
      </>}
    </div>
  </main>;
}

export function AppDeployPage({ user }: { user: User }) {
  const { query, navigate } = useRouter();
  const catalog = useAppsCatalog();
  const option = catalog.options.find((item) => item.id === query.get("model") && item.app.id === query.get("app"));
  const configuration = option?.configurations.find((item) => item.key === query.get("selection"));
  const template = configuration?.model?.template_id ?? option?.app.id ?? "";
  const available = configuration?.hardware.available === true && option?.status === "available";
  const quoteParams = new URLSearchParams({
    template_id: template,
    offer_id: configuration?.hardware.offer_id ?? "",
    gpu_count: String(configuration?.hardware.gpu_count ?? ""),
  });
  if (configuration?.model) quoteParams.set("storage_gb", String(configuration.model.included_storage_gib));
  if (configuration?.model?.configuration_id) quoteParams.set("model_configuration_id", configuration.model.configuration_id);
  const lookup = useApi<PricingQuote>(user.can_deploy && available ? `/api/v1/public/pricing/quote?${quoteParams}` : null);
  const candidateQuote = lookup.data;
  const quote = candidateQuote && candidateQuote.template_id === template
    && candidateQuote.offer_id === configuration?.hardware.offer_id
    && candidateQuote.configuration.gpu_count === configuration?.hardware.gpu_count
    && (candidateQuote.model_configuration_id ?? "") === (configuration?.model?.configuration_id ?? "")
    ? candidateQuote : null;
  const automaticName = useAutomaticInstanceName(template, user.can_deploy && Boolean(quote));
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState("");
  const [submissionKey, setSubmissionKey] = useState(newIdempotencyKey);
  const inFlight = useRef(false);

  async function deploy() {
    if (!option || !configuration || !available || !quote || lookup.loading || inFlight.current || !automaticName.reservationToken) return;
    inFlight.current = true;
    setBusy(true);
    setFailure("");
    try {
      const result = await submitQuotedDeployment({
        quote, offerId: configuration.hardware.offer_id, template,
        count: configuration.hardware.gpu_count, model: option.model?.id,
        configuration: configuration.model?.configuration_id, automaticName,
        idempotencyKey: submissionKey,
      });
      navigate(`/dashboard/instances/${result.id}`);
    } catch (error) {
      setFailure(error instanceof ApiError ? error.message : "The request could not be confirmed. Retry to check the same deployment request.");
      if (error instanceof ApiError && error.status === 409) {
        setSubmissionKey(newIdempotencyKey());
        catalog.reload();
        lookup.reload();
      }
    } finally {
      inFlight.current = false;
      setBusy(false);
    }
  }

  const legacyApp = catalog.options.find((item) => item.app.id === query.get("app"));
  const back = option ? optionsUrl(option) : legacyApp ? `/apps?category=${legacyApp.category.id}` : "/apps";
  return <main className="app-page apps-page app-journey">
    <div className="app-page-container apps-review">
      <Link to={back}><ArrowLeft size={16} /> {option ? "Other configurations" : "Browse applications"}</Link>
      <PageHeader title="Review application deployment" description={option && `${option.category.title} · ${interfaceName(option)}`} />
      {catalog.error && <ErrorState title="Applications unavailable" message={catalog.error.message} retry={catalog.reload} />}
      {!catalog.ready && !catalog.error && <LoadingBlock label="Checking GPU availability" />}
      {catalog.ready && (!option || !configuration || !available) && <Card className="apps-empty">
        <h2 aria-live="polite">{option?.status === "not_qualified" ? "Not currently supported." : option ? "Temporarily out of capacity." : "Choose an application configuration"}</h2>
        <p>{option ? "Return to the model to check for another compatible configuration." : "Choose an application and available hardware before reviewing your deployment."}</p>
        <LinkButton to={back}>View options <ArrowRight size={16} /></LinkButton>
      </Card>}
      {option && configuration && available && <Card className="apps-hardware">
        <h2>{optionName(option)}</h2>
        <h3>{hardwareName(configuration)}</h3>
        <HardwareDetails configuration={configuration} quote={quote ?? undefined} />
        {quote && <div className="apps-review-price"><strong>{formatUsd(quote.totals.per_hour_usd, 4)}/hr</strong>
          <p>GPU billing begins when the instance is ready.</p>
          <p>{quote.stopped_totals.per_hour_usd === 0 ? "$0 ongoing charge when stopped under the current workspace retention policy." : `${formatUsd(quote.stopped_totals.per_hour_usd, 6)}/hr when stopped.`}</p>
          {automaticName.name && <p>Instance name · <strong>{automaticName.name}</strong></p>}
        </div>}
        {!user.can_deploy && <p role="status">{user.email_verified ? "Your account needs approval before you can deploy." : "Verify your email before deploying."}</p>}
        {lookup.loading && <LoadingBlock label="Checking the signed deployment quote" />}
        {lookup.error && <ErrorState title="Deployment quote unavailable" message={lookup.error.message} retry={lookup.reload} />}
        {candidateQuote && !quote && <ErrorState title="Deployment quote changed" message="Refresh to review a quote for this configuration." retry={lookup.reload} />}
        {automaticName.error && <ErrorState title="Instance name unavailable" message={automaticName.error} retry={automaticName.retry} />}
        {user.can_deploy && <Button disabled={busy || lookup.loading || !quote?.quote_signature || !automaticName.reservationToken} onClick={() => void deploy()}>
          <Rocket size={16} />{busy ? "Submitting…" : "Deploy application"}
        </Button>}
      </Card>}
      {failure && <p className="form-error" role="alert">{failure}</p>}
    </div>
  </main>;
}
