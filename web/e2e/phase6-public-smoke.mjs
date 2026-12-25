import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_PHASE6_URL ?? "https://coresome.eu").replace(/\/$/, "");
const outputPath = process.env.CORESOME_PHASE6_OUTPUT
  ?? path.join(repoRoot, "docs", "evidence", "phase6", "public-browser.json");
const screenshotDir = path.join(repoRoot, "docs", "evidence", "phase7", "screenshots");
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });

const evidence = {
  phase: "6-public-browser",
  origin: base,
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
};

const forbiddenFundingTerms = [
  "simulated balance",
  "simulated credit",
  "simulated funding",
  "simulated payment",
  "simulated pricing",
  "simulated test",
  "test balance",
  "test credit",
  "demo wallet",
  "mock payment",
  "test funding mode",
];

function assertNoRetiredFundingTerms(value, label) {
  const lowered = String(value).toLowerCase();
  for (const term of forbiddenFundingTerms) {
    assert.equal(
      lowered.includes(term),
      false,
      `${label} contains retired funding term: ${term}`,
    );
  }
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
    if (response.status() >= 400) {
      evidence.browser_events.push({
        kind: "http",
        status: response.status(),
        path: new URL(response.url()).pathname,
      });
    }
  });
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 5; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(80);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

try {
  const statusResponse = await fetch(`${base}/api/v1/public/status`);
  assert.equal(statusResponse.status, 200);
  const status = await statusResponse.json();
  assert.equal(status.fleet.hosts_online, 4);
  assert.equal(status.fleet.gpus_installed, 20);
  assert.equal(status.fleet.currently_available_gpus, 20);
  assert.equal(status.public_launch_blocked, true);
  evidence.checks.public_status_live = true;
  evidence.fleet = {
    hosts_online: status.fleet.hosts_online,
    hosts_total: status.fleet.hosts_total,
    gpus_installed: status.fleet.gpus_installed,
    currently_available_gpus: status.fleet.currently_available_gpus,
  };
  assertNoRetiredFundingTerms(JSON.stringify(status), "public status API");

  const homeResponse = await fetch(`${base}/`);
  const homeHtml = await homeResponse.text();
  assertNoRetiredFundingTerms(homeHtml, "public HTML");
  const assetPaths = [...homeHtml.matchAll(/<script[^>]+src="([^"]+\.js)"/g)].map(
    (match) => match[1],
  );
  assert.ok(assetPaths.length > 0, "production bundle script was not found");
  for (const assetPath of assetPaths) {
    const assetResponse = await fetch(new URL(assetPath, `${base}/`));
    assert.equal(assetResponse.status, 200);
    assertNoRetiredFundingTerms(await assetResponse.text(), `production bundle ${assetPath}`);
  }
  evidence.checks.production_bundle_has_no_retired_terms = true;

  for (const viewport of [
    { name: "desktop", width: 1440, height: 1000 },
    { name: "mobile", width: 390, height: 844 },
  ]) {
    const context = await browser.newContext({ viewport });
    const page = await context.newPage();
    attach(page);
    await page.goto(`${base}/`, { waitUntil: "domcontentloaded", timeout: 30_000 });
    await page.getByRole("link", { name: "Coresome — European GPU Cloud" }).first().waitFor();
    await page.waitForFunction(() => {
      const text = document.body.innerText;
      return !/Loading data|Reading qualified apps|Reading infrastructure status/.test(text);
    }, null, { timeout: 30_000 });
    await setTheme(page, "light");
    await page.screenshot({
      path: path.join(screenshotDir, `production-home-${viewport.name}-light.png`),
      fullPage: true,
    });
    evidence.screenshots.push(`production-home-${viewport.name}-light.png`);
    await setTheme(page, "dark");
    await page.screenshot({
      path: path.join(screenshotDir, `production-home-${viewport.name}-dark.png`),
      fullPage: true,
    });
    evidence.screenshots.push(`production-home-${viewport.name}-dark.png`);
    const state = await page.evaluate(() => ({
      overflow: document.documentElement.scrollWidth > innerWidth + 1,
      canonical: document.querySelector('link[rel="canonical"]')?.getAttribute("href"),
      body: document.body.innerText,
    }));
    assert.equal(state.overflow, false, `${viewport.name} overflowed`);
    assert.equal(state.canonical, "https://coresome.eu/");
    assert.match(state.body, /Published pricing/);
    assert.doesNotMatch(state.body, /Simulated pricing/);
    assertNoRetiredFundingTerms(state.body, `${viewport.name} public page`);
    await context.close();
  }
  evidence.checks.homepage_desktop_mobile_light_dark = true;
  evidence.checks.public_simulated_pricing_removed = true;

  const registrationContext = await browser.newContext({
    viewport: { width: 390, height: 844 },
  });
  const registrationPage = await registrationContext.newPage();
  attach(registrationPage);
  const smokeCode = "cor_phase6-fragment-smoke-only";
  await registrationPage.goto(
    `${base}/register#invite=${encodeURIComponent(smokeCode)}`,
    { waitUntil: "domcontentloaded", timeout: 30_000 },
  );
  await registrationPage.locator("#auth-invite").waitFor();
  assert.equal(await registrationPage.locator("#auth-invite").inputValue(), smokeCode);
  assert.equal(await registrationPage.evaluate(() => window.location.hash), "");
  assert.equal(
    await registrationPage.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1),
    false,
  );
  await registrationPage.screenshot({
    path: path.join(screenshotDir, "production-register-mobile.png"),
    fullPage: true,
  });
  evidence.screenshots.push("production-register-mobile.png");
  await registrationContext.close();
  evidence.checks.invitation_fragment_prefill_and_removal = true;

  const pricingContext = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const pricingPage = await pricingContext.newPage();
  attach(pricingPage);
  await pricingPage.goto(`${base}/pricing`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await pricingPage.getByRole("heading", { name: "GPU rates", exact: true }).waitFor();
  const pricingText = await pricingPage.locator("body").innerText();
  assert.match(pricingText, /Published pricing/i);
  assertNoRetiredFundingTerms(pricingText, "pricing page");
  await pricingPage.screenshot({
    path: path.join(screenshotDir, "production-pricing-mobile.png"),
    fullPage: true,
  });
  evidence.screenshots.push("production-pricing-mobile.png");
  await pricingContext.close();
  evidence.checks.pricing_page_is_commercial_only = true;

  const legalRoutes = [
    ["/terms", "Terms of Service"],
    ["/privacy", "Privacy Policy"],
    ["/acceptable-use", "Acceptable Use Policy"],
    ["/payment-credit-policy", "Payment, Billing and Credit Policy"],
    ["/refund-policy", "Refund and Service Compensation Policy"],
    ["/storage-retention-policy", "Storage, Retention and Deletion Policy"],
    ["/security-shared-responsibility", "Shared Responsibility and Security Policy"],
    ["/legal", "Legal Notice and Consumer Information"],
  ];
  const legalContext = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const legalPage = await legalContext.newPage();
  attach(legalPage);
  for (const [route, heading] of legalRoutes) {
    await legalPage.goto(`${base}${route}`, { waitUntil: "domcontentloaded", timeout: 30_000 });
    await legalPage.getByRole("heading", { name: heading, exact: true }).waitFor();
    const text = await legalPage.locator("body").innerText();
    assert.match(text, /commercial-2026-12-25/);
    assert.doesNotMatch(text, /Prepared for review|Draft placeholder|pending legal review/i);
    assert.match(text, /ZECE LA GRILE S\.R\.L\./);
  }
  await legalContext.close();
  evidence.checks.commercial_legal_pages_live = true;

  evidence.checks.zero_unexpected_browser_events = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
} finally {
  await browser.close();
  fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
  fs.mkdirSync(path.dirname(outputPath), { recursive: true, mode: 0o700 });
  fs.writeFileSync(outputPath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence));
console.log(JSON.stringify({ passed: true, checks: evidence.checks, fleet: evidence.fleet }));
