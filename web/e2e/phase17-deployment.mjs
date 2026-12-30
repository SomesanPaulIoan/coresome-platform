import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const webRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const repoRoot = path.resolve(webRoot, "..");
const distRoot = path.join(webRoot, "dist");
const screenshotDir = process.env.CORESOME_PHASE17_SCREENSHOT_DIR ?? path.join(repoRoot, "screenshots/phase17");
const outputPath = process.env.CORESOME_PHASE17_OUTPUT ?? path.join(repoRoot, "docs/evidence/phase17/browser.json");
fs.mkdirSync(screenshotDir, { recursive: true });
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

const now = "2026-12-25T20:00:00Z";
const user = {
  id: "usr-browser",
  email: "browser@example.test",
  display_name: "Beta Customer",
  role: "customer",
  status: "APPROVED",
  email_verified: true,
  can_deploy: true,
  theme_preference: "light",
  created_at: now,
  approved_at: now,
  last_login_at: now,
};

function quote(config, storageGb = 20) {
  const vcpus = config.included_vcpus;
  const memoryMb = config.included_memory_gib * 1024;
  const additional = 0;
  const hourly = config.hourly_usd;
  const stoppedHourly = 0;
  return {
    quote_id: `quote-${config.gpu_count}-${storageGb}`,
    quote_signature: "a".repeat(64),
    signature_expires_at: 1798235900,
    engine_version: 6,
    pricing_version: 1,
    policy_version: 1,
    offer_id: config.offer_id,
    template_id: config.template_id,
    model_configuration_id: config.configuration_id,
    currency: "USD",
    legacy_snapshot: false,
    configuration: {
      gpu_count: config.gpu_count,
      vcpus,
      memory_mb: memoryMb,
      memory_gib: config.included_memory_gib,
      storage_gib: storageGb,
      included_storage_gib: config.included_storage_gib,
      additional_storage_gib: additional,
      standard_vcpus: vcpus,
      standard_memory_mb: memoryMb,
      minimum_vcpus: vcpus,
      minimum_memory_mb: memoryMb,
      adaptive_package: false,
    },
    components: [{ id: "gpu", label: "GPU compute", quantity: config.gpu_count, quantity_unit: "GPU", unit_rate_usd: config.gpu_hourly_usd, rate_unit: "GPU-hour", included: false, cost_per_minute_usd: hourly / 60, cost_per_hour_usd: hourly, cost_per_24h_usd: hourly * 24, cost_per_30d_usd: hourly * 720, stopped_cost_per_hour_usd: 0 }],
    totals: { per_minute_usd: hourly / 60, per_hour_usd: hourly, per_24h_usd: hourly * 24, per_30d_usd: hourly * 720 },
    stopped_totals: { per_minute_usd: stoppedHourly / 60, per_hour_usd: stoppedHourly, per_24h_usd: stoppedHourly * 24, per_30d_usd: stoppedHourly * 720 },
    rates: { gpu_hour_usd: config.gpu_hourly_usd },
    standard_package: { vcpus_per_gpu: 8, nominal_vram_gib_per_gpu: config.vram_per_gpu_gb, ram_ratio_to_nominal_vram: 1, ram_gib_per_gpu: config.included_memory_gib / config.gpu_count, included_storage_gib_per_gpu: config.included_storage_gib / config.gpu_count },
    units: { gpu: "GPU-hour", vcpu: "vCPU", memory: "GiB", storage: "GiB", additional_storage: "GiB-month", hours_per_day: 24, days_per_month: 30, hours_per_month: 720 },
    policy: { provisioning_charged: false, gpu_rental_includes_standard_package: true, cpu_ram_included_in_gpu_price: true, included_storage_in_gpu_price: true, additional_storage_billed_while_reserved: false, gpu_rental_charged_while_stopped: false, full_storage_billed_while_stopped: false, adaptive_resource_package_supported: true, stopped_policy: "storage_only" },
  };
}

const configurations = [
  { id: "cfg-4090-1", configuration_id: "mc-4090-1", template_id: "vllm-cuda", template_name: "vLLM Inference", offer_id: "offer-4090", offer_model: "NVIDIA GeForce RTX 4090", gpu_model: "NVIDIA GeForce RTX 4090", gpu_count: 1, location: "Bistrița, Romania", vram_per_gpu_gb: 24, aggregate_vram_gb: 24, available_count: 4, available: true, parallelism: "single", parallel_size: 1, precision: "AWQ 4-bit", runtime_version: "vLLM 0.33.0 / CUDA 13.0", context_length: 4096, model_max_context: 40960, cache_ids: ["qwen3-14b-awq"], included_vcpus: 8, included_memory_gib: 20, included_storage_gib: 20, hourly_usd: 0.35, gpu_hourly_usd: 0.35, daily_usd: 8.4, monthly_usd: 252, stopped_hourly_usd: 0, stopped_monthly_usd: 0, cache_state: "pre_downloaded", expected_performance: { tokens_per_second: 72 }, recommended: true, lowest_cost: true, higher_performance: false },
  { id: "cfg-4090-2", configuration_id: "mc-4090-2", template_id: "vllm-cuda", template_name: "vLLM Inference", offer_id: "offer-4090", offer_model: "NVIDIA GeForce RTX 4090", gpu_model: "NVIDIA GeForce RTX 4090", gpu_count: 2, location: "Bistrița, Romania", vram_per_gpu_gb: 24, aggregate_vram_gb: 48, available_count: 2, available: true, parallelism: "tensor_parallel", parallel_size: 2, precision: "AWQ 4-bit", runtime_version: "vLLM 0.33.0 / CUDA 13.0", context_length: 4096, model_max_context: 40960, cache_ids: ["qwen3-14b-awq"], included_vcpus: 16, included_memory_gib: 40, included_storage_gib: 40, hourly_usd: 0.7, gpu_hourly_usd: 0.7, daily_usd: 16.8, monthly_usd: 504, stopped_hourly_usd: 0, stopped_monthly_usd: 0, cache_state: "pre_downloaded", expected_performance: { tokens_per_second: 140 }, recommended: false, lowest_cost: false, higher_performance: true },
  { id: "cfg-5080-4", configuration_id: "mc-5080-4", template_id: "vllm-dp-cuda", template_name: "vLLM Data Parallel", offer_id: "offer-5080", offer_model: "NVIDIA GeForce RTX 5080", gpu_model: "NVIDIA GeForce RTX 5080", gpu_count: 4, location: "Năsăud, Romania", vram_per_gpu_gb: 16, aggregate_vram_gb: 64, available_count: 0, available: false, availability_status: "temporarily_unavailable", availability_reason: "Compatible — temporarily out of capacity.", parallelism: "data_parallel", parallel_size: 4, precision: "AWQ 4-bit", runtime_version: "vLLM 0.33.0 / CUDA 13.0", context_length: 4096, model_max_context: 40960, cache_ids: ["qwen3-14b-awq"], included_vcpus: 32, included_memory_gib: 64, included_storage_gib: 80, hourly_usd: 1.08, gpu_hourly_usd: 1.08, daily_usd: 25.92, monthly_usd: 777.6, stopped_hourly_usd: 0, stopped_monthly_usd: 0, cache_state: "pre_downloaded", expected_performance: { concurrent_tokens_per_second: 480 }, recommended: false, lowest_cost: false, higher_performance: true },
];

const model = {
  id: "vllm-qwen3-14b-awq",
  template_id: "vllm-cuda",
  template_name: "vLLM Inference",
  name: "Qwen3 14B AWQ",
  family: "Qwen3",
  version: "14B AWQ",
  workload: "text-generation",
  license: "Apache-2.0",
  artifact_bytes: 10_500_000_000,
  precision: "AWQ 4-bit / FP16 compute",
  required_vram_gb: 8,
  recommended_vram_gb: 16,
  supported_gpu_models: ["NVIDIA GeForce RTX 4090", "NVIDIA GeForce RTX 5080"],
  min_gpu_count: 1,
  max_gpu_count: 4,
  runtime_compatibility: "vLLM 0.33.0 / PyTorch 2.14.0+cu130",
  context_length: 40960,
  limits: { api_authentication: "required", gpu_memory_utilization: 0.86 },
  benchmarks: { tokens_per_second: 72 },
  cache_id: "qwen3-14b-awq",
  qualification_state: "qualified",
  qualification: { source: "measured-test-fixture" },
  available: true,
  compatible: true,
  deployable: true,
  compatibility_status: "available",
  disabled_reason: "",
  cache_availability: "pre_downloaded",
  configurations,
  available_configuration_count: 2,
  compatible_configuration_count: 3,
  starting_hourly_usd: 0.35,
  has_pre_downloaded_base: true,
};

const matrix = {
  model_id: model.id,
  model_name: model.name,
  required_vram_gb_per_device: model.required_vram_gb,
  aggregate_vram_is_not_unified: true,
  generated_at: now,
  combinations: [
    { offer_id: "offer-4090", gpu_model: "NVIDIA GeForce RTX 4090", gpu_count: 1, vram_per_gpu_gb: 24, aggregate_vram_gb: 24, location: "Bistrița, Romania", compatibility_status: "available", reason: "", configuration_ids: ["mc-4090-1"], recommendation: "" },
    { offer_id: "offer-4090", gpu_model: "NVIDIA GeForce RTX 4090", gpu_count: 2, vram_per_gpu_gb: 24, aggregate_vram_gb: 48, location: "Bistrița, Romania", compatibility_status: "available", reason: "", configuration_ids: ["mc-4090-2"], recommendation: "" },
    { offer_id: "offer-4090", gpu_model: "NVIDIA GeForce RTX 4090", gpu_count: 3, vram_per_gpu_gb: 24, aggregate_vram_gb: 72, location: "Bistrița, Romania", compatibility_status: "not_qualified", reason: "This exact model, GPU family and GPU count has not passed workload qualification.", configuration_ids: [], recommendation: "Available with 2 × RTX 4090." },
    { offer_id: "offer-4090", gpu_model: "NVIDIA GeForce RTX 4090", gpu_count: 4, vram_per_gpu_gb: 24, aggregate_vram_gb: 96, location: "Bistrița, Romania", compatibility_status: "incompatible", reason: "This model requires at least 16 GB of GPU memory per device.", configuration_ids: [], recommendation: "Available with 2 × RTX 4090." },
    { offer_id: "offer-5080", gpu_model: "NVIDIA GeForce RTX 5080", gpu_count: 1, vram_per_gpu_gb: 16, aggregate_vram_gb: 16, location: "Năsăud, Romania", compatibility_status: "not_qualified", reason: "This exact model, GPU family and GPU count has not passed workload qualification.", configuration_ids: [], recommendation: "Available with 1 × RTX 4090." },
    { offer_id: "offer-5080", gpu_model: "NVIDIA GeForce RTX 5080", gpu_count: 2, vram_per_gpu_gb: 16, aggregate_vram_gb: 32, location: "Năsăud, Romania", compatibility_status: "not_qualified", reason: "This exact model, GPU family and GPU count has not passed workload qualification.", configuration_ids: [], recommendation: "Available with 2 × RTX 4090." },
    { offer_id: "offer-5080", gpu_model: "NVIDIA GeForce RTX 5080", gpu_count: 3, vram_per_gpu_gb: 16, aggregate_vram_gb: 48, location: "Năsăud, Romania", compatibility_status: "not_qualified", reason: "This exact model, GPU family and GPU count has not passed workload qualification.", configuration_ids: [], recommendation: "Available with 2 × RTX 4090." },
    { offer_id: "offer-5080", gpu_model: "NVIDIA GeForce RTX 5080", gpu_count: 4, vram_per_gpu_gb: 16, aggregate_vram_gb: 64, location: "Năsăud, Romania", compatibility_status: "temporarily_unavailable", reason: "Compatible — temporarily out of capacity.", configuration_ids: ["mc-5080-4"], recommendation: "" },
  ],
};

let submitted = null;
let theme = "light";
let streamFailure = false;
let sseConnections = 0;
const streams = new Set();
const apiCounts = new Map();
let instance = makeDeployment("PROVISIONING");

function makeDeployment(status) {
  const ready = status === "READY";
  return {
    id: "dep-browser",
    name: "vllm-1",
    status,
    status_reason: ready ? "" : "Preparing your encrypted workspace and starting the instance.",
    gpu: { model: "NVIDIA GeForce RTX 4090", models: [{ model: "NVIDIA GeForce RTX 4090", count: 1, vram_per_gpu_mb: 24576 }], count: 1, vram_per_gpu_mb: 24576, aggregate_vram_mb: 24576, aggregate_vram_note: "Physically distributed GPU memory." },
    resources: { vcpus: 8, memory_mb: 24576, storage_gb: 20, storage_type: "local encrypted ephemeral SSD" },
    template_id: "vllm-cuda", template_version: "phase17-fixture", image_digest_qualified: true, qualification_id: "qual-test", location: "Bistrița, Romania", location_id: "loc-bistrita",
    created_at: now, updated_at: now, ready_at: ready ? now : null, terminated_at: null,
    estimated_cost_usd: ready ? 0.12 : 0, hourly_estimate_usd: 0.35, current_hourly_estimate_usd: 0.35,
    pricing: quote(configurations[0], 20),
    ssh: null, workspace: { available: ready, reason: ready ? "" : "Browser workspace tools become available when the instance is READY.", supported_tools: { terminal: true, files: true, jupyter: false, application: false }, tools: { terminal: ready, files: ready, jupyter: false, application: false }, personal_ssh_available: false, closing_note: "Closing a workspace does not stop the instance.", storage_note: "Files persist across Stop/Start.", included_in_instance: true },
    stopped_resource_policy: "Storage only", terminated_data_policy: "Permanent deletion", progress: [], events: [],
  };
}

function json(res, status, payload) {
  const body = JSON.stringify(payload);
  res.writeHead(status, { "Content-Type": "application/json", "Cache-Control": "no-store", "Content-Length": Buffer.byteLength(body) });
  res.end(body);
}

function sendSse(res, event, payload, id) {
  if (id) res.write(`id: ${id}\n`);
  res.write(`event: ${event}\n`);
  res.write(`data: ${JSON.stringify(payload)}\n\n`);
}

async function waitForApiCount(pathname, minimum, timeoutMs) {
  const deadline = performance.now() + timeoutMs;
  while ((apiCounts.get(pathname) ?? 0) < minimum) {
    if (performance.now() >= deadline) {
      throw new Error(`Timed out waiting for ${minimum} requests to ${pathname}`);
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
}

function contentType(file) {
  return { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".woff2": "font/woff2", ".json": "application/json" }[path.extname(file)] ?? "application/octet-stream";
}

function serveStatic(res, pathname) {
  const direct = path.resolve(distRoot, pathname.replace(/^\/+/, ""));
  const file = direct.startsWith(distRoot + path.sep) && fs.existsSync(direct) && fs.statSync(direct).isFile()
    ? direct
    : path.resolve(distRoot, "index.html");
  if (!file.startsWith(distRoot + path.sep) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
    res.writeHead(404, { "Content-Type": "text/plain" });
    res.end("not found");
    return;
  }
  res.writeHead(200, { "Content-Type": contentType(file), "Cache-Control": "no-store" });
  fs.createReadStream(file).pipe(res);
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  const pathname = url.pathname;
  if (!pathname.startsWith("/api/")) return serveStatic(res, pathname);
  apiCounts.set(pathname, (apiCounts.get(pathname) ?? 0) + 1);
  if (pathname === "/api/v1/auth/session") return json(res, 200, { authenticated: true, user: { ...user, theme_preference: theme } });
  if (pathname === "/api/v1/account/notifications") return json(res, 200, { unread_count: 0, items: [] });
  if (pathname === "/api/v1/account/ssh-keys") return json(res, 200, { ssh_keys: [] });
  if (pathname === "/api/v1/billing/summary") return json(res, 200, { currency: "USD", notice: "Prepaid service credit", paid_balance_usd: 10, promotional_balance_usd: 0, balance_usd: 10, available_after_open_usage_usd: 10, open_usage_usd: 0, current_spending_rate_usd: 0, current_spending_totals: { per_minute_usd: 0, per_hour_usd: 0, per_24h_usd: 0, per_30d_usd: 0 }, billable_reservation_count: 1, estimated_remaining_seconds: null, estimated_remaining_hours: null, additional_storage_rates: { per_gib_month_usd: 1, per_gib_30d_usd: 1, per_gib_720h_usd: 1, per_gib_24h_usd: 0.0333, per_gib_hour_usd: 0.00139, per_gib_minute_usd: 0.000023, hours_per_month: 720, days_per_month: 30 }, real: { available: false }, usage: [] });
  if (pathname === "/api/v1/public/offers") return json(res, 200, {
    offers: [
      { id: "offer-4090", model: "NVIDIA GeForce RTX 4090", pricing_mode: "single_model", location: "Bistrița, Romania", available_count: 5, deployable: true, supported_gpu_counts: [1, 2, 3, 4, 5], price: { gpu_hour_usd: 0.35 }, standard_package: { vcpus_per_gpu: 8, nominal_vram_gib_per_gpu: 24, ram_gib_per_gpu: 20, included_storage_gib_per_gpu: 170 } },
      { id: "offer-5080", model: "NVIDIA GeForce RTX 5080", pricing_mode: "single_model", location: "Năsăud, Romania", available_count: 6, deployable: true, supported_gpu_counts: [1, 2, 3, 4, 5, 6], price: { gpu_hour_usd: 0.27 }, standard_package: { vcpus_per_gpu: 7, nominal_vram_gib_per_gpu: 16, ram_gib_per_gpu: 16, included_storage_gib_per_gpu: 243 } },
      { id: "offer-5080-other", model: "NVIDIA GeForce RTX 5080", pricing_mode: "single_model", location: "Bistrița, Romania", available_count: 5, deployable: true, supported_gpu_counts: [1, 2, 3, 4, 5], price: { gpu_hour_usd: 0.27 }, standard_package: { vcpus_per_gpu: 8, nominal_vram_gib_per_gpu: 16, ram_gib_per_gpu: 16, included_storage_gib_per_gpu: 215 } },
    ],
  });
  if (pathname === "/api/v1/public/apps") return json(res, 200, { count: 1, categories: { language_models: "Language Models" }, generated_at: now, owned_infrastructure: true, apps: [{ id: "vllm-cuda", name: "vLLM Inference", category: "language_models", category_label: "Language Models", summary: "Qualified OpenAI-compatible model serving.", description: "OpenAI-compatible model serving.", action_label: "Open Terminal", browser_mode: "terminal", application_kind: null, models: [{ id: model.id, name: model.name }], qualification: "production-qualified", commercial_supply_chain_qualified: true, qualification_note: "Measured exact scopes.", featured: true, compatible: true, deployable: true, disabled_reason: "", starting_hourly_usd: 0.35, compatible_configurations: configurations }] });
  if (pathname === "/api/v1/public/models") return json(res, 200, { models: [model], count: 1, deployable_count: 1, generated_at: now, owned_infrastructure: true });
  if (pathname === `/api/v1/public/models/${model.id}/compatibility`) return json(res, 200, matrix);
  if (pathname === "/api/v1/public/templates") return json(res, 200, { offer_id: url.searchParams.get("offer_id"), gpu_count: Number(url.searchParams.get("gpu_count")), generated_at: now, custom_images_enabled: false, templates: [{ id: "vllm-cuda", name: "vLLM Inference", description: "OpenAI-compatible model serving.", runtime_profile: "v3", template_version: "phase17-fixture", cuda_version: "13.0", registry_digest: "sha256:" + "a".repeat(64), catalog_tier: "production", browser_mode: "terminal", capabilities: ["ssh", "cuda", "python", "vllm"], qualification: "internal-qualified", qualification_note: "Measured exact scope.", min_gpu_count: 1, max_gpu_count: 4, compatible: true, available: true, compatibility_status: "available", disabled_reason: "", qualification_checks: [], qualification_summary: null, available_for_internal_testing: true, deployable_for_current_account: true, commercial_supply_chain_qualified: true, commercial_qualification: {}, signed_internal_image: true, internal_supply_chain_note: "", compatible_gpu_counts: [1, 2, 4], available_gpu_counts: [1, 2], max_compatible_gpu_count: 4 }] });
  if (pathname === "/api/v1/public/configuration") {
    const count = Number(url.searchParams.get("gpu_count"));
    const config = configurations.find((item) => item.gpu_count === count) ?? configurations[0];
    const sample = quote(config, config.included_storage_gib);
    return json(res, 200, { offer_id: config.offer_id, template_id: config.template_id, gpu_count: config.gpu_count, model_configuration_id: config.configuration_id, limits: { max_storage_gb: 100, min_storage_gb: config.included_storage_gib, included_vcpus: config.included_vcpus, included_memory_mb: config.included_memory_gib * 1024, included_storage_gb: config.included_storage_gib, available_standard_slots: config.available_count, guaranteed_host_capacity: 12, max_additional_storage_gb: 100 - config.included_storage_gib, minimum_vcpus_per_gpu: 2, maximum_vcpus_per_gpu: 8, recommended_vcpus_per_gpu: 8, standard_vcpus_per_gpu: 8, minimum_memory_gib_per_gpu: 8, maximum_memory_gib_per_gpu: 24, recommended_memory_gib_per_gpu: 24, standard_memory_gib_per_gpu: 24, minimum_vcpus_total: config.gpu_count * 2, maximum_vcpus_total: config.gpu_count * 8, minimum_memory_mb_total: config.gpu_count * 8192, maximum_memory_mb_total: config.gpu_count * 24576 }, suggested: { gpu_count: config.gpu_count, vcpus_included: config.included_vcpus, memory_mb_included: config.included_memory_gib * 1024, storage_gb: config.included_storage_gib, additional_storage_gib: 0 }, estimate: { gpu_hour_usd: config.hourly_usd, cpu_hour_usd: 0, memory_hour_usd: 0, storage_hour_usd: 0, hourly_usd: config.hourly_usd, daily_usd: config.daily_usd }, aggregate_vram_gb: config.aggregate_vram_gb, quote: sample, standard_package: sample.standard_package, vram_note: "Distributed", fair_share_note: "Live limits" });
  }
  if (pathname === "/api/v1/public/pricing/quote") {
    const count = Number(url.searchParams.get("gpu_count"));
    const storage = Number(url.searchParams.get("storage_gb"));
    const config = configurations.find((item) => item.gpu_count === count) ?? configurations[0];
    return json(res, 200, {
      ...quote({ ...config, included_storage_gib: storage,
        included_vcpus: Number(url.searchParams.get("vcpus")) || config.included_vcpus }, storage),
      resource_limits: { cpu_policy_version: 2, minimum_vcpus_total: 4, maximum_vcpus_total: 24,
        recommended_vcpus_total: config.included_vcpus },
      model_configuration_id: url.searchParams.get("model_configuration_id"),
    });
  }
  if (pathname === "/api/v1/instance-names" && req.method === "POST") return json(res, 201, { name: "vllm-1", base_name: "vllm", source: "automatic", reservation_token: "nm-browser-1" });
  if (pathname === "/api/v1/instances/events") {
    if (streamFailure) return json(res, 503, { error: "TEST_UNAVAILABLE", message: "stream temporarily unavailable" });
    sseConnections += 1;
    res.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-cache", Connection: "keep-alive" });
    streams.add(res);
    sendSse(res, "snapshot", { instances: [instance], event_cursor: 10 }, 10);
    res.on("close", () => streams.delete(res));
    return;
  }
  if (pathname === "/api/v1/instances" && req.method === "POST") {
    const parts = [];
    req.on("data", (part) => parts.push(part));
    req.on("end", () => {
      const body = JSON.parse(Buffer.concat(parts));
      submitted = body;
      json(res, 201, { id: instance.id });
    });
    return;
  }
  if (pathname === "/api/v1/instances") return json(res, 200, { instances: [instance] });
  if (pathname === `/api/v1/instances/${instance.id}`) return json(res, 200, instance);
  if (pathname === `/api/v1/instances/${instance.id}/metrics`) return json(res, 200, { deployment_id: instance.id, metrics: [], gpu: [], latest: null, sampled_at: now, limits: { vcpus: 8, memory_mb: 24576, storage_bytes: 20 * 1024 ** 3 }, refresh_after_s: 15 });
  if (pathname === "/api/v1/dashboard") return json(res, 200, { summary: { running_instances: instance.status === "READY" ? 1 : 0, stopped_workspaces: 0, reserved_gpus: instance.status === "READY" ? 1 : 0, balance_usd: 10, paid_balance_usd: 10, promotional_balance_usd: 0, open_usage_usd: 0, current_spending_rate_usd: 0.35, available_after_open_usage_usd: 10, estimated_remaining_seconds: 100000, support_unread_count: 0 }, notifications: [], recent_instances: [instance], recent_activity: [] });
  if (pathname === "/favicon.ico") { res.writeHead(204); return res.end(); }
  return json(res, 404, { error: "NOT_FOUND", message: "Not in phase17 fixture" });
});

await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const baseUrl = `http://127.0.0.1:${server.address().port}`;
const result = { started_at: new Date().toISOString(), checks: {}, screenshots: [], failures: [], propagation_ms: null, fallback_ms: null };
const browser = await chromium.launch({ executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox", "--no-proxy-server"] });

async function capture(page, name, fullPage = true) {
  const destination = path.join(screenshotDir, `${name}.png`);
  await page.screenshot({ path: destination, fullPage, animations: "disabled" });
  result.screenshots.push(path.basename(destination));
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 4; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(100);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

function pushLifecycle(status, eventId) {
  instance = makeDeployment(status);
  const payload = { event_id: eventId, deployment_id: instance.id, status, status_reason: instance.status_reason, updated_at: now, ready_at: instance.ready_at, terminated_at: null };
  for (const stream of streams) sendSse(stream, "lifecycle", payload, eventId);
}

try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(String(error)));
  await page.goto(`${baseUrl}/docs/model-catalog`);
  const modelCard = page.locator(".docs-model-card").filter({ hasText: model.name });
  await modelCard.getByText("Ready to deploy", { exact: true }).waitFor();
  await modelCard.getByText("Tested configurations (3)").click();
  await modelCard.getByText("Independent replicas").waitFor();
  await page.locator(".docs-model-hardware summary").click();
  await page.getByLabel("GPU count", { exact: true }).selectOption("2");
  await page.getByLabel("Minimum total VRAM (GiB)").fill("48");
  await page.getByLabel("Maximum hourly rate (USD)").fill("0.4");
  await page.getByText("No models match those filters.").waitFor();
  await page.getByLabel("Maximum hourly rate (USD)").fill("0.7");
  await modelCard.getByText("Tested configurations (1)").waitFor();
  await page.getByLabel("GPU count", { exact: true }).selectOption("4");
  await page.getByLabel("Maximum hourly rate (USD)").fill("1.1");
  await modelCard.getByText("Temporarily unavailable", { exact: true }).waitFor();
  assert.equal(await modelCard.getByRole("link", { name: /^Configure/ }).count(), 0);
  await page.getByRole("checkbox", { name: "Ready to deploy" }).check();
  await page.getByText("No models match those filters.").waitFor();
  await page.getByRole("button", { name: "Clear filters" }).click();
  await modelCard.getByText("Tested configurations (3)").click();
  result.checks.hardware_and_price_filters_match_the_same_configuration = true;
  const templatesRoute = "**/api/v1/public/templates?*";
  await page.route(templatesRoute, async (route) => {
    const response = await route.fetch();
    const data = await response.json();
    for (const template of data.templates) {
      Object.assign(template, {
        compatible: false, available: false, compatibility_status: "incompatible",
        disabled_reason: "Generic environment requires a different resource package.",
      });
    }
    await route.fulfill({ response, json: data });
  });
  await modelCard.getByRole("link", { name: /Choose Qwen3 14B AWQ on 2 .*Tensor parallel/ }).click();
  await page.waitForURL(/\/apps\/deploy\?app=vllm-cuda&model=vllm-qwen3-14b-awq&selection=cfg-4090-2/);
  const review = page.locator(".apps-review");
  await review.locator(".apps-review-price").waitFor();
  assert.match(await review.innerText(), /\$0\.70\/hr/);
  assert.match(await review.innerText(), /40 GiB/);
  const customName = review.getByRole("textbox", { name: "Instance name" });
  await page.waitForFunction(() => document.querySelector(".apps-review-price input")?.value === "vllm-1");
  await customName.fill("review-model");
  assert.equal(await customName.inputValue(), "review-model");
  await capture(page, "exact-model-review");
  await page.unroute(templatesRoute);
  result.checks.model_catalog_opens_exact_configuration = true;
  await page.goto(`${baseUrl}/deploy?app=vllm-cuda`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Choose hardware" }).waitFor();
  await page.getByLabel("GPU count for RTX 4090").selectOption("5");
  assert.match(await page.getByLabel("Configuration summary").innerText(), /Aggregate VRAM\s*120 GiB/);
  assert.match(await page.getByLabel("Configuration summary").innerText(), /Included system RAM\s*100 GiB/);
  assert.match(await page.getByLabel("Configuration summary").innerText(), /850 GiB/);
  await page.getByLabel("GPU count for RTX 5080").selectOption("6");
  assert.match(await page.getByLabel("Configuration summary").innerText(), /Included vCPU\s*42/);
  assert.match(await page.getByLabel("Configuration summary").innerText(), /1458 GiB/);
  await page.getByLabel("GPU count for RTX 4090").selectOption("3");
  assert.match(await page.getByLabel("Configuration summary").innerText(), /72 GiB/);
  await page.getByLabel("GPU count for RTX 4090").selectOption("2");
  assert.equal(await page.getByRole("list", { name: "Deployment steps" }).locator("li").count(), 3);
  assert.equal(await page.locator("input[type=range]").count(), 0);
  result.checks.fixed_and_arbitrary_count_controls = true;
  await setTheme(page, "light");
  await capture(page, "hardware-desktop-light");
  await setTheme(page, "dark");
  await capture(page, "hardware-desktop-dark");
  await page.getByRole("button", { name: "Choose environment", exact: true }).click();
  await page.getByRole("heading", { name: "Large language models" }).waitFor();
  await page.getByRole("button", { name: /Qwen3 14B AWQ/i }).waitFor();
  await page.getByRole("searchbox", { name: "Search environments" }).fill("Qwen3");
  assert.equal(await page.getByRole("button", { name: /vLLM Inference/i }).count(), 0);
  await page.getByRole("button", { name: /Qwen3 14B AWQ/i }).click();
  await page.getByRole("searchbox", { name: "Search environments" }).clear();
  await capture(page, "environment-desktop-dark");
  await page.getByRole("button", { name: "Review deployment" }).click();
  await page.waitForFunction(() => document.querySelector("#deployment-name")?.value === "vllm-1");
  await page.locator("#deployment-name").fill("my-custom-run");
  assert.equal(await page.locator("#deployment-name").inputValue(), "my-custom-run");
  await page.locator("#deployment-name").fill("vllm-1");
  await page.getByText("$0 ongoing charge when stopped.", { exact: false }).waitFor();
  assert.match(await page.getByLabel("Configuration summary").innerText(), /Included system RAM\s*40 GiB/);
  await page.getByLabel("Total vCPUs").selectOption("12");
  await page.waitForFunction(() => document.querySelector("#deployment-cpu")?.value === "12");
  assert.match(await page.getByLabel("Configuration summary").innerText(), /Included vCPU\s*12/);
  await capture(page, "review-desktop-dark");
  for (const width of [320, 390, 600, 768, 900, 1080, 1440]) {
    await page.setViewportSize({ width, height: 844 });
    assert.ok(await page.locator(".deployment-summary").evaluate(panel => {
      const bounds = panel.getBoundingClientRect();
      return [...panel.querySelectorAll("dt,dd")].every(cell => {
        const rect = cell.getBoundingClientRect();
        return rect.left >= bounds.left && rect.right <= bounds.right && cell.scrollWidth <= cell.clientWidth + 1;
      });
    }), `Resource summary overflows at ${width}px`);
  }
  result.checks.resource_summary_fits = true;
  await page.setViewportSize({ width: 390, height: 844 });
  for (const palette of ["dark", "light"]) {
    await setTheme(page, palette);
    assert.ok((await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)) <= 1);
    await capture(page, `review-mobile-${palette}`);
  }
  await page.getByRole("button", { name: "Deploy instance" }).click();
  await page.waitForURL("**/dashboard/instances/dep-browser");
  assert.equal(submitted.name_source, "automatic");
  assert.equal(submitted.expected_storage_gb, 340);
  assert.equal(submitted.expected_quote_signature, "a".repeat(64));
  assert.equal(submitted.model_configuration_id, "mc-4090-2");
  assert.equal(submitted.vcpus, 12);
  assert.equal(submitted.expected_vcpus, 12);
  assert.equal(submitted.expected_memory_mb, 40 * 1024);
  result.checks.dynamic_cpu_selection = true;
  assert.equal(submitted.memory_mb, undefined);
  result.checks.three_step_deployment_and_automatic_name = true;
  await page.setViewportSize({ width: 1440, height: 1000 });

  await page.goto(`${baseUrl}/dashboard/instances`, { waitUntil: "domcontentloaded" });
  await page.locator(".instances-table").waitFor({ timeout: 20_000 });
  await page.getByText("PROVISIONING", { exact: true }).waitFor();
  assert.equal(streams.size, 1);
  const firstConnection = sseConnections;
  for (const stream of streams) stream.end();
  streams.clear();
  await page.waitForTimeout(4_000);
  assert.ok(sseConnections >= firstConnection + 1, "EventSource did not automatically reconnect");
  result.checks.sse_automatic_reconnect = true;
  const requestsBeforeEvent = apiCounts.get("/api/v1/instances") ?? 0;
  const started = performance.now();
  pushLifecycle("READY", 11);
  await page.getByText("READY", { exact: true }).waitFor({ timeout: 1_000 });
  result.propagation_ms = Math.round(performance.now() - started);
  assert.ok(result.propagation_ms < 1_000);
  assert.ok((apiCounts.get("/api/v1/instances") ?? 0) > requestsBeforeEvent);
  result.checks.sse_event_driven_ready = true;
  await setTheme(page, "light");
  await setTheme(page, "dark");
  await page.setViewportSize({ width: 390, height: 844 });
  await setTheme(page, "light");
  await setTheme(page, "dark");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.getByRole("link", { name: "SSH Keys", exact: true }).click();
  await page.waitForURL("**/dashboard/ssh-keys", { timeout: 5_000 });
  await page.waitForTimeout(500);
  assert.equal(streams.size, 0, "SSE connection remained after client-side navigation");
  result.checks.navigation_cleanup = true;
  assert.deepEqual(pageErrors, []);
  result.checks.no_page_errors = true;
  await context.close();

  instance = makeDeployment("PROVISIONING");
  streamFailure = true;
  const fallbackContext = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const fallbackPage = await fallbackContext.newPage();
  const baseline = apiCounts.get("/api/v1/instances") ?? 0;
  await fallbackPage.goto(`${baseUrl}/dashboard/instances`, { waitUntil: "domcontentloaded" });
  await fallbackPage.locator(".instances-table").waitFor();
  await fallbackPage.getByText("PROVISIONING", { exact: true }).waitFor();
  const transitionFallbackStart = performance.now();
  await waitForApiCount("/api/v1/instances", baseline + 2, 8_000);
  result.checks.polling_fallback_transitional = true;

  instance = makeDeployment("READY");
  await fallbackPage.reload({ waitUntil: "domcontentloaded" });
  await fallbackPage.getByText("READY", { exact: true }).waitFor();
  const stableBaseline = apiCounts.get("/api/v1/instances") ?? 0;
  const stableStarted = performance.now();
  await waitForApiCount("/api/v1/instances", stableBaseline + 1, 25_000);
  result.stable_fallback_ms = Math.round(performance.now() - stableStarted);
  assert.ok((apiCounts.get("/api/v1/instances") ?? 0) > stableBaseline);
  result.checks.polling_fallback_stable = true;
  await fallbackContext.close();
  result.fallback_ms = Math.round(performance.now() - transitionFallbackStart);
  result.completed_at = new Date().toISOString();
  result.passed = Object.values(result.checks).every(Boolean) && result.failures.length === 0;
  fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + "\n");
  console.log(JSON.stringify(result, null, 2));
} catch (error) {
  result.failures.push(String(error));
  result.completed_at = new Date().toISOString();
  result.passed = false;
  fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + "\n");
  throw error;
} finally {
  await browser.close();
  for (const stream of streams) stream.end();
  streams.clear();
  await new Promise((resolve) => server.close(resolve));
}
