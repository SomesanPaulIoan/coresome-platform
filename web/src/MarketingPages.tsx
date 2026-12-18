import React, { useMemo, useState } from "react";
import {
  ArrowRight,
  Boxes,
  Braces,
  Check,
  ChevronRight,
  CircuitBoard,
  Cloud,
  Cpu,
  Database,
  Film,
  FlaskConical,
  Gauge,
  HardDrive,
  Layers3,
  LockKeyhole,
  Network,
  Rocket,
  Search,
  Server,
  ShieldCheck,
  Sparkles,
  TerminalSquare,
  Waves
} from "lucide-react";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  LinkButton,
  LoadingBlock,
  Notice,
  PageHeader
} from "./components";
import { formatBytes, formatUsd } from "./api";
import { useApi } from "./hooks";
import { Link } from "./router";
import type {
  OffersResponse,
  PlatformStatus,
  Template
} from "./types";

const USE_CASES = [
  {
    icon: <BrainIcon />,
    title: "AI model training",
    text: "Run distributed PyTorch workloads across compatible GPUs on one host."
  },
  {
    icon: <Sparkles size={20} />,
    title: "Fine-tuning",
    text: "Iterate on models with dedicated VRAM and local encrypted workspaces."
  },
  {
    icon: <TerminalSquare size={20} />,
    title: "LLM inference",
    text: "Serve models with vLLM and multi-GPU tensor parallelism when qualified."
  },
  {
    icon: <Film size={20} />,
    title: "Image and video generation",
    text: "Purpose-built GPU resources for generative pipelines and rendering."
  },
  {
    icon: <FlaskConical size={20} />,
    title: "Scientific computing",
    text: "CUDA acceleration for simulation, analysis, and research workloads."
  },
  {
    icon: <Braces size={20} />,
    title: "GPU development",
    text: "SSH into a reproducible CUDA environment with SCP and SFTP support."
  }
];

function BrainIcon() {
  return <CircuitBoard size={20} />;
}

export function LandingPage() {
  const status = useApi<PlatformStatus>("/api/v1/public/status");
  const offers = useApi<OffersResponse>("/api/v1/public/offers");
  const templates = useApi<{ templates: Template[] }>("/api/v1/public/templates");
  const fleet = status.data?.fleet;
  const topOffers = offers.data?.offers.slice(0, 3) ?? [];

  return (
    <>
      <section className="hero">
        <div className="hero-grid" aria-hidden="true" />
        <div className="container hero-inner">
          <div className="hero-copy">
            <Badge tone="blue" className="hero-badge">
              <span className="pulse-dot" /> Public site · approved accounts
            </Badge>
            <h1>
              Dedicated GPU compute.
              <br />
              <span>Power something awesome.</span>
            </h1>
            <p className="hero-lead">
              Coresome provides on-demand dedicated GPU compute with local NVMe
              storage, predictable resources, and a scheduler built for one
              simple idea: your workload gets the GPUs it asks for.
            </p>
            <div className="hero-actions">
              <LinkButton to="/gpus" size="lg">
                Browse GPUs <ArrowRight size={17} />
              </LinkButton>
              <LinkButton to="/dashboard" variant="secondary" size="lg">
                Open dashboard
              </LinkButton>
            </div>
            <p className="hero-note">
              Access is invitation-only while Coresome completes its
              commercial launch gates. No public onboarding is enabled.
            </p>
          </div>
          <div className="hero-console" aria-label="Example Coresome deployment">
            <div className="console-bar">
              <span />
              <span />
              <span />
              <small>coresome compute</small>
            </div>
            <div className="console-body">
              <p><i>$</i> coresome deploy</p>
              <p className="muted">Selecting compatible GPUs…</p>
              <p><b>✓</b> 4 × NVIDIA RTX 4090 reserved</p>
              <p><b>✓</b> encrypted local SSD prepared</p>
              <p><b>✓</b> exact GPU UUIDs verified</p>
              <p><b>✓</b> SSH ready · instance online</p>
              <div className="console-result">
                <span>READY</span>
                <code>ssh -p 51000 root@private-node</code>
              </div>
            </div>
          </div>
        </div>
      </section>

      <section className="proof-strip" aria-label="Live fleet summary">
        <div className="container proof-grid">
          <div>
            <strong>{fleet?.hardware_qualified_gpus ?? "—"}</strong>
            <span>hardware-qualified GPUs</span>
          </div>
          <div>
            <strong>{fleet?.hosts_online ?? "—"}</strong>
            <span>hosts online</span>
          </div>
          <div>
            <strong>{fleet?.gpus_installed ?? "—"}</strong>
            <span>GPUs installed</span>
          </div>
          <div>
            <strong>
              {fleet ? formatBytes(fleet.physical_storage_available_bytes) : "—"}
            </strong>
            <span>local SSD available</span>
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-heading split">
            <div>
              <p className="eyebrow">Available capacity</p>
              <h2>Real infrastructure. Live availability.</h2>
              <p>
                Every offer reflects the authoritative scheduler. GPU counts,
                resource ceilings, and prices update from the platform—not a
                static marketing table.
              </p>
            </div>
            <LinkButton to="/gpus" variant="secondary">
              View all GPUs <ArrowRight size={16} />
            </LinkButton>
          </div>
          {offers.loading && <LoadingBlock label="Reading live GPU inventory" />}
          {offers.error && (
            <ErrorState message={offers.error.message} retry={offers.reload} />
          )}
          <div className="offer-grid">
            {topOffers.map((offer) => (
              <OfferCard key={offer.id} offer={offer} />
            ))}
          </div>
        </div>
      </section>

      <section className="section section-muted">
        <div className="container">
          <div className="section-heading center">
            <p className="eyebrow">Built for real work</p>
            <h2>One GPU cloud for every compute-heavy idea.</h2>
            <p>
              Start with a focused product: dedicated GPU compute. No fake
              feature matrix, no implied availability we cannot verify.
            </p>
          </div>
          <div className="use-case-grid">
            {USE_CASES.map((item) => (
              <Card key={item.title} className="use-case-card">
                <span className="icon-tile">{item.icon}</span>
                <h3>{item.title}</h3>
                <p>{item.text}</p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container workflow-layout">
          <div className="section-heading">
            <p className="eyebrow">From idea to compute</p>
            <h2>Four steps. No infrastructure ceremony.</h2>
            <p>
              The same scheduler, GPU claims, encrypted storage, and host agents
              used in our infrastructure validation power the customer workflow.
            </p>
          </div>
          <ol className="steps-grid">
            {[
              ["01", "Choose GPU", "Pick a live same-host configuration and quantity."],
              ["02", "Configure", "Set CPU, RAM, local SSD, template, and SSH key."],
              ["03", "Connect", "Use SSH, SCP, or SFTP over the private test path."],
              ["04", "Compute", "Run CUDA, PyTorch, inference, or your own workload."]
            ].map(([number, title, text]) => (
              <li key={number}>
                <span>{number}</span>
                <div>
                  <h3>{title}</h3>
                  <p>{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <section className="section section-muted">
        <div className="container infrastructure-layout">
          <div className="infrastructure-copy">
            <p className="eyebrow">Infrastructure</p>
            <h2>Measured capacity. Explicit boundaries.</h2>
            <p>
              Coresome separates hardware-qualified GPUs, live available
              capacity, reserved resources, and excluded hardware. Rig 2 GPU 81
              remains commercially excluded due to its historical remapped-row
              counter.
            </p>
            <Link to="/status" className="text-link">
              Inspect live service status <ChevronRight size={15} />
            </Link>
          </div>
          <div className="infrastructure-metrics">
            <MetricCard
              icon={<Cpu />}
              label="GPU families"
              value="RTX 4080 / 4090 / 5080"
              detail="Three NVIDIA architectures qualified on the fleet"
            />
            <MetricCard
              icon={<HardDrive />}
              label="Local storage"
              value={
                fleet
                  ? formatBytes(fleet.physical_storage_available_bytes)
                  : "Reading…"
              }
              detail="Local NVMe/SSD only; never cross-host volumes"
            />
            <MetricCard
              icon={<LockKeyhole />}
              label="Storage boundary"
              value="LUKS2 + ext4"
              detail="Per-instance encrypted backing with a hard capacity"
            />
            <MetricCard
              icon={<Network />}
              label="Public interface"
              value="Trusted HTTPS"
              detail="Public website; compute remains invitation-only and approved"
            />
          </div>
        </div>
      </section>

      <section className="section">
        <div className="container">
          <div className="section-heading center">
            <p className="eyebrow">Container templates</p>
            <h2>Start from a qualified environment.</h2>
            <p>
              Templates are enabled only after infrastructure verification.
              Commercial image-signature enforcement remains a launch gate.
            </p>
          </div>
          <div className="template-strip">
            {templates.data?.templates
              .filter((item) => item.qualification === "internal-qualified")
              .map((template) => (
                <div key={template.id} className="template-pill">
                  <span className="template-icon">
                    <Layers3 size={18} />
                  </span>
                  <div>
                    <strong>{template.name}</strong>
                    <small>
                      {template.min_gpu_count}–{template.max_gpu_count} GPUs
                    </small>
                  </div>
                  <Badge tone="green">Internal</Badge>
                </div>
              ))}
          </div>
          <Notice tone="warning" title="Commercial supply-chain gates stay enforced">
            Deployable internal templates use the trusted-internal native
            container path. Digest-only private registry publication, signature
            enforcement, SBOM admission, and vulnerability gates remain required
            before public launch.
          </Notice>
        </div>
      </section>

      <section className="section section-muted">
        <div className="container">
          <div className="section-heading center">
            <p className="eyebrow">What comes next</p>
            <h2>Building the full Coresome platform.</h2>
            <p>Future products are clearly upcoming—not available today.</p>
          </div>
          <div className="future-grid">
            {[
              ["Coresome Storage", "Persistent local and regional cloud storage.", <Database />],
              ["Coresome Studio", "Cloud editing and creative workspaces.", <Film />],
              ["Coresome Render", "Distributed rendering pipelines.", <Rocket />],
              ["Coresome Secure", "VM-isolated workloads with verified sanitization.", <ShieldCheck />]
            ].map(([title, text, icon]) => (
              <Card key={String(title)} className="future-card">
                <span className="icon-tile">{icon}</span>
                <Badge>Upcoming</Badge>
                <h3>{title}</h3>
                <p>{text}</p>
              </Card>
            ))}
          </div>
        </div>
      </section>

      <section className="cta-band">
        <div className="container cta-inner">
          <div>
            <p className="eyebrow">Coresome.ai</p>
            <h2>Power something awesome.</h2>
            <p>
              Explore the live fleet, or sign in to the approved customer
              dashboard with your invitation.
            </p>
          </div>
          <div className="hero-actions">
            <LinkButton to="/gpus" size="lg">
              Browse GPUs
            </LinkButton>
            <LinkButton to="/dashboard" variant="secondary" size="lg">
              Dashboard
            </LinkButton>
          </div>
        </div>
      </section>
    </>
  );
}

function OfferCard({ offer }: { offer: OffersResponse["offers"][number] }) {
  return (
    <Card className="offer-card">
      <div className="offer-card-top">
        <span className="gpu-chip">
          <CircuitBoard size={18} />
        </span>
        <Badge tone={offer.available_count > 0 ? "green" : "amber"}>
          {offer.available_count} available
        </Badge>
      </div>
      <h3>{offer.model.replace("NVIDIA GeForce ", "")}</h3>
      <p className="offer-location">{offer.location}</p>
      <div className="offer-price">
        <strong>{formatUsd(offer.price.gpu_hour_usd)}</strong>
        <span>/ GPU hour</span>
      </div>
      <dl className="offer-specs">
        <div><dt>VRAM / GPU</dt><dd>{offer.vram_per_gpu_gb} GB</dd></div>
        <div><dt>Available</dt><dd>{offer.available_count} GPUs</dd></div>
        <div><dt>CPU included</dt><dd>{offer.standard_package.vcpus_per_gpu} vCPU / GPU</dd></div>
        <div><dt>RAM included</dt><dd>{offer.standard_package.ram_gib_per_gpu} GiB / GPU</dd></div>
        <div><dt>SSD included</dt><dd>{offer.standard_package.included_storage_gib_per_gpu} GiB / GPU</dd></div>
        <div><dt>Multi-GPU</dt><dd>up to {offer.max_gpu_count}</dd></div>
      </dl>
      <Link
        to={`/deploy?offer=${encodeURIComponent(offer.id)}`}
        className="button button-secondary button-md offer-button"
      >
        Configure instance <ArrowRight size={15} />
      </Link>
    </Card>
  );
}

function MetricCard({
  icon,
  label,
  value,
  detail
}: {
  icon: React.ReactNode;
  label: string;
  value: string;
  detail: string;
}) {
  return (
    <Card className="metric-card">
      <span className="metric-icon">{icon}</span>
      <p>{label}</p>
      <strong>{value}</strong>
      <small>{detail}</small>
    </Card>
  );
}

export function GpuMarketplacePage() {
  const [params, setParams] = useState({
    model: "",
    location: "",
    multi_gpu: false,
    sort: "recommended",
    min_gpus: "",
    max_price: ""
  });
  const query = useMemo(() => {
    const values = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== "" && value !== false) values.set(key, String(value));
    });
    return values.toString();
  }, [params]);
  const offers = useApi<OffersResponse>(
    `/api/v1/public/offers${query ? `?${query}` : ""}`
  );
  return (
    <main className="page">
      <div className="container">
        <PageHeader
          eyebrow="GPU marketplace"
          title="Find the right dedicated GPUs."
          description="Every offer is a same-host configuration backed by the live scheduler. GPUs from separate physical hosts are never combined."
          actions={
            <LinkButton to="/deploy">
              Configure an instance <ArrowRight size={16} />
            </LinkButton>
          }
        />
        <Notice tone="warning" title="Invitation-only compute access">
          The marketplace is public. Deploying requires an invitation and
          explicit administrator approval; public registration and real
          payments remain disabled.
        </Notice>
        <Card className="filter-bar">
          <div className="filter-search">
            <Search size={17} />
            <select
              aria-label="Filter by GPU model"
              value={params.model}
              onChange={(event) =>
                setParams({ ...params, model: event.target.value })
              }
            >
              <option value="">All GPU models</option>
              {offers.data?.filters.models.map((model) => (
                <option key={model} value={model}>
                  {model.replace("NVIDIA GeForce ", "")}
                </option>
              ))}
            </select>
          </div>
          <select
            aria-label="Minimum available GPUs"
            value={params.min_gpus}
            onChange={(event) =>
              setParams({ ...params, min_gpus: event.target.value })
            }
          >
            <option value="">Any quantity</option>
            {[1, 2, 3, 4, 5, 6].map((count) => (
              <option key={count} value={count}>{count}+ GPUs</option>
            ))}
          </select>
          <select
            aria-label="Filter by location"
            value={params.location}
            onChange={(event) =>
              setParams({ ...params, location: event.target.value })
            }
          >
            <option value="">All locations</option>
            {offers.data?.filters.locations.map((location) => (
              <option key={location} value={location}>{location}</option>
            ))}
          </select>
          <label className="check-control">
            <input
              type="checkbox"
              checked={params.multi_gpu}
              onChange={(event) =>
                setParams({ ...params, multi_gpu: event.target.checked })
              }
            />
            Multi-GPU
          </label>
          <select
            aria-label="Sort offers"
            value={params.sort}
            onChange={(event) =>
              setParams({ ...params, sort: event.target.value })
            }
          >
            <option value="recommended">Recommended</option>
            <option value="price">Lowest price</option>
            <option value="vram">Most VRAM</option>
            <option value="capacity">Most available</option>
          </select>
        </Card>
        {offers.loading && <LoadingBlock label="Reading current GPU offers" />}
        {offers.error && (
          <ErrorState message={offers.error.message} retry={offers.reload} />
        )}
        {!offers.loading && offers.data?.offers.length === 0 && (
          <Card className="state-block">
            <h3>No offers match those filters</h3>
            <p>Clear one filter or refresh live capacity.</p>
            <Button
              variant="secondary"
              onClick={() =>
                setParams({
                  model: "",
                  location: "",
                  multi_gpu: false,
                  sort: "recommended",
                  min_gpus: "",
                  max_price: ""
                })
              }
            >
              Clear filters
            </Button>
          </Card>
        )}
        <div className="marketplace-list">
          {offers.data?.offers.map((offer) => (
            <Card key={offer.id} className="marketplace-row">
              <div className="marketplace-model">
                <span className="gpu-chip"><CircuitBoard size={20} /></span>
                <div>
                  <h2>{offer.model.replace("NVIDIA GeForce ", "")}</h2>
                  <p>
                    {offer.location} · {offer.standard_package.vcpus_per_gpu} vCPU ·{" "}
                    {offer.standard_package.ram_gib_per_gpu} GiB RAM ·{" "}
                    {offer.standard_package.included_storage_gib_per_gpu} GiB SSD per GPU included
                  </p>
                </div>
              </div>
              <div className="marketplace-stats">
                <div><strong>{offer.available_count}</strong><span>available now</span></div>
                <div><strong>{offer.vram_per_gpu_gb} GB</strong><span>VRAM per GPU</span></div>
                <div><strong>1–{offer.max_gpu_count}</strong><span>same-host GPUs</span></div>
                <div><strong>{offer.pcie_links.join(" · ") || "Live link"}</strong><span>negotiated PCIe</span></div>
              </div>
              <div className="marketplace-price">
                <strong>{formatUsd(offer.price.gpu_hour_usd)}</strong>
                <span>per GPU hour</span>
                <Badge tone={offer.availability === "AVAILABLE" ? "green" : "amber"}>
                  {offer.availability}
                </Badge>
              </div>
              <LinkButton
                to={`/deploy?offer=${encodeURIComponent(offer.id)}`}
                variant="secondary"
              >
                Configure
              </LinkButton>
            </Card>
          ))}
        </div>
        <div className="capacity-key">
          <h3>How to read capacity</h3>
          <div>
            <span><Badge tone="green">Available</Badge> qualified, online, unclaimed and ready for the scheduler.</span>
            <span><Badge tone="amber">Reserved</Badge> held by an active or fenced allocation.</span>
            <span><Badge>Internal-only</Badge> installed hardware excluded from customer placement.</span>
          </div>
        </div>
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
          eyebrow="Pricing"
          title="Transparent, configurable compute pricing."
          description="GPU and resource rates are stored as versioned platform configuration. Values below are simulated test pricing."
        />
        <Notice tone="warning" title="Simulated pricing">
          No real payment is accepted. Charges affect only simulated test credit
          balances. Production billing, invoices, tax, and payment
          reconciliation remain disabled.
        </Notice>
        {pricing.loading && <LoadingBlock />}
        {pricing.error && (
          <ErrorState message={pricing.error.message} retry={pricing.reload} />
        )}
        <div className="pricing-grid">
          {pricing.data?.models.map((model) => (
            <Card key={model.model} className="price-card">
              <p className="eyebrow">Dedicated GPU</p>
              <h2>{model.model.replace("NVIDIA GeForce ", "")}</h2>
              <div className="price-hero">
                <strong>{formatUsd(model.gpu_hour_usd)}</strong>
                <span>/ GPU hour</span>
              </div>
              <ul>
                <li><Check size={16} /> {model.standard_package.vcpus_per_gpu} vCPU included</li>
                <li><Check size={16} /> RAM equal to nominal GPU VRAM</li>
                <li><Check size={16} /> {model.standard_package.included_storage_gib_per_gpu} GiB encrypted SSD included</li>
                <li><Check size={16} /> Browser Terminal, File Manager &amp; JupyterLab</li>
                <li><Check size={16} /> Provisioning is not charged before READY</li>
              </ul>
              <LinkButton to="/gpus" variant="secondary">
                Check availability
              </LinkButton>
            </Card>
          ))}
        </div>
        <Card className="pricing-resources">
          <div>
            <h2>Standard package and additional storage</h2>
            <p>
              CPU, RAM, and the included SSD are part of the GPU price. Only
              additional local SSD is billed separately.
            </p>
          </div>
          <div className="resource-rate-table">
            <div><span>CPU</span><strong>{pricing.data?.standard_package_policy.vcpus_per_gpu ?? 0} vCPU</strong><small>included per GPU</small></div>
            <div><span>System RAM</span><strong>{pricing.data?.standard_package_policy.ram_ratio_to_nominal_vram ?? 1}× VRAM</strong><small>included per GPU</small></div>
            <div><span>Included SSD</span><strong>{pricing.data?.standard_package_policy.included_storage_gib_per_gpu ?? 0} GiB</strong><small>included per GPU</small></div>
            <div><span>Additional SSD</span><strong>{formatUsd(pricing.data?.models[0]?.additional_storage_gib_month_usd ?? 0, 4)}</strong><small>/ GiB-month · 720 hours</small></div>
          </div>
        </Card>
        <Notice tone="info" title="Stopped-instance reservation policy">
          The GPU package, included resources, additional SSD, and SSH port
          remain reserved while an instance is stopped. For new rentals, the
          GPU rent and additional SSD continue to accrue until permanent
          termination. Provisioning before READY is not charged.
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
            The website is public, but compute deployment remains invitation-only
            and subject to administrator approval. Shared-host isolation,
            sanitization, and independent security review remain launch gates.
          </Notice>
          <section id="quickstart">
            <h2>Quickstart</h2>
            <ol className="docs-steps">
              <li>Sign in with an approved account; no personal SSH key is required.</li>
              <li>Browse a live GPU offer and select a supported same-host quantity.</li>
              <li>Choose a qualified template and configure scheduler-bounded CPU, RAM, and SSD.</li>
              <li>Review the hourly estimate and deploy. The existing scheduler owns the reservation.</li>
              <li>Use Terminal, File Manager, or JupyterLab after the state becomes READY.</li>
            </ol>
          </section>
          <section id="lifecycle">
            <h2>Instance lifecycle</h2>
            <p>
              Deploy moves through real backend states: provisioning, running,
              stopping, stopped, starting, and permanently terminated. Progress
              reflects authoritative scheduler and host-agent events; there are no
              artificial timers.
            </p>
            <p>
              Stop preserves the container, encrypted storage, and resource
              reservation. Usage billing closes while stopped. Permanent
              termination removes the instance container, destroys its storage
              key, deletes the encrypted local volume, releases resources, and
              restores mining on eligible released GPUs.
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
            <pre><code>{`ssh -p <port> -i <private-key-file> root@<private-host>
scp -P <port> -i <private-key-file> model.py root@<private-host>:/workspace/
sftp -P <port> -i <private-key-file> root@<private-host>`}</code></pre>
          </section>
          <section id="storage">
            <h2>Local encrypted storage</h2>
            <p>
              Each instance receives a preallocated LUKS2 volume on the same
              physical host as its GPUs. The filesystem is a hard quota mounted at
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
              Native Docker provides device cgroup isolation, exact CDI GPU UUIDs,
              read-only roots, least privilege, seccomp, AppArmor, resource limits,
              tenant egress controls, and per-instance encrypted volumes. It still
              shares the host kernel and NVIDIA driver and is not a public
              hostile-tenant boundary.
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
          <Card><ShieldCheck /><h3>Evidence over claims</h3><p>Capabilities are exposed only after measured qualification. Known blockers remain visible.</p></Card>
          <Card><Gauge /><h3>Operational precision</h3><p>Stable GPU UUIDs, atomic reservations, explicit limits, and auditable lifecycle operations.</p></Card>
          <Card><LockKeyhole /><h3>Security by architecture</h3><p>Customer access is separated from infrastructure administration and exposed only through private paths.</p></Card>
        </div>
      </div>
    </main>
  );
}

const FAQS = [
  ["Is Coresome publicly available?", "No. Coresome is private and invitation-only while public multi-tenancy, GPU sanitization, supply-chain, billing, and isolation gates remain open."],
  ["Which GPUs are offered?", "The live marketplace reads the authoritative fleet inventory and shows only healthy, commercially qualified hardware. Separate hosts are never combined into one offer."],
  ["Can I choose multiple GPUs?", "Yes, when a single physical host has the requested qualified GPUs and the selected container template has passed multi-GPU qualification."],
  ["Does backing up or restarting preserve my data?", "Normal stop/start and temporary container restarts preserve the encrypted local workspace. Permanent termination destroys it."],
  ["Where is my data stored?", "On local encrypted NVMe/SSD attached to the same physical host as your GPUs. There is no centralized NAS in this phase."],
  ["Why does the UI say test pricing?", "Coresome is validating usage metering and pricing behavior. Balances and top-ups are simulated; no real payment is accepted."],
  ["Can I use my own image?", "Not yet. Custom image ingestion remains disabled until a safe pull, scan, sign, SBOM, and qualification pipeline exists."]
];

export function FaqPage() {
  return (
    <main className="page">
      <div className="container narrow">
        <PageHeader eyebrow="FAQ" title="Questions, answered plainly." />
        <div className="faq-list">
          {FAQS.map(([question, answer]) => (
            <details key={question}>
              <summary>{question}<span>+</span></summary>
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
          <LinkButton to="/dashboard" variant="secondary">Open dashboard</LinkButton>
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
                <div><strong>{status.data.fleet.standard_package_rentable_gpus}</strong><span>standard-package rentable</span></div>
                <div><strong>{status.data.fleet.currently_available_gpus}</strong><span>currently available</span></div>
                <div><strong>{status.data.fleet.reserved_or_rented_gpus}</strong><span>reserved or rented</span></div>
                <div><strong>{status.data.fleet.internal_only_gpus}</strong><span>internal-only</span></div>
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
  detail
}: {
  name: string;
  ok: boolean;
  detail: string;
}) {
  return (
    <Card className="status-item">
      <span className={ok ? "status-orb ok" : "status-orb"} />
      <div><h3>{name}</h3><p>{detail}</p></div>
      <Badge tone={ok ? "green" : "red"}>{ok ? "Operational" : "Degraded"}</Badge>
    </Card>
  );
}

function LegalPage({ type }: { type: "privacy" | "terms" }) {
  const isPrivacy = type === "privacy";
  return (
    <main className="page">
      <div className="container narrow">
        <Notice tone="warning" title="Draft placeholder — pending legal review">
          This page is not a final legal policy. It must be reviewed and approved
          before public launch or real commercial billing.
        </Notice>
        <PageHeader
          eyebrow="Legal placeholder"
          title={isPrivacy ? "Privacy policy" : "Terms of service"}
        />
        <div className="prose">
          <h2>Status</h2>
          <p>
            The final {isPrivacy ? "privacy policy" : "terms"} for Coresome.ai is
            pending legal review. This placeholder records the intended scope and
            does not create binding public-service terms.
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
            and backing file. Account, audit, usage, and simulated billing records
            remain in the isolated commercial database for operational review.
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
        <h1>This page escaped the scheduler.</h1>
        <p>The route does not exist or is no longer available.</p>
        <LinkButton to="/">Return home</LinkButton>
      </div>
    </main>
  );
}
