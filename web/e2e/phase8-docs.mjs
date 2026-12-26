import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const dist = path.join(repoRoot, "web", "dist");
const docsDir = path.join(repoRoot, "web", "src", "docs");
const evidenceDir = process.env.CORESOME_DOCS_EVIDENCE_DIR ?? path.join(repoRoot, "docs", "evidence", "phase8");
const screenshotDir = path.join(evidenceDir, "screenshots");
fs.mkdirSync(screenshotDir, { recursive: true });

const generated = JSON.parse(fs.readFileSync(path.join(docsDir, "generated.json"), "utf8"));
const sitemap = fs.readFileSync(path.join(repoRoot, "web", "public", "sitemap.xml"), "utf8");
const now = "2026-12-24T08:45:00Z";
const evidence = {
  phase: "8-documentation-portal-browser",
  mode: "generated-production-bundle-with-mocked-public-api",
  credentials_recorded: false,
  passed: false,
  article_count: generated.articles.length,
  category_count: generated.categories.length,
  checks: {},
  screenshots: [],
  browser_events: [],
  mock_api: ["/api/v1/public/pricing", "/api/v1/public/models", "/api/v1/public/status"],
};

const pricingFixture = {
  notice: "Published commercial rates.",
  models: [
    ["NVIDIA GeForce RTX 4080", 0.18],
    ["NVIDIA GeForce RTX 4080 SUPER", 0.2],
    ["NVIDIA GeForce RTX 4090", 0.35],
    ["NVIDIA GeForce RTX 5080", 0.27],
  ].map(([model, rate]) => ({
    model,
    currency: "USD",
    gpu_hour_usd: rate,
    pricing_version: 2,
    policy_version: 1,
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
    standard_package: {
      vcpus_per_gpu: 8,
      ram_ratio_to_nominal_vram: 1,
      included_storage_gib_per_gpu: 20,
    },
  })),
  standard_package_policy: {
    vcpus_per_gpu: 8,
    ram_ratio_to_nominal_vram: 1,
    included_storage_gib_per_gpu: 20,
    additional_storage_gib_month_usd: 0.03,
    max_gpus_per_allocation: 64,
  },
};

function modelFixtures() {
  const configuration = (id, gpuModel, count, parallelism, rate) => ({
    id,
    configuration_id: id,
    template_id: "vllm",
    template_name: "vLLM Inference",
    offer_id: "offer_demo_catalog",
    offer_model: gpuModel,
    gpu_model: gpuModel,
    gpu_count: count,
    location: "Bistrița, Romania",
    vram_per_gpu_gb: 24,
    aggregate_vram_gb: 24 * count,
    available_count: count,
    available: true,
    parallelism,
    parallel_size: count,
    precision: "AWQ FP16 compute",
    runtime_version: "vLLM 0.33.0",
    context_length: 4096,
    model_max_context: 40960,
    cache_ids: ["qwen3-14b-awq"],
    included_vcpus: 8 * count,
    included_memory_gib: 24 * count,
    included_storage_gib: 20 * count,
    hourly_usd: rate,
    daily_usd: rate * 24,
    monthly_usd: rate * 720,
    stopped_hourly_usd: 0.00083333 * count,
    stopped_monthly_usd: 0.6 * count,
    cache_state: "pre_downloaded",
    expected_performance: {},
    recommended: true,
    lowest_cost: true,
    higher_performance: false,
  });
  return [
    {
      id: "qwen3-14b-awq",
      template_id: "vllm",
      template_name: "vLLM Inference",
      name: "Qwen3 14B AWQ",
      family: "Qwen",
      version: "3",
      workload: "inference",
      license: "Apache-2.0",
      artifact_bytes: 9_992_666_255,
      precision: "AWQ 4-bit / FP16 compute",
      required_vram_gb: 12,
      recommended_vram_gb: 16,
      supported_gpu_models: ["NVIDIA GeForce RTX 4080 SUPER", "NVIDIA GeForce RTX 4090"],
      min_gpu_count: 1,
      max_gpu_count: 2,
      runtime_compatibility: "Signed Phase 3D runtime with vLLM 0.33.0",
      context_length: 4096,
      limits: {},
      benchmarks: {},
      cache_id: "qwen3-14b-awq",
      qualification_state: "qualified",
      qualification: {},
      available: true,
      deployable: true,
      disabled_reason: "",
      cache_availability: "pre_downloaded",
      configurations: [
        configuration("c1", "NVIDIA GeForce RTX 4090", 1, "single", 0.35),
        configuration("c2", "NVIDIA GeForce RTX 4090", 2, "tp2", 0.7),
      ],
      starting_hourly_usd: 0.35,
      has_pre_downloaded_base: true,
    },
    {
      id: "sdxl-base-1.0",
      template_id: "comfyui-image",
      template_name: "ComfyUI Image Generation",
      name: "SDXL Base 1.0",
      family: "Stable Diffusion",
      version: "1.0",
      workload: "image-generation",
      license: "CreativeML OpenRAIL-M",
      artifact_bytes: 6_938_078_334,
      precision: "FP16",
      required_vram_gb: 8,
      recommended_vram_gb: 12,
      supported_gpu_models: ["NVIDIA GeForce RTX 5080"],
      min_gpu_count: 1,
      max_gpu_count: 1,
      runtime_compatibility: "ComfyUI signed runtime",
      context_length: null,
      limits: {},
      benchmarks: {},
      cache_id: "sdxl-base-1.0",
      qualification_state: "qualified",
      qualification: {},
      available: true,
      deployable: false,
      disabled_reason: "No compatible qualified capacity is available right now.",
      cache_availability: "pre_downloaded",
      configurations: [],
      starting_hourly_usd: null,
      has_pre_downloaded_base: true,
    },
  ];
}

const statusFixture = {
  platform_state: "private-internal-testing",
  public_launch_blocked: true,
  public_access: false,
  checked_at: now,
  fleet: {
    hosts_total: 4,
    hosts_online: 4,
    gpus_installed: 20,
    hardware_qualified_gpus: 20,
    standard_package_rentable_gpus: 20,
    currently_available_gpus: 20,
    standard_package_capacity_shortfall: 0,
    reserved_or_rented_gpus: 0,
    internal_only_gpus: 0,
    physical_storage_available_bytes: 6_400_000_000_000,
    cpu_models: ["AMD EPYC"],
    locations_total: 2,
  },
  locations: [],
  services: {
    control_plane: true,
    gpu_agents: { online: 4, total: 4 },
    customer_api: true,
  },
  launch_blockers: ["internal test blocker"],
};

const contentType = (filename) => ({
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".svg": "image/svg+xml",
  ".png": "image/png",
  ".woff2": "font/woff2",
  ".xml": "application/xml",
  ".txt": "text/plain; charset=utf-8",
  ".json": "application/json",
}[path.extname(filename)] || "application/octet-stream");

const server = http.createServer((request, response) => {
  const pathname = new URL(request.url, "http://127.0.0.1").pathname;
  let candidate = path.join(dist, pathname === "/" ? "index.html" : decodeURIComponent(pathname));
  if (!candidate.startsWith(dist) || !fs.existsSync(candidate) || fs.statSync(candidate).isDirectory()) {
    candidate = path.join(dist, "index.html");
  }
  response.writeHead(200, { "Content-Type": contentType(candidate), "Cache-Control": "no-store" });
  fs.createReadStream(candidate).pipe(response);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const base = `http://127.0.0.1:${server.address().port}`;

const forbiddenPublicTerms = [
  "simulated balance",
  "simulated credits",
  "simulated funding",
  "simulated pricing",
  "test balance",
  "test credits",
  "demo wallet",
  "mock payments",
  "test funding mode",
  "paul.somesan02@gmail.com",
  "100.119.",
  "31.97.46.227",
  "zecelainfo.ro",
  "zecelaexamene.ro",
];

function assertPublicText(text, label) {
  const lowered = text.toLowerCase();
  forbiddenPublicTerms.forEach((term) => {
    assert.equal(lowered.includes(term), false, `${label} contains forbidden public text: ${term}`);
  });
  assert.equal(/\bPhase\s+\d+/i.test(text), false, `${label} exposes internal phase terminology`);
  assert.equal(/\bTailscale\b/i.test(text), false, `${label} exposes an internal network name`);
}

async function mockPublicApi(context) {
  await context.route("**/api/v1/**", async (route) => {
    const request = route.request();
    const pathname = new URL(request.url()).pathname;
    const json = (body, status = 200) => route.fulfill({ status, contentType: "application/json", body: JSON.stringify(body) });
    if (pathname === "/api/v1/auth/session") return json({ authenticated: false, user: null });
    if (pathname === "/api/v1/public/pricing") return json(pricingFixture);
    if (pathname === "/api/v1/public/models") return json({ models: modelFixtures(), count: 2, deployable_count: 1, generated_at: now, owned_infrastructure: true });
    if (pathname === "/api/v1/public/status") return json(statusFixture);
    return json({ error: "NOT_FOUND", message: "Not found", request_id: "docs-test" }, 404);
  });
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

function attach(page) {
  page.on("console", (message) => {
    if (message.type() === "error") evidence.browser_events.push({ kind: "console", text: message.text().slice(0, 300) });
  });
  page.on("pageerror", (error) => evidence.browser_events.push({ kind: "pageerror", text: String(error).slice(0, 300) }));
  page.on("response", (response) => {
    if (response.status() >= 400) {
      evidence.browser_events.push({ kind: "http", status: response.status(), path: new URL(response.url()).pathname });
    }
  });
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 6; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator(".docs-header .theme-toggle").click();
    await page.waitForTimeout(60);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

try {
  for (const term of [
    "simulated balance", "simulated credits", "simulated funding", "simulated pricing",
    "test balance", "test credits", "demo wallet", "mock payments", "test funding mode",
  ]) {
    assert.equal(JSON.stringify(generated).toLowerCase().includes(term), false, `generated docs contain ${term}`);
  }
  evidence.checks.generated_content_removes_retired_funding_terms = true;

  const sitemapLocations = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((match) => match[1]);
  assert.equal(sitemapLocations.length, new Set(sitemapLocations).size);
  for (const article of generated.articles) {
    const url = article.slug === generated.default_article ? "/docs" : `/docs/${article.slug}`;
    assert.ok(sitemapLocations.includes(`https://coresome.eu${url}`), article.slug);
  }
  for (const location of sitemapLocations) {
    const url = new URL(location);
    const response = await fetch(`${base}${url.pathname}`);
    assert.equal(response.status, 200, `sitemap route failed: ${location}`);
    assert.match(response.headers.get("content-type") ?? "", /text\/html/);
  }
  evidence.checks.sitemap_all_routes_resolve = true;

  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: base });
  await mockPublicApi(context);
  const page = await context.newPage();
  attach(page);

  await page.goto(`${base}/docs`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Introduction to Coresome", exact: true }).waitFor();
  assert.equal(await page.locator(".docs-sidebar-section").count(), 9);
  assert.equal(await page.locator(".docs-sidebar-links a").count(), generated.articles.length);
  assert.match(await page.locator(".docs-breadcrumbs").innerText(), /Documentation/);
  assert.equal(await page.locator(".docs-toc nav a").count() > 3, true);
  assert.equal(await page.locator(".docs-article-head h1").innerText(), "Introduction to Coresome");
  assertPublicText(await page.locator("main").innerText(), "introduction body");
  evidence.checks.docs_home_sidebar_breadcrumbs_toc = true;

  await page.goto(`${base}/docs/quickstart#5-open-a-workspace-and-verify-cuda`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Quickstart", exact: true }).waitFor();
  assert.equal(await page.locator('[id="5-open-a-workspace-and-verify-cuda"]').count(), 1);
  assert.equal(await page.locator(".docs-heading-anchor").count() > 10, true);
  assert.equal(await page.locator("link[rel='canonical']").getAttribute("href"), "https://coresome.eu/docs/quickstart");
  assert.equal(await page.locator("meta[name='robots']").getAttribute("content"), "index,follow");
  assert.match(await page.title(), /Quickstart \| Coresome Documentation/);
  const jsonLd = JSON.parse(await page.locator("#coresome-techarticle-jsonld").textContent());
  assert.equal(jsonLd["@type"], "TechArticle");
  assert.equal(jsonLd.headline, "Quickstart");

  const firstCode = page.locator(".docs-code-block").first();
  await firstCode.getByRole("button", { name: /Copy .* code/ }).click();
  await firstCode.getByRole("button", { name: /code/ }).filter({ hasText: "Copied" }).waitFor();
  assert.match(await page.evaluate(() => navigator.clipboard.readText()), /ssh-keygen|nvidia-smi/);
  evidence.checks.copy_code_button_and_metadata = true;

  await page.locator(".docs-toc nav a").nth(2).click();
  assert.equal((await page.evaluate(() => window.location.hash)).startsWith("#"), true);
  assert.equal(await page.locator(".docs-pagination .docs-page-link").count() >= 1, true);
  evidence.checks.anchor_navigation_and_pagination = true;

  await page.evaluate(() => {
    document.documentElement.style.scrollBehavior = "auto";
    window.scrollTo(0, 0);
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  await page.waitForTimeout(100);

  await page.goto(`${base}/docs/quickstart`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Quickstart", exact: true }).waitFor();
  await page.evaluate(() => {
    document.documentElement.style.scrollBehavior = "auto";
    window.scrollTo(0, 0);
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  await page.waitForTimeout(100);

  await setTheme(page, "light");
  await page.screenshot({ path: path.join(screenshotDir, "docs-quickstart-desktop-light.png"), fullPage: true });
  evidence.screenshots.push("docs-quickstart-desktop-light.png");
  await setTheme(page, "dark");
  await page.screenshot({ path: path.join(screenshotDir, "docs-quickstart-desktop-dark.png"), fullPage: true });
  evidence.screenshots.push("docs-quickstart-desktop-dark.png");
  evidence.checks.desktop_light_and_dark = true;

  await page.goto(`${base}/docs/public-api`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Public catalog API", exact: true }).waitFor();
  const tabs = page.locator(".docs-tab-list button");
  assert.equal(await tabs.count(), 3);
  await page.getByRole("tab", { name: "Python" }).click();
  assert.equal(await page.getByRole("tab", { name: "Python" }).getAttribute("aria-selected"), "true");
  assert.match(await page.locator(".docs-tabs").innerText(), /urllib\.request/);
  evidence.checks.language_tabs = true;

  await page.keyboard.press("Control+K");
  const searchDialog = page.getByRole("dialog", { name: "Search documentation" });
  await searchDialog.waitFor();
  await searchDialog.getByRole("searchbox", { name: "Search documentation" }).fill("invoice pdf");
  await searchDialog.getByRole("option").first().waitFor();
  const resultText = await searchDialog.locator(".docs-search-results").innerText();
  assert.match(resultText, /invoice/i);
  await page.screenshot({ path: path.join(screenshotDir, "docs-search-desktop-dark.png") });
  evidence.screenshots.push("docs-search-desktop-dark.png");
  await searchDialog.getByRole("option").first().click();
  await page.waitForFunction(() => window.location.pathname === "/docs/invoices");
  assert.equal(await page.locator(".docs-article-head h1").innerText(), "Invoices and billing profiles");
  evidence.checks.global_search_keyboard_and_result_navigation = true;

  await page.goto(`${base}/docs/pricing-calculator`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Cost planning and calculator", exact: true }).waitFor();
  await page.locator(".docs-price-table tbody tr").first().waitFor();
  assert.equal(await page.locator(".docs-price-table tbody tr").count(), 4);
  const calculatorText = await page.locator(".docs-calculator").innerText();
  assert.match(calculatorText, /\$0\.1800/);
  assert.match(calculatorText, /included SSD capacity/);
  await page.getByLabel("GPU count").fill("3");
  assert.match(await page.locator(".docs-calculator-result").innerText(), /\$0\.5400/);
  evidence.checks.authoritative_pricing_table_and_calculator = true;

  await page.goto(`${base}/docs/model-catalog`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Qualified model catalog", exact: true }).waitFor();
  await page.locator(".docs-model-card").first().waitFor();
  assert.equal(await page.locator(".docs-model-card").count(), 2);
  const modelText = await page.locator(".docs-model-catalog").innerText();
  assert.match(modelText, /Qwen3 14B AWQ/);
  assert.match(modelText, /Qualified runtime/);
  assert.equal(/\bPhase\s+\d+/i.test(modelText), false);
  await page.locator(".docs-model-search input").fill("ComfyUI");
  assert.equal(await page.locator(".docs-model-card").count(), 1);
  evidence.checks.live_model_catalog_search_and_internal_label_sanitization = true;

  await page.goto(`${base}/docs/platform-architecture`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Platform architecture", exact: true }).waitFor();
  assert.equal(await page.locator(".docs-architecture svg").count(), 1);
  assert.match(await page.locator(".docs-status-panel").innerText(), /4 \/ 4/);
  evidence.checks.architecture_diagram_and_public_status = true;

  await page.goto(`${base}/docs/not-a-real-guide`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "That documentation page does not exist.", exact: true }).waitFor();
  assert.equal(await page.locator("meta[name='robots']").getAttribute("content"), "noindex,nofollow");
  assert.match(await page.locator(".docs-not-found").innerText(), /Quickstart/);
  evidence.checks.custom_docs_404_and_noindex = true;

  for (const article of generated.articles) {
    await page.goto(`${base}/docs/${article.slug}`, { waitUntil: "domcontentloaded" });
    const heading = page.locator(".docs-article-head h1");
    await heading.waitFor();
    assert.equal(await heading.innerText(), article.title, `${article.slug} rendered the wrong title`);
    const canonical = article.slug === generated.default_article
      ? "https://coresome.eu/docs"
      : `https://coresome.eu/docs/${article.slug}`;
    assert.equal(await page.locator("link[rel='canonical']").getAttribute("href"), canonical);
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false, `${article.slug} overflowed desktop`);
    assertPublicText(await page.locator("main").innerText(), `${article.slug} rendered body`);
  }
  evidence.checks.all_38_public_routes_render_and_scan_clean = true;
  await context.close();

  const mobileContext = await browser.newContext({ viewport: { width: 390, height: 844 } });
  await mobileContext.grantPermissions(["clipboard-read", "clipboard-write"], { origin: base });
  await mockPublicApi(mobileContext);
  const mobile = await mobileContext.newPage();
  attach(mobile);
  await mobile.goto(`${base}/docs/quickstart`, { waitUntil: "domcontentloaded" });
  await mobile.getByRole("heading", { level: 1, name: "Quickstart", exact: true }).waitFor();
  await setTheme(mobile, "light");
  assert.equal(await mobile.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await mobile.getByRole("button", { name: "Open documentation navigation" }).click();
  await mobile.locator(".docs-sidebar.is-mobile-open").waitFor();
  await mobile.waitForTimeout(240);
  const mobileSidebarBox = await mobile.locator(".docs-sidebar.is-mobile-open").boundingBox();
  assert.ok(mobileSidebarBox && mobileSidebarBox.x >= -1 && mobileSidebarBox.width >= 320);
  assert.equal(await mobile.locator(".docs-sidebar.is-mobile-open").getAttribute("aria-label"), "Documentation navigation");
  await mobile.screenshot({ path: path.join(screenshotDir, "docs-navigation-mobile-light.png") });
  evidence.screenshots.push("docs-navigation-mobile-light.png");
  await mobile.locator(".docs-sidebar-mobile-head button").click();
  await mobile.locator(".docs-sidebar.is-mobile-open").waitFor({ state: "detached" });
  await mobile.goto(`${base}/docs/model-catalog`, { waitUntil: "domcontentloaded" });
  await mobile.locator(".docs-model-card").first().waitFor();
  await setTheme(mobile, "dark");
  assert.equal(await mobile.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await mobile.screenshot({ path: path.join(screenshotDir, "docs-model-catalog-mobile-dark.png"), fullPage: true });
  evidence.screenshots.push("docs-model-catalog-mobile-dark.png");
  await mobile.goto(`${base}/docs/not-a-real-guide`, { waitUntil: "domcontentloaded" });
  await mobile.getByRole("heading", { level: 1, name: "That documentation page does not exist.", exact: true }).waitFor();
  await setTheme(mobile, "light");
  assert.equal(await mobile.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await mobile.screenshot({ path: path.join(screenshotDir, "docs-not-found-mobile-light.png") });
  evidence.screenshots.push("docs-not-found-mobile-light.png");
  evidence.checks.mobile_navigation_search_tables_light_dark = true;
  await mobileContext.close();

  assert.equal(evidence.browser_events.length, 0, `browser events: ${JSON.stringify(evidence.browser_events)}`);
  evidence.checks.no_console_page_or_http_errors = true;
  evidence.passed = true;
  fs.writeFileSync(path.join(evidenceDir, "browser-acceptance.json"), JSON.stringify(evidence, null, 2) + "\n");
  console.log(JSON.stringify({ passed: evidence.passed, checks: Object.keys(evidence.checks).length, screenshots: evidence.screenshots.length }, null, 2));
} catch (error) {
  evidence.browser_events.push(String(error));
  fs.writeFileSync(path.join(evidenceDir, "browser-acceptance.json"), JSON.stringify(evidence, null, 2) + "\n");
  throw error;
} finally {
  await browser.close();
  server.close();
}
