export type User = {
  id: string;
  email: string;
  display_name: string;
  role: "customer" | "admin";
  status: "PENDING" | "APPROVED" | "SUSPENDED" | "REJECTED";
  email_verified: boolean;
  can_deploy: boolean;
  credit_balance_usd: number;
  created_at: number;
  approved_at: number | null;
  last_login_at: number | null;
};

export type SessionResponse = {
  authenticated: boolean;
  user: User | null;
};

export type Price = {
  model?: string;
  pricing_version: number;
  policy_version: number;
  pricing_engine_version: number;
  gpu_hour_usd: number;
  additional_storage_gib_month_usd: number;
  standard_package: {
    vcpus_per_gpu: number;
    ram_ratio_to_nominal_vram: number;
    included_storage_gib_per_gpu: number;
  };
  currency: "USD";
  test_pricing: boolean;
  units: {
    gpu: "GPU-hour";
    vcpu: "vCPU";
    memory: "GiB";
    storage: "GiB";
    additional_storage: "GiB-month";
    hours_per_day: number;
    days_per_month: number;
    hours_per_month: number;
  };
  policy: {
    provisioning_charged: boolean;
    gpu_rental_includes_standard_package: boolean;
    cpu_ram_included_in_gpu_price: boolean;
    included_storage_in_gpu_price: boolean;
    additional_storage_billed_while_reserved: boolean;
    gpu_rental_charged_while_stopped: boolean;
    stopped_policy: string;
  };
};

export type PricingComponent = {
  id:
    | "gpu"
    | "cpu"
    | "memory"
    | "included_storage"
    | "additional_storage"
    | "storage";
  label: string;
  quantity: number;
  quantity_unit: string;
  unit_rate_usd: number;
  rate_unit: string;
  included: boolean;
  cost_per_minute_usd: number;
  cost_per_hour_usd: number;
  cost_per_24h_usd: number;
  cost_per_30d_usd: number;
  stopped_cost_per_hour_usd: number;
};

export type PricingQuote = {
  quote_id: string;
  engine_version: number;
  pricing_version: number;
  policy_version: number;
  model?: string;
  offer_id?: string;
  template_id?: string;
  calculated_at?: string;
  currency: "USD";
  test_pricing: boolean;
  legacy_snapshot: boolean;
  configuration: {
    gpu_count: number;
    vcpus: number;
    memory_mb: number;
    memory_gib: number;
    storage_gib: number;
    included_storage_gib: number;
    additional_storage_gib: number;
  };
  components: PricingComponent[];
  totals: {
    per_minute_usd: number;
    per_hour_usd: number;
    per_24h_usd: number;
    per_30d_usd: number;
  };
  stopped_totals: {
    per_minute_usd: number;
    per_hour_usd: number;
    per_24h_usd: number;
    per_30d_usd: number;
  };
  rates: Record<string, number>;
  standard_package:
    | {
        vcpus_per_gpu: number;
        nominal_vram_gib_per_gpu: number;
        ram_ratio_to_nominal_vram: number;
        ram_gib_per_gpu: number;
        included_storage_gib_per_gpu: number;
      }
    | Record<string, never>;
  units: Price["units"];
  policy: Price["policy"];
};

export type Offer = {
  id: string;
  model: string;
  vram_per_gpu_mb: number;
  vram_per_gpu_gb: number;
  available_count: number;
  hardware_qualified_count: number;
  standard_package_rentable_count: number;
  capacity_shortfall: number;
  reserved_or_rented_count: number;
  internal_only_count: number;
  max_gpu_count: number;
  supported_gpu_counts: number[];
  aggregate_vram_available_mb: number;
  aggregate_vram_available_gb: number;
  aggregate_vram_note: string;
  location: string;
  availability: "AVAILABLE" | "RESERVED" | "OFFLINE";
  deployable: boolean;
  available_vcpus: number;
  available_memory_gb: number;
  available_storage_gb: number;
  pcie_links: string[];
  price: Price;
  standard_package: {
    vcpus_per_gpu: number;
    nominal_vram_gib_per_gpu: number;
    ram_gib_per_gpu: number;
    included_storage_gib_per_gpu: number;
    additional_storage_gib_month_usd: number;
    included_in_gpu_price: true;
  };
  benchmarks: Record<string, string>;
  internal_testing_only: boolean;
};

export type OffersResponse = {
  offers: Offer[];
  count: number;
  filters: {
    models: string[];
    locations: string[];
    sort: string[];
  };
  access: string;
  generated_at: string;
};

export type PlatformStatus = {
  platform_state: string;
  public_launch_blocked: boolean;
  public_access: boolean;
  checked_at: string;
  fleet: {
    hosts_total: number;
    hosts_online: number;
    gpus_installed: number;
    hardware_qualified_gpus: number;
    standard_package_rentable_gpus: number;
    currently_available_gpus: number;
    standard_package_capacity_shortfall: number;
    reserved_or_rented_gpus: number;
    internal_only_gpus: number;
    physical_storage_available_bytes: number;
    cpu_models: string[];
  };
  services: {
    control_plane: boolean;
    gpu_agents: { online: number; total: number };
    customer_api: boolean;
  };
  launch_blockers: string[];
};

export type Template = {
  id: string;
  name: string;
  description: string;
  runtime_profile: string;
  qualification: "internal-qualified" | "pending";
  qualification_note: string;
  min_gpu_count: number;
  max_gpu_count: number;
  qualified_models: string[];
  available_for_internal_testing: boolean;
  deployable_for_current_account: boolean;
  commercial_supply_chain_qualified: boolean;
  internal_supply_chain_note: string;
};

export type ConfigurationConstraints = {
  offer_id: string;
  template_id: string;
  gpu_count: number;
  limits: {
    max_storage_gb: number;
    min_storage_gb: number;
    included_vcpus: number;
    included_memory_mb: number;
    included_storage_gb: number;
    available_standard_slots: number;
    guaranteed_host_capacity: number;
    max_additional_storage_gb: number;
  };
  suggested: {
    gpu_count: number;
    vcpus_included: number;
    memory_mb_included: number;
    storage_gb: number;
    additional_storage_gib: number;
  };
  estimate: {
    gpu_hour_usd: number;
    cpu_hour_usd: number;
    memory_hour_usd: number;
    storage_hour_usd: number;
    hourly_usd: number;
    daily_usd: number;
  };
  aggregate_vram_gb: number;
  quote: PricingQuote;
  standard_package: PricingQuote["standard_package"];
  vram_note: string;
  fair_share_note: string;
};

export type SshKey = {
  id: string;
  name: string;
  public_key: string;
  fingerprint: string;
  created_at: number;
  last_used_at: number | null;
};

export type ProgressStep = {
  id: string;
  label: string;
  state: "complete" | "active" | "pending";
};

export type DeploymentEvent = {
  id: number;
  kind: string;
  message: string;
  created_at: string;
};

export type SshConnection = {
  host: string;
  port: number;
  user: string;
  command: string;
  scp_example: string;
  sftp_command: string;
  private_path: string;
  publicly_exposed: false;
};

export type Deployment = {
  id: string;
  name: string;
  status: string;
  status_reason: string | null;
  gpu: {
    model: string;
    count: number;
    vram_per_gpu_mb: number;
    aggregate_vram_mb: number;
    aggregate_vram_note: string;
  };
  resources: {
    vcpus: number;
    memory_mb: number;
    storage_gb: number;
    storage_type: string;
  };
  template_id: string;
  location: string;
  created_at: string;
  updated_at: string;
  ready_at: string | null;
  terminated_at: string | null;
  estimated_cost_usd: number;
  hourly_estimate_usd: number;
  pricing: PricingQuote;
  pricing_test_data: boolean;
  ssh: SshConnection | null;
  stopped_resource_policy: string;
  terminated_data_policy: string;
  progress: ProgressStep[];
  events: DeploymentEvent[];
  infrastructure_events?: Array<{
    kind: string;
    message: string;
    created_at: string;
  }>;
};

export type MetricPoint = {
  collected_at: string;
  container_state: string | null;
  running: boolean;
  cpu_percent: number | null;
  memory_mb: number | null;
  storage_used_bytes: number | null;
  pids: number | null;
  network_rx_bytes: number | null;
  network_tx_bytes: number | null;
  upload_mbps: number | null;
  download_mbps: number | null;
};

export type GpuTelemetry = {
  model: string;
  utilization_percent: number | null;
  vram_used_mb: number | null;
  vram_total_mb: number;
  temperature_c: number | null;
  power_draw_w: number | null;
  power_limit_w: number | null;
  state: string;
};

export type MetricsResponse = {
  deployment_id: string;
  metrics: MetricPoint[];
  gpu: GpuTelemetry[];
  latest: MetricPoint | null;
  sampled_at: string;
  refresh_after_s: number;
};

export type BillingSummary = {
  simulated: true;
  notice: string;
  balance_usd: number;
  available_after_open_usage_usd: number;
  open_usage_usd: number;
  transactions: Array<{
    id: string;
    kind: string;
    amount_usd: number;
    description: string;
    reference_id: string | null;
    simulated: boolean;
    created_at: string;
  }>;
  usage: Array<{
    id: string;
    deployment_id: string;
    deployment_name: string;
    started_at: string;
    stopped_at: string | null;
    billable_seconds: number;
    gpu_seconds: number;
    gpu_count: number;
    gpu_models: string[];
    vcpus: number;
    memory_mb: number;
    storage_gb: number;
    cost_usd: number;
    charge_kind: "COMPUTE_RUNNING" | "STOPPED_RESERVATION" | "STORAGE";
    open: boolean;
    simulated: true;
  }>;
};

export type AuditEvent = {
  id: number;
  action: string;
  target_type: string | null;
  target_id: string | null;
  outcome: string;
  detail: Record<string, unknown>;
  created_at: string;
};

export type AdminOverview = {
  generated_at: string;
  infrastructure: {
    summary: Record<string, number>;
    hosts: Array<Record<string, unknown>>;
    gpus: Array<Record<string, unknown>>;
    infrastructure_events: Array<Record<string, unknown>>;
    operations: Record<string, unknown>;
    standard_package: {
      hardware_qualified_gpus: number;
      rentable_gpus: number;
      currently_available_gpus: number;
      capacity_shortfall: number;
    };
    standard_capacity: Array<{
      host_id: string;
      hardware_qualified_count: number;
      guaranteed_capacity: number;
      capacity_shortfall: number;
    }>;
  };
  customers: Array<{
    id: string;
    email: string;
    display_name: string;
    role: string;
    status: string;
    email_verified: boolean;
    balance_usd: number;
    created_at: string;
    approved_at: string | null;
    suspension_reason: string | null;
  }>;
  instances: Array<{
    id: string;
    customer_id: string;
    customer_email: string;
    name: string;
    status: string;
    model: string;
    gpu_count: number;
    host_id: string;
    location: string;
    template_id: string;
    vcpus: number;
    memory_mb: number;
    storage_gb: number;
    created_at: string;
    ready_at: string | null;
    estimated_cost_usd: number;
  }>;
  pricing: Array<Price & { model: string; active: boolean; updated_at: string }>;
  standard_package_policy: {
    vcpus_per_gpu: number;
    ram_ratio_to_nominal_vram: number;
    included_storage_gib_per_gpu: number;
    additional_storage_gib_month_usd: number;
    policy_version: number;
    updated_at: string;
  };
  templates: Array<{
    id: string;
    name: string;
    image: string;
    qualification: string;
    qualified_hosts: string[];
    min_gpu_count: number;
    max_gpu_count: number;
    qualification_note: string;
    active: boolean;
  }>;
  security_events: AuditEvent[];
  launch_state: {
    public_access: boolean;
    public_launch_blocked: boolean;
    blockers: string[];
  };
};
