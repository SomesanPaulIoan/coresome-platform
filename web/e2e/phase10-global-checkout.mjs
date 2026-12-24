import assert from "node:assert/strict";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const dist = path.join(repoRoot, "web", "dist");
const evidenceDir = path.join(repoRoot, "docs", "evidence", "phase10");
const screenshotDir = path.join(evidenceDir, "screenshots");
fs.mkdirSync(screenshotDir, { recursive: true });

const forbidden = [
  "checkout_restrict_to_allowlist",
  "checkout_allowed_user_ids",
  "owner-authorized restricted test",
  "allowlisted test account",
  "owner-test-2026-12-23",
  "simulated balance",
  "simulated credit",
  "simulated funding",
  "simulated payment",
  "test funding mode",
];

const evidence = {
  phase: "10-global-checkout-public-browser",
  mode: "generated-production-bundle-with-local-static-server",
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
  bundle_files_scanned: 0,
};

function scanBundle(directory) {
  if (!fs.existsSync(directory)) return;
  for (const entry of fs.readdirSync(directory, { withFileTypes: true })) {
    const full = path.join(directory, entry.name);
    if (entry.isDirectory()) scanBundle(full);
    else if (/\.(js|css|html)$/.test(entry.name)) {
      evidence.bundle_files_scanned += 1;
      const content = fs.readFileSync(full, "utf8").toLowerCase();
      for (const term of forbidden) {
        assert.equal(content.includes(term), false, `${entry.name} contains retired term: ${term}`);
      }
    }
  }
}

scanBundle(dist);
evidence.checks.generated_bundle_has_no_retired_checkout_terms = true;

const contentType = (filename) => ({
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript",
  ".css": "text/css",
  ".svg": "image/svg+xml",
  ".woff2": "font/woff2",
}[path.extname(filename)] || "application/octet-stream");

const server = http.createServer((request, response) => {
  const pathname = new URL(request.url, "http://127.0.0.1").pathname;
  let candidate = path.join(dist, pathname === "/" ? "index.html" : pathname);
  if (!candidate.startsWith(dist) || !fs.existsSync(candidate) || fs.statSync(candidate).isDirectory()) {
    candidate = path.join(dist, "index.html");
  }
  response.writeHead(200, { "Content-Type": contentType(candidate), "Cache-Control": "no-store" });
  fs.createReadStream(candidate).pipe(response);
});
await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const base = `http://127.0.0.1:${server.address().port}`;

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 6; attempt += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(60);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  await context.route("**/api/v1/**", async (route) => {
    const pathname = new URL(route.request().url()).pathname;
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(pathname === "/api/v1/auth/session" ? { authenticated: false } : {}),
    });
  });
  const page = await context.newPage();
  page.on("console", (message) => { if (message.type() === "error") evidence.browser_events.push(message.text().slice(0, 300)); });
  page.on("pageerror", (error) => evidence.browser_events.push(String(error).slice(0, 300)));

  await page.goto(`${base}/terms`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Terms and Conditions", exact: true }).waitFor();
  let text = await page.locator("body").innerText();
  assert.match(text, /commercial-2026-12-24/);
  assert.match(text, /Romanian billing profiles pay and receive invoices in RON/);
  assert.match(text, /outside Romania use USD for payment and invoicing/);
  assert.doesNotMatch(text, /restricted owner|allowlisted test account|Other countries.*remain disabled/i);
  evidence.checks.commercial_terms_are_current = true;

  await setTheme(page, "light");
  await page.screenshot({ path: path.join(screenshotDir, "terms-commercial-light-desktop.png"), fullPage: true });
  evidence.screenshots.push("terms-commercial-light-desktop.png");

  await page.goto(`${base}/payment-credit-policy`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Payment and Credit Policy", exact: true }).waitFor();
  text = await page.locator("body").innerText();
  assert.match(text, /Romanian profiles are quoted and paid in RON/);
  assert.match(text, /Profiles outside Romania are quoted and paid in USD/);
  assert.doesNotMatch(text, /allowlisted owner|International profiles.*remain disabled/i);
  evidence.checks.payment_credit_policy_matches_currency_policy = true;

  await setTheme(page, "dark");
  await page.screenshot({ path: path.join(screenshotDir, "payment-policy-dark-desktop.png"), fullPage: true });
  evidence.screenshots.push("payment-policy-dark-desktop.png");

  await page.goto(`${base}/docs/billing-payments`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Billing and payments", exact: true }).waitFor();
  text = await page.locator("body").innerText();
  assert.match(text, /Romania[\s\S]*RON[\s\S]*Official BNR USD\/RON/);
  assert.match(text, /Outside Romania[\s\S]*USD[\s\S]*No USD\/RON conversion/);
  assert.match(text, /Every other billing profile uses direct USD checkout/);
  assert.match(text, /no country, state or customer-category checkout allowlist or denylist/);
  assert.match(text, /VAT-registered EU businesses use reverse charge/);
  evidence.checks.public_billing_documentation_is_accurate = true;

  const mobile = await browser.newContext({ viewport: { width: 390, height: 844 }, colorScheme: "dark" });
  await mobile.route("**/api/v1/**", async (route) => {
    await route.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ authenticated: false }) });
  });
  const mobilePage = await mobile.newPage();
  await mobilePage.goto(`${base}/docs/billing-payments`, { waitUntil: "domcontentloaded" });
  await mobilePage.getByRole("heading", { name: "Billing and payments", exact: true }).waitFor();
  await setTheme(mobilePage, "dark");
  await mobilePage.screenshot({ path: path.join(screenshotDir, "billing-docs-dark-mobile.png"), fullPage: true });
  evidence.screenshots.push("billing-docs-dark-mobile.png");
  evidence.checks.mobile_dark_layout = true;
  await mobile.close();

  assert.equal(evidence.browser_events.length, 0, JSON.stringify(evidence.browser_events));
  evidence.checks.no_browser_errors = true;
  evidence.passed = true;
  await context.close();
  fs.writeFileSync(path.join(evidenceDir, "browser-acceptance.json"), JSON.stringify(evidence, null, 2) + "\n");
  console.log(JSON.stringify({ passed: true, checks: Object.keys(evidence.checks).length, screenshots: evidence.screenshots.length }, null, 2));
} catch (error) {
  evidence.browser_events.push(String(error));
  fs.writeFileSync(path.join(evidenceDir, "browser-acceptance.json"), JSON.stringify(evidence, null, 2) + "\n");
  throw error;
} finally {
  await browser.close();
  await new Promise((resolve) => server.close(resolve));
}
