import React, { useEffect, useMemo, useState } from "react";
import { Calculator, ExternalLink, RotateCw, Search } from "lucide-react";
import { ErrorState, LoadingBlock } from "../components";
import { formatBytes, formatDate, formatUsd } from "../api";
import { useApi } from "../hooks";
import type { ModelCatalogResponse, PlatformStatus } from "../types";

type PricingModel = {
  model: string;
  currency: "USD";
  gpu_hour_usd: number;
  pricing_version: number;
  policy_version: number;
  additional_storage_rates: {
    per_gib_month_usd: number;
    hours_per_month: number;
  };
  standard_package: {
    vcpus_per_gpu: number;
    ram_ratio_to_nominal_vram: number;
    included_storage_gib_per_gpu: number;
  };
};

type PricingResponse = {
  models: PricingModel[];
  standard_package_policy: {
    vcpus_per_gpu: number;
    ram_ratio_to_nominal_vram: number;
    included_storage_gib_per_gpu: number;
    additional_storage_gib_month_usd: number;
    max_gpus_per_allocation: number;
  };
};

function publicSafeText(value: unknown, fallback = ""): string {
  if (typeof value !== "string" || !value.trim()) return fallback;
  return value
    .replace(/\bPhase\s+\d+[A-Za-z0-9 .-]*/gi, "Qualified runtime")
    .replace(/\bphase\d+[a-z0-9-]*/gi, "qualified")
    .replace(/\binternal[- ]qualified\b/gi, "qualified")
    .replace(/\bprivate-internal-testing\b/gi, "restricted access")
    .replace(/\s+/g, " ")
    .trim();
}

export function ArchitectureDiagram() {
  return (
    <figure className="docs-architecture">
      <svg viewBox="0 0 940 430" role="img" aria-labelledby="docs-architecture-title docs-architecture-desc">
        <title id="docs-architecture-title">Coresome platform architecture</title>
        <desc id="docs-architecture-desc">A customer browser reaches the Coresome commercial service. The scheduler reserves exact GPUs and resources on one physical host, which runs isolated customer containers, encrypted local storage and independent miners for idle GPUs.</desc>
        <defs>
          <marker id="docs-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M 0 0 L 10 5 L 0 10 z" className="docs-diagram-arrowhead" />
          </marker>
        </defs>

        <g className="docs-diagram-node">
          <rect x="20" y="132" width="150" height="92" rx="14" />
          <text x="95" y="165" textAnchor="middle" className="docs-diagram-title">Customer browser</text>
          <text x="95" y="188" textAnchor="middle" className="docs-diagram-copy">Dashboard · checkout</text>
          <text x="95" y="205" textAnchor="middle" className="docs-diagram-copy">terminal · files</text>
        </g>

        <path d="M 174 178 H 242" className="docs-diagram-line" markerEnd="url(#docs-arrow)" />

        <g className="docs-diagram-node docs-diagram-node-accent">
          <rect x="246" y="96" width="205" height="164" rx="16" />
          <text x="348" y="130" textAnchor="middle" className="docs-diagram-title">Coresome service</text>
          <text x="348" y="154" textAnchor="middle" className="docs-diagram-copy">Accounts · sessions · API</text>
          <text x="348" y="174" textAnchor="middle" className="docs-diagram-copy">Pricing · billing · invoices</text>
          <text x="348" y="194" textAnchor="middle" className="docs-diagram-copy">Authoritative scheduler</text>
          <text x="348" y="214" textAnchor="middle" className="docs-diagram-copy">PostgreSQL ledger and events</text>
          <text x="348" y="236" textAnchor="middle" className="docs-diagram-small">exact GPU + resource transaction</text>
        </g>

        <path d="M 455 178 H 535" className="docs-diagram-line" markerEnd="url(#docs-arrow)" />
        <text x="495" y="164" textAnchor="middle" className="docs-diagram-small">reservation</text>

        <g className="docs-diagram-node">
          <rect x="540" y="63" width="375" height="232" rx="16" />
          <text x="727" y="95" textAnchor="middle" className="docs-diagram-title">One physical GPU host</text>
          <text x="727" y="117" textAnchor="middle" className="docs-diagram-copy">exact NVIDIA UUIDs exposed with native CDI</text>

          <rect x="564" y="137" width="154" height="82" rx="10" className="docs-diagram-inner" />
          <text x="641" y="162" textAnchor="middle" className="docs-diagram-title">Customer instance</text>
          <text x="641" y="181" textAnchor="middle" className="docs-diagram-copy">container · vCPU · RAM</text>
          <text x="641" y="198" textAnchor="middle" className="docs-diagram-copy">assigned GPU devices</text>

          <rect x="737" y="137" width="154" height="82" rx="10" className="docs-diagram-inner" />
          <text x="814" y="162" textAnchor="middle" className="docs-diagram-title">Encrypted SSD</text>
          <text x="814" y="181" textAnchor="middle" className="docs-diagram-copy">local /workspace</text>
          <text x="814" y="198" textAnchor="middle" className="docs-diagram-copy">hard quota</text>

          <rect x="564" y="238" width="327" height="42" rx="10" className="docs-diagram-inner" />
          <text x="727" y="264" textAnchor="middle" className="docs-diagram-copy">Independent mining container per unallocated GPU</text>
        </g>

        <g className="docs-diagram-node">
          <rect x="257" y="330" width="184" height="70" rx="14" />
          <text x="349" y="357" textAnchor="middle" className="docs-diagram-title">Payment provider</text>
          <text x="349" y="378" textAnchor="middle" className="docs-diagram-copy">signed events · reconciliation</text>
        </g>
        <g className="docs-diagram-node">
          <rect x="466" y="330" width="184" height="70" rx="14" />
          <text x="558" y="357" textAnchor="middle" className="docs-diagram-title">Invoicing</text>
          <text x="558" y="378" textAnchor="middle" className="docs-diagram-copy">original PDF · delivery status</text>
        </g>
        <g className="docs-diagram-node">
          <rect x="675" y="330" width="184" height="70" rx="14" />
          <text x="767" y="357" textAnchor="middle" className="docs-diagram-title">Email</text>
          <text x="767" y="378" textAnchor="middle" className="docs-diagram-copy">billing · capacity · notices</text>
        </g>
        <path d="M 348 262 V 326" className="docs-diagram-line" />
        <path d="M 403 262 V 305 H 558 V 326" className="docs-diagram-line" markerEnd="url(#docs-arrow)" />
        <path d="M 432 262 V 305 H 767 V 326" className="docs-diagram-line" markerEnd="url(#docs-arrow)" />
      </svg>
      <figcaption>
        The browser never selects a host, GPU device or trusted price. The scheduler commits one exact reservation before a host receives a preparation command.
      </figcaption>
    </figure>
  );
}

function PricingTable() {
  const pricing = useApi<PricingResponse>("/api/v1/public/pricing");
  if (pricing.loading) return <LoadingBlock label="Loading current GPU rates" />;
  if (pricing.error) {
    return (
      <ErrorState
        title="Current rates unavailable"
        message={pricing.error.message}
        retry={pricing.reload}
      />
    );
  }
  const models = pricing.data?.models ?? [];
  return (
    <div className="docs-dynamic-card">
      <div className="docs-dynamic-head">
        <div>
          <p className="docs-kicker">Live commercial rates</p>
          <h3>GPU-hour pricing</h3>
        </div>
        <button type="button" className="docs-text-button" onClick={pricing.reload}>
          <RotateCw size={14} aria-hidden="true" /> Refresh
        </button>
      </div>
      <div className="docs-table-wrap" tabIndex={0} role="region" aria-label="Live Coresome GPU pricing">
        <table className="docs-table docs-price-table">
          <thead>
            <tr>
              <th scope="col">GPU</th>
              <th scope="col">Hourly rate</th>
              <th scope="col">vCPU / GPU</th>
              <th scope="col">RAM / GPU</th>
              <th scope="col">Included SSD / GPU</th>
            </tr>
          </thead>
          <tbody>
            {models.map((model) => (
              <tr key={model.model}>
                <td><strong>{model.model.replace("NVIDIA GeForce ", "")}</strong></td>
                <td>{formatUsd(model.gpu_hour_usd)} / hour</td>
                <td>{model.standard_package.vcpus_per_gpu} vCPU</td>
                <td>{model.standard_package.ram_ratio_to_nominal_vram} × nominal VRAM</td>
                <td>{model.standard_package.included_storage_gib_per_gpu} GiB</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {models[0] && (
        <p className="docs-dynamic-note">
          Additional storage: {formatUsd(models[0].additional_storage_rates.per_gib_month_usd, 4)} per GiB per {models[0].additional_storage_rates.hours_per_month}-hour month. This table is read from the public pricing endpoint each time it opens.
        </p>
      )}
    </div>
  );
}

function PricingCalculator() {
  const pricing = useApi<PricingResponse>("/api/v1/public/pricing");
  const models = pricing.data?.models ?? [];
  const [selectedModel, setSelectedModel] = useState("");
  const [gpuCount, setGpuCount] = useState(1);
  const [hours, setHours] = useState(24);
  const [storageGib, setStorageGib] = useState(20);
  const maxGpus = pricing.data?.standard_package_policy.max_gpus_per_allocation ?? 64;

  useEffect(() => {
    if (!selectedModel && models.length > 0) {
      setSelectedModel(models[0].model);
      const included = models[0].standard_package.included_storage_gib_per_gpu * gpuCount;
      setStorageGib(included);
    }
  }, [models, selectedModel, gpuCount]);

  const model = models.find((item) => item.model === selectedModel) ?? models[0];
  const safeGpuCount = Math.max(1, Math.min(maxGpus, Number.isFinite(gpuCount) ? gpuCount : 1));
  const safeHours = Math.max(0, Number.isFinite(hours) ? hours : 0);
  const includedStorage = (model?.standard_package.included_storage_gib_per_gpu ?? 0) * safeGpuCount;
  const safeStorage = Math.max(includedStorage, Number.isFinite(storageGib) ? storageGib : includedStorage);
  const extraStorage = Math.max(0, safeStorage - includedStorage);
  const gpuCost = (model?.gpu_hour_usd ?? 0) * safeGpuCount * safeHours;
  const extraPerHour = (model?.additional_storage_rates.per_gib_month_usd ?? 0)
    * extraStorage / (model?.additional_storage_rates.hours_per_month ?? 720);
  const extraCost = extraPerHour * safeHours;
  const stoppedHours = safeHours > 0 ? Math.max(0, safeHours) : 0;
  const stoppedStorageCost = (model?.additional_storage_rates.per_gib_month_usd ?? 0)
    * safeStorage / (model?.additional_storage_rates.hours_per_month ?? 720) * stoppedHours;
  const total = gpuCost + extraCost;

  if (pricing.loading && !pricing.data) return <LoadingBlock label="Loading cost calculator" />;
  if (pricing.error) {
    return <ErrorState title="Calculator unavailable" message={pricing.error.message} retry={pricing.reload} />;
  }
  if (!model) return null;

  return (
    <div className="docs-calculator">
      <div className="docs-calculator-grid">
        <label>
          <span>GPU model</span>
          <select
            value={model.model}
            onChange={(event) => {
              setSelectedModel(event.target.value);
              const next = models.find((item) => item.model === event.target.value);
              if (next) setStorageGib(next.standard_package.included_storage_gib_per_gpu * safeGpuCount);
            }}
          >
            {models.map((item) => (
              <option key={item.model} value={item.model}>{item.model.replace("NVIDIA GeForce ", "")}</option>
            ))}
          </select>
        </label>
        <label>
          <span>GPU count</span>
          <input
            type="number"
            min={1}
            max={maxGpus}
            value={gpuCount}
            onChange={(event) => setGpuCount(Number(event.target.value) || 1)}
          />
        </label>
        <label>
          <span>Reserved hours</span>
          <input
            type="number"
            min={0}
            step={1}
            value={hours}
            onChange={(event) => setHours(Math.max(0, Number(event.target.value) || 0))}
          />
        </label>
        <label>
          <span>Total SSD (GiB)</span>
          <input
            type="number"
            min={includedStorage}
            step={1}
            value={safeStorage}
            onChange={(event) => setStorageGib(Number(event.target.value) || includedStorage)}
          />
        </label>
      </div>
      <div className="docs-calculator-result" aria-live="polite">
        <span className="docs-calculator-icon"><Calculator size={20} aria-hidden="true" /></span>
        <div>
          <p>Estimated cost</p>
          <strong>{formatUsd(total, 4)}</strong>
          <small>
            {safeGpuCount} × {model.model.replace("NVIDIA GeForce ", "")} for {safeHours} h
          </small>
        </div>
        <dl>
          <div><dt>GPU time</dt><dd>{formatUsd(gpuCost, 4)}</dd></div>
          <div><dt>Additional SSD</dt><dd>{formatUsd(extraCost, 4)}</dd></div>
          <div><dt>Hourly rate</dt><dd>{formatUsd((model.gpu_hour_usd * safeGpuCount) + extraPerHour, 4)}/h</dd></div>
          <div><dt>Storage-only hourly rate</dt><dd>{formatUsd(model.additional_storage_rates.per_gib_month_usd * safeStorage / model.additional_storage_rates.hours_per_month, 4)}/h</dd></div>
        </dl>
      </div>
      <p className="docs-dynamic-note">
        Estimate only. The accepted deployment quote is authoritative and accounts for the exact host package, lifecycle and metering. A quick reference for one {safeHours}-hour stopped period is {formatUsd(stoppedStorageCost, 4)} in retained-storage cost for the selected SSD. <a href="/gpus">Compare live GPU capacity <ExternalLink size={13} aria-hidden="true" /></a>
      </p>
    </div>
  );
}

function ModelCatalog() {
  const catalog = useApi<ModelCatalogResponse>("/api/v1/public/models");
  const [query, setQuery] = useState("");
  const [workload, setWorkload] = useState("all");
  const models = catalog.data?.models ?? [];
  const workloads = useMemo(
    () => Array.from(new Set(models.map((model) => model.workload).filter(Boolean))).sort(),
    [models]
  );
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    return models.filter((model) => {
      if (workload !== "all" && model.workload !== workload) return false;
      if (!needle) return true;
      return [
        model.name,
        model.family,
        model.workload,
        model.license,
        model.precision,
        model.runtime_compatibility,
        model.cache_availability,
        ...model.supported_gpu_models,
        ...model.configurations.map((item) => item.template_name ?? ""),
        ...model.configurations.map((item) => item.parallelism ?? ""),
      ].join(" ").toLowerCase().includes(needle);
    });
  }, [models, query, workload]);

  if (catalog.loading && !catalog.data) return <LoadingBlock label="Loading qualified models" />;
  if (catalog.error) {
    return <ErrorState title="Model catalog unavailable" message={catalog.error.message} retry={catalog.reload} />;
  }
  return (
    <div className="docs-model-catalog">
      <div className="docs-model-tools">
        <label className="docs-model-search">
          <Search size={16} aria-hidden="true" />
          <span className="sr-only">Search qualified models</span>
          <input
            type="search"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search model, family, GPU or license"
          />
        </label>
        <label>
          <span className="sr-only">Filter by workload</span>
          <select value={workload} onChange={(event) => setWorkload(event.target.value)}>
            <option value="all">All workloads</option>
            {workloads.map((item) => <option key={item} value={item}>{item.replace(/-/g, " ")}</option>)}
          </select>
        </label>
        <span className="docs-model-count" aria-live="polite">
          {filtered.length} of {models.length} models
        </span>
      </div>
      {filtered.length === 0 ? (
        <div className="docs-empty">
          <strong>No qualified model matches those filters.</strong>
          <p>Clear the search or choose another workload.</p>
        </div>
      ) : (
        <div className="docs-model-grid">
          {filtered.map((model) => (
            <article key={model.id} className="docs-model-card">
              <div className="docs-model-card-head">
                <div>
                  <p className="docs-kicker">{publicSafeText(model.family, "Model")} · v{model.version}</p>
                  <h3>{model.name}</h3>
                </div>
                <span className={`docs-status ${model.deployable ? "is-ready" : "is-muted"}`}>
                  {model.deployable ? "Deployable" : model.available ? "Not currently deployable" : "Unavailable"}
                </span>
              </div>
              <p>{publicSafeText(model.runtime_compatibility, "Qualified runtime")}</p>
              <dl className="docs-model-facts">
                <div><dt>Workload</dt><dd>{model.workload.replace(/-/g, " ")}</dd></div>
                <div><dt>Precision</dt><dd>{publicSafeText(model.precision, "—")}</dd></div>
                <div><dt>Required VRAM</dt><dd>{model.required_vram_gb} GiB</dd></div>
                <div><dt>Recommended VRAM</dt><dd>{model.recommended_vram_gb} GiB</dd></div>
                <div><dt>Artifact</dt><dd>{formatBytes(model.artifact_bytes)}</dd></div>
                <div><dt>License</dt><dd>{publicSafeText(model.license, "Review model license")}</dd></div>
                <div><dt>Cache</dt><dd>{model.cache_availability.replace(/_/g, " ")}</dd></div>
                <div><dt>GPU families</dt><dd>{model.supported_gpu_models.map((item) => item.replace("NVIDIA GeForce ", "")).join(", ")}</dd></div>
              </dl>
              <div className="docs-model-configs">
                <strong>Qualified configurations</strong>
                {model.configurations.length === 0 ? (
                  <p>No active deployment configuration is available.</p>
                ) : (
                  <div className="docs-table-wrap" tabIndex={0} role="region" aria-label={`${model.name} configurations`}>
                    <table className="docs-table docs-model-table">
                      <thead>
                        <tr><th scope="col">GPUs</th><th scope="col">Mode</th><th scope="col">Context</th><th scope="col">Rate</th></tr>
                      </thead>
                      <tbody>
                        {model.configurations.map((configuration) => (
                          <tr key={configuration.id}>
                            <td>{configuration.gpu_count} × {configuration.gpu_model.replace("NVIDIA GeForce ", "")}</td>
                            <td>{publicSafeText(configuration.parallelism, "single")}</td>
                            <td>{configuration.context_length ? configuration.context_length.toLocaleString("en-US") : "—"}</td>
                            <td>{formatUsd(configuration.hourly_usd)}/h</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
              {!model.deployable && model.disabled_reason && (
                <p className="docs-model-disabled">{publicSafeText(model.disabled_reason, "This configuration is not currently available.")}</p>
              )}
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

function PlatformStatusPanel() {
  const status = useApi<PlatformStatus>("/api/v1/public/status");
  if (status.loading && !status.data) return <LoadingBlock label="Reading fleet status" />;
  if (status.error) {
    return <ErrorState title="Status unavailable" message={status.error.message} retry={status.reload} />;
  }
  const data = status.data;
  if (!data) return null;
  return (
    <div className="docs-status-panel">
      <div className="docs-status-panel-head">
        <div>
          <p className="docs-kicker">Live public snapshot</p>
          <h3>Compute availability</h3>
        </div>
        <span>Checked {formatDate(data.checked_at)}</span>
      </div>
      <dl>
        <div><dt>GPU hosts online</dt><dd>{data.fleet.hosts_online} / {data.fleet.hosts_total}</dd></div>
        <div><dt>Hardware-qualified GPUs</dt><dd>{data.fleet.hardware_qualified_gpus}</dd></div>
        <div><dt>Available GPUs now</dt><dd>{data.fleet.currently_available_gpus}</dd></div>
        <div><dt>Reserved or rented</dt><dd>{data.fleet.reserved_or_rented_gpus}</dd></div>
      </dl>
      <p className="docs-dynamic-note">
        This is a point-in-time catalog snapshot. The scheduler rechecks exact capacity when a deployment is submitted.
      </p>
    </div>
  );
}

export function DocsDynamic({ name }: { name: string }) {
  if (name === "pricing-table") return <PricingTable />;
  if (name === "pricing-calculator") return <PricingCalculator />;
  if (name === "model-catalog") return <ModelCatalog />;
  if (name === "architecture-diagram") return <ArchitectureDiagram />;
  if (name === "platform-status") return <PlatformStatusPanel />;
  return null;
}
