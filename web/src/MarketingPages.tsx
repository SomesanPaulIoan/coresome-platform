import { useState, type FormEvent } from "react";
import {
  ArrowRight,
  AppWindow,
  BookOpen,
  CheckCircle2,
  CircuitBoard,
  Cpu,
  FolderOpen,
  Gauge,
  HardDrive,
  LifeBuoy,
  LockKeyhole,
  Mail,
  MapPin,
  RefreshCw,
  Server,
  Send,
  ShieldCheck,
  SquareTerminal,
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  LinkButton,
  LoadingBlock,
  Notice,
  PageHeader,
} from "./components";
import { api, ApiError, apiErrorTitle, formatBytes, formatUsd } from "./api";
import { useApi, useOfferTemplates } from "./hooks";
import { Link } from "./router";
import { ComputeDie } from "./ComputeDie";
import type {
  ApplicationCatalogResponse,
  Offer,
  OffersResponse,
  PlatformStatus,
  TemplateCatalogResponse,
} from "./types";

const modelName = (name: string) => name.replace("NVIDIA GeForce ", "");
const offerUrl = (offer: Offer, count = 1) =>
  `/deploy?offer=${encodeURIComponent(offer.id)}&count=${count}`;

const HOME_FAQS = [
  [
    "Is Coresome publicly available?",
    "Anyone can browse live inventory and documentation. Compute requires an invitation, verified email, and administrator approval.",
  ],
  [
    "What is included in the GPU price?",
    "Each rented GPU includes 8 vCPU, system RAM equal to its nominal VRAM, and 20 GiB of encrypted local SSD. Additional SSD is priced separately.",
  ],
  [
    "Can separate GPUs share one memory pool?",
    "No. Aggregate VRAM is physically distributed across the rented GPUs. Software must support multi-GPU execution, and host topology and template qualifications still apply.",
  ],
  [
    "What happens when I stop an instance?",
    "Stop releases the GPU, CPU, RAM and compute ports while keeping your encrypted files on the original host. GPU rental stops and only the reserved SSD is billed. You can still browse and download files without a GPU. Permanent termination destroys the workspace.",
  ],
  [
    "How do I connect without an SSH key?",
    "Approved customers can use Web Terminal, File Manager, and supported JupyterLab sessions directly from the browser. A personal public SSH key is optional.",
  ],
];

function Capacity({ offer }: { offer: Offer }) {
  if (offer.deployable && offer.availability === "AVAILABLE") {
    return (
      <span className="available" title={offer.availability_reasons?.join(" ")}>
        <i />
        {offer.available_count} available
      </span>
    );
  }
  if (offer.availability === "OFFLINE") return <>Temporarily offline</>;
  return (
    <>
      {offer.reserved_or_rented_count >= offer.hardware_qualified_count &&
      offer.hardware_qualified_count > 0
        ? "Fully reserved"
        : "Unavailable"}
    </>
  );
}

export function LandingPage() {
  const inventory = useApi<OffersResponse>("/api/v1/public/offers");
  const templates = useApi<TemplateCatalogResponse>("/api/v1/public/templates");
  const platform = useApi<PlatformStatus>("/api/v1/public/status");
  const applications = useApi<ApplicationCatalogResponse>("/api/v1/public/apps");
  const offers = inventory.data?.offers ?? [];
  const rates = offers
    .filter((o) => o.deployable)
    .map((o) => o.price.gpu_hour_usd);
  const environments =
    templates.data?.templates.filter(
      (template) =>
        template.qualification === "internal-qualified" &&
        template.browser_mode === "terminal",
    ) ?? [];
  const featuredApps = (
    applications.data?.apps.filter((app) => app.deployable) ?? []
  )
    .sort((left, right) => Number(right.featured) - Number(left.featured))
    .slice(0, 4);
  return (
    <main>
      <section className="container introduction">
        <div>
          <p className="eyebrow">European GPU Cloud</p>
          <h1>
            GPU compute.
            <br />
            <span>On demand.</span>
          </h1>
          <p className="lead">
            Launch ready-to-use AI apps or configure your own dedicated GPU
            environment directly in your browser.
          </p>
          <div className="intro-actions">
            <LinkButton to="/gpus">
              Explore GPUs <ArrowRight size={17} />
            </LinkButton>
            <LinkButton to="/docs" variant="secondary">
              <BookOpen size={16} /> View documentation
            </LinkButton>
          </div>
          <p className="rate">
            {rates.length > 0 && (
              <>
                From <strong>{formatUsd(Math.min(...rates))}/GPU-hour</strong>{" "}
                ·{" "}
              </>
            )}
            Published pricing · Invitation only
          </p>
        </div>
        <ComputeDie />
      </section>
      <section className="inventory">
        <div className="container">
          <div className="section-title">
            <h2>GPU availability</h2>
            <Link to="/gpus">
              Compare GPUs <ArrowRight size={16} />
            </Link>
          </div>
          {inventory.loading && <LoadingBlock />}
          {inventory.error && (
            <ErrorState
              title={apiErrorTitle(inventory.error, "Live capacity unavailable")}
              message={inventory.error.message}
              retry={inventory.reload}
            />
          )}
          {inventory.data && !offers.length && (
            <p>No offers listed right now.</p>
          )}
          {offers.map((o) => (
            <Link
              key={o.id}
              to={o.deployable ? offerUrl(o) : "/gpus"}
              className="stock-row"
            >
              <strong>
                <CircuitBoard size={19} />
                {modelName(o.model)}
              </strong>
              <span>
                {o.vram_per_gpu_gb} GB VRAM{" "}
                <small className="site-mobile">
                  · {o.location.split(" · ").pop()}
                </small>
              </span>
              <span>{o.location}</span>
              <span>
                <Capacity offer={o} />
              </span>
              <strong>
                {o.pricing_mode === "mixed_rates" ? "From " : ""}
                {formatUsd(o.price.gpu_hour_usd)} <small>/ GPU-h</small>
              </strong>
              <ArrowRight size={16} />
            </Link>
          ))}
        </div>
      </section>
      <section className="home-section home-apps-section">
        <div className="container">
          <div className="home-section-head split">
            <div>
              <p className="eyebrow">Coresome Apps</p>
              <h2>Your favorite AI tools. Ready to run.</h2>
            </div>
            <div>
              <p>Choose an application, deploy a GPU, and start creating directly in your browser.</p>
              <Link to="/apps" className="inline-link">Explore all apps <ArrowRight size={14} /></Link>
            </div>
          </div>
          {applications.loading && <LoadingBlock label="Reading qualified apps" />}
          {applications.error && <ErrorState title={apiErrorTitle(applications.error, "Qualified apps unavailable")} message={applications.error.message} retry={applications.reload} />}
          {featuredApps.length > 0 && (
            <div className="home-apps-grid">
              {featuredApps.map((app) => (
                <article key={app.id} className="home-app-card">
                  <div className="home-app-card-head">
                    <span className="icon-tile"><AppWindow size={19} /></span>
                    <Badge tone="green">Qualified</Badge>
                  </div>
                  <h3>{app.name}</h3>
                  <p>{app.summary}</p>
                  {app.models[0] && <small>{app.models[0].name}{app.models[0].license ? ` · ${app.models[0].license}` : ""}</small>}
                  <div className="home-app-card-foot">
                    <strong>{app.starting_hourly_usd !== null ? `${formatUsd(app.starting_hourly_usd, 4)}/h` : "Check price"}</strong>
                    <LinkButton to={`/apps/deploy?app=${encodeURIComponent(app.id)}`} size="sm">Deploy <ArrowRight size={14} /></LinkButton>
                  </div>
                </article>
              ))}
            </div>
          )}
        </div>
      </section>
      <section className="home-section how-section">
        <div className="container">
          <div className="home-section-head">
            <p className="eyebrow">How Coresome works</p>
            <h2>From same-host capacity to a working GPU environment.</h2>
            <p>
              Every reservation is validated against the physical host, GPU
              UUIDs, template qualification, and included resources before the
              scheduler accepts it.
            </p>
          </div>
          <ol className="how-steps">
            <li>
              <span>01</span>
              <div><strong>Choose GPUs on one host</strong><p>Select a live model and quantity that the scheduler can place together. Separate hosts are never combined into one allocation.</p></div>
            </li>
            <li>
              <span>02</span>
              <div><strong>Select a qualified environment</strong><p>Only images validated for that exact host, GPU family, count, driver, and topology remain selectable.</p></div>
            </li>
            <li>
              <span>03</span>
              <div><strong>Review the included package</strong><p>Each rented GPU includes 8 vCPU, RAM equal to its nominal VRAM, and 20 GiB local encrypted SSD. The quote shows any extra storage.</p></div>
            </li>
            <li>
              <span>04</span>
              <div><strong>Connect in the browser</strong><p>After the instance reaches READY, open a ready-to-use app, terminal, File Manager, or a supported JupyterLab workspace.</p></div>
            </li>
          </ol>
        </div>
      </section>

      <section className="home-section environments-section">
        <div className="container">
          <div className="home-section-head split">
            <div>
              <p className="eyebrow">Supported AI environments</p>
              <h2>Versioned environments for GPU-first teams.</h2>
            </div>
            <p>
              For technical workflows that need a terminal, local model
              serving, or their own libraries. Every entry uses the same exact
              qualification records as the deployment wizard.
            </p>
          </div>
          {templates.loading && <LoadingBlock label="Loading environments" />}
          {templates.error && <ErrorState title={apiErrorTitle(templates.error, "Environments unavailable")} message={templates.error.message} retry={templates.reload} />}
          {environments.length > 0 && (
            <div className="environment-grid">
              {environments.map((environment) => (
                <article key={environment.id} className="environment-item">
                  <div className="environment-meta">
                    <Badge tone="blue">{environment.cuda_version ? `CUDA ${environment.cuda_version}` : "Browser tools"}</Badge>
                    <span>v{environment.template_version}</span>
                  </div>
                  <h3>{environment.name}</h3>
                  <p>{environment.description}</p>
                  <div className="environment-capabilities">
                    {environment.capabilities.slice(0, 5).map((capability) => (
                      <span key={capability}>{capability.replaceAll("-", " ")}</span>
                    ))}
                  </div>
                </article>
              ))}
            </div>
          )}
          <p className="rate">
            Internal-qualified environments are available to approved accounts.
            Compatibility depends on the selected host and GPU count.
          </p>
        </div>
      </section>

      <section className="home-section workspace-showcase">
        <div className="container workspace-showcase-grid">
          <div>
            <p className="eyebrow">Browser workspace</p>
            <h2>Work where the GPU runs.</h2>
            <p>
              Open a secure shell, manage the encrypted workspace, inspect live
              monitoring, and use JupyterLab when the selected environment
              supports it. No personal SSH key is required for browser access.
            </p>
            <ul className="workspace-feature-list">
              <li><SquareTerminal size={18} /><span><strong>Web Terminal</strong><small>Real PTY sessions with resize, tabs, and copy controls.</small></span></li>
              <li><FolderOpen size={18} /><span><strong>File Manager</strong><small>Upload, download, rename, and resume transfers inside the workspace quota.</small></span></li>
              <li><ShieldCheck size={18} /><span><strong>Encrypted local SSD</strong><small>Files survive stop/start and are destroyed on permanent termination.</small></span></li>
            </ul>
            <LinkButton to="/docs" variant="secondary">
              Read workspace documentation <ArrowRight size={15} />
            </LinkButton>
          </div>
          <figure className="workspace-proof">
            <img
              src="/workspace-file-manager.webp"
              alt="Coresome File Manager showing folders and a completed upload in an encrypted workspace."
              width="1440"
              height="960"
              loading="lazy"
            />
            <figcaption>
              Actual Coresome File Manager connected to a live test workspace.
              Customer files are never staged on the control-plane VPS.
            </figcaption>
          </figure>
        </div>
      </section>

      <section className="home-section infrastructure-section">
        <div className="container">
          <div className="home-section-head split">
            <div>
              <p className="eyebrow">Infrastructure overview</p>
              <h2>Physical GPUs, measured control.</h2>
            </div>
            <p>
              Infrastructure is operated from{" "}
              {platform.data?.locations.some((location) => location.hosts_total > 0)
                ? platform.data.locations
                    .filter((location) => location.hosts_total > 0)
                    .map((location) => location.name)
                    .join(" and ")
                : "Bistrița and Năsăud, Romania"}
              . Availability is read from live host agents and the authoritative
              scheduler.
            </p>
          </div>
          {platform.loading && <LoadingBlock label="Reading infrastructure status" />}
          {platform.error && <ErrorState title={apiErrorTitle(platform.error, "Platform status unavailable")} message={platform.error.message} retry={platform.reload} />}
          {platform.data && (
            <>
              <div className="infra-metrics">
                <div><Server size={18} /><strong>{platform.data.fleet.hosts_online} / {platform.data.fleet.hosts_total}</strong><span>GPU rigs online</span></div>
                <div><CircuitBoard size={18} /><strong>{platform.data.fleet.gpus_installed}</strong><span>NVIDIA GPUs installed</span></div>
                <div><Gauge size={18} /><strong>{platform.data.fleet.currently_available_gpus}</strong><span>advertised available now</span></div>
                <div><HardDrive size={18} /><strong>{formatBytes(platform.data.fleet.physical_storage_available_bytes)}</strong><span>free local SSD capacity</span></div>
              </div>
              <div className="infra-notes">
                {platform.data.locations
                  .filter((location) => location.hosts_total > 0)
                  .map((location) => (
                    <span key={location.id}>
                      <MapPin size={15} /> {location.name}:{" "}
                      {location.hosts_online}/{location.hosts_total} hosts ·{" "}
                      {location.currently_available_gpus} GPUs available
                    </span>
                  ))}
                <span><CheckCircle2 size={15} /> {platform.data.fleet.hardware_qualified_gpus} hardware-qualified GPUs</span>
                <span><CheckCircle2 size={15} /> One independent miner per unallocated GPU</span>
                <span><CheckCircle2 size={15} /> Atomic GPU, CPU, RAM, storage, and port reservations</span>
              </div>
              <p className="infra-checked">Checked {platform.data.checked_at} · Invitation-only compute · Published pricing</p>
            </>
          )}
        </div>
      </section>

      <section className="home-section home-faq-section">
        <div className="container home-faq-layout">
          <div>
            <p className="eyebrow">FAQ</p>
            <h2>Clear answers before you deploy.</h2>
            <p>More detail is available in the <Link to="/faq" className="inline-link">full FAQ</Link> and <Link to="/docs" className="inline-link">documentation</Link>.</p>
          </div>
          <div className="faq-list">
            {HOME_FAQS.map(([question, answer]) => (
              <details key={question}>
                <summary>{question}<span>+</span></summary>
                <p>{answer}</p>
              </details>
            ))}
          </div>
        </div>
      </section>

      <section className="home-final-cta">
        <div className="container home-final-cta-inner">
          <div>
            <p className="eyebrow">GPU compute. On demand.</p>
            <h2>Explore the live fleet or continue to your console.</h2>
          </div>
          <div className="intro-actions">
            <LinkButton to="/gpus">Compare GPUs <ArrowRight size={16} /></LinkButton>
            <LinkButton to="/login" variant="secondary">Sign in</LinkButton>
          </div>
        </div>
      </section>
    </main>
  );
}

const defaults = {
  model: "",
  location: "",
  count: "1",
  vram: "",
  price: "",
  availability: "",
  template: "",
  sort: "recommended",
};

function MarketplaceRow({
  offer: o,
  count,
  filter,
}: {
  offer: Offer;
  count: number;
  filter: string;
}) {
  const supported = o.deployable && o.supported_gpu_counts.includes(count);
  const catalog = useOfferTemplates(supported ? o.id : undefined, count);
  const compatible = catalog.data?.templates.filter((t) => t.compatible) ?? [];
  const canConfigure = supported && compatible.length > 0;
  if (
    filter &&
    !catalog.loading &&
    !catalog.error &&
    !compatible.some((t) => t.id === filter)
  )
    return null;
  const pkg = o.standard_package;
  const selectedTemplate = filter
    ? compatible.find((template) => template.id === filter)
    : undefined;
  const maxCompatible = filter
    ? selectedTemplate?.max_compatible_gpu_count
    : Math.max(
        0,
        ...compatible.map((template) => template.max_compatible_gpu_count ?? 0),
      );
  const capacityReasons = o.availability_reasons ?? [];
  return (
    <article className="offer-line">
      <div>
        <h2>{modelName(o.model)}</h2>
        <small>{o.location}</small>
      </div>
      <div>
        {o.vram_per_gpu_gb} GB<small>VRAM / GPU</small>
      </div>
      <div>
        <Capacity offer={o} />
        <small>
          Up to {o.max_gpu_count} on host
          {filter && maxCompatible
            ? ` · ${selectedTemplate?.name ?? "environment"} up to ${maxCompatible}`
            : maxCompatible
              ? ` · compatible up to ${maxCompatible}`
              : ""}
        </small>
        {(o.capacity_shortfall ?? 0) > 0 && (
          <small className="offer-limit" title={capacityReasons.join(" ")}>
            {o.capacity_shortfall} qualified not advertised ·{" "}
            {pkg.vcpus_per_gpu} vCPU / {pkg.ram_gib_per_gpu} GiB RAM package
            limit
          </small>
        )}
        {(o.availability_details?.internal_only ?? 0) > 0 && (
          <small className="offer-limit">
            {o.availability_details?.internal_only} internal-only excluded
          </small>
        )}
      </div>
      <div>
        {pkg.vcpus_per_gpu} vCPU · {pkg.ram_gib_per_gpu} GiB RAM
        <small>{pkg.included_storage_gib_per_gpu} GiB SSD / GPU</small>
      </div>
      <div className="compatibility">
        {catalog.loading ? (
          "Checking…"
        ) : catalog.error ? (
          <Button variant="quiet" size="sm" onClick={catalog.reload}>
            Retry compatibility
          </Button>
        ) : canConfigure ? (
          compatible.map((t) => t.name).join(" · ")
        ) : supported || o.deployable ? (
          "Unsupported quantity"
        ) : (
          "Unavailable"
        )}
      </div>
      <div>
        <strong>
          {o.pricing_mode === "mixed_rates" ? "From " : ""}
          {formatUsd(o.price.gpu_hour_usd)}
        </strong>
        <small>
          {o.pricing_mode === "mixed_rates"
            ? "/ GPU-hour · exact rate by allocated model"
            : "/ GPU-hour"}
        </small>
      </div>
      {canConfigure ? (
        <LinkButton
          size="sm"
          variant="secondary"
          to={
            offerUrl(o, count) +
            (filter ? "&template=" + encodeURIComponent(filter) : "")
          }
        >
          Configure <ArrowRight size={14} />
        </LinkButton>
      ) : (
        <Button size="sm" variant="quiet" disabled>
          Configure
        </Button>
      )}
    </article>
  );
}

export function GpuCloudPage() {
  const [expanded, setExpanded] = useState(false);
  const [params, set] = useState(defaults);
  const offers = useApi<OffersResponse>(
    "/api/v1/public/offers?sort=" + params.sort,
  );
  const catalog = useApi<TemplateCatalogResponse>("/api/v1/public/templates");
  const rows = offers.data?.offers ?? [];
  const bind = (key: keyof typeof defaults) => ({
    value: params[key],
    onChange: (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
      set({ ...params, [key]: e.target.value }),
  });
  const filtered = rows.filter(
    (o) =>
      (!params.model || o.model === params.model) &&
      (!params.location || o.location === params.location) &&
      (!params.price || o.price.gpu_hour_usd <= Number(params.price)) &&
      (!params.vram || o.vram_per_gpu_gb >= Number(params.vram)) &&
      (!params.availability || o.availability === params.availability),
  );
  const storageRate = rows[0]?.price.additional_storage_rates;
  return (
    <main className="page">
      <div className="container">
        <PageHeader
          eyebrow="Compute"
          title="GPU Cloud"
          description="Owned Coresome GPU capacity, with live same-host packages, compatible environments, and published GPU-hour rates."
          actions={
            <Button
              variant="secondary"
              onClick={() => {
                offers.reload();
                catalog.reload();
              }}
              disabled={offers.loading || catalog.loading}
            >
              <RefreshCw size={15} /> Refresh
            </Button>
          }
        />
        <Notice tone="info" title="Standard package included in every GPU rate">
          Each rented GPU includes 8 vCPU, system RAM equal to its nominal VRAM,
          and 20 GiB local encrypted SSD. Combine GPUs only on one qualified
          host; aggregate VRAM remains physically distributed.
          {storageRate && (
            <>
              {" "}Extra SSD is {formatUsd(storageRate.per_gib_month_usd, 4)} per
              GiB-month ({formatUsd(storageRate.per_gib_hour_usd, 8)}/GiB-hour).
            </>
          )}
        </Notice>
        <button
          type="button"
          aria-expanded={expanded}
          className="filter-toggle button button-secondary button-sm"
          onClick={() => setExpanded(!expanded)}
        >
          {expanded ? "Hide filters" : "Show filters"} · {params.count} GPU
          {params.count === "1" ? "" : "s"}
        </button>
        <div className={expanded ? "filters expanded" : "filters"}>
          <label>
            GPU model
            <select aria-label="GPU model" {...bind("model")}>
              <option value="">All models</option>
              {offers.data?.filters.models.map((m) => (
                <option key={m} value={m}>
                  {modelName(m)}
                </option>
              ))}
            </select>
          </label>
          <label>
            GPUs per host
            <select aria-label="GPUs per host" {...bind("count")}>
              {Array.from(
                {
                  length: Math.max(
                    1,
                    ...rows.map((o) => o.max_gpu_count),
                    Number(params.count),
                  ),
                },
                (_, i) => (
                  <option key={i}>{i + 1}</option>
                ),
              )}
            </select>
          </label>
          <label>
            Environment
            <select aria-label="Environment" {...bind("template")}>
              <option value="">All templates</option>
              {catalog.data?.templates
                .filter((t) => t.qualification === "internal-qualified")
                .map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
            </select>
          </label>
          <label>
            Availability
            <select aria-label="Availability" {...bind("availability")}>
              <option value="">All states</option>
              <option value="AVAILABLE">Available</option>
              <option value="RESERVED">Reserved</option>
              <option value="OFFLINE">Offline</option>
            </select>
          </label>
          <label>
            Min VRAM (GB)
            <input aria-label="Min VRAM (GB)" type="number" min="0" placeholder="Any" {...bind("vram")} />
          </label>
          <label>
            Max $ / GPU-h
            <input
              aria-label="Max $ / GPU-h"
              type="number"
              min="0"
              step=".01"
              placeholder="Any"
              {...bind("price")}
            />
          </label>
          <label>
            Location
            <select aria-label="Location" {...bind("location")}>
              <option value="">All locations</option>
              {offers.data?.filters.locations.map((m) => (
                <option key={m}>{m}</option>
              ))}
            </select>
          </label>
        </div>
        <div className="sort-bar">
          <Button size="sm" variant="quiet" onClick={() => set(defaults)}>
            Reset filters
          </Button>
          <select aria-label="Sort offers" {...bind("sort")}>
            <option value="recommended">Recommended</option>
            <option value="price">Lowest price</option>
            <option value="vram">Most VRAM</option>
            <option value="capacity">Most available</option>
          </select>
        </div>
        {offers.loading && <LoadingBlock />}
        {offers.error && (
          <ErrorState
            title={apiErrorTitle(offers.error, "GPU Cloud unavailable")}
            message={offers.error.message}
            retry={offers.reload}
          />
        )}
        {catalog.error && (
          <ErrorState
            title={apiErrorTitle(catalog.error, "Environment catalog unavailable")}
            message={catalog.error.message}
            retry={catalog.reload}
          />
        )}
        {offers.data && (
          <>
            <div className="marketplace-summary" role="status">
              <span>
                <strong>{filtered.length}</strong> matching offer
                {filtered.length === 1 ? "" : "s"} ·{" "}
                <strong>{offers.data.fleet.available_gpu_count}</strong>{" "}
                available ·{" "}
                <strong>{offers.data.fleet.qualified_gpu_count}</strong>{" "}
                commercially qualified fleet-wide
              </span>
              <small>Checked {offers.data.generated_at}</small>
            </div>
            <div className="offer-list">
            <div className="offer-line columns">
              <span>GPU / location</span>
              <span>Memory</span>
              <span>Capacity</span>
              <span>Included per GPU</span>
              <span>Compatible with {params.count}×</span>
              <span>Rate</span>
            </div>
            {filtered.map((o) => (
              <MarketplaceRow
                key={o.id + "-" + offers.data?.generated_at}
                offer={o}
                count={Number(params.count)}
                filter={params.template}
              />
            ))}
            {filtered.length === 0 && (
              <p className="no-match" role="status">
                {rows.length === 0
                  ? "No GPU offers are currently published. The fleet may be temporarily offline or under maintenance."
                  : "No offers match. Try fewer GPUs or reset your filters."}
              </p>
            )}
            </div>
          </>
        )}
        <p className="rate">
          Availability reflects qualification, active reservations, and the
          host capacity needed to guarantee every standard package. Each GPU
          has separate VRAM and compatible multi-GPU software is required. The
          scheduler validates inventory again at deployment.
        </p>
      </div>
    </main>
  );
}

export function PricingPage() {
  const pricing = useApi<{
    test_pricing: true;
    notice: string;
    models: Array<{
      model: string;
      pricing_version: number;
      gpu_hour_usd: number;
      additional_storage_gib_month_usd: number;
      additional_storage_rates: {
        per_gib_month_usd: number;
        per_gib_hour_usd: number;
      };
      standard_package: {
        vcpus_per_gpu: number;
        ram_ratio_to_nominal_vram: number;
        included_storage_gib_per_gpu: number;
      };
    }>;
    standard_package_policy: {
      vcpus_per_gpu: number;
      ram_ratio_to_nominal_vram: number;
      included_storage_gib_per_gpu: number;
      additional_storage_gib_month_usd: number;
      policy_version: number;
    };
  }>("/api/v1/public/pricing");
  return (
    <main className="page">
      <div className="container">
        <PageHeader
          eyebrow="Published pricing"
          title="GPU rates"
          description="One hourly running rate includes GPU compute, CPU, RAM and 20 GiB encrypted SSD per GPU. Stopping releases compute and bills only the reserved SSD. Purchasing credits requires an approved account and the launch checkout controls."
          actions={
            <LinkButton to="/gpus">
              Check availability <ArrowRight size={16} />
            </LinkButton>
          }
        />
        {pricing.loading && <LoadingBlock />}
        {pricing.error && (
          <ErrorState title={apiErrorTitle(pricing.error, "Pricing unavailable")} message={pricing.error.message} retry={pricing.reload} />
        )}
        {pricing.data && (
          <>
            <div className="rates-list">
              {pricing.data.models.map((m) => (
                <div key={m.model}>
                  <strong>{modelName(m.model)}</strong>
                  <span>
                    {m.standard_package.vcpus_per_gpu} vCPU ·{" "}
                    {m.standard_package.ram_ratio_to_nominal_vram}× VRAM in
                    system RAM ·{" "}
                    {m.standard_package.included_storage_gib_per_gpu} GiB SSD
                  </span>
                  <strong>
                    {formatUsd(m.gpu_hour_usd)} <small>/ GPU-hour</small>
                    <small>{formatUsd(m.gpu_hour_usd * 24, 2)} / day · {formatUsd(m.gpu_hour_usd * 720, 2)} / 30 days</small>
                  </strong>
                </div>
              ))}
            </div>
            <Card className="pricing-resources">
              <div>
                <h2>Additional storage</h2>
                <p>
                  While running, only SSD above your included allowance costs
                  extra. While stopped, the entire reserved SSD, including the
                  included amount, is billed at the same GiB-month rate.
                </p>
              </div>
              <div className="pricing-storage-rate">
                <strong>
                  {formatUsd(
                    pricing.data.standard_package_policy
                      .additional_storage_gib_month_usd,
                    4,
                  )}{" "}
                  / GiB-month
                </strong>
                {pricing.data.models[0]?.additional_storage_rates && (
                  <small>
                    {formatUsd(
                      pricing.data.models[0].additional_storage_rates
                        .per_gib_hour_usd,
                      8,
                    )}{" "}
                    / GiB-hour · prorated over 720 hours
                  </small>
                )}
              </div>
            </Card>
            <Card className="pricing-resources">
              <div>
                <h2>Stopped storage examples</h2>
                <p>
                  GPU, CPU, RAM and compute ports are released. The encrypted
                  files remain manageable without a GPU on the original host.
                </p>
              </div>
              <div className="pricing-storage-rate">
                <strong>20 GiB · $0.60 / 30 days</strong>
                <small>40 GiB · $1.20 · 100 GiB · $3.00 · 200 GiB · $6.00 · 500 GiB · $15.00</small>
              </div>
            </Card>
          </>
        )}
        <Notice tone="info" title="When charges apply">
          Published usage charges start when your instance is ready. Stop confirms
          workload shutdown, releases compute, restores eligible GPUs to
          mining, and bills only the entire reserved SSD. Start revalidates
          compatible GPUs on the storage host. Permanent Terminate destroys the
          encrypted files and ends storage billing.
        </Notice>
      </div>
    </main>
  );
}

export function DocsPage() {
  return (
    <main className="page">
      <div className="container docs-layout">
        <aside className="docs-nav">
          <strong>Documentation</strong>
          <a href="#quickstart">Quickstart</a>
          <a href="#lifecycle">Lifecycle</a>
          <a href="#ssh">SSH & files</a>
          <a href="#storage">Storage</a>
          <a href="#limits">Limits</a>
          <a href="#security">Security</a>
        </aside>
        <article className="docs-content">
          <PageHeader
            eyebrow="Documentation"
            title="Coresome GPU Compute"
            description="Essential guidance for approved customers using the public Coresome website."
          />
          <Notice tone="warning" title="Approved compute access">
            The website is public, but compute deployment remains
            invitation-only and subject to administrator approval. Shared-host
            isolation, sanitization, and independent security review remain
            launch gates.
          </Notice>
          <section id="quickstart">
            <h2>Quickstart</h2>
            <ol className="docs-steps">
              <li>
                Sign in with an approved account; no personal SSH key is
                required.
              </li>
              <li>
                Browse a live GPU offer and select a supported same-host
                quantity.
              </li>
              <li>
                Pick a compatible environment. Review included CPU and RAM, then
                choose SSD capacity.
              </li>
              <li>
                Review the hourly estimate and deploy. The existing scheduler
                owns the reservation.
              </li>
              <li>
                Use Terminal, File Manager, or JupyterLab after the state
                becomes READY.
              </li>
            </ol>
          </section>
          <section id="lifecycle">
            <h2>Instance lifecycle</h2>
            <p>
              Deploy moves through real backend states: provisioning, running,
              stopping, stopped, starting, and permanently terminated. Progress
              reflects authoritative scheduler and host-agent events; there are
              no artificial timers.
            </p>
            <p>
              Stop confirms workload shutdown, releases the GPU, CPU, RAM and
              compute port, restores eligible GPUs to mining, and keeps the
              encrypted files on the same rig. GPU rental stops; the full
              reserved SSD is billed at the storage-only rate and remains
              accessible through a minimal GPU-less File Manager. Starting
              revalidates compatible GPUs on that rig. Permanent termination
              destroys the storage key and encrypted local volume.
            </p>
          </section>
          <section id="ssh">
            <h2>Browser workspace and SSH</h2>
            <p>
              Approved customers use a real PTY Web Terminal, graphical File
              Manager, and isolated JupyterLab from the public website without
              client-side Tailscale.
            </p>
            <p>
              Conventional customer SSH terminates inside the assigned workload
              container, never at host administrative SSH. Its current private
              Tailscale path is retained for infrastructure administration and
              rollback; a public SSH gateway has not yet been qualified.
            </p>
            <pre>
              <code>{`ssh -p <port> -i <private-key-file> root@<private-host>
scp -P <port> -i <private-key-file> model.py root@<private-host>:/workspace/
sftp -P <port> -i <private-key-file> root@<private-host>`}</code>
            </pre>
          </section>
          <section id="storage">
            <h2>Local encrypted storage</h2>
            <p>
              Each instance receives a preallocated LUKS2 volume on the same
              physical host as its GPUs. The filesystem is a hard quota mounted
              at
              <code>/workspace</code>. The container root is read-only.
            </p>
            <p>
              Storage is ephemeral. It survives normal stop/start and temporary
              container restarts, and is permanently destroyed on termination.
              There is no NAS or persistent cloud storage at this stage.
            </p>
          </section>
          <section id="limits">
            <h2>Resource limits</h2>
            <p>
              Configuration limits are read from the scheduler snapshot for the
              selected offer and GPU count. CPU, memory, and storage use
              GPU-proportional fair-share bounds. If capacity changes before
              deployment, the backend rejects the stale request and asks you to
              refresh.
            </p>
          </section>
          <section id="security">
            <h2>Security boundaries</h2>
            <p>
              Native Docker provides device cgroup isolation, exact CDI GPU
              UUIDs, read-only roots, least privilege, seccomp, AppArmor,
              resource limits, tenant egress controls, and per-instance
              encrypted volumes. It still shares the host kernel and NVIDIA
              driver and is not a public hostile-tenant boundary.
            </p>
          </section>
        </article>
      </div>
    </main>
  );
}

export function AboutPage() {
  return (
    <main className="page">
      <div className="container narrow">
        <PageHeader
          eyebrow="About Coresome"
          title="Serious infrastructure for ambitious compute."
          description="Coresome is building European GPU Cloud infrastructure for developers, researchers, startups, creators, and enterprises."
        />
        <div className="prose">
          <p>
            We believe cloud compute should be clear: know which physical GPUs
            you receive, know which host they share, understand exactly which
            resources are reserved, and see when infrastructure is truly ready.
          </p>
          <p>
            Coresome operates its own GPU cloud, starting with dedicated GPU
            compute in Bistrița and Năsăud, Romania. Customers work with
            Coresome-owned infrastructure rather than a third-party hardware
            marketplace.
          </p>
          <blockquote>Power something awesome.</blockquote>
        </div>
        <div className="values-grid">
          <Card>
            <ShieldCheck />
            <h3>Evidence over claims</h3>
            <p>
              Capabilities are exposed only after measured qualification. Known
              blockers remain visible.
            </p>
          </Card>
          <Card>
            <Gauge />
            <h3>Operational precision</h3>
            <p>
              Stable GPU UUIDs, atomic reservations, explicit limits, and
              auditable lifecycle operations.
            </p>
          </Card>
          <Card>
            <LockKeyhole />
            <h3>Security by architecture</h3>
            <p>
              Approved customers use the public browser workspace.
              Infrastructure administration stays private.
            </p>
          </Card>
        </div>
      </div>
    </main>
  );
}

const FAQS = [
  [
    "Is Coresome publicly available?",
    "Anyone can browse GPU offers. Compute requires an invitation, verified email and approval. General commercial access remains closed.",
  ],
  [
    "Which GPUs are offered?",
    "GPU Cloud reads Coresome's authoritative fleet inventory and shows only healthy, commercially qualified owned hardware. Separate hosts are never combined into one offer.",
  ],
  [
    "Can I choose multiple GPUs?",
    "Yes, when a single physical host has the requested qualified GPUs and the selected container template has passed multi-GPU qualification.",
  ],
  [
    "Does stopping or restarting preserve my data?",
    "Normal stop/start and temporary container restarts preserve the encrypted local workspace. Permanent termination destroys it.",
  ],
  [
    "Where is my data stored?",
    "On local encrypted NVMe/SSD attached to the same physical host as your GPUs. There is no centralized NAS in this phase.",
  ],
  [
    "Can I purchase credits now?",
    "Published rates are shown publicly, while checkout and invoicing stay behind separate approval and fiscal controls. Approved accounts can purchase only when the production checkout is active.",
  ],
  [
    "Can I use my own image?",
    "Not yet. Custom image ingestion remains disabled until a safe pull, scan, sign, SBOM, and qualification pipeline exists.",
  ],
];

export function FaqPage() {
  return (
    <main className="page">
      <div className="container narrow">
        <PageHeader eyebrow="FAQ" title="Questions, answered plainly." />
        <div className="faq-list">
          {FAQS.map(([question, answer]) => (
            <details key={question}>
              <summary>
                {question}
                <span>+</span>
              </summary>
              <p>{answer}</p>
            </details>
          ))}
        </div>
      </div>
    </main>
  );
}

export function ContactPage() {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [company, setCompany] = useState("");
  const [subject, setSubject] = useState("");
  const [message, setMessage] = useState("");
  const [privacyAcknowledged, setPrivacyAcknowledged] = useState(false);
  const [website, setWebsite] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [reference, setReference] = useState("");

  async function submitEnquiry(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setReference("");
    try {
      const result = await api<{ accepted: boolean; reference?: string }>(
        "/api/v1/public/contact",
        {
          method: "POST",
          body: {
            name,
            email,
            company,
            subject,
            message,
            privacy_acknowledged: privacyAcknowledged,
            website,
          },
        },
      );
      setReference(result.reference ?? "");
      setName("");
      setEmail("");
      setCompany("");
      setSubject("");
      setMessage("");
      setPrivacyAcknowledged(false);
      setWebsite("");
    } catch (caught) {
      setError(
        caught instanceof ApiError
          ? caught.message
          : "Your enquiry could not be sent. Try again shortly.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="page">
      <div className="container narrow">
        <PageHeader
          eyebrow="Support"
          title="Get help with your account or compute."
          description="Authenticated customers use the support ticket system in the Coresome console. Prospective customers need an invitation before registration."
        />
        <div className="public-support-grid">
          <Card className="support-card">
            <LifeBuoy size={26} />
            <h2>Existing customers</h2>
            <p>
              Sign in, open <strong>Support</strong> in the workspace, and
              create a ticket. You can associate an instance you own, keep a
              conversation history, and see unread replies in the console
              notification bell.
            </p>
            <p>
              Include the instance name or ID, approximate UTC time, the
              lifecycle action, and the visible error. Never include passwords,
              access tokens, private SSH keys, or unrelated customer data.
            </p>
            <p>
              Approved customers can also email{" "}
              <a href="mailto:support@coresome.eu">support@coresome.eu</a>. A
              reply creates or continues the same workspace support thread.
            </p>
            <LinkButton to="/login">
              Sign in to support <ArrowRight size={15} />
            </LinkButton>
          </Card>
          <Card className="support-card">
            <ShieldCheck size={26} />
            <h2>Prospective customers</h2>
            <p>
              Coresome compute and customer accounts remain invitation-only.
              Registration requires an invitation issued by an existing
              Coresome account operator, followed by email verification and
              explicit account approval.
            </p>
            <p>
              Commercial and partnership enquiries can be sent securely to{" "}
              <a href="mailto:contact@coresome.eu">contact@coresome.eu</a> or
              through the form below. Never send credentials or private keys.
            </p>
            <LinkButton to="/register" variant="secondary">
              Use an invitation
            </LinkButton>
          </Card>
        </div>
        <Card className="contact-enquiry-card">
          <div className="card-heading">
            <div>
              <h2><Mail size={18} /> Contact Coresome</h2>
              <p>
                Send a commercial, partnership or pre-sales enquiry. The
                message is delivered privately to the Coresome administration
                inbox.
              </p>
            </div>
          </div>
          {reference && (
            <Notice tone="success" title="Enquiry received">
              Thank you. The Coresome team will reply to the email address you
              provided.{reference ? ` Reference: ${reference}.` : ""}
            </Notice>
          )}
          {error && (
            <Notice tone="danger" title="Enquiry not sent">
              {error}
            </Notice>
          )}
          <form className="contact-form-grid" onSubmit={(event) => void submitEnquiry(event)}>
            <label className="contact-honeypot" aria-hidden="true">
              Website
              <input
                tabIndex={-1}
                autoComplete="off"
                value={website}
                onChange={(event) => setWebsite(event.target.value)}
              />
            </label>
            <label>
              Full name
              <input
                required
                minLength={2}
                maxLength={120}
                autoComplete="name"
                value={name}
                onChange={(event) => setName(event.target.value)}
              />
            </label>
            <label>
              Work email
              <input
                required
                type="email"
                maxLength={254}
                autoComplete="email"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
              />
            </label>
            <label>
              Company <span className="muted">(optional)</span>
              <input
                maxLength={160}
                autoComplete="organization"
                value={company}
                onChange={(event) => setCompany(event.target.value)}
              />
            </label>
            <label>
              Subject
              <input
                required
                minLength={4}
                maxLength={180}
                value={subject}
                onChange={(event) => setSubject(event.target.value)}
              />
            </label>
            <label className="contact-form-wide">
              Message
              <textarea
                required
                minLength={20}
                maxLength={5000}
                rows={7}
                value={message}
                onChange={(event) => setMessage(event.target.value)}
                placeholder="Tell us about your GPU workload, timing and requirements."
              />
            </label>
            <label className="check-field contact-form-wide">
              <input
                type="checkbox"
                checked={privacyAcknowledged}
                onChange={(event) => setPrivacyAcknowledged(event.target.checked)}
              />
              <span>
                I acknowledge the Coresome{" "}
                <Link to="/privacy">Privacy Policy</Link> and consent to being
                contacted about this enquiry.
              </span>
            </label>
            <div className="contact-form-wide contact-form-actions">
              <Button
                type="submit"
                disabled={
                  busy ||
                  name.trim().length < 2 ||
                  !email.trim() ||
                  subject.trim().length < 4 ||
                  message.trim().length < 20 ||
                  !privacyAcknowledged
                }
              >
                <Send size={15} /> {busy ? "Sending…" : "Send enquiry"}
              </Button>
              <span className="muted">
                We reply from contact@coresome.eu. Never include passwords or
                private keys.
              </span>
            </div>
          </form>
        </Card>
        <Notice tone="info" title="No public SSH or administrative support channel">
          Host SSH, the control plane, and administrative APIs remain private.
          Customer tickets are authenticated by account and can only be read by
          the owning customer or an authorized Coresome administrator.
        </Notice>
      </div>
    </main>
  );
}

export function StatusPage() {
  const status = useApi<PlatformStatus>("/api/v1/public/status");
  return (
    <main className="page">
      <div className="container">
        <PageHeader
          eyebrow="Service status"
          title="Live platform health."
          description="Status is derived from the active controller and current host-agent inventory."
        />
        {status.loading && <LoadingBlock />}
        {status.error && (
          <ErrorState title={apiErrorTitle(status.error, "Platform status unavailable")} message={status.error.message} retry={status.reload} />
        )}
        {status.data && (
          <>
            <Notice
              tone={status.data.services.control_plane ? "success" : "danger"}
              title={
                status.data.services.control_plane
                  ? "Core infrastructure is responding"
                  : "Infrastructure status is degraded"
              }
            >
              Checked {status.data.checked_at}. The public website is available;
              general commercial and hostile-multi-tenant launch remains gated
              by the documented controls.
            </Notice>
            {status.data.fleet.standard_package_capacity_shortfall > 0 && (
              <Notice
                tone="warning"
                title="Standard-package capacity reservation"
              >
                {status.data.fleet.hardware_qualified_gpus} GPUs are
                hardware-qualified, while{" "}
                {status.data.fleet.standard_package_rentable_gpus} concurrent
                standard GPU packages can currently be guaranteed after
                infrastructure reserves.{" "}
                {status.data.fleet.standard_package_capacity_shortfall} GPUs
                remain unadvertised until host CPU or memory capacity is
                expanded.
              </Notice>
            )}
            <div className="status-grid">
              <StatusItem
                name="Scheduler and control plane"
                ok={status.data.services.control_plane}
                detail="Single authoritative loopback controller"
              />
              <StatusItem
                name="GPU host agents"
                ok={
                  status.data.services.gpu_agents.online ===
                  status.data.services.gpu_agents.total
                }
                detail={`${status.data.services.gpu_agents.online} of ${status.data.services.gpu_agents.total} online`}
              />
              <StatusItem
                name="Customer API"
                ok={status.data.services.customer_api}
                detail="Public HTTPS via the isolated ingress"
              />
            </div>
            <Card className="status-capacity">
              <h2>Current capacity</h2>
              <div className="status-numbers">
                <div>
                  <strong>
                    {status.data.fleet.standard_package_rentable_gpus}
                  </strong>
                  <span>standard-package rentable</span>
                </div>
                <div>
                  <strong>{status.data.fleet.currently_available_gpus}</strong>
                  <span>currently available</span>
                </div>
                <div>
                  <strong>{status.data.fleet.reserved_or_rented_gpus}</strong>
                  <span>reserved or rented</span>
                </div>
                <div>
                  <strong>{status.data.fleet.internal_only_gpus}</strong>
                  <span>internal-only</span>
                </div>
              </div>
            </Card>
          </>
        )}
      </div>
    </main>
  );
}

function StatusItem({
  name,
  ok,
  detail,
}: {
  name: string;
  ok: boolean;
  detail: string;
}) {
  return (
    <Card className="status-item">
      <span className={ok ? "status-orb ok" : "status-orb"} />
      <div>
        <h3>{name}</h3>
        <p>{detail}</p>
      </div>
      <Badge tone={ok ? "green" : "red"}>
        {ok ? "Operational" : "Degraded"}
      </Badge>
    </Card>
  );
}

function LegalPage({ type }: { type: "privacy" | "terms" }) {
  const isPrivacy = type === "privacy";
  return (
    <main className="page">
      <div className="container narrow">
        <Notice tone="warning" title="Draft placeholder — pending legal review">
          This page is not a final legal policy. It must be reviewed and
          approved before public launch or real commercial billing.
        </Notice>
        <PageHeader
          eyebrow="Legal placeholder"
          title={isPrivacy ? "Privacy policy" : "Terms of service"}
        />
        <div className="prose">
          <h2>Status</h2>
          <p>
            The final {isPrivacy ? "privacy policy" : "terms"} for Coresome
            is pending legal review. This placeholder records the intended scope
            and does not create binding public-service terms.
          </p>
          <h2>Current service boundary</h2>
          <p>
            The Coresome website and approved-customer browser workspace are
            publicly reachable over trusted HTTPS. Registration and compute
            access remain invitation-only and subject to administrator approval.
            No real payments are accepted, and no security certification or
            hardware-sanitization claim is made beyond documented measured
            controls.
          </p>
          <h2>Data handling</h2>
          <p>
            Customer workload storage is local, encrypted, and ephemeral during
            this phase. Permanent termination destroys the encrypted volume key
            and backing file. Account, audit, usage, and service-credit billing
            records remain in the isolated commercial database for operational
            review.
          </p>
        </div>
      </div>
    </main>
  );
}

export function PrivacyPage() {
  return <LegalPage type="privacy" />;
}

export function TermsPage() {
  return <LegalPage type="terms" />;
}

export function NotFoundPage() {
  return (
    <main className="page">
      <div className="container narrow state-block">
        <strong className="error-code">404</strong>
        <h1>Page not found</h1>
        <p>The route does not exist or is no longer available.</p>
        <LinkButton to="/">Return home</LinkButton>
      </div>
    </main>
  );
}
