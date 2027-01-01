export type User = {
  id: string;
  email: string;
  display_name: string;
  role: "customer" | "admin";
  status: "PENDING" | "APPROVED" | "SUSPENDED" | "REJECTED";
  email_verified: boolean;
  can_deploy: boolean;
  theme_preference?: "light" | "dark";
  created_at: string | number | null;
  approved_at: string | number | null;
  last_login_at: string | number | null;
  admin_origin?: string | null;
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
  additional_storage_rates?: {
    per_gib_month_usd: number;
    per_gib_30d_usd: number;
    per_gib_720h_usd: number;
    per_gib_24h_usd: number;
    per_gib_hour_usd: number;
    per_gib_minute_usd: number;
    hours_per_month: number;
    days_per_month: number;
  };
  standard_package: {
    vcpus_per_gpu: number;
    ram_ratio_to_nominal_vram: number;
    included_storage_gib_per_gpu: number;
  };
  currency: "USD";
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
    full_storage_billed_while_stopped?: boolean;
    adaptive_resource_package_supported?: boolean;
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
  resource_limits?: {
    cpu_policy_version?: number;
    minimum_vcpus_total: number;
    maximum_vcpus_total: number;
    recommended_vcpus_total: number;
  };
  gpu_model?: string | null;
  quote_id: string;
  quote_signature?: string;
  signature_expires_at?: number;
  engine_version: number;
  pricing_version: number;
  policy_version: number;
  model?: string;
  offer_id?: string;
  template_id?: string;
  model_configuration_id?: string | null;
  gpu_breakdown?: Array<{
    model: string;
    gpu_hour_usd: number;
    pricing_version: number;
  }>;
  calculated_at?: string;
  currency: "USD";
  legacy_snapshot: boolean;
  configuration: {
    gpu_count: number;
    vcpus: number;
    memory_mb: number;
    memory_gib: number;
    storage_gib: number;
    included_storage_gib: number;
    additional_storage_gib: number;
    standard_vcpus?: number;
    standard_memory_mb?: number;
    minimum_vcpus?: number;
    minimum_memory_mb?: number;
    adaptive_package?: boolean;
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
  pricing_mode: "single_model" | "mixed_rates";
  gpu_models: string[];
  vram_per_gpu_mb: number;
  vram_per_gpu_gb: number;
  available_count: number;
  hardware_qualified_count: number;
  currently_unclaimed_count?: number;
  capacity_note?: string;
  standard_package_rentable_count: number;
  capacity_shortfall: number;
  host_capacity_shortfall?: number;
  availability_details?: {
    host_online: boolean;
    hardware_qualified: number;
    standard_package_rentable: number;
    available_now: number;
    reserved_or_rented: number;
    internal_only: number;
    standard_package_capacity_shortfall: number;
  };
  availability_reasons?: string[];
  reserved_or_rented_count: number;
  internal_only_count: number;
  max_gpu_count: number;
  supported_gpu_counts: number[];
  aggregate_vram_available_mb: number;
  aggregate_vram_available_gb: number;
  aggregate_vram_note: string;
  location: string;
  location_id?: string | null;
  availability: "AVAILABLE" | "RESERVED" | "OFFLINE";
  deployable: boolean;
  available_vcpus: number;
  available_memory_gb: number;
  available_storage_gb: number;
  pcie_links: string[];
  price: Price;
  hourly_price_by_gpu_count?: Record<string, { hourly_usd: number; from: boolean }>;
  standard_package: {
    vcpus_per_gpu: number;
    nominal_vram_gib_per_gpu: number;
    ram_gib_per_gpu: number;
    included_storage_gib_per_gpu: number;
    additional_storage_gib_month_usd: number;
    min_vcpus_per_gpu: number;
    min_memory_gib_per_gpu: number;
    max_gpus_per_allocation: number;
    included_in_gpu_price: true;
  };
  benchmarks: Record<string, string>;
  internal_testing_only: boolean;
};

export type OffersResponse = {
  offers: Offer[];
  count: number;
  fleet: {
    qualified_gpu_count: number;
    available_gpu_count: number;
    hosts_with_offers: number;
  };
  filters: {
    models: string[];
    locations: string[];
    sort: string[];
  };
  access: string;
  generated_at: string;
};

export type ApplicationConfiguration = {
  included_vcpus?: number;
  included_memory_gib?: number;
  included_storage_gib?: number;
  offer_id: string;
  offer_model?: string;
  gpu_model: string;
  gpu_count: number;
  location: string;
  location_id?: string | null;
  vram_per_gpu_gb: number;
  aggregate_vram_gb: number;
  available_count: number;
  available?: boolean;
  availability_status?: "available" | "temporarily_unavailable";
  availability_reason?: string;
  hourly_usd: number;
  gpu_hourly_usd?: number;
  recommended: boolean;
  recommendation: string;
};

export type ApplicationCatalogEntry = {
  id: string;
  name: string;
  category: string;
  category_label: string;
  summary: string;
  description: string;
  action_label: string;
  browser_mode: "terminal" | "jupyter" | "guided" | "none";
  application_kind: "comfyui" | "ollama" | "audio" | "training" | null;
  models: Array<{
    id: string;
    name: string;
    license?: string;
    description?: string;
    note?: string;
  }>;
  qualification: "internal-qualified" | "production-qualified" | "pending";
  commercial_supply_chain_qualified?: boolean;
  qualification_note: string;
  featured: boolean;
  compatible?: boolean;
  deployable: boolean;
  disabled_reason: string;
  starting_hourly_usd: number | null;
  compatible_configurations: ApplicationConfiguration[];
};

export type ApplicationCatalogResponse = {
  apps: ApplicationCatalogEntry[];
  count: number;
  categories: Record<string, string>;
  generated_at: string;
  owned_infrastructure: true;
};

export type ModelConfiguration = {
  image_workspace?: { tier?: "Essential" | "Pro"; release: string; models: string[]; features: string[] };
  creative_workspace?: {
    studio_package?: boolean;
    hardware_available?: boolean;
    hardware_reason?: string;
    editor?: string;
    music?: boolean;
    effects?: boolean;
    tier: "Essential" | "Pro";
    models: Array<{ id: string; name: string; fps: number; image_conditioning: boolean; text_to_video: boolean;
      native_sizes: Array<{size: number[]; frames: number[]}> }>;
  };
  id: string;
  configuration_id?: string;
  template_id?: string;
  template_name?: string;
  offer_id: string;
  offer_model?: string;
  gpu_model: string;
  gpu_count: number;
  location: string;
  location_id?: string | null;
  vram_per_gpu_gb: number;
  aggregate_vram_gb: number;
  available_count: number;
  available?: boolean;
  availability_status?: "available" | "temporarily_unavailable";
  availability_reason?: string;
  parallelism?: string;
  parallel_size?: number;
  precision?: string;
  runtime_version?: string;
  context_length?: number | null;
  model_max_context?: number | null;
  limits?: Record<string, unknown>;
  cache_ids?: string[];
  included_vcpus: number;
  included_memory_gib: number;
  included_storage_gib: number;
  hourly_usd: number;
  gpu_hourly_usd?: number;
  daily_usd: number;
  monthly_usd: number;
  stopped_hourly_usd: number;
  stopped_monthly_usd: number;
  cache_state: string;
  expected_performance: Record<string, unknown>;
  verified_performance?: Record<string, unknown>;
  recommended: boolean;
  lowest_cost: boolean;
  best_value?: boolean;
  higher_performance: boolean;
  performance_comparison?: { workload: Array<string | number | null>; rate: number };
};

export type ModelCatalogEntry = {
  id: string;
  template_id: string;
  template_name?: string;
  name: string;
  family: string;
  version: string;
  workload: string;
  license: string;
  artifact_bytes: number;
  precision: string;
  required_vram_gb: number;
  recommended_vram_gb: number;
  supported_gpu_models: string[];
  min_gpu_count: number;
  max_gpu_count: number;
  runtime_compatibility: string;
  context_length?: number | null;
  limits: Record<string, unknown>;
  benchmarks: Record<string, unknown>;
  cache_id?: string | null;
  qualification_state: "qualified" | "pending" | "disabled";
  qualification: Record<string, unknown>;
  available: boolean;
  compatible?: boolean;
  compatibility_status?:
    | "available"
    | "temporarily_unavailable"
    | "not_qualified";
  deployable: boolean;
  disabled_reason: string;
  cache_availability: string;
  configurations: ModelConfiguration[];
  available_configuration_count?: number;
  compatible_configuration_count?: number;
  starting_hourly_usd: number | null;
  has_pre_downloaded_base: boolean;
};

export type ModelCatalogResponse = {
  models: ModelCatalogEntry[];
  count: number;
  deployable_count: number;
  generated_at: string | number | null;
  owned_infrastructure: boolean;
};

export type ModelCompatibilityCombination = {
  offer_id: string;
  gpu_model: string;
  gpu_count: number;
  vram_per_gpu_gb: number;
  aggregate_vram_gb: number;
  location: string;
  compatibility_status:
    | "available"
    | "temporarily_unavailable"
    | "incompatible"
    | "not_qualified";
  reason: string;
  configuration_ids: string[];
  recommendation: string;
};

export type ModelCompatibilityResponse = {
  model_id: string;
  model_name: string;
  required_vram_gb_per_device: number;
  aggregate_vram_is_not_unified: true;
  combinations: ModelCompatibilityCombination[];
  generated_at: string | number | null;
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
    locations_total: number;
  };
  locations: Array<{
    id: string;
    name: string;
    country_code: string;
    status: "OPERATIONAL" | "DEGRADED" | "NO_HOSTS";
    hosts_total: number;
    hosts_online: number;
    gpus_installed: number;
    hardware_qualified_gpus: number;
    standard_package_rentable_gpus: number;
    currently_available_gpus: number;
    reserved_or_rented_gpus: number;
    physical_storage_available_bytes: number;
  }>;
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
  template_version: string;
  cuda_version: string | null;
  registry_digest: string | null;
  catalog_tier: "experimental" | "internal" | "production";
  browser_mode?: "terminal" | "jupyter" | "guided" | "none";
  capabilities: string[];
  qualification: "internal-qualified" | "production-qualified" | "pending";
  commercial_supply_chain_qualified: boolean;
  commercial_qualification: Record<string, unknown>;
  qualification_note: string;
  min_gpu_count: number;
  max_gpu_count: number;
  compatible: boolean;
  available?: boolean;
  compatibility_status?:
    | "available"
    | "temporarily_unavailable"
    | "not_qualified"
    | "incompatible"
    | "unscoped";
  disabled_reason: string;
  qualification_checks: Array<{
    code: string;
    passed: boolean;
    message: string;
  }>;
  qualification_summary: {
    gpu_model: string | null;
    gpu_count: number | null;
    driver_range: string | null;
    cuda_version: string | null;
    template_version: string | null;
    image_digest_qualified: boolean;
    registry_digest: string | null;
    require_same_numa: boolean;
    topology: Array<{ kind: string; value: string }>;
  } | null;
  available_for_internal_testing: boolean;
  deployable_for_current_account: boolean;
  signed_internal_image: boolean;
  internal_supply_chain_note: string;
  compatible_gpu_counts?: number[];
  available_gpu_counts?: number[];
  max_compatible_gpu_count?: number | null;
};

export type TemplateCatalogResponse = {
  offer_id: string | null;
  gpu_count: number | null;
  generated_at: string | null;
  templates: Template[];
  custom_images_enabled: false;
};

export type ConfigurationConstraints = {
  offer_id: string;
  template_id: string;
  gpu_count: number;
  model_configuration_id?: string | null;
  limits: {
    max_storage_gb: number;
    min_storage_gb: number;
    included_vcpus: number;
    included_memory_mb: number;
    included_storage_gb: number;
    available_standard_slots: number;
    guaranteed_host_capacity: number;
    max_additional_storage_gb: number;
    minimum_vcpus_per_gpu: number;
    maximum_vcpus_per_gpu: number;
    recommended_vcpus_per_gpu: number;
    standard_vcpus_per_gpu: number;
    minimum_memory_gib_per_gpu: number;
    maximum_memory_gib_per_gpu: number;
    recommended_memory_gib_per_gpu: number;
    standard_memory_gib_per_gpu: number;
    minimum_vcpus_total: number;
    maximum_vcpus_total: number;
    minimum_memory_mb_total: number;
    maximum_memory_mb_total: number;
  };
  suggested: {
    gpu_count: number;
    vcpus_included: number;
    memory_mb_included: number;
    vcpus_per_gpu?: number;
    memory_gib_per_gpu?: number;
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
  created_at: string | number | null;
  last_used_at: string | number | null;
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
  created_at: string | number | null;
};

export type SshConnection = {
  mode: "public" | "private";
  available: boolean;
  reason: string;
  host: string;
  port: number;
  user: string;
  route: string;
  command: string;
  host_key_fingerprint: string | null;
  workload_host_key_fingerprint?: string | null;
  host_key_algorithm: string;
  host_key_verification: string;
  key_setup_command: string;
  scp_example: string;
  sftp_command: string;
  vs_code_config: string;
  registered_keys: number;
  private_path?: string;
  publicly_exposed: boolean;
};

export type WorkspaceAccess = {
  available: boolean;
  reason: string;
  supported_tools: {
    terminal: boolean;
    files: boolean;
    jupyter: boolean;
    application?: boolean;
  };
  tools: {
    terminal: boolean;
    files: boolean;
    jupyter: boolean;
    application?: boolean;
  };
  application_kind?: "comfyui" | "ollama" | "audio" | "training" | null;
  application?: {
    kind: "comfyui" | "ollama" | "audio";
    template_id: string;
    name: string;
    summary: string;
    action_label: string;
    browser_tool: "application";
    available: boolean;
    reason: string;
    models: Array<Record<string, unknown>>;
  } | null;
  personal_ssh_available: boolean;
  closing_note: string;
  storage_note: string;
  included_in_instance: true;
  storage_only?: boolean;
  files_without_compute?: boolean;
};

export type Deployment = {
  application_product?: {id: "image-studio" | "creator-studio" | "comfyui"; name: string; action_label: string; summary: string} | null;
  recorded_compute_seconds?: number | null;
  inference_api_supported?: boolean;
  id: string;
  name: string;
  status: string;
  status_reason: string | null;
  gpu: {
    model: string;
    models?: Array<{
      model: string;
      count: number;
      vram_per_gpu_mb: number;
    }>;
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
  template_version?: string;
  image_digest_qualified?: boolean;
  qualification_id?: string | null;
  location: string;
  location_id?: string | null;
  created_at: string | number | null;
  updated_at: string | number | null;
  ready_at: string | null;
  terminated_at: string | null;
  estimated_cost_usd: number;
  hourly_estimate_usd: number;
  current_hourly_estimate_usd?: number;
  storage?: {
    reserved_gib: number;
    reserved_bytes: number;
    state: "ACTIVE" | "RETAINED" | "RELEASED";
    gpu_released: boolean;
    files_accessible_without_gpu: boolean;
    storage_only_hourly_usd: number;
    storage_only_30d_usd: number;
    included_gib_while_running: number;
  };
  selected_model?: ModelCatalogEntry | null;
  model_cache?: {
    cache_id: string | null;
    pre_downloaded: boolean;
    readiness: string;
    customer_quota_charge?: boolean | null;
  } | null;
  restart_availability?: {
    compatible: boolean;
    required_gpu_count: number;
    available_compatible_gpu_count: number;
    gpu_model: string;
    host_relation: string;
    required_vcpus?: number;
    required_memory_mb?: number;
    available_vcpus?: number;
    available_memory_mb?: number;
    price_snapshot_preserved: boolean;
    price_confirmation_required: boolean;
    message: string;
  };
  pricing: PricingQuote;
  ssh: SshConnection | null;
  public_ssh?: SshConnection;
  workspace: WorkspaceAccess;
  stopped_resource_policy: string;
  terminated_data_policy: string;
  progress: ProgressStep[];
  events: DeploymentEvent[];
  infrastructure_events?: Array<{
    kind: string;
    message: string;
    created_at: string | number | null;
  }>;
};

export type MetricPoint = {
  collected_at: string;
  container_state: string | null;
  running: boolean;
  cpu_percent: number | null;
  cpu_raw_percent: number | null;
  cpu_vcpus_entitled: number;
  memory_mb: number | null;
  memory_limit_mb: number;
  storage_used_bytes: number | null;
  storage_limit_bytes: number;
  pids: number | null;
  network_rx_bytes: number | null;
  network_tx_bytes: number | null;
  upload_mbps: number | null;
  download_mbps: number | null;
  network_rate_reason: string | null;
};

export type GpuTelemetry = {
  model: string;
  utilization_percent: number | null;
  utilization_reported_percent: number | null;
  utilization_status:
    | "measured"
    | "unreliable"
    | "unavailable"
    | "unverified"
    | "unknown";
  utilization_reason: string | null;
  memory_utilization_percent: number | null;
  vram_used_mb: number | null;
  vram_total_mb: number;
  temperature_c: number | null;
  power_draw_w: number | null;
  power_limit_w: number | null;
  performance_state: string | null;
  sm_clock_mhz: number | null;
  memory_clock_mhz: number | null;
  compute_process_count: number | null;
  state: string;
  collected_at: string | null;
  age_seconds: number | null;
  current: boolean;
};

export type MetricsResponse = {
  deployment_id: string;
  metrics: MetricPoint[];
  gpu: GpuTelemetry[];
  latest: MetricPoint | null;
  sampled_at: string | null;
  limits: {
    vcpus: number;
    memory_mb: number;
    storage_bytes: number;
  };
  refresh_after_s: number;
};

export type BillingSummary = {
  currency: "USD";
  notice: string;
  paid_balance_usd: number;
  promotional_balance_usd: number;
  balance_usd: number;
  available_after_open_usage_usd: number;
  open_usage_usd: number;
  current_spending_rate_usd: number;
  current_spending_totals: {
    per_minute_usd: number;
    per_hour_usd: number;
    per_24h_usd: number;
    per_30d_usd: number;
  };
  billable_reservation_count: number;
  estimated_remaining_seconds: number | null;
  estimated_remaining_hours: number | null;
  additional_storage_rates: {
    per_gib_month_usd: number;
    per_gib_30d_usd: number;
    per_gib_720h_usd: number;
    per_gib_24h_usd: number;
    per_gib_hour_usd: number;
    per_gib_minute_usd: number;
    hours_per_month: number;
    days_per_month: number;
  };
  real: RealBillingSummary | { available: false };
  usage: Array<{
    id: string;
    deployment_id: string;
    deployment_name: string;
    application_name?: string | null;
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
    charge_kind: "COMPUTE_RUNNING" | "STOPPED_RESERVATION" | "STOPPED_STORAGE" | "STORAGE";
    open: boolean;
  }>;
};

export type RealLedgerEntry = {
  id: string;
  entry_type: string;
  amount_usd: number;
  amount_exact: string;
  balance_after_usd: number;
  balance_after_exact: string;
  reference_type: string | null;
  reference_id: string | null;
  description: string;
  created_at: string;
};

export type BillingProfile = {
  id: string;
  account_type: "INDIVIDUAL" | "BUSINESS";
  full_name: string;
  legal_company_name: string;
  billing_email: string;
  country_code: string;
  country_name?: string;
  region: string;
  city: string;
  postal_code: string;
  address_line1: string;
  address_line2: string;
  tax_id: string;
  vat_id: string;
  trade_registry_number: string;
  profile_label: string;
  vat_status: "NOT_APPLICABLE" | "VAT_REGISTERED" | "NOT_VAT_REGISTERED";
  checkout_available?: boolean;
  checkout_message?: string | null;
  is_default: boolean;
  created_at: string;
  updated_at: string;
};

export type PaymentOrder = {
  id: string;
  merchant_reference: string;
  status: string;
  provider_state: string;
  provider_order_id: string | null;
  requested_credit_usd: string;
  checkout_currency: "RON" | "USD";
  checkout_subtotal: string;
  tax_amount: string;
  checkout_total: string;
  tax_treatment: string;
  exchange_rate: string | null;
  exchange_rate_publication_date: string | null;
  quote_expires_at: string;
  checkout_url: string | null;
  terms_version: string;
  privacy_version: string;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
};

export type InvoiceRecord = {
  id: string;
  payment_order_id: string;
  status: string;
  series: string;
  number: string | null;
  currency: string;
  subtotal: string;
  tax_amount: string;
  total: string;
  tax_treatment: string;
  issued_at: string | null;
  pdf_status: string;
  pdf_preparing: boolean;
  download_available: boolean;
  created_at: string;
};

export type RealBillingSummary = {
  checkout_allowed: boolean;
  balance_usd: number;
  balance_exact_usd: string;
  promotional_balance_usd: number;
  promotional_balance_exact_usd: string;
  spendable_balance_usd: number;
  spendable_balance_exact_usd: string;
  pending_usage_usd: number;
  available_after_open_usage_usd: number;
  available_exact_usd: string;
  paid_available_after_open_usage_usd: number;
  current_spending_rate_usd: number;
  estimated_remaining_seconds: number | null;
  low_balance: boolean;
  low_balance_threshold_usd: number;
  gpu_spending_30d_usd: number;
  storage_spending_30d_usd: number;
  usage_chart: Array<{
    date: string;
    purchases_usd: number;
    gpu_usage_usd: number;
    storage_usage_usd: number;
    other_usd: number;
  }>;
  transactions: RealLedgerEntry[];
  promotional_grants: Array<{
    id: string;
    campaign_id: string;
    campaign_name: string;
    initial_credit_usd: number;
    remaining_credit_usd: number;
    status: "ACTIVE" | "EXPIRED" | "REVOKED";
    created_at: string;
    expires_at: string;
  }>;
  promotional_transactions: Array<{
    id: string;
    grant_id: string;
    entry_type: "GRANT" | "PROMO_USAGE" | "PROMO_USAGE_REVERSAL" | "PROMO_EXPIRY" | "ADMIN_REVERSAL";
    amount_usd: number;
    amount_exact_usd: string;
    balance_after_usd: number;
    balance_after_exact_usd: string;
    reference_type: string | null;
    reference_id: string | null;
    description: string;
    created_at: string;
  }>;
  payment_orders: PaymentOrder[];
  invoices: InvoiceRecord[];
  refunds: Array<{
    id: string;
    payment_order_id: string;
    amount: string;
    currency: string;
    status: string;
    reason: string;
    created_at: string;
    updated_at: string;
  }>;
  disputes: Array<{
    id: string;
    payment_order_id: string;
    amount: string;
    currency: string;
    status: string;
    reason: string;
    created_at: string;
  }>;
  billing_profiles: BillingProfile[];
};

export type PromotionCampaign = {
  id: string;
  name: string;
  notes: string;
  enabled: boolean;
  status: "ACTIVE" | "DISABLED" | "ARCHIVED";
  credit_amount_usd: number;
  credit_amount_exact_usd: string;
  invitation_expires_days: number;
  credit_expires_days: number;
  invitation_message_template: string;
  invitation_limit: number | null;
  redemption_limit: number | null;
  face_value_limit_usd: number | null;
  face_value_limit_exact_usd: string | null;
  created_at: string;
  updated_at: string;
  enabled_at: string | null;
  archived_at: string | null;
  invitations_total: number;
  invitations_remaining: number;
  invitations_unused: number;
  invitations_expired: number;
  invitations_revoked: number;
  invitations_redeemed: number;
  approved_redemptions: number;
  redemption_rate: number;
  conversion_rate: number;
  grants: number;
  pending_activations?: number;
  redemptions_remaining: number | null;
  face_value_issued_usd: number;
  outstanding_promotional_exposure_usd: number;
  face_value_remaining_usd: number | null;
  initial_credit_usd: number;
  remaining_credit_usd: number;
  consumed_credit_usd: number;
  expired_credit_usd: number;
  paying_customers_acquired: number;
  real_revenue_usd: number;
  last_activation_acknowledgement: {
    id: string;
    actor_user_id: string;
    scope: "RESTRICTED_BETA";
    limitations_version: string;
    independent_security_audit_status: "SCHEDULED_NOT_COMPLETED";
    unrestricted_public_launch_ready: false;
    acknowledged_at: string;
  } | null;
};

export type PromotionOverview = {
  generated_at: string;
  campaigns: PromotionCampaign[];
  totals: {
    campaigns: number;
    enabled_campaigns: number;
    invitations: number;
    invitations_available: number;
    invitations_expired: number;
    invitations_revoked: number;
    redeemed: number;
    redemption_rate: number;
    approved_redemptions: number;
    grants: number;
    face_value_issued_usd: number;
    outstanding_promotional_exposure_usd: number;
    initial_credit_usd: number;
    remaining_credit_usd: number;
    consumed_credit_usd: number;
    expired_credit_usd: number;
    paying_customers_acquired: number;
    real_revenue_usd: number;
  };
  controls: {
    redemptions_enabled: boolean;
    beta_provisioning_enabled: boolean;
    reason: string;
    updated_at: string | null;
    version: number;
  };
  readiness: {
    restricted_beta: "OWNER_ACTIVATION_REQUIRED" | "ACTIVE";
    independent_security_audit: {
      status: "SCHEDULED_NOT_COMPLETED";
      required_before: "UNRESTRICTED_PUBLIC_LAUNCH";
    };
    unrestricted_public_launch_ready: false;
    sanitization_sensitive_workloads_allowed: false;
  };
  policy: {
    initial_campaign_default: string;
    fixed_credit_usd: number;
    default_invitation_expiry_days: number;
    default_credit_expiry_days: number;
    campaign_limits_optional: boolean;
    fixed_campaign_limits: boolean;
    max_codes_per_generation_request: number;
    default_invitation_message_template: string;
    one_initial_grant_per_account: boolean;
    withdrawable: boolean;
    transferable: boolean;
    cash_refundable: boolean;
    paid_credit_conversion: boolean;
    use_expiring_credit_first: boolean;
  };
};

export type BillingQuote = {
  quote_token?: string;
  requested_credit_usd: string;
  checkout_currency: "RON" | "USD";
  checkout_subtotal: string;
  tax_amount: string;
  checkout_total: string;
  tax_treatment: string;
  tax_rate_basis_points: number;
  tax_inclusive: boolean;
  reverse_charge: boolean;
  exchange_rate: string | null;
  exchange_rate_publication_date: string | null;
  exchange_rate_source: string | null;
  quote_expires_at: string;
  country_code: string;
  account_type: "INDIVIDUAL" | "BUSINESS";
};

export type PaymentOptions = {
  payments_enabled: boolean;
  checkout_enabled: boolean;
  checkout_scope: "all_approved_accounts";
  provider: string;
  api_version: string;
  return_url?: string;
  cancel_url?: string;
  webhook_url?: string;
  currency: "USD";
  minimum_credit_usd: string;
  maximum_credit_usd: string;
  suggested_credit_usd: string[];
  low_balance_threshold_usd: string;
  terms_version: string;
  privacy_version: string;
  legal_catalog?: {
    immediate_performance: {
      version: string;
      statement: string;
      statement_sha256: string;
      separate_from_terms: boolean;
    };
    documents: Array<{
      slug: string;
      title: string;
      category: string;
      version: string;
      language: "en" | "ro";
      public_path: string;
    }>;
  };
  invoicing_enabled: boolean;
  countries: Array<{ code: string; name: string }>;
  romanian_counties: string[];
  country_rules: {
    default: CountryAddressRule;
    by_country: Record<string, CountryAddressRule>;
    eu_countries: string[];
    region_required_countries: string[];
    postal_optional_countries: string[];
  };
  checkout_contexts: Array<{
    country_code: string;
    account_type: "INDIVIDUAL" | "BUSINESS" | "ANY";
    vat_registered: "YES" | "NO" | "ANY";
    region_codes?: string[];
    region_names?: string[];
  }>;
  legal_company: {
    legal_name: string;
    tax_id: string;
    trade_registry_number: string;
    registered_address: string;
    country_code: string;
  };
};

export type CountryAddressRule = {
  postal_required: boolean;
  region_required: boolean;
  region_label: string;
  region_options: string[];
};

export type AuditEvent = {
  id: number;
  action: string;
  target_type: string | null;
  target_id: string | null;
  outcome: string;
  detail: Record<string, unknown>;
  created_at: string | number | null;
};

export type SecurityEventsResponse = {
  events: AuditEvent[];
  pagination: {
    limit: number;
    offset: number;
    has_more: boolean;
  };
  filters: {
    outcomes: string[];
    categories: string[];
  };
};

export type DashboardOverview = {
  generated_at: string;
  summary: {
    account_status: User["status"];
    can_deploy: boolean;
    running_instances: number;
    active_instances: number;
    compute_active_instances?: number;
    stopped_workspaces?: number;
    reserved_gpus: number;
    retained_storage_gb?: number;
    balance_usd: number;
    open_usage_usd: number;
    available_after_open_usage_usd: number;
    current_spending_rate_usd: number;
    estimated_remaining_seconds: number | null;
    paid_balance_usd?: number;
    promotional_balance_usd?: number;
    available_real_credit_usd?: number;
    support_unread_count: number;
  };
  recent_instances: Deployment[];
  recent_activity: AuditEvent[];
  notifications: Array<{
    tone: "info" | "warning" | "danger";
    title: string;
    message: string;
    href: string;
  }>;
};

export type SupportCategory =
  | "technical_issue"
  | "deployment_issue"
  | "billing"
  | "account_security"
  | "general_inquiry";

export type SupportStatus =
  | "OPEN"
  | "WAITING_FOR_SUPPORT"
  | "WAITING_FOR_CUSTOMER"
  | "RESOLVED"
  | "CLOSED";

export type SupportMessage = {
  id: string;
  author_role: "customer" | "admin" | "system";
  author_name: string;
  body: string;
  source?: "web" | "email" | string;
  attachments?: SupportAttachment[];
  created_at: string | number | null;
};

export type SupportAttachment = {
  id: string;
  filename: string;
  content_type: string;
  size_bytes: number;
  sha256?: string;
};

export type SupportDeploymentRef = {
  id: string;
  name: string;
  status: string;
};

export type SupportTicketSummary = {
  id: string;
  subject: string;
  category: SupportCategory;
  category_label: string;
  status: SupportStatus;
  status_label: string;
  created_at: string | number | null;
  updated_at: string | number | null;
  closed_at: string | number | null;
  message_count: number;
  source?: string;
  requester_email?: string | null;
  deployment: SupportDeploymentRef | null;
  unread: boolean;
  customer?: {
    id: string;
    email: string;
    display_name: string;
  };
  assigned_to?: {
    id: string;
    display_name: string;
  } | null;
};

export type SupportTicketDetail = SupportTicketSummary & {
  description: string;
  can_reply: boolean;
  can_close: boolean;
  messages: SupportMessage[];
};

export type SupportTicketsResponse = {
  tickets: SupportTicketSummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  categories: Record<SupportCategory, string>;
  statuses: Record<SupportStatus, string>;
};

export type EmailEnquirySummary = {
  id: string;
  identity: "support" | "contact";
  name: string;
  email: string;
  company: string;
  subject: string;
  status: "OPEN" | "WAITING_FOR_CUSTOMER" | "WAITING_FOR_ADMIN" | "CLOSED";
  unread: boolean;
  message_count: number;
  last_message: string;
  assigned_to: { id: string; display_name: string } | null;
  created_at: string | number | null;
  updated_at: string | number | null;
};

export type EmailEnquiryMessage = {
  id: string;
  author_role: "customer" | "admin" | "system";
  author_name: string;
  author_email: string;
  body: string;
  attachments: SupportAttachment[];
  created_at: string | number | null;
};

export type EmailEnquiryDetail = EmailEnquirySummary & {
  closed_at: string | number | null;
  messages: EmailEnquiryMessage[];
};

export type EmailEnquiriesResponse = {
  enquiries: EmailEnquirySummary[];
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
};

export type SupportNotifications = {
  unread_count: number;
  items: Array<{
    id: string;
    kind?: "support" | "balance";
    subject: string;
    status: string;
    detail?: string;
    updated_at: string | number | null;
    href: string;
  }>;
};

export type AdminOverview = {
  generated_at: string;
  infrastructure: {
    summary: Record<string, number>;
    hosts: Array<Record<string, unknown>>;
    gpus: Array<Record<string, unknown>>;
    infrastructure_events: Array<Record<string, unknown>>;
    gpu_history: Array<Record<string, unknown>>;
    operations: Record<string, unknown>;
    standard_package: {
      hardware_qualified_gpus: number;
      rentable_gpus: number;
      currently_available_gpus: number;
      capacity_shortfall: number;
    };
    standard_capacity: Array<{
      host_id: string;
      cpu?: {
        installed: number; healthy: number; qualified: number; rented: number;
        threads: number; reserved_cpu: number; allocatable_cpu: number;
        restrictions: string[];
        pressure: { utilization?: number; cpu_some?: number; io_full?: number; iowait?: number; memory_full?: number };
        configurations: { count: number; minimum: number; balanced: number; maximum: number }[];
      };
      hardware_qualified_count: number;
      guaranteed_capacity: number;
      capacity_shortfall: number;
    }>;
    locations: Array<{
      id: string;
      name: string;
      country_code: string;
      status: "OPERATIONAL" | "DEGRADED" | "NO_HOSTS";
      hosts_total: number;
      hosts_online: number;
      gpus_installed: number;
      hardware_qualified_gpus: number;
      standard_package_rentable_gpus: number;
      currently_available_gpus: number;
      reserved_or_rented_gpus: number;
      physical_storage_available_bytes: number;
      hosts: Array<{
        host_id: string;
        name: string;
        status: string;
        last_seen: string | null;
      }>;
    }>;
    model_cache: Array<{
      host_id: string;
      name: string;
      budget_bytes: number;
      used_bytes: number;
      free_bytes: number;
      filesystem_available_bytes?: number | null;
      reservation_protocol?: number | null;
      reserved_bytes?: number;
      entries: Array<Record<string, unknown>>;
      integrity_checked: string | null;
    }>;
  };
  customers: Array<{
    id: string;
    email: string;
    display_name: string;
    role: string;
    status: string;
    email_verified: boolean;
    paid_balance_usd: number;
    promotional_balance_usd: number;
    spendable_balance_usd: number;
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
    status_reason?: string | null;
    error?: string | null;
    model: string;
    gpu_count: number;
    host_id: string;
    location: string;
    location_id?: string | null;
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
    included_resources_effective_at?: string | null;
    vcpus_per_gpu: number;
    ram_ratio_to_nominal_vram: number;
    included_storage_gib_per_gpu: number;
    additional_storage_gib_month_usd: number;
    min_vcpus_per_gpu: number;
    min_memory_gib_per_gpu: number;
    max_gpus_per_allocation: number;
    policy_version: number;
    updated_at: string;
  };
  templates: Array<{
    id: string;
    name: string;
    image: string;
    qualification: string;
    commercial_supply_chain_qualified: boolean;
    commercial_evidence: Record<string, unknown>;
    qualified_at: string | null;
    catalog_tier: string;
    qualified_hosts: string[];
    qualification_scopes: Array<{
      id: string;
      host_id: string;
      gpu_model: string;
      min_gpu_count: number;
      max_gpu_count: number;
      driver_min: string;
      driver_max_exclusive: string;
      cuda_version: string;
      template_version: string;
      registry_digest: string | null;
      image_digest: string | null;
      signature_required: boolean;
      sbom_required: boolean;
      require_same_numa: boolean;
      qualification_state: string;
      evidence: Record<string, unknown>;
    }>;
    template_version: string;
    cuda_version: string | null;
    registry_digest: string | null;
    image_digest: string | null;
    supply_chain_state: string;
    min_gpu_count: number;
    max_gpu_count: number;
    qualification_note: string;
    active: boolean;
  }>;
  security_events: AuditEvent[];
  support: {
    total_tickets: number;
    active_tickets: number;
    unread_tickets: number;
  };
  activation?: {
    invitations_created: number;
    invitations_redeemed: number;
    verified_customers: number;
    customers_who_deployed: number;
    customers_who_reached_ready: number;
    repeat_customers: number;
    metered_gpu_hours: number;
    average_seconds_to_ready: number | null;
  };
  launch_state: {
    public_access: boolean;
    public_launch_blocked: boolean;
    blockers: string[];
  };
};
