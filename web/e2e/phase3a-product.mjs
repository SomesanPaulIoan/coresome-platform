import assert from "node:assert/strict";
import { mkdirSync } from "node:fs";
import { chromium } from "@playwright/test";

const BASE_URL = process.env.CORESOME_E2E_URL ?? "http://127.0.0.1:4173";
const CHROME = process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome";
const SCREENSHOT_DIR = process.env.CORESOME_SCREENSHOT_DIR ?? "";
if (SCREENSHOT_DIR) mkdirSync(SCREENSHOT_DIR, { recursive: true });

function quote(count = 1, storage = 20) {
  const included = count * 20;
  const extra = Math.max(0, storage - included);
  const hourly = count * 0.27 + extra * 0.03 / 720;
  const round = (value) => Math.round(value * 1e8) / 1e8;
  return {
    quote_id: "quote-phase3a-fixture",
    engine_version: 3,
    pricing_version: 2,
    policy_version: 1,
    model: "NVIDIA GeForce RTX 5080",
    offer_id: "off-1",
    template_id: "pytorch-cuda",
    calculated_at: "2026-12-19T09:00:00Z",
    currency: "USD",
    test_pricing: true,
    legacy_snapshot: false,
    configuration: {
      gpu_count: count,
      vcpus: count * 8,
      memory_mb: count * 16384,
      memory_gib: count * 16,
      storage_gib: storage,
      included_storage_gib: included,
      additional_storage_gib: extra,
    },
    components: [
      {
        id: "gpu", label: "GPU rental", quantity: count, quantity_unit: "GPU",
        unit_rate_usd: 0.27, rate_unit: "GPU-hour", included: false,
        cost_per_minute_usd: 0.0045, cost_per_hour_usd: 0.27,
        cost_per_24h_usd: 6.48, cost_per_30d_usd: 194.4,
        stopped_cost_per_hour_usd: 0.27,
      },
    ],
    totals: {
      per_minute_usd: round(hourly / 60),
      per_hour_usd: round(hourly),
      per_24h_usd: round(hourly * 24),
      per_30d_usd: round(hourly * 720),
    },
    stopped_totals: {
      per_minute_usd: round(hourly / 60),
      per_hour_usd: round(hourly),
      per_24h_usd: round(hourly * 24),
      per_30d_usd: round(hourly * 720),
    },
    rates: { gpu_hour_usd: 0.27, additional_storage_gib_month_usd: 0.03 },
    units: {
      gpu: "GPU-hour", vcpu: "vCPU", memory: "GiB", storage: "GiB",
      additional_storage: "GiB-month", hours_per_day: 24,
      days_per_month: 30, hours_per_month: 720,
    },
    standard_package: {
      vcpus_per_gpu: 8, nominal_vram_gib_per_gpu: 16,
      ram_ratio_to_nominal_vram: 1, ram_gib_per_gpu: 16,
      included_storage_gib_per_gpu: 20,
    },
    policy: {
      provisioning_charged: false,
      gpu_rental_includes_standard_package: true,
      cpu_ram_included_in_gpu_price: true,
      included_storage_in_gpu_price: true,
      additional_storage_billed_while_reserved: true,
      gpu_rental_charged_while_stopped: true,
      stopped_policy: "Reserved resources continue billing until termination.",
    },
  };
}

const price = {
  model: "NVIDIA GeForce RTX 5080",
  pricing_version: 2,
  policy_version: 1,
  pricing_engine_version: 3,
  gpu_hour_usd: 0.27,
  additional_storage_gib_month_usd: 0.03,
  additional_storage_rates: {
    per_gib_month_usd: 0.03,
    per_gib_30d_usd: 0.03,
    per_gib_720h_usd: 0.03,
    per_gib_24h_usd: 0.001,
    per_gib_hour_usd: 0.00004167,
    per_gib_minute_usd: 0.00000069,
    hours_per_month: 720,
    days_per_month: 30,
  },
  currency: "USD",
  test_pricing: true,
  standard_package: { vcpus_per_gpu: 8, ram_ratio_to_nominal_vram: 1, included_storage_gib_per_gpu: 20 },
  units: quote().units,
  policy: quote().policy,
};

const offer = {
  id: "off-1",
  model: "NVIDIA GeForce RTX 5080",
  vram_per_gpu_mb: 16303,
  vram_per_gpu_gb: 15.9,
  available_count: 5,
  hardware_qualified_count: 6,
  standard_package_rentable_count: 5,
  capacity_shortfall: 1,
  host_capacity_shortfall: 1,
  availability_details: {
    host_online: true,
    hardware_qualified: 6,
    standard_package_rentable: 5,
    available_now: 5,
    reserved_or_rented: 0,
    internal_only: 0,
    standard_package_capacity_shortfall: 1,
  },
  availability_reasons: [
    "1 qualified GPU is not advertised because the host cannot guarantee the standard 8 vCPU / 16 GiB RAM package for every advertised GPU.",
  ],
  reserved_or_rented_count: 0,
  internal_only_count: 0,
  max_gpu_count: 5,
  supported_gpu_counts: [1, 2, 3, 4, 5],
  aggregate_vram_available_mb: 81515,
  aggregate_vram_available_gb: 79.6,
  aggregate_vram_note: "VRAM remains physically distributed across individual GPUs and requires compatible multi-GPU software.",
  location: "Bistrița, Romania",
  location_id: "loc_bistrita",
  availability: "AVAILABLE",
  deployable: true,
  available_vcpus: 43,
  available_memory_gb: 110.4,
  available_storage_gb: 1614.7,
  pcie_links: ["Gen3 x16", "Gen3 x8"],
  price,
  standard_package: {
    vcpus_per_gpu: 8, nominal_vram_gib_per_gpu: 16, ram_gib_per_gpu: 16,
    included_storage_gib_per_gpu: 20,
    additional_storage_gib_month_usd: 0.03,
    included_in_gpu_price: true,
  },
  benchmarks: {},
  internal_testing_only: true,
};

const templates = [
  ["comfyui-image", "ComfyUI — Image Generation", "12.8", 1],
  ["comfyui-video", "ComfyUI — Video Generation", "12.8", 1],
  ["ollama", "Ollama", "12.8.1", 1],
  ["ubuntu-cuda", "Ubuntu + CUDA", "12.8.1", 5],
  ["pytorch-cuda", "PyTorch + CUDA", "12.8", 3],
  ["jupyterlab", "JupyterLab", "12.8", 3],
  ["vllm-cuda", "vLLM Inference", "13.0", 2],
].map(([id, name, cuda, max]) => ({
  id, name, cuda_version: cuda,
  description: `${name} qualified internal developer environment.`,
  runtime_profile: "v3", template_version: "phase2b2",
  registry_digest: `sha256:${id.padEnd(64, "0").slice(0, 64)}`,
  catalog_tier: "internal",
  capabilities: ["ssh", "cuda", "python", "pytorch", "jupyterlab", "vllm"],
  qualification: "internal-qualified",
  qualification_note: "Qualified for the selected host, GPU family, and count.",
  min_gpu_count: 1, max_gpu_count: max,
  compatible: true, disabled_reason: "",
  qualification_checks: [], qualification_summary: null,
  available_for_internal_testing: true,
  deployable_for_current_account: true,
  commercial_supply_chain_qualified: false,
  signed_internal_image: true,
  internal_supply_chain_note: "Signed internal image.",
  compatible_gpu_counts: Array.from({ length: max }, (_, index) => index + 1),
  max_compatible_gpu_count: max,
}));

const applications = {
  count: 4,
  owned_infrastructure: true,
  generated_at: "2026-12-19T09:00:00Z",
  categories: {
    image_video: "Image & Video Generation",
    language_models: "Language Models",
    ai_development: "AI Development",
  },
  apps: [
    {
      id: "comfyui-image", name: "ComfyUI — Image Generation",
      category: "image_video", category_label: "Image & Video Generation",
      summary: "Generate and transform images with a guided ComfyUI workspace.",
      description: "Qualified ComfyUI image environment.", action_label: "Open ComfyUI",
      browser_mode: "guided", application_kind: "comfyui",
      models: [{ id: "sd15", name: "Stable Diffusion 1.5", license: "CreativeML OpenRAIL-M" }],
      qualification: "internal-qualified", qualification_note: "Qualified.", featured: true,
      deployable: true, disabled_reason: "", starting_hourly_usd: 0.27,
      compatible_configurations: [{ offer_id: "off-1", gpu_model: offer.model, gpu_count: 1, location: offer.location, vram_per_gpu_gb: 15.9, aggregate_vram_gb: 15.9, available_count: 5, hourly_usd: 0.27, recommended: true, recommendation: "Recommended: provides 15.9 GB VRAM per GPU with live qualified capacity." }],
    },
    {
      id: "comfyui-video", name: "ComfyUI — Video Generation",
      category: "image_video", category_label: "Image & Video Generation",
      summary: "Create short videos with the qualified Wan 2.1 workflow.",
      description: "Qualified ComfyUI video environment.", action_label: "Open ComfyUI",
      browser_mode: "guided", application_kind: "comfyui",
      models: [{ id: "wan21", name: "Wan 2.1 T2V 1.3B", license: "Apache-2.0" }],
      qualification: "internal-qualified", qualification_note: "Qualified.", featured: true,
      deployable: true, disabled_reason: "", starting_hourly_usd: 0.27,
      compatible_configurations: [{ offer_id: "off-1", gpu_model: offer.model, gpu_count: 1, location: offer.location, vram_per_gpu_gb: 15.9, aggregate_vram_gb: 15.9, available_count: 5, hourly_usd: 0.27, recommended: true, recommendation: "Recommended for short Wan video workflows." }],
    },
    {
      id: "ollama", name: "Ollama", category: "language_models", category_label: "Language Models",
      summary: "Download a compatible model and run local inference in the browser.",
      description: "Qualified Ollama environment.", action_label: "Open Ollama",
      browser_mode: "guided", application_kind: "ollama",
      models: [{ id: "qwen2.5:0.5b", name: "Qwen 2.5 0.5B", license: "Apache-2.0" }],
      qualification: "internal-qualified", qualification_note: "Qualified.", featured: true,
      deployable: true, disabled_reason: "", starting_hourly_usd: 0.27,
      compatible_configurations: [{ offer_id: "off-1", gpu_model: offer.model, gpu_count: 1, location: offer.location, vram_per_gpu_gb: 15.9, aggregate_vram_gb: 15.9, available_count: 5, hourly_usd: 0.27, recommended: true, recommendation: "Recommended for low-VRAM local inference." }],
    },
    {
      id: "jupyterlab", name: "JupyterLab", category: "ai_development", category_label: "AI Development",
      summary: "Notebooks on the qualified PyTorch + CUDA environment.",
      description: "Qualified notebooks.", action_label: "Open JupyterLab",
      browser_mode: "jupyter", application_kind: null, models: [], qualification: "internal-qualified",
      qualification_note: "Qualified.", featured: false, deployable: true, disabled_reason: "",
      starting_hourly_usd: 0.27,
      compatible_configurations: [{ offer_id: "off-1", gpu_model: offer.model, gpu_count: 1, location: offer.location, vram_per_gpu_gb: 15.9, aggregate_vram_gb: 15.9, available_count: 5, hourly_usd: 0.27, recommended: true, recommendation: "Qualified notebook configuration." }],
    },
  ],
};

const deployment = (id, name, status, count = 1) => ({
  id, name, status, status_reason: status === "READY" ? "ready" : null,
  gpu: {
    model: "NVIDIA GeForce RTX 5080", count, vram_per_gpu_mb: 16303,
    aggregate_vram_mb: 16303 * count, aggregate_vram_note: "Distributed across GPUs.",
  },
  resources: { vcpus: 8 * count, memory_mb: 16384 * count, storage_gb: 20 * count, storage_type: "local encrypted ephemeral SSD" },
  template_id: "pytorch-cuda", template_version: "phase2b2",
  location: "Bistrița, Romania",
  location_id: "loc_bistrita",
  created_at: "2026-12-19T08:00:00Z", updated_at: "2026-12-19T08:10:00Z",
  ready_at: status === "READY" ? "2026-12-19T08:02:00Z" : null,
  terminated_at: null, estimated_cost_usd: 0.42, hourly_estimate_usd: count * 0.27,
  pricing: quote(count), pricing_test_data: true, ssh: null,
  workspace: {
    available: status === "READY", reason: status === "READY" ? "" : "Start the instance.",
    supported_tools: { terminal: true, files: true, jupyter: true },
    tools: { terminal: status === "READY", files: status === "READY", jupyter: status === "READY" },
    personal_ssh_available: false, closing_note: "Closing a tab does not stop billing.",
    storage_note: "Workspace persists across stop/start.", included_in_instance: true,
  },
  stopped_resource_policy: "Reserved resources continue billing until termination.",
  terminated_data_policy: "Termination destroys the workspace.", progress: [], events: [],
});

const liveInstance = deployment("dep-live", "training-run", "READY", 2);
const stoppedInstance = deployment("dep-stopped", "evaluation-run", "STOPPED", 1);

const billing = {
  simulated: true,
  notice: "All balances, top-ups, and usage charges are simulated. No payment is accepted.",
  balance_usd: 125,
  available_after_open_usage_usd: 124.58,
  open_usage_usd: 0.42,
  current_spending_rate_usd: 0.54,
  current_spending_totals: {
    per_minute_usd: 0.009,
    per_hour_usd: 0.54,
    per_24h_usd: 12.96,
    per_30d_usd: 388.8,
  },
  billable_reservation_count: 2,
  estimated_remaining_seconds: 830533.33,
  estimated_remaining_hours: 230.7037,
  additional_storage_rates: {
    per_gib_month_usd: 0.03,
    per_gib_30d_usd: 0.03,
    per_gib_720h_usd: 0.03,
    per_gib_24h_usd: 0.001,
    per_gib_hour_usd: 0.00004167,
    per_gib_minute_usd: 0.00000069,
    hours_per_month: 720,
    days_per_month: 30,
  },
  transactions: [{
    id: "topup-1", kind: "TEST_TOPUP", amount_usd: 50,
    description: "Simulated internal test credit top-up", reference_id: null,
    simulated: true, created_at: "2026-12-19T07:00:00Z",
  }],
  usage: [{
    id: "use-1", deployment_id: liveInstance.id, deployment_name: liveInstance.name,
    started_at: "2026-12-19T08:02:00Z", stopped_at: null,
    billable_seconds: 3600, gpu_seconds: 7200, gpu_count: 2,
    gpu_models: ["NVIDIA GeForce RTX 5080", "NVIDIA GeForce RTX 5080"],
    vcpus: 16, memory_mb: 32768, storage_gb: 40, cost_usd: 0.54,
    charge_kind: "COMPUTE_RUNNING", open: true, simulated: true,
  }],
};

const supportTicket = {
  id: "sup-1", subject: "Workspace upload stalled", category: "deployment_issue",
  category_label: "Deployment issue", status: "WAITING_FOR_CUSTOMER",
  status_label: "Waiting for customer", created_at: "2026-12-19T08:20:00Z",
  updated_at: "2026-12-19T08:40:00Z", closed_at: null, message_count: 2,
  deployment: { id: liveInstance.id, name: liveInstance.name, status: "READY" },
  unread: true,
};

const supportDetail = {
  ...supportTicket, description: "The upload stopped before reaching the workspace.",
  can_reply: true, can_close: true,
  messages: [
    { id: "msg-1", author_role: "customer", author_name: "Customer Tester", body: "The upload stopped before reaching the workspace.", created_at: "2026-12-19T08:20:00Z" },
    { id: "msg-2", author_role: "admin", author_name: "Coresome support", body: "Please retry the transfer from File Manager and tell us whether it resumes.", created_at: "2026-12-19T08:40:00Z" },
  ],
};

const securityPayload = {
  events: [
    { id: 5, action: "auth.login", target_type: "account", target_id: "usr-1", outcome: "success", detail: {}, created_at: 1700000000 },
    { id: 4, action: "auth.logout", target_type: "account", target_id: "usr-1", outcome: "success", detail: {}, created_at: 1700000000000 },
    { id: 3, action: "operator.account_created", target_type: "account", target_id: "usr-1", outcome: "success", detail: {}, created_at: "2026-12-19T09:00:00+01:00" },
    { id: 2, action: "instance.deploy_requested", target_type: "deployment", target_id: "dep-live", outcome: "success", detail: { gpu_count: 2 }, created_at: null },
    { id: 1, action: "unknown.action", target_type: "deployment", target_id: "dep-x", outcome: "success", detail: {}, created_at: "not-a-date" },
  ],
  pagination: { limit: 25, offset: 0, has_more: false },
  filters: { outcomes: ["success", "failure"], categories: ["auth", "account", "instance"] },
};

function customerSession() {
  return {
    authenticated: true,
    user: {
      id: "usr-1", email: "customer@coresome.test", display_name: "Customer Tester",
      role: "customer", status: "APPROVED", email_verified: true, can_deploy: true,
      credit_balance_usd: 125, created_at: "2026-12-18T00:00:00Z", approved_at: "2026-12-18T01:00:00Z", last_login_at: "2026-12-19T08:00:00Z",
    },
  };
}

function adminSession() {
  return {
    authenticated: true,
    user: {
      id: "usr-admin", email: "owner@coresome.test", display_name: "Owner",
      role: "admin", status: "APPROVED", email_verified: true, can_deploy: true,
      credit_balance_usd: 500, created_at: "2026-12-18T00:00:00Z", approved_at: "2026-12-18T01:00:00Z", last_login_at: "2026-12-19T08:00:00Z",
    },
  };
}

function json(route, payload, status = 200) {
  return route.fulfill({ status, contentType: "application/json", body: JSON.stringify(payload) });
}

async function installRoutes(context, admin = false) {
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname;
    if (path === "/api/v1/auth/session") return json(route, admin ? adminSession() : customerSession());
    if (path === "/api/v1/account/notifications") return json(route, { unread_count: 1, items: [{ id: "sup-1", subject: supportTicket.subject, status: supportTicket.status, updated_at: supportTicket.updated_at, href: "/dashboard/support/sup-1" }] });
    if (path === "/api/v1/dashboard") return json(route, {
      generated_at: "2026-12-19T09:00:00Z",
      summary: { account_status: "APPROVED", can_deploy: true, running_instances: 1, active_instances: 2, reserved_gpus: 3, balance_usd: 125, open_usage_usd: 0.42, available_after_open_usage_usd: 124.58, current_spending_rate_usd: 0.54, estimated_remaining_seconds: 830533.33, support_unread_count: 1 },
      recent_instances: [liveInstance, stoppedInstance],
      recent_activity: securityPayload.events.slice(0, 3),
      notifications: [{ tone: "warning", title: "Stopped resources remain reserved", message: "1 stopped instance retains GPUs and storage.", href: "/dashboard/instances" }],
    });
    if (path === "/api/v1/instances") return json(route, { instances: [liveInstance, stoppedInstance] });
    if (path === "/api/v1/instances/dep-live") return json(route, liveInstance);
    if (path === "/api/v1/instances/dep-live/metrics") return json(route, { deployment_id: "dep-live", metrics: [], gpu: [], latest: null, sampled_at: "2026-12-19T09:00:00Z", refresh_after_s: 15, limits: { vcpus: 16, memory_mb: 32768, storage_bytes: 40 * 1024 ** 3 } });
    if (path === "/api/v1/billing/summary") return json(route, billing);
    if (path === "/api/v1/account/ssh-keys") return json(route, { ssh_keys: [] });
    if (path === "/api/v1/account/security-events") return json(route, securityPayload);
    if (path === "/api/v1/support/tickets" && request.method() === "GET") return json(route, { tickets: [supportTicket], total: 1, limit: 25, offset: 0, has_more: false, categories: {}, statuses: {} });
    if (path === "/api/v1/support/tickets" && request.method() === "POST") return json(route, { ...supportDetail, id: "sup-new" }, 201);
    if (path === "/api/v1/support/tickets/sup-1") return json(route, supportDetail);
    if (path === "/api/v1/public/offers") return json(route, { offers: [offer], count: 1, filters: { models: [offer.model], locations: [offer.location], sort: ["recommended", "price", "vram", "capacity"] }, access: "private-internal-testing", generated_at: "2026-12-19T09:00:00Z" });
    if (path === "/api/v1/public/templates") return json(route, { offer_id: url.searchParams.get("offer_id"), gpu_count: url.searchParams.get("gpu_count") ? Number(url.searchParams.get("gpu_count")) : null, generated_at: "2026-12-19T09:00:00Z", templates, custom_images_enabled: false });
    if (path === "/api/v1/public/apps") return json(route, applications);
    if (path === "/api/v1/public/status") return json(route, {
      platform_state: "private-internal-testing", public_launch_blocked: true, public_access: false,
      checked_at: "2026-12-19T09:00:00Z",
      fleet: { hosts_total: 4, hosts_online: 4, gpus_installed: 20, hardware_qualified_gpus: 19, standard_package_rentable_gpus: 17, currently_available_gpus: 17, standard_package_capacity_shortfall: 2, reserved_or_rented_gpus: 0, internal_only_gpus: 1, physical_storage_available_bytes: 6980721295360, cpu_models: [], locations_total: 2 },
      locations: [
        { id: "loc_bistrita", name: "Bistrița, Romania", country_code: "RO", status: "OPERATIONAL", hosts_total: 3, hosts_online: 3, gpus_installed: 15, hardware_qualified_gpus: 14, standard_package_rentable_gpus: 12, currently_available_gpus: 12, reserved_or_rented_gpus: 0, physical_storage_available_bytes: 5235540971520 },
        { id: "loc_nasaud", name: "Năsăud, Romania", country_code: "RO", status: "OPERATIONAL", hosts_total: 1, hosts_online: 1, gpus_installed: 5, hardware_qualified_gpus: 5, standard_package_rentable_gpus: 5, currently_available_gpus: 5, reserved_or_rented_gpus: 0, physical_storage_available_bytes: 1745180323840 },
      ],
      services: { control_plane: true, gpu_agents: { online: 4, total: 4 }, customer_api: true }, launch_blockers: [],
    });
    if (path === "/api/v1/public/pricing") return json(route, { test_pricing: true, notice: "Simulated pricing", models: [{ model: offer.model, pricing_version: 2, gpu_hour_usd: 0.27, additional_storage_gib_month_usd: 0.03, additional_storage_rates: price.additional_storage_rates, standard_package: price.standard_package }], standard_package_policy: { vcpus_per_gpu: 8, ram_ratio_to_nominal_vram: 1, included_storage_gib_per_gpu: 20, additional_storage_gib_month_usd: 0.03, policy_version: 1 } });
    if (path === "/api/v1/public/configuration") {
      const count = Number(url.searchParams.get("gpu_count") ?? 1);
      const storage = Number(url.searchParams.get("storage_gb") ?? count * 20);
      const q = quote(count, storage);
      return json(route, { offer_id: "off-1", template_id: url.searchParams.get("template_id"), gpu_count: count, limits: { max_storage_gb: 200, min_storage_gb: count * 20, included_vcpus: count * 8, included_memory_mb: count * 16384, included_storage_gb: count * 20, available_standard_slots: 5, guaranteed_host_capacity: 5, max_additional_storage_gb: 100 }, suggested: { gpu_count: count, vcpus_included: count * 8, memory_mb_included: count * 16384, storage_gb: count * 20, additional_storage_gib: 0 }, estimate: { gpu_hour_usd: 0.27, cpu_hour_usd: 0, memory_hour_usd: 0, storage_hour_usd: 0, hourly_usd: q.totals.per_hour_usd, daily_usd: q.totals.per_24h_usd }, aggregate_vram_gb: count * 16, quote: q, standard_package: q.standard_package, vram_note: "Distributed VRAM.", fair_share_note: "Host capacity checked by the scheduler." });
    }
    if (path === "/api/v1/public/pricing/quote") return json(route, quote(Number(url.searchParams.get("gpu_count") ?? 1), Number(url.searchParams.get("storage_gb") ?? 20)));
    if (path === "/api/v1/admin/overview") return json(route, {
      generated_at: "2026-12-19T09:00:00Z",
      infrastructure: { summary: { hosts_online: 4, hosts_total: 4 }, hosts: [], gpus: [], infrastructure_events: [], operations: {}, standard_package: { hardware_qualified_gpus: 19, rentable_gpus: 17, currently_available_gpus: 17, capacity_shortfall: 2 }, standard_capacity: [], locations: [{ id: "loc_bistrita", name: "Bistrița, Romania", country_code: "RO", status: "OPERATIONAL", hosts_total: 3, hosts_online: 3, gpus_installed: 15, hardware_qualified_gpus: 14, standard_package_rentable_gpus: 12, currently_available_gpus: 12, reserved_or_rented_gpus: 0, physical_storage_available_bytes: 5235540971520, hosts: [{ host_id: "rig1", name: "Rig 1", status: "ONLINE", last_seen: null }] }, { id: "loc_nasaud", name: "Năsăud, Romania", country_code: "RO", status: "OPERATIONAL", hosts_total: 1, hosts_online: 1, gpus_installed: 5, hardware_qualified_gpus: 5, standard_package_rentable_gpus: 5, currently_available_gpus: 5, reserved_or_rented_gpus: 0, physical_storage_available_bytes: 1745180323840, hosts: [{ host_id: "rig4", name: "Rig 4", status: "ONLINE", last_seen: null }] }] },
      customers: [], instances: [], pricing: [],
      standard_package_policy: { vcpus_per_gpu: 8, ram_ratio_to_nominal_vram: 1, included_storage_gib_per_gpu: 20, additional_storage_gib_month_usd: 0.03, policy_version: 1, updated_at: "2026-12-19T00:00:00Z" },
      templates: [], security_events: [],
      support: { total_tickets: 1, active_tickets: 1, unread_tickets: 1 },
      launch_state: { public_access: false, public_launch_blocked: true, blockers: ["test blocker"] },
    });
    if (path === "/api/v1/admin/support/tickets") return json(route, { tickets: [{ ...supportTicket, customer: { id: "usr-1", email: "customer@coresome.test", display_name: "Customer Tester" }, assigned_to: null }], total: 1, limit: 25, offset: 0, has_more: false, categories: {}, statuses: {} });
    if (path === "/api/v1/admin/support/tickets/sup-1") return json(route, { ...supportDetail, customer: { id: "usr-1", email: "customer@coresome.test", display_name: "Customer Tester" }, assigned_to: null });
    return json(route, { error: "NOT_FOUND", message: `Unmocked ${path}` }, 404);
  });
}

const browser = await chromium.launch({ executablePath: CHROME, headless: true, args: ["--no-sandbox"] });
const pageErrors = [];
try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await installRoutes(context);
  const page = await context.newPage();
  page.on("pageerror", (error) => pageErrors.push(error.name));
  const capture = async (name) => {
    if (SCREENSHOT_DIR) {
      await page.screenshot({ path: `${SCREENSHOT_DIR}/${name}.png`, fullPage: true });
    }
  };
  await page.goto(`${BASE_URL}/dashboard`);
  await page.getByRole("heading", { name: /Welcome back, Customer Tester/ }).waitFor();
  await capture("dashboard-overview");
  assert.equal(await page.locator(".site-header").count(), 0, "marketing header leaked into app shell");
  assert.equal(await page.getByRole("link", { name: "Overview" }).count(), 1);
  assert.equal(await page.getByRole("link", { name: "Instances", exact: true }).count(), 1);
  assert.equal(await page.getByRole("link", { name: "GPU Cloud", exact: true }).count(), 1);
  assert.equal(await page.getByText("$125.00", { exact: true }).count(), 1);
  assert.match(await page.locator(".overview-runway h2").innerText(), /9d/);
  assert.equal(await page.getByRole("button", { name: /Notifications, 1 unread/ }).count(), 1);
  await page.getByRole("button", { name: /Notifications, 1 unread/ }).click();
  await page.getByText(supportTicket.subject).waitFor();

  await page.getByRole("link", { name: "Instances", exact: true }).click();
  await page.getByRole("heading", { name: "Instances" }).waitFor();
  await page.getByText("training-run").waitFor();
  await capture("instances");
  assert.equal(await page.getByText("2 × RTX 5080").count(), 1);
  assert.equal(await page.getByText("16 vCPU · 32 GiB RAM").count(), 1);
  assert.equal(await page.getByRole("button", { name: "Open Web Terminal for training-run" }).count(), 1);
  assert.equal(await page.getByRole("link", { name: "Open monitoring for evaluation-run" }).count(), 1);

  await page.goto(`${BASE_URL}/dashboard/billing`);
  await page.getByRole("heading", { name: "Usage & billing" }).waitFor();
  await page.getByText("$0.00004167").first().waitFor();
  await page.getByText("Stopping keeps resources and charges reserved").waitFor();
  await capture("billing");

  await page.goto(`${BASE_URL}/dashboard/ssh-keys`);
  await page.getByText("No personal SSH key saved").waitFor();
  assert.equal(await page.getByText("Add a public key before deploying an instance.").count(), 0);
  assert.match(await page.locator(".ssh-keys-page").innerText(), /Browser access works without an SSH key/);
  await capture("ssh-keys");

  await page.goto(`${BASE_URL}/dashboard/security`);
  await page.getByRole("heading", { name: "Security activity" }).waitFor();
  await page.getByText("Successful sign-in", { exact: true }).waitFor();
  const securityText = await page.locator(".security-page").innerText();
  assert.match(securityText, /Successful sign-in/);
  assert.match(securityText, /Signed out/);
  assert.match(securityText, /Account created/);
  assert.match(securityText, /14 Nov 2023, 22:13 UTC/);
  assert.doesNotMatch(securityText, /1970/);
  assert.match(securityText, /—/);
  await capture("security");

  await page.goto(`${BASE_URL}/dashboard/support`);
  await page.getByRole("heading", { name: "Support", exact: true }).waitFor();
  await page.getByText(supportTicket.subject).waitFor();
  await page.getByRole("button", { name: "New ticket" }).click();
  const subject = page.locator("#support-subject");
  await subject.focus();
  await page.keyboard.type("Upload issue");
  assert.equal(await subject.inputValue(), "Upload issue");
  assert.equal(await subject.evaluate((element) => document.activeElement === element), true);
  await page.getByRole("button", { name: "Cancel" }).click();
  await page.getByRole("link", { name: new RegExp(supportTicket.subject) }).click();
  await page.getByText("Please retry the transfer from File Manager").waitFor();
  assert.match(await page.locator(".support-detail-page").innerText(), /Coresome support/);
  await capture("support-conversation");

  await page.goto(`${BASE_URL}/`);
  await page.getByText("PyTorch + CUDA").first().waitFor();
  await page.getByText("17", { exact: true }).first().waitFor();
  const homeText = await page.locator("main").innerText();
  const homeLower = homeText.toLowerCase();
  const ordered = ["gpu compute.", "gpu availability", "your favorite ai tools. ready to run.", "how coresome works", "supported ai environments", "work where the gpu runs.", "infrastructure overview", "clear answers before you deploy."];
  let previous = -1;
  for (const text of ordered) {
    const index = homeLower.indexOf(text);
    assert.ok(index > previous, `${text} missing or out of order`);
    previous = index;
  }
  assert.match(homeText, /Bistrița, Romania/);
  assert.match(homeText, /Năsăud, Romania/);
  assert.match(homeText, /17/);
  assert.match(homeText, /20/);
  const image = page.getByAltText(/Coresome File Manager showing folders/);
  await image.waitFor();
  await image.scrollIntoViewIfNeeded();
  await image.evaluate((element) => new Promise((resolve, reject) => {
    if (element.complete && element.naturalWidth > 0) return resolve(true);
    element.addEventListener("load", () => resolve(true), { once: true });
    element.addEventListener("error", () => reject(new Error("image failed")), { once: true });
  }));
  assert.equal(await image.evaluate((element) => element.complete && element.naturalWidth > 0), true);
  await capture("homepage");

  await page.goto(`${BASE_URL}/gpus`);
  await page.getByRole("heading", { name: "GPU Cloud", exact: true }).waitFor();
  await page.locator(".offer-line:not(.columns)").filter({ hasText: "Bistrița, Romania" }).waitFor();
  const marketText = await page.locator("main").innerText();
  assert.match(marketText, /Bistrița, Romania/);
  assert.match(marketText, /1 qualified not advertised · 8 vCPU \/ 16 GiB RAM package limit/);
  assert.doesNotMatch(marketText, /EU West/);
  await capture("marketplace");

  await page.goto(`${BASE_URL}/apps`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Choose what you want to accomplish." }).waitFor();
  await page.getByText("ComfyUI — Image Generation").first().waitFor();
  await page.getByText("Ollama", { exact: true }).first().waitFor();
  await capture("apps-catalog");
  await page.goto(`${BASE_URL}/apps/deploy?app=comfyui-image`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Deploy ComfyUI — Image Generation" }).waitFor();
  await page.getByText("Recommended", { exact: true }).first().waitFor();
  await capture("apps-deploy");

  await page.goto(`${BASE_URL}/deploy?offer=off-1&count=3&template=pytorch-cuda`);
  await page.getByRole("heading", { name: "Create instance" }).waitFor();
  await page.getByText("GPU quantity").waitFor();
  await capture("deployment");

  for (const width of [390, 768, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    for (const theme of ["dark", "light"]) {
      await page.goto(`${BASE_URL}/dashboard`);
      const current = await page.locator("html").getAttribute("data-theme");
      if (current !== theme) {
        await page.getByRole("button", { name: `Use ${theme} mode` }).click();
      }
      for (const route of ["/", "/gpus", "/apps", "/dashboard", "/dashboard/instances", "/dashboard/billing", "/dashboard/ssh-keys", "/dashboard/security", "/dashboard/support"]) {
        await page.goto(`${BASE_URL}${route}`, { waitUntil: "domcontentloaded" });
        await page.locator("main").first().waitFor();
        await page.waitForTimeout(120);
        const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
        assert.equal(overflow, false, `${route} overflowed at ${width}px in ${theme}`);
      }
    }
  }
  await context.close();

  const adminContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await installRoutes(adminContext, true);
  const adminPage = await adminContext.newPage();
  adminPage.on("pageerror", (error) => pageErrors.push(error.name));
  await adminPage.goto(`${BASE_URL}/admin?tab=support`);
  await adminPage.getByRole("heading", { name: "Operations" }).waitFor();
  await adminPage.getByRole("heading", { name: "Ticket queue" }).waitFor();
  await adminPage.getByText(supportTicket.subject).first().waitFor();
  assert.match(await adminPage.locator(".app-sidebar").innerText(), /administration/i);
  assert.doesNotMatch(await adminPage.locator(".app-sidebar").innerText(), /GPU Marketplace/);
  await adminPage.getByRole("tab", { name: "Fleet & health" }).click();
  await adminPage.getByRole("heading", { name: "Infrastructure locations" }).waitFor();
  assert.match(await adminPage.locator(".location-monitor").innerText(), /Bistrița, Romania/);
  assert.match(await adminPage.locator(".location-monitor").innerText(), /Năsăud, Romania/);
  await adminContext.close();

  assert.deepEqual(pageErrors, []);
  console.log("PHASE3A_PRODUCT_UI_OK routes=9 widths=3 themes=2");
} finally {
  await browser.close();
}
