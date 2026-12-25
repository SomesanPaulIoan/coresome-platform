import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const generated = JSON.parse(fs.readFileSync(path.join(repoRoot, "web/src/docs/generated.json"), "utf8"));
const base = "https://coresome.eu";
const evidenceDir = path.join(repoRoot, "docs/evidence/phase8");
const screenshotDir = path.join(evidenceDir, "live-screenshots");
fs.mkdirSync(screenshotDir, { recursive: true });

const evidence = {
  phase: "8-documentation-live-production",
  origin: base,
  checked_at: new Date().toISOString(),
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
};

const forbidden = [
  "simulated balance", "simulated credits", "simulated funding", "simulated pricing",
  "test balance", "test credits", "demo wallet", "mock payments", "test funding mode",
  "paul.somesan02@gmail.com", "100.119.", "31.97.46.227",
];

function assertPublicText(text, label) {
  const lowered = text.toLowerCase();
  for (const term of forbidden) {
    assert.equal(lowered.includes(term), false, `${label} contains ${term}`);
  }
  assert.equal(/\bPhase\s+\d+/i.test(text), false, `${label} exposes internal phase terminology`);
  assert.equal(/\bTailscale\b/i.test(text), false, `${label} exposes an internal network name`);
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: [
    "--no-sandbox",
    "--no-proxy-server",
    ...(process.env.CORESOME_CHROME_HOST_RESOLVER
      ? [`--host-resolver-rules=MAP coresome.eu ${process.env.CORESOME_CHROME_HOST_RESOLVER}`]
      : []),
  ],
});

function attach(page) {
  page.on("console", (message) => {
    if (message.type() === "error") {
      evidence.browser_events.push({ kind: "console", text: message.text().slice(0, 300) });
    }
  });
  page.on("pageerror", (error) => {
    evidence.browser_events.push({ kind: "pageerror", text: String(error).slice(0, 300) });
  });
  page.on("response", (response) => {
    if (response.status() >= 400 && !response.url().includes("/docs/this-guide-does-not-exist")) {
      evidence.browser_events.push({ kind: "http", status: response.status(), path: new URL(response.url()).pathname });
    }
  });
}

async function fetchWithRetry(url, attempts = 4) {
  let lastError;
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    try {
      return await fetch(url);
    } catch (error) {
      lastError = error;
      await new Promise((resolve) => setTimeout(resolve, 500 * (attempt + 1)));
    }
  }
  throw lastError;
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
  const sitemapResponse = await fetchWithRetry(`${base}/sitemap.xml`);
  assert.equal(sitemapResponse.status, 200);
  const sitemap = await sitemapResponse.text();
  const locations = [...sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((match) => match[1]);
  const expectedSitemap = fs.readFileSync(path.join(repoRoot, "web/public/sitemap.xml"), "utf8");
  const expectedLocations = [...expectedSitemap.matchAll(/<loc>([^<]+)<\/loc>/g)].map((match) => match[1]);
  assert.deepEqual([...locations].sort(), [...expectedLocations].sort());
  for (const location of locations) {
    const response = await fetchWithRetry(location);
    assert.equal(response.status, 200, `sitemap URL returned ${response.status}: ${location}`);
  }
  const robotsResponse = await fetchWithRetry(`${base}/robots.txt`);
  assert.equal(robotsResponse.status, 200);
  assert.match(await robotsResponse.text(), /Sitemap: https:\/\/coresome\.eu\/sitemap\.xml/);
  evidence.checks.sitemap_and_robots_live = true;

  for (const article of generated.articles) {
    const response = await fetchWithRetry(`${base}/docs/${article.slug}`);
    assert.equal(response.status, 200, `${article.slug} returned ${response.status}`);
    assert.match(response.headers.get("content-type") ?? "", /text\/html/);
  }
  evidence.checks.all_38_documentation_urls_http_200 = true;

  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await context.grantPermissions(["clipboard-read", "clipboard-write"], { origin: base });
  const page = await context.newPage();
  attach(page);

  await page.goto(`${base}/docs/quickstart`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.getByRole("heading", { level: 1, name: "Quickstart", exact: true }).waitFor();
  assert.equal(await page.locator(".docs-sidebar-links a").count(), 38);
  assert.equal(await page.locator(".docs-toc nav a").count() > 5, true);
  assert.equal(await page.locator("link[rel='canonical']").getAttribute("href"), "https://coresome.eu/docs/quickstart");
  assert.equal(await page.locator("meta[name='robots']").getAttribute("content"), "index,follow");
  assertPublicText(await page.locator("main").innerText(), "live quickstart");
  const firstCode = page.locator(".docs-code-block").first();
  await firstCode.getByRole("button", { name: /Copy .* code/ }).click();
  await firstCode.getByRole("button", { name: /code/ }).filter({ hasText: "Copied" }).waitFor();
  evidence.checks.quickstart_content_copy_and_metadata_live = true;

  await page.goto(`${base}/docs/quickstart`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.getByRole("heading", { level: 1, name: "Quickstart", exact: true }).waitFor();
  await setTheme(page, "light");
  await page.evaluate(() => {
    document.documentElement.style.scrollBehavior = "auto";
    window.scrollTo(0, 0);
    if (document.activeElement instanceof HTMLElement) document.activeElement.blur();
  });
  await page.waitForTimeout(100);
  assert.equal(await page.evaluate(() => Math.round(window.scrollY)), 0);
  await page.screenshot({ path: path.join(screenshotDir, "docs-quickstart-desktop-light.png") });
  evidence.screenshots.push("docs-quickstart-desktop-light.png");

  await page.goto(`${base}/docs/pricing-calculator`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Cost planning and calculator", exact: true }).waitFor();
  await page.locator(".docs-price-table tbody tr").first().waitFor();
  assert.equal(await page.locator(".docs-price-table tbody tr").count(), 4);
  assert.match(await page.locator(".docs-calculator-result").innerText(), /\$/);
  await setTheme(page, "dark");
  await page.screenshot({ path: path.join(screenshotDir, "docs-pricing-desktop-dark.png") });
  evidence.screenshots.push("docs-pricing-desktop-dark.png");
  evidence.checks.live_pricing_table_and_calculator = true;

  await page.goto(`${base}/docs/model-catalog`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Qualified model catalog", exact: true }).waitFor();
  await page.locator(".docs-model-card").first().waitFor();
  const modelCount = await page.locator(".docs-model-card").count();
  assert.equal(modelCount > 0, true);
  const modelText = await page.locator(".docs-model-catalog").innerText();
  assertPublicText(modelText, "live model catalog");
  assert.match(modelText, /Qualified runtime/);
  evidence.model_count = modelCount;
  evidence.checks.live_model_catalog = true;

  await page.goto(`${base}/docs/platform-architecture`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "Platform architecture", exact: true }).waitFor();
  const statusText = await page.locator(".docs-status-panel").innerText();
  assert.match(statusText, /4 \/ 4/);
  assert.match(statusText, /20/);
  evidence.checks.live_architecture_and_fleet_snapshot = true;

  await page.keyboard.press("Control+K");
  const search = page.getByRole("dialog", { name: "Search documentation" });
  await search.waitFor();
  await search.getByRole("searchbox", { name: "Search documentation" }).fill("invoice download");
  await search.getByRole("option").first().waitFor();
  await search.getByRole("option").first().click();
  await page.waitForFunction(() => window.location.pathname.startsWith("/docs/"));
  evidence.checks.live_search_and_navigation = true;

  await page.goto(`${base}/docs/this-guide-does-not-exist`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { level: 1, name: "That documentation page does not exist.", exact: true }).waitFor();
  assert.equal(await page.locator("meta[name='robots']").getAttribute("content"), "noindex,nofollow");
  evidence.checks.live_custom_404 = true;
  await context.close();

  const mobileContext = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const mobile = await mobileContext.newPage();
  attach(mobile);
  await mobile.goto(`${base}/docs/quickstart`, { waitUntil: "domcontentloaded" });
  await mobile.getByRole("heading", { level: 1, name: "Quickstart", exact: true }).waitFor();
  await setTheme(mobile, "light");
  assert.equal(await mobile.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  await mobile.getByRole("button", { name: "Open documentation navigation" }).click();
  await mobile.locator(".docs-sidebar.is-mobile-open").waitFor();
  await mobile.waitForTimeout(240);
  await mobile.screenshot({ path: path.join(screenshotDir, "docs-navigation-mobile-light.png") });
  evidence.screenshots.push("docs-navigation-mobile-light.png");
  evidence.checks.live_mobile_navigation = true;
  await mobileContext.close();

  assert.equal(evidence.browser_events.length, 0, JSON.stringify(evidence.browser_events));
  evidence.checks.no_browser_console_page_or_http_errors = true;
  evidence.passed = true;
  fs.writeFileSync(path.join(evidenceDir, "live-acceptance.json"), JSON.stringify(evidence, null, 2) + "\n");
  console.log(JSON.stringify({ passed: evidence.passed, checks: Object.keys(evidence.checks).length, screenshots: evidence.screenshots.length, models: evidence.model_count }, null, 2));
} catch (error) {
  evidence.browser_events.push(String(error));
  fs.writeFileSync(path.join(evidenceDir, "live-acceptance.json"), JSON.stringify(evidence, null, 2) + "\n");
  throw error;
} finally {
  await browser.close();
}
