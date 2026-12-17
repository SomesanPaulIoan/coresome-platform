import React, { useEffect, useMemo, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CircuitBoard,
  Cpu,
  HardDrive,
  KeyRound,
  MemoryStick,
  Rocket,
  Server,
  ShieldCheck,
  TerminalSquare
} from "lucide-react";
import {
  api,
  ApiError,
  formatUsd,
  newIdempotencyKey
} from "./api";
import {
  Badge,
  Button,
  Card,
  ErrorState,
  Field,
  LinkButton,
  LoadingBlock,
  Notice,
  PageHeader
} from "./components";
import { useApi } from "./hooks";
import { Link, useRouter } from "./router";
import type {
  ConfigurationConstraints,
  OffersResponse,
  SshKey,
  Template,
  User
} from "./types";

export function DeployPage({ user }: { user: User }) {
  const { query, navigate } = useRouter();
  const offers = useApi<OffersResponse>("/api/v1/public/offers");
  const templates = useApi<{ templates: Template[] }>("/api/v1/public/templates");
  const keys = useApi<{ ssh_keys: SshKey[] }>("/api/v1/account/ssh-keys");
  const [step, setStep] = useState(1);
  const [offerId, setOfferId] = useState(query.get("offer") ?? "");
  const [gpuCount, setGpuCount] = useState(1);
  const [templateId, setTemplateId] = useState("");
  const [name, setName] = useState("");
  const [sshKeyId, setSshKeyId] = useState("");
  const [vcpus, setVcpus] = useState(4);
  const [memoryMb, setMemoryMb] = useState(8192);
  const [storageGb, setStorageGb] = useState(20);
  const [envText, setEnvText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [idempotencyKey, setIdempotencyKey] = useState(newIdempotencyKey);
  const [limitNotice, setLimitNotice] = useState("");
  const selectedOffer = offers.data?.offers.find((offer) => offer.id === offerId);
  const selectedTemplate = templates.data?.templates.find(
    (template) => template.id === templateId
  );
  const constraintPath =
    offerId && templateId && gpuCount
      ? `/api/v1/public/configuration?offer_id=${encodeURIComponent(offerId)}&template_id=${encodeURIComponent(templateId)}&gpu_count=${gpuCount}`
      : null;
  const constraints = useApi<ConfigurationConstraints>(constraintPath);

  useEffect(() => {
    if (offers.data?.offers.length && !offerId) {
      const firstDeployable = offers.data.offers.find((offer) => offer.deployable);
      if (firstDeployable) setOfferId(firstDeployable.id);
    }
  }, [offers.data, offerId]);

  useEffect(() => {
    if (!selectedOffer) return;
    if (gpuCount > selectedOffer.max_gpu_count) {
      setGpuCount(selectedOffer.max_gpu_count);
    }
    setTemplateId("");
    constraints.reload();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [offerId]);

  useEffect(() => {
    setTemplateId("");
  }, [gpuCount]);

  useEffect(() => {
    if (!constraints.data) return;
    setVcpus(constraints.data.suggested.vcpus);
    setMemoryMb(constraints.data.suggested.memory_mb);
    setStorageGb(constraints.data.suggested.storage_gb);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    constraints.data?.offer_id,
    constraints.data?.template_id,
    constraints.data?.gpu_count
  ]);

  useEffect(() => {
    if (sshKeyId || !keys.data?.ssh_keys.length) return;
    setSshKeyId(keys.data.ssh_keys[0].id);
  }, [keys.data, sshKeyId]);

  const compatibleTemplates = useMemo(
    () =>
      templates.data?.templates.filter(
        (template) =>
          template.available_for_internal_testing &&
          template.min_gpu_count <= gpuCount &&
          template.max_gpu_count >= gpuCount &&
          (!selectedOffer ||
            template.qualified_models.includes(selectedOffer.model))
      ) ?? [],
    [templates.data, gpuCount, selectedOffer]
  );

  useEffect(() => {
    if (
      templateId &&
      !compatibleTemplates.some((template) => template.id === templateId)
    ) {
      setTemplateId("");
    }
  }, [compatibleTemplates, templateId]);

  function parseEnv(): Record<string, string> {
    const result: Record<string, string> = {};
    for (const [index, raw] of envText.split("\n").entries()) {
      const line = raw.trim();
      if (!line || line.startsWith("#")) continue;
      const separator = line.indexOf("=");
      if (separator < 1) {
        throw new Error(`Environment line ${index + 1} must use KEY=value`);
      }
      const key = line.slice(0, separator).trim();
      const value = line.slice(separator + 1);
      if (!/^[A-Za-z_][A-Za-z0-9_]*$/.test(key)) {
        throw new Error(`Environment line ${index + 1} has an invalid name`);
      }
      result[key] = value;
    }
    return result;
  }

  async function deploy() {
    if (!selectedOffer || !selectedTemplate || !sshKeyId) {
      setError("Complete the offer, template, and SSH key selections first.");
      return;
    }
    if (!name.trim()) {
      setError("Enter an instance name.");
      return;
    }
    let env: Record<string, string>;
    try {
      env = parseEnv();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Invalid environment.");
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
          offer_id: offerId,
          template_id: templateId,
          gpu_count: gpuCount,
          vcpus,
          memory_mb: memoryMb,
          storage_gb: storageGb,
          ssh_key_id: sshKeyId,
          env
        }
      });
      navigate(`/dashboard/instances/${deployment.id}`);
    } catch (caught) {
      if (caught instanceof ApiError) {
        setError(caught.message);
        if (
          caught.code === "OFFER_CHANGED" ||
          caught.code === "RESOURCE_LIMIT_CHANGED"
        ) {
          setLimitNotice(caught.message);
          setIdempotencyKey(newIdempotencyKey());
          offers.reload();
          constraints.reload();
        }
      } else {
        setError("Deployment could not be submitted.");
      }
    } finally {
      setBusy(false);
    }
  }

  if (!user.can_deploy) {
    return (
      <main className="page">
        <div className="container narrow">
          <PageHeader
            eyebrow="Deploy"
            title="Infrastructure access is not active yet."
            description="Approved internal accounts with verified email may deploy compute."
          />
          <Notice tone="warning" title="Account approval required">
            This account is <strong>{user.status}</strong>
            {user.email_verified ? "" : " and email verification is incomplete"}.
            An administrator must approve the account before a request can reach
            the scheduler.
          </Notice>
          <LinkButton to="/dashboard" variant="secondary">
            Return to dashboard
          </LinkButton>
        </div>
      </main>
    );
  }

  return (
    <main className="deploy-page">
      <div className="container">
        <PageHeader
          eyebrow="Instance wizard"
          title="Configure your GPU instance."
          description="Every choice is validated again inside the scheduler's atomic reservation transaction."
          actions={
            <LinkButton to="/gpus" variant="quiet">
              <ArrowLeft size={15} /> GPU marketplace
            </LinkButton>
          }
        />
        <ol className="wizard-steps" aria-label="Deployment steps">
          {[
            "GPU",
            "Template",
            "Resources",
            "Access & review"
          ].map((label, index) => (
            <li
              key={label}
              className={step === index + 1 ? "active" : step > index + 1 ? "complete" : ""}
            >
              <span>{step > index + 1 ? <Check size={14} /> : index + 1}</span>
              {label}
            </li>
          ))}
        </ol>
        {limitNotice && (
          <Notice tone="warning" title="Availability changed">
            {limitNotice}
          </Notice>
        )}
        {(offers.loading || templates.loading) && <LoadingBlock />}
        {(offers.error || templates.error) && (
          <ErrorState
            message={offers.error?.message ?? templates.error?.message ?? ""}
            retry={() => {
              offers.reload();
              templates.reload();
            }}
          />
        )}
        {offers.data && templates.data && (
          <div className="deploy-layout">
            <div className="deploy-main">
              {step === 1 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 1</p>
                      <h2>Choose a live GPU offer</h2>
                      <p>Each offer is one physical host and one GPU model.</p>
                    </div>
                  </div>
                  <div className="wizard-offers">
                    {offers.data.offers.map((offer) => (
                      <button
                        key={offer.id}
                        type="button"
                        className={`wizard-offer ${offerId === offer.id ? "selected" : ""}`}
                        disabled={!offer.deployable}
                        onClick={() => setOfferId(offer.id)}
                      >
                        <span className="gpu-chip"><CircuitBoard size={19} /></span>
                        <span>
                          <strong>{offer.model.replace("NVIDIA GeForce ", "")}</strong>
                          <small>{offer.location}</small>
                        </span>
                        <span className="wizard-offer-price">
                          <strong>{formatUsd(offer.price.gpu_hour_usd)}</strong>
                          <small>GPU/hour</small>
                        </span>
                        <Badge tone={offer.deployable ? "green" : "amber"}>
                          {offer.available_count} available
                        </Badge>
                      </button>
                    ))}
                  </div>
                  {selectedOffer && (
                    <div className="quantity-picker">
                      <div>
                        <h3>GPU quantity</h3>
                        <p>
                          Select up to {selectedOffer.max_gpu_count} compatible
                          GPUs on the same host.
                        </p>
                      </div>
                      <div className="segmented">
                        {selectedOffer.supported_gpu_counts.map((count) => (
                          <button
                            key={count}
                            type="button"
                            className={gpuCount === count ? "active" : ""}
                            onClick={() => setGpuCount(count)}
                          >
                            {count}
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </Card>
              )}
              {step === 2 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 2</p>
                      <h2>Select a qualified template</h2>
                      <p>
                        Only internally qualified templates appear here. Commercial
                        signature enforcement still blocks public launch.
                      </p>
                    </div>
                  </div>
                  <div className="template-options">
                    {compatibleTemplates.map((template) => (
                      <button
                        key={template.id}
                        type="button"
                        className={`template-option ${templateId === template.id ? "selected" : ""}`}
                        onClick={() => setTemplateId(template.id)}
                      >
                        <span className="icon-tile"><TerminalSquare size={19} /></span>
                        <span>
                          <strong>{template.name}</strong>
                          <small>{template.description}</small>
                        </span>
                        <Badge tone="green">Qualified internally</Badge>
                      </button>
                    ))}
                  </div>
                  {compatibleTemplates.length === 0 && (
                    <Notice tone="warning">
                      No template is qualified for this offer and GPU count.
                    </Notice>
                  )}
                  {selectedTemplate && (
                    <Notice tone="info" title="Qualification scope">
                      {selectedTemplate.qualification_note}
                    </Notice>
                  )}
                </Card>
              )}
              {step === 3 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 3</p>
                      <h2>Reserve CPU, RAM, and local SSD</h2>
                      <p>
                        Limits come from the scheduler's current GPU-proportional
                        fair-share snapshot.
                      </p>
                    </div>
                  </div>
                  {constraints.loading && <LoadingBlock />}
                  {constraints.error && (
                    <ErrorState
                      message={constraints.error.message}
                      retry={constraints.reload}
                    />
                  )}
                  {constraints.data && (
                    <div className="resource-form">
                      <ResourceSlider
                        icon={<Cpu size={18} />}
                        label="vCPU"
                        value={vcpus}
                        min={constraints.data.limits.min_vcpus}
                        max={constraints.data.limits.max_vcpus}
                        step={1}
                        unit="vCPU"
                        onChange={setVcpus}
                      />
                      <ResourceSlider
                        icon={<MemoryStick size={18} />}
                        label="System RAM"
                        value={memoryMb / 1024}
                        min={constraints.data.limits.min_memory_mb / 1024}
                        max={constraints.data.limits.max_memory_mb / 1024}
                        step={1}
                        unit="GiB"
                        onChange={(value) => setMemoryMb(Math.round(value * 1024))}
                      />
                      <ResourceSlider
                        icon={<HardDrive size={18} />}
                        label="Local encrypted SSD"
                        value={storageGb}
                        min={constraints.data.limits.min_storage_gb}
                        max={constraints.data.limits.max_storage_gb}
                        step={1}
                        unit="GiB"
                        onChange={setStorageGb}
                      />
                    </div>
                  )}
                </Card>
              )}
              {step === 4 && (
                <Card className="wizard-card">
                  <div className="card-heading">
                    <div>
                      <p className="eyebrow">Step 4</p>
                      <h2>Access and final review</h2>
                      <p>The SSH key and public key remain tied to your account.</p>
                    </div>
                  </div>
                  {keys.loading && <LoadingBlock />}
                  {keys.error && (
                    <ErrorState message={keys.error.message} retry={keys.reload} />
                  )}
                  <div className="review-form">
                    <Field label="Instance name" htmlFor="instance-name">
                      <input
                        id="instance-name"
                        maxLength={80}
                        required
                        value={name}
                        placeholder="training-run-01"
                        onChange={(event) => setName(event.target.value)}
                      />
                    </Field>
                    <Field
                      label="SSH public key"
                      htmlFor="instance-key"
                      hint="You can add another public key from Account → SSH keys."
                    >
                      <select
                        id="instance-key"
                        value={sshKeyId}
                        required
                        onChange={(event) => setSshKeyId(event.target.value)}
                      >
                        <option value="">Select a key</option>
                        {keys.data?.ssh_keys.map((key) => (
                          <option key={key.id} value={key.id}>
                            {key.name} · {key.fingerprint}
                          </option>
                        ))}
                      </select>
                    </Field>
                    {!keys.loading && keys.data?.ssh_keys.length === 0 && (
                      <Notice tone="warning">
                        Add an SSH public key in{" "}
                        <Link to="/dashboard/ssh-keys">Account settings</Link>{" "}
                        before deploying.
                      </Notice>
                    )}
                    <Field
                      label="Optional non-secret environment variables"
                      htmlFor="instance-env"
                      hint="One KEY=value per line. Do not place passwords, tokens, or private keys here."
                    >
                      <textarea
                        id="instance-env"
                        rows={4}
                        value={envText}
                        placeholder="HF_HOME=/workspace/huggingface&#10;OMP_NUM_THREADS=8"
                        onChange={(event) => setEnvText(event.target.value)}
                      />
                    </Field>
                    <Notice tone="warning" title="Local storage is ephemeral">
                      The selected SSD is local to this physical host. It persists
                      across stop/start, and is permanently destroyed on
                      termination.
                    </Notice>
                    {error && <p className="form-error" role="alert">{error}</p>}
                  </div>
                </Card>
              )}
              <div className="wizard-nav">
                <Button
                  variant="secondary"
                  disabled={step === 1}
                  onClick={() => setStep(step - 1)}
                >
                  <ArrowLeft size={15} /> Back
                </Button>
                {step < 4 ? (
                  <Button
                    onClick={() => setStep(step + 1)}
                    disabled={
                      (step === 1 && !selectedOffer) ||
                      (step === 2 && !selectedTemplate) ||
                      (step === 3 && (!constraints.data || constraints.loading))
                    }
                  >
                    Continue <ArrowRight size={15} />
                  </Button>
                ) : (
                  <Button size="lg" onClick={deploy} disabled={busy}>
                    <Rocket size={16} />
                    {busy ? "Reserving resources…" : "Deploy through scheduler"}
                  </Button>
                )}
              </div>
            </div>
            <aside className="deploy-summary">
              <Card>
                <p className="eyebrow">Configuration summary</p>
                {selectedOffer ? (
                  <>
                    <h2>{selectedOffer.model.replace("NVIDIA GeForce ", "")}</h2>
                    <p>{gpuCount} GPU{gpuCount > 1 ? "s" : ""} · {selectedOffer.location}</p>
                    <dl>
                      <div><dt>Template</dt><dd>{selectedTemplate?.name ?? "Not selected"}</dd></div>
                      <div><dt>vCPU</dt><dd>{vcpus}</dd></div>
                      <div><dt>System RAM</dt><dd>{memoryMb / 1024} GiB</dd></div>
                      <div><dt>Local SSD</dt><dd>{storageGb} GiB</dd></div>
                      <div><dt>Aggregate VRAM</dt><dd>{constraints.data?.aggregate_vram_gb ?? selectedOffer.vram_per_gpu_gb * gpuCount} GB</dd></div>
                    </dl>
                    <div className="estimate-box">
                      <span>Estimated hourly</span>
                      <strong>
                        {formatUsd(
                          constraints.data?.estimate.hourly_usd ??
                            selectedOffer.price.gpu_hour_usd * gpuCount
                        )}
                      </strong>
                      <small>
                        {formatUsd(
                          constraints.data?.estimate.daily_usd ??
                            selectedOffer.price.gpu_hour_usd * gpuCount * 24
                        )}{" "}
                        per day
                      </small>
                      <Badge tone="amber">Simulated test pricing</Badge>
                    </div>
                    <p className="summary-note">
                      <ShieldCheck size={15} /> Resource limits are revalidated
                      atomically at deploy time.
                    </p>
                  </>
                ) : (
                  <p>Select a GPU offer to begin.</p>
                )}
              </Card>
              <Card className="summary-help">
                <h3><Server size={17} /> What gets reserved</h3>
                <p>
                  Exact GPU UUIDs, CPU, RAM, encrypted local storage, and one SSH
                  port are claimed together in the authoritative scheduler.
                </p>
              </Card>
            </aside>
          </div>
        )}
      </div>
    </main>
  );
}

function ResourceSlider({
  icon,
  label,
  value,
  min,
  max,
  step,
  unit,
  onChange
}: {
  icon: React.ReactNode;
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  unit: string;
  onChange: (value: number) => void;
}) {
  const safeValue = Math.min(Math.max(value, min), max);
  return (
    <div className="resource-slider">
      <div className="resource-slider-head">
        <span className="metric-icon">{icon}</span>
        <div><strong>{label}</strong><small>Minimum {min} {unit} · Maximum {max} {unit}</small></div>
        <div className="number-input">
          <input
            type="number"
            value={Math.round(safeValue)}
            min={min}
            max={max}
            step={step}
            aria-label={`${label} value`}
            onChange={(event) => onChange(Number(event.target.value))}
          />
          <span>{unit}</span>
        </div>
      </div>
      <input
        type="range"
        value={safeValue}
        min={min}
        max={max}
        step={step}
        aria-label={`${label} slider`}
        onChange={(event) => onChange(Number(event.target.value))}
      />
    </div>
  );
}
