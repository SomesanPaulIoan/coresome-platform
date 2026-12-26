import React, { useMemo, useState } from "react";
import { Calculator, ExternalLink, RotateCw, Search } from "lucide-react";
import { ErrorState, LinkButton, LoadingBlock } from "../components";
import { formatBytes, formatDate, formatUsd } from "../api";
import { useApi } from "../hooks";
import type { ModelCatalogResponse, ModelConfiguration, PlatformStatus } from "../types";

type PricingModel = {
  model: string;
  currency: "USD";
  gpu_hour_usd: number;
  included_system_ram_gib_per_gpu?: number;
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
  included_resources_effective_at?: string | null;
  adaptive_cpu_effective_at?: string | null;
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
              <th scope="col">System RAM / GPU</th>
              <th scope="col">Included SSD / GPU</th>
            </tr>
          </thead>
          <tbody>
            {models.map((model) => (
              <tr key={model.model}>
                <td><strong>{model.model.replace("NVIDIA GeForce ", "")}</strong></td>
                <td>{formatUsd(model.gpu_hour_usd)} / hour</td>
                <td>{pricing.data?.adaptive_cpu_effective_at ? "Up to 8 vCPU" : `${model.standard_package.vcpus_per_gpu} vCPU`}</td>
                <td>{model.included_system_ram_gib_per_gpu
                  ? `${model.included_system_ram_gib_per_gpu} GiB`
                  : `${model.standard_package.ram_ratio_to_nominal_vram} × nominal VRAM`}</td>
                <td>{pricing.data?.included_resources_effective_at ? "Included in deployment quote" : `${model.standard_package.included_storage_gib_per_gpu} GiB`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function PricingCalculator() {
  const pricing = useApi<PricingResponse>("/api/v1/public/pricing");
  const models = pricing.data?.models ?? [];
  const [selectedModel, setSelectedModel] = useState("");
  const [gpuCount, setGpuCount] = useState(1);
  const [hours, setHours] = useState(24);
  const maximum = pricing.data?.standard_package_policy.max_gpus_per_allocation ?? 64;
  const model = models.find((item) => item.model === selectedModel) ?? models[0];
  const count = Math.max(1, Math.min(maximum, Math.trunc(gpuCount) || 1));
  const duration = Math.max(0, hours || 0);
  if (pricing.loading && !pricing.data) return <LoadingBlock label="Loading cost calculator" />;
  if (pricing.error) return <ErrorState title="Calculator unavailable" message={pricing.error.message} retry={pricing.reload} />;
  if (!model) return null;
  const hourly = model.gpu_hour_usd * count;
  return (
    <div className="docs-calculator">
      <div className="docs-calculator-grid">
        <label><span>GPU model</span>
          <select value={model.model} onChange={(event) => setSelectedModel(event.target.value)}>
            {models.map((item) => <option key={item.model} value={item.model}>{item.model.replace("NVIDIA GeForce ", "")}</option>)}
          </select>
        </label>
        <label><span>GPU count</span><input type="number" min={1} max={maximum} step={1} value={gpuCount} onChange={(event) => setGpuCount(Number(event.target.value))} /></label>
        <label><span>Running hours</span><input type="number" min={0} step="any" value={hours} onChange={(event) => setHours(Number(event.target.value))} /></label>
      </div>
      <dl className="docs-calculator-result">
        <div><dt>GPU compute per hour</dt><dd>{formatUsd(hourly, 4)}</dd></div>
        <div><dt>Estimated GPU compute</dt><dd>{formatUsd(hourly * duration, 2)}</dd></div>
      </dl>
      <p className="docs-dynamic-note">The deployment quote shows included SSD capacity and the terms that apply when stopped.</p>
    </div>
  );
}

const parallelModes: Record<string, string> = {
  single: "Single GPU",
  tensor_parallel: "Tensor parallel",
  pipeline_parallel: "Pipeline parallel",
  data_parallel: "Independent replicas",
  tensor_data_parallel: "Replicated tensor groups",
};

function modelDeploymentPath(model: string, configuration: ModelConfiguration) {
  const params = new URLSearchParams({
    model,
    offer: configuration.offer_id,
    count: String(configuration.gpu_count),
  });
  if (configuration.configuration_id) params.set("configuration", configuration.configuration_id);
  return `/deploy?${params}`;
}

function ModelCatalog() {
  const catalog = useApi<ModelCatalogResponse>("/api/v1/public/models");
  const [query, setQuery] = useState("");
  const [workload, setWorkload] = useState("all");
  const [availableOnly, setAvailableOnly] = useState(false);
  const [gpuCount, setGpuCount] = useState("");
  const [minVram, setMinVram] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const models = catalog.data?.models ?? [];
  const workloads = useMemo(
    () => Array.from(new Set(models.map((model) => model.workload).filter(Boolean))).sort(),
    [models]
  );
  const gpuCounts = useMemo(() => Array.from(new Set(
    models.flatMap((model) => model.configurations.map((item) => item.gpu_count)),
  )).sort((a, b) => a - b), [models]);
  const filtered = useMemo(() => {
    const needle = query.trim().toLowerCase();
    const filterHardware = Boolean(gpuCount || minVram || maxPrice);
    return models.flatMap((model) => {
      if (workload !== "all" && model.workload !== workload) return [];
      const configurations = model.configurations.filter((item) =>
        (!gpuCount || item.gpu_count === Number(gpuCount)) &&
        (!minVram || item.aggregate_vram_gb >= Number(minVram)) &&
        (!maxPrice || item.hourly_usd <= Number(maxPrice)) &&
        (!availableOnly || item.available === true),
      );
      if ((filterHardware || availableOnly) && configurations.length === 0) return [];
      const attributes = [
        model.name,
        model.family,
        model.workload,
        model.license,
        model.precision,
        model.runtime_compatibility,
        model.cache_availability,
        ...model.supported_gpu_models,
        ...configurations.map((item) => item.template_name ?? ""),
        ...configurations.map((item) => item.parallelism ?? ""),
      ].join(" ").toLowerCase();
      if (needle && !attributes.includes(needle)) return [];
      return [{
        model, configurations,
        available: model.deployable && configurations.some((item) => item.available === true),
      }];
    }).sort((left, right) =>
      Number(right.available) - Number(left.available)
      || Number(Boolean(right.model.compatible)) - Number(Boolean(left.model.compatible)),
    );
  }, [models, query, workload, availableOnly, gpuCount, minVram, maxPrice]);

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
        <label className="docs-model-availability">
          <input type="checkbox" checked={availableOnly} onChange={(event) => setAvailableOnly(event.target.checked)} />
          Ready to deploy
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
        <details className="docs-model-hardware">
          <summary>GPU and price filters</summary>
          <div className="docs-model-hardware-fields">
            <label><span id="model-filter-gpu-count">GPU count</span>
              <select aria-labelledby="model-filter-gpu-count" value={gpuCount} onChange={(event) => setGpuCount(event.target.value)}>
                <option value="">Any count</option>
                {gpuCounts.map((count) => <option key={count} value={count}>{count}</option>)}
              </select>
            </label>
            <label>Minimum total VRAM (GiB)
              <input type="number" min={0} step="any" value={minVram} onChange={(event) => setMinVram(event.target.value)} />
            </label>
            <label>Maximum hourly rate (USD)
              <input type="number" min={0} step="any" value={maxPrice} onChange={(event) => setMaxPrice(event.target.value)} />
            </label>
          </div>
        </details>
      </div>
      {filtered.length === 0 ? (
        <div className="docs-empty">
          <strong>No models match those filters.</strong>
          <button type="button" className="docs-model-reset" onClick={() => {
            setQuery("");
            setWorkload("all");
            setAvailableOnly(false);
            setGpuCount("");
            setMinVram("");
            setMaxPrice("");
          }}>Clear filters</button>
        </div>
      ) : (
        <div className="docs-model-grid">
          {filtered.map(({ model, configurations, available }) => {
            const ready = configurations.filter((configuration) => configuration.available === true);
            const primary = ready.find((configuration) => configuration.recommended) ?? ready[0];
            const status = available
              ? "Ready to deploy"
              : model.compatible ? "Temporarily unavailable"
                : model.qualification_state === "pending" ? "Not yet qualified" : "Unavailable for deployment";
            return (
            <article key={model.id} className="docs-model-card">
              <div className="docs-model-card-head">
                <div>
                  <p className="docs-kicker">{publicSafeText(model.family, "Model")}</p>
                  <h3>{model.name}</h3>
                </div>
                <span className={`docs-status ${available ? "is-ready" : "is-muted"}`}>
                  {status}
                </span>
              </div>
              <p>{publicSafeText(model.runtime_compatibility, "Qualified runtime")}</p>
              <dl className="docs-model-facts">
                <div><dt>Workload</dt><dd>{model.workload.replace(/-/g, " ")}</dd></div>
                <div><dt>Precision</dt><dd>{publicSafeText(model.precision, "—")}</dd></div>
                <div><dt>Model files</dt><dd>{model.artifact_bytes > 0 ? formatBytes(model.artifact_bytes) : "Size unavailable"}</dd></div>
                <div><dt>License</dt><dd>{publicSafeText(model.license, "Review model license")}</dd></div>
              </dl>
              {available && primary && (
                <div className="docs-model-action">
                  <div>
                    <strong>{primary.gpu_count} × {primary.gpu_model.replace("NVIDIA GeForce ", "")}</strong>
                    <span>{primary.aggregate_vram_gb} GiB total VRAM</span>
                    <span>{formatUsd(primary.hourly_usd, 4)}/h · {primary.location}</span>
                  </div>
                  <LinkButton to={modelDeploymentPath(model.id, primary)} size="sm"
                    aria-label={`Configure ${model.name}`}>Configure</LinkButton>
                </div>
              )}
              {configurations.length > 0 && (
                <details className="docs-model-configs">
                  <summary>Tested configurations ({configurations.length})</summary>
                  <ul className="docs-model-options">
                    {configurations.map((configuration) => (
                      <li key={configuration.id}>
                        <div>
                          <strong>{configuration.gpu_count} × {configuration.gpu_model.replace("NVIDIA GeForce ", "")}</strong>
                          <span>{configuration.location}{configuration.parallelism && parallelModes[configuration.parallelism]
                            ? ` · ${parallelModes[configuration.parallelism]}` : ""}</span>
                          {configuration.context_length && <span>{configuration.context_length.toLocaleString("en-US")} token context</span>}
                          {!configuration.available && <span>{publicSafeText(configuration.availability_reason, "Temporarily unavailable")}</span>}
                        </div>
                        {configuration.available === true && (
                          <LinkButton to={modelDeploymentPath(model.id, configuration)} variant="secondary" size="sm"
                            aria-label={`Choose ${model.name} on ${configuration.gpu_count} ${configuration.gpu_model} in ${configuration.location}${configuration.parallelism && parallelModes[configuration.parallelism] ? ` with ${parallelModes[configuration.parallelism]}` : ""}`}>
                            {formatUsd(configuration.hourly_usd, 4)}/h
                          </LinkButton>
                        )}
                      </li>
                    ))}
                  </ul>
                </details>
              )}
              {!available && model.disabled_reason && (
                <p className="docs-model-disabled">{publicSafeText(model.disabled_reason, "This configuration is not currently available.")}</p>
              )}
            </article>
            );
          })}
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
