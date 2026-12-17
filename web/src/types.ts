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
  gpu_hour_usd: number;
  vcpu_hour_usd: number;
  memory_gb_hour_usd: number;
  storage_gb_hour_usd: number;
  currency: "USD";
  test_pricing: boolean;
};

export type Offer = {
  id: string;
  model: string;
  vram_per_gpu_mb: number;
  vram_per_gpu_gb: number;
  available_count: number;
  hardware_qualified_count: number;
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
    currently_available_gpus: number;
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
    max_vcpus: number;
    max_memory_mb: number;
    max_storage_gb: number;
    min_vcpus: number;
    min_memory_mb: number;
    min_storage_gb: number;
  };
  suggested: {
    gpu_count: number;
    vcpus: number;
    memory_mb: number;
    storage_gb: number;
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
  pricing: Array<
    Price & { model: string; active: boolean; updated_at: string }
  >;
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
