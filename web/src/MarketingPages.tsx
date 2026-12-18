import { useState } from "react";
import {
  ArrowRight,
  BookOpen,
  CircuitBoard,
  Gauge,
  LockKeyhole,
  RefreshCw,
  ShieldCheck,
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
import { formatBytes, formatUsd } from "./api";
import { useApi } from "./hooks";
import { Link } from "./router";
import { ComputeDie } from "./ComputeDie";
import type {
  Offer,
  OffersResponse,
  PlatformStatus,
  TemplateCatalogResponse,
} from "./types";

const modelName = (name: string) => name.replace("NVIDIA GeForce ", "");
const offerUrl = (offer: Offer, count = 1) =>
  `/deploy?offer=${encodeURIComponent(offer.id)}&count=${count}`;

function Capacity({ offer }: { offer: Offer }) {
  if (offer.deployable && offer.availability === "AVAILABLE")
    return (
      <span className="available">
        <i />
        {offer.available_count} available
      </span>
    );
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
  const offers = inventory.data?.offers ?? [];
  const rates = offers
    .filter((o) => o.deployable)
    .map((o) => o.price.gpu_hour_usd);
  const [selected, select] = useState("");
  const offer =
    offers.find((o) => o.id === selected) ?? offers.find((o) => o.deployable);
  const catalog = useApi<TemplateCatalogResponse>(
    offer
      ? `/api/v1/public/templates?offer_id=${encodeURIComponent(offer.id)}&gpu_count=1`
      : null,
  );
  const [environment, choose] = useState("");
  const templates = catalog.data?.templates.filter((t) => t.compatible) ?? [];
  const template = templates.find((t) => t.id === environment) ?? templates[0];
  return (
    <main>
      <section className="container introduction">
        <div>
          <p className="eyebrow">European GPU cloud</p>
          <h1>
            GPU compute.
            <br />
            <span>On demand.</span>
          </h1>
          <p className="lead">
            Rent dedicated NVIDIA GPUs for AI training and inference. Launch
            PyTorch, CUDA or JupyterLab right in your browser.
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
            Simulated pricing · Invitation only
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
                {formatUsd(o.price.gpu_hour_usd)} <small>/ GPU-h</small>
              </strong>
              <ArrowRight size={16} />
            </Link>
          ))}
        </div>
      </section>
      {offer && (
        <section className="container walkthrough">
          <div>
            <p className="eyebrow">Browser workspace</p>
            <h2>From GPU to notebook</h2>
            <p>
              Preview a single GPU setup. For multi-GPU jobs, choose a
              compatible group on one host in the marketplace.
            </p>
            <p>
              Files on encrypted local SSD survive restarts. Terminating the
              instance deletes them.
            </p>
          </div>
          <div className="preview">
            <label>
              01　Select a GPU
              <select
                value={offer.id}
                onChange={(e) => {
                  select(e.target.value);
                  choose("");
                }}
              >
                {offers
                  .filter((o) => o.deployable)
                  .map((o) => (
                    <option key={o.id} value={o.id}>
                      {modelName(o.model)} · {o.location}
                    </option>
                  ))}
              </select>
            </label>
            {catalog.loading && <LoadingBlock />}
            {catalog.error && (
              <ErrorState
                message={catalog.error.message}
                retry={catalog.reload}
              />
            )}
            {template && (
              <>
                <label>
                  02　Choose an environment
                  <select
                    value={template.id}
                    onChange={(e) => choose(e.target.value)}
                  >
                    {templates.map((t) => (
                      <option key={t.id} value={t.id}>
                        {t.name}
                      </option>
                    ))}
                  </select>
                </label>
                <div>
                  03　After deployment
                  <p>
                    Web Terminal · File Manager
                    {template.name.includes("Jupyter") && " · JupyterLab"}
                  </p>
                </div>
                <LinkButton
                  to={
                    offerUrl(offer) +
                    "&template=" +
                    encodeURIComponent(template.id)
                  }
                >
                  Review setup <ArrowRight size={16} />
                </LinkButton>
              </>
            )}
            {catalog.data && !template && (
              <p>No compatible environment for this selection.</p>
            )}
          </div>
        </section>
      )}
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
  const catalog = useApi<TemplateCatalogResponse>(
    supported
      ? `/api/v1/public/templates?offer_id=${encodeURIComponent(o.id)}&gpu_count=${count}`
      : null,
  );
  const matches =
    catalog.data?.offer_id === o.id && catalog.data.gpu_count === count;
  const compatible = matches
    ? (catalog.data?.templates.filter((t) => t.compatible) ?? [])
    : [];
  const canConfigure = supported && compatible.length > 0;
  if (
    filter &&
    !catalog.loading &&
    !catalog.error &&
    !compatible.some((t) => t.id === filter)
  )
    return null;
  const pkg = o.standard_package;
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
        <small>Max {o.max_gpu_count} on host</small>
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
        <strong>{formatUsd(o.price.gpu_hour_usd)}</strong>
        <small>/ GPU-hour</small>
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

export function GpuMarketplacePage() {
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
  return (
    <main className="page">
      <div className="container">
        <PageHeader
          eyebrow="Compute"
          title="GPU marketplace"
          description="Choose GPUs on one host. Rates are simulated. Deployment requires an invitation and approval."
          actions={
            <Button
              variant="secondary"
              onClick={offers.reload}
              disabled={offers.loading}
            >
              <RefreshCw size={15} /> Refresh
            </Button>
          }
        />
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
            <select {...bind("model")}>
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
            <select {...bind("count")}>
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
            <select {...bind("template")}>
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
            <select {...bind("availability")}>
              <option value="">All states</option>
              <option value="AVAILABLE">Available</option>
              <option value="RESERVED">Reserved</option>
              <option value="OFFLINE">Offline</option>
            </select>
          </label>
          <label>
            Min VRAM (GB)
            <input type="number" min="0" placeholder="Any" {...bind("vram")} />
          </label>
          <label>
            Max $ / GPU-h
            <input
              type="number"
              min="0"
              step=".01"
              placeholder="Any"
              {...bind("price")}
            />
          </label>
          <label>
            Location
            <select {...bind("location")}>
              <option value="">All sites</option>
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
          <ErrorState message={offers.error.message} retry={offers.reload} />
        )}
        {catalog.error && (
          <ErrorState message={catalog.error.message} retry={catalog.reload} />
        )}
        {offers.data && (
          <div className="offer-list">
            <div className="offer-line columns">
              <span>GPU / site</span>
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
            <p className="no-match" role="status">
              No offers match. Try fewer GPUs or reset your filters.
            </p>
          </div>
        )}
        <p className="rate">
          Host capacity varies by environment. Each GPU has separate VRAM.
          Availability is checked again at deployment.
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
          eyebrow="Simulated pricing"
          title="GPU rates"
          description="One hourly rate includes compute and encrypted storage. No real payments are accepted."
          actions={
            <LinkButton to="/gpus">
              Check availability <ArrowRight size={16} />
            </LinkButton>
          }
        />
        {pricing.loading && <LoadingBlock />}
        {pricing.error && (
          <ErrorState message={pricing.error.message} retry={pricing.reload} />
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
                  </strong>
                </div>
              ))}
            </div>
            <Card className="pricing-resources">
              <div>
                <h2>Additional storage</h2>
                <p>
                  Only SSD above your included allowance costs extra. Estimates
                  use a 720-hour month.
                </p>
              </div>
              <strong>
                {formatUsd(
                  pricing.data.standard_package_policy
                    .additional_storage_gib_month_usd,
                  4,
                )}{" "}
                / GiB-month
              </strong>
            </Card>
          </>
        )}
        <Notice tone="info" title="When charges apply">
          Simulated charges start when your instance is ready. Stopping keeps
          the GPU and extra storage reserved at the same rate. Terminate to end
          charges and delete local files.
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
              Stop preserves the container, encrypted storage, and resource
              reservation. The GPU package and extra SSD remain billable while
              stopped. Permanent termination removes the instance container,
              destroys its storage key, deletes the encrypted local volume,
              releases resources, and restores mining on eligible released GPUs.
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
          description="Coresome.ai is building European GPU cloud infrastructure for developers, researchers, startups, creators, and enterprises."
        />
        <div className="prose">
          <p>
            We believe cloud compute should be clear: know which physical GPUs
            you receive, know which host they share, understand exactly which
            resources are reserved, and see when infrastructure is truly ready.
          </p>
          <p>
            Coresome starts with dedicated GPU compute. The long-term platform
            expands into storage, studio workflows, rendering, secure isolated
            compute, AI services, and a distributed GPU marketplace.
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
    "The live marketplace reads the authoritative fleet inventory and shows only healthy, commercially qualified hardware. Separate hosts are never combined into one offer.",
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
    "Why does the UI say test pricing?",
    "Coresome is validating usage metering and pricing behavior. Balances and top-ups are simulated; no real payment is accepted.",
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
  return (
    <main className="page">
      <div className="container narrow">
        <PageHeader
          eyebrow="Support"
          title="Talk to the people building it."
          description="Account approval and support details are issued privately with each approved account."
        />
        <Card className="support-card">
          <ShieldCheck size={28} />
          <h2>Approved-customer support</h2>
          <p>
            There is no public sales phone line. Approved customers receive
            their support contact and incident escalation path with account
            approval.
          </p>
          <p>
            For urgent infrastructure incidents, include the instance ID,
            approximate UTC time, lifecycle action, and visible error message.
            Never send passwords, private SSH keys, or customer data.
          </p>
          <LinkButton to="/dashboard" variant="secondary">
            Open dashboard
          </LinkButton>
        </Card>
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
          <ErrorState message={status.error.message} retry={status.reload} />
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
            The final {isPrivacy ? "privacy policy" : "terms"} for Coresome.ai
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
            and backing file. Account, audit, usage, and simulated billing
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
