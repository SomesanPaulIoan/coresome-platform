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
import { api, ApiError, apiErrorTitle, formatDate, formatBytes, formatUsd } from "./api";

import { useApi, useOfferTemplates } from "./hooks";
import { Link } from "./router";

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

const studies = [
  { title: "FLUX.2 Klein 4B", kind: "Image generation", image: "flux-klein-observatory", alt: "An alpine observatory at sunset", path: "image/comfyui-image-flux2-klein-4b" },
  { title: "Wan 2.2 TI2V 5B", kind: "Video frame", image: "wan-tram-frame", alt: "A tram reflected on rain-soaked cobbles", path: "video/comfyui-video-wan22-ti2v-5b" },
  { title: "Qwen Image 2512", kind: "Image generation", image: "qwen-2512-blue-hour", alt: "A cobalt perfume bottle in a studio", path: "image/comfyui-image-qwen-image-2512-fp8" },
];

export function LandingPage() {
  const inventory = useApi<OffersResponse>("/api/v1/public/offers");
  const offers = inventory.data?.offers ?? [];
  const rates = offers.filter(o => o.deployable).map(o => o.price.gpu_hour_usd);
  const [index, setIndex] = useState(0);
  const study = studies[index];
  return (
    <main className="front">
      <section className="container front-hero">
        <div>
          <p className="eyebrow">European GPU cloud</p>
          <h1>Dedicated GPUs<br />for <span>AI workloads.</span></h1>
          <p className="front-lead">Generate video, fine-tune models or build in CUDA. Rent one or more NVIDIA GPUs on servers we own and operate in Romania.</p>
          <div className="front-price">
            {rates.length ? <>From <strong>{formatUsd(Math.min(...rates))}</strong> / GPU-hour</> : <Link to="/pricing">View hourly pricing</Link>}
            <span>CPU, RAM and encrypted SSD included</span>
          </div>
          <div className="front-actions">
            <LinkButton to="/apps">Explore AI apps <ArrowRight size={16} /></LinkButton>
            <LinkButton to="/gpus" variant="secondary"><CircuitBoard size={17} /> Compare GPUs</LinkButton>
          </div>
          <Link className="beta-invite" to="/register">Founding Beta · Join with an invitation <ArrowRight size={14} /></Link>
        </div>
        <figure className="study">
          <div className="study-frame">
            <img width="640" height="440" src={`/docs/benchmarks/${study.image}.jpg`} alt={study.alt} />
            <span>Benchmark output / 0{index+1}</span>
          </div>
          <figcaption>
            <Link to={`/apps/${study.path}`} aria-live="polite">
              <small>{study.kind}</small><strong>{study.title} <ArrowRight size={14} /></strong>
            </Link>
            <div role="group" aria-label="Benchmark samples">
              {studies.map((item, i) => <button key={item.image} aria-label={`Show ${item.title}`} aria-pressed={i===index} onClick={()=>setIndex(i)}>
                <img width="48" height="38" alt="" src={`/docs/benchmarks/${item.image}.jpg`} />
              </button>)}
            </div>
          </figcaption>
        </figure>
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
      <section className="container front-paths" aria-label="Explore Coresome">
        <Link to="/docs/compute-benchmarks"><Gauge /><h2>Compare measured results</h2><p>See generation times, inference throughput and sample output on our hardware.</p><span>Compute benchmarks <ArrowRight size={15}/></span></Link>
        <Link to="/docs/browser-workspace"><FolderOpen /><h2>Keep your workspace</h2><p>Stop releases compute and retains files. Current included packages cost $0 while stopped, subject to retention and your quote.</p><span>Workspace guide <ArrowRight size={15}/></span></Link>
        <Link to="/docs/quickstart"><SquareTerminal /><h2>Start in your browser</h2><p>Connect from anywhere with a verified invitation account. Use Terminal, Files or a ready-to-run app.</p><span>Quickstart <ArrowRight size={15}/></span></Link>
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
  const canConfigure = supported && compatible.length > 0 && !catalog.loading && !catalog.error;
  if (
    filter &&
    !catalog.loading &&
    !catalog.error &&
    !compatible.some((t) => t.id === filter)
  )
    return null;
  const pkg = o.standard_package;
  const total = o.hourly_price_by_gpu_count?.[String(count)];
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
          {o.supported_gpu_counts.length ? `Groups of ${o.supported_gpu_counts.join(", ")}` : "No free group"}
          {filter && maxCompatible ? ` · up to ${maxCompatible} with this environment` : ""}
        </small>
        {(o.capacity_shortfall ?? 0) > 0 && (
          <small className="offer-limit" title={capacityReasons.join(" ")}>
            {o.capacity_shortfall} qualified not advertised ·{" "}
            {pkg.vcpus_per_gpu} vCPU / {pkg.ram_gib_per_gpu} GiB RAM package
            limit
          </small>
        )}
      </div>
      <div>
        {pkg.vcpus_per_gpu} vCPU · {pkg.ram_gib_per_gpu} GiB RAM
        <small>{pkg.included_storage_gib_per_gpu > 0 ? `${pkg.included_storage_gib_per_gpu} GiB SSD / GPU` : "SSD capacity at deployment"}</small>
      </div>
      <div className="compatibility">
        {catalog.loading ? (
          "Checking…"
        ) : catalog.error ? (
          <Button variant="quiet" size="sm" onClick={catalog.reload}>
            Retry compatibility
          </Button>
        ) : canConfigure ? (
          <details><summary>{compatible.length} environments</summary>
            {compatible.map(t => <small key={t.id}>{t.name}</small>)}
            {o.pcie_links?.length > 0 && <small>PCIe · {o.pcie_links.join(", ")}</small>}
          </details>
        ) : supported || o.deployable ? (
          supported ? "No compatible environment" : "Group unavailable"
        ) : (
          "Unavailable"
        )}
      </div>
      <div>
        <strong>
          {total ? `${total.from ? "From " : ""}${formatUsd(total.hourly_usd)}` : "—"}
        </strong>
        <small>{count} GPU{count === 1 ? "" : "s"} / hr</small>
        {count > 1 && <small>{o.pricing_mode === "mixed_rates" ? "From " : ""}{formatUsd(o.price.gpu_hour_usd)} per GPU / hr</small>}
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
  return (
    <main className="page">
      <div className="container">
        <PageHeader
          eyebrow="Compute"
          title="GPU Cloud"
          description="Choose a GPU group on one server. Compare hourly totals, locations and environments."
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
        <Notice tone="info" title="Included with compute">
          Each rented GPU includes up to 8 vCPU, system RAM and encrypted local SSD.
          Your deployment quote shows the exact allocation. GPU memory remains separate on each device.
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
                {params.template ? "Filtered by environment" : <><strong>{filtered.length}</strong> matching offer{filtered.length === 1 ? "" : "s"}</>} ·{" "}
                <strong>{offers.data.fleet.available_gpu_count}</strong>{" "}
                available ·{" "}
                <strong>{offers.data.fleet.qualified_gpu_count}</strong>{" "}
                qualified across the fleet
              </span>
              <small>Checked {formatDate(offers.data.generated_at)}</small>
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
            {params.template && filtered.length > 0 && (
              <p role="status" className="no-match environment-empty">
                No available group matches this environment. Choose a smaller group or a different environment.
              </p>
            )}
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
    models: Array<{ model: string; gpu_hour_usd: number }>;
    included_resources_effective_at: string | null;
    adaptive_cpu_effective_at?: string | null;
    included_system_ram_effective_at?: string | null;
    resources: {
      cpu: string; memory: string; included_storage: string; stopped_policy: string;
    };
  }>("/api/v1/public/pricing");
  const effective = pricing.data?.included_system_ram_effective_at
    ?? pricing.data?.adaptive_cpu_effective_at ?? pricing.data?.included_resources_effective_at;
  return (
    <main className="page">
      <div className="container">
        <PageHeader eyebrow="Pricing · USD" title="GPU rates" description="See the hourly rate for each GPU. Your deployment quote shows exactly what is included."
          actions={<LinkButton to="/gpus">Check availability <ArrowRight size={16} /></LinkButton>} />
        {pricing.loading && <LoadingBlock />}
        {pricing.error && <ErrorState title={apiErrorTitle(pricing.error, "Pricing unavailable")} message={pricing.error.message} retry={pricing.reload} />}
        {pricing.data && <>
          <div className="rate-layout"><div className="rates-list">{pricing.data.models.map((model) => <div key={model.model}>
            <strong>{modelName(model.model)}</strong>
            <strong>{formatUsd(model.gpu_hour_usd)} <small>/ GPU-hour</small></strong>
          </div>)}</div>
          <Card className="pricing-resources"><div>
            <h2>Included resources</h2>
            <p>{pricing.data.resources.cpu}. {pricing.data.resources.memory}.</p>
            <p>{pricing.data.resources.included_storage}</p>
            {effective && <small>
              Effective for new deployments from <time dateTime={effective}>
                {new Date(effective).toISOString().replace("T", " ").replace(".000Z", " UTC")}
              </time>.
            </small>}
          </div></Card></div>
          <Notice tone="info" title="When charges apply">
            Compute billing starts when your instance is ready. {pricing.data.resources.stopped_policy}
          </Notice>
          <Link to="/docs/pricing-calculator" className="inline-link">Estimate a workload <ArrowRight size={15}/></Link>
        </>}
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
          title="Our European GPU infrastructure"
          description="We operate dedicated NVIDIA servers in Romania for developers, researchers and creators worldwide."
        />
        <div className="prose">
          <p>Our facilities in Bistrița and Năsăud run on Coresome-owned hardware. Each instance gets dedicated GPUs on one physical server and an encrypted local workspace.</p>
          <Link className="inline-link" to="/docs/platform-architecture">Explore the architecture <ArrowRight size={15}/></Link>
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
    "Anyone can browse GPU offers. Compute requires a valid invitation, an active account and verified email. General commercial access remains closed.",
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
    "On local encrypted NVMe/SSD attached to the same physical host as your GPUs. Compute-instance storage does not depend on a centralized NAS.",
  ],
  [
    "Can I purchase credits now?",
    "Published rates are shown publicly. Approved accounts can buy credits and receive invoices when their billing profile resolves to the applicable active tax policy. Public registration remains invitation-only.",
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
        <PageHeader eyebrow="FAQ" title="Frequently asked questions" />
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
              Coresome account operator. A valid invitation activates the new
              account; email verification is required before compute access.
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
                <Link to="/legal/en/privacy">Privacy Policy</Link> and consent to being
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
        <Notice tone="info" title="Protect your access details">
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
              Checked {status.data.checked_at}. The public website is available.
              Customer compute access remains invitation-only and requires
              email verification.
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
                detail="Authoritative GPU allocation service"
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
                detail="Public HTTPS via the reviewed edge"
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
