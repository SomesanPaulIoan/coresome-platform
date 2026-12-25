import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const publicUrl = (process.env.CORESOME_PHASE5_PUBLIC_URL ?? "https://coresome.eu").replace(/\/$/, "");
const privateUrl = (process.env.CORESOME_PHASE5_PRIVATE_URL ?? "http://100.119.169.43:8443").replace(/\/$/, "");
const customerPath = process.env.CORESOME_PHASE5_CUSTOMER_ACCOUNT ?? "/tmp/coresome-phase3a-accounts-5ed72a7/a.account.json";
const adminPath = process.env.CORESOME_PHASE5_ADMIN_ACCOUNT ?? "/tmp/coresome-phase3a-accounts-5ed72a7/admin.account.json";
const outputPath = process.env.CORESOME_PHASE5_BROWSER_OUTPUT ?? path.join(repoRoot, "docs", "evidence", "phase5", "production-browser.json");
const customer = JSON.parse(fs.readFileSync(customerPath, "utf8"));
const admin = JSON.parse(fs.readFileSync(adminPath, "utf8"));

const evidence = {
  phase: "5-production-browser-smoke",
  public_origin: publicUrl,
  official_domain_cutover_complete: publicUrl === "https://coresome.eu",
  credentials_recorded: false,
  passed: false,
  checks: {},
  expected_denials: [],
  browser_events: [],
};
const browser = await chromium.launch({ executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome", headless: true, args: ["--no-sandbox", "--no-proxy-server"] });

function attach(page, expected = () => false, expectedConsole = () => false) {
  page.on("console", (message) => {
    if (message.type() === "error" && !expectedConsole(message.text())) {
      evidence.browser_events.push({ kind: "console", text: message.text().slice(0, 300) });
    }
  });
  page.on("pageerror", (error) => evidence.browser_events.push({ kind: "pageerror", text: String(error).slice(0, 300) }));
  page.on("response", (response) => {
    if (response.status() < 400) return;
    const url = new URL(response.url());
    if (expected(url.pathname, response.status())) {
      evidence.expected_denials.push({ status: response.status(), path: url.pathname });
      return;
    }
    evidence.browser_events.push({ kind: "http", status: response.status(), path: url.pathname });
  });
}

async function login(page, base, account) {
  await page.goto(`${base}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
}

async function setTheme(page, wanted) {
  for (let i = 0; i < 5; i += 1) {
    if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(80);
  }
}

try {
  const publicContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const publicPage = await publicContext.newPage();
  attach(publicPage);
  await publicPage.goto(`${publicUrl}/`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await publicPage.getByRole("link", { name: "Coresome — European GPU Cloud" }).first().waitFor({ timeout: 30_000 });
  const publicBrandState = await publicPage.evaluate(() => {
    const logo = document.querySelector("a.logo");
    const artwork = logo?.querySelector(".brand-art");
    return {
      title: document.title,
      logoLabel: logo?.getAttribute("aria-label"),
      artwork: artwork ? getComputedStyle(artwork).backgroundImage : "",
      canonical: document.querySelector('link[rel="canonical"]')?.getAttribute("href"),
      ogUrl: document.querySelector('meta[property="og:url"]')?.getAttribute("content"),
      favicon: document.querySelector("#theme-favicon")?.getAttribute("href"),
      footer: document.querySelector("footer")?.textContent ?? "",
    };
  });
  assert.equal(publicBrandState.title, "Coresome — European GPU Cloud");
  assert.equal(publicBrandState.logoLabel, "Coresome — European GPU Cloud");
  assert.match(publicBrandState.artwork, /coresome-eu-horizontal-(dark|light)-.*\.svg/);
  assert.equal(publicBrandState.canonical, "https://coresome.eu/");
  assert.equal(publicBrandState.ogUrl, "https://coresome.eu/");
  assert.match(publicBrandState.favicon, /\/favicon-(dark|light)\.svg$/);
  assert.match(publicBrandState.footer, /European GPU Cloud/);
  await publicContext.close();

  const customerContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const customerPage = await customerContext.newPage();
  attach(customerPage);
  await login(customerPage, publicUrl, customer);
  await customerPage.goto(`${publicUrl}/dashboard/billing`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await customerPage.getByRole("heading", { name: "Usage & billing", exact: true }).waitFor({ timeout: 30_000 });
  await customerPage.getByRole("heading", { name: "Invoices", exact: true }).waitFor({ timeout: 30_000 });
  await customerPage.getByRole("heading", { name: "Financial ledger", exact: true }).waitFor({ timeout: 30_000 });
  const themeButton = customerPage.locator("button.theme-toggle").first();
  const initialTheme = await customerPage.locator("html").getAttribute("data-theme");
  assert.ok(initialTheme === "light" || initialTheme === "dark");
  assert.equal((await themeButton.innerText()).trim(), "");
  assert.equal(await themeButton.locator("svg").count(), 1);
  const expectedTheme = initialTheme === "dark" ? "light" : "dark";
  for (const wanted of [expectedTheme, initialTheme]) {
    const saved = customerPage.waitForResponse(
      (response) => new URL(response.url()).pathname === "/api/v1/account/preferences" && response.request().method() === "PUT",
      { timeout: 30_000 }
    );
    await themeButton.click();
    await saved;
    await customerPage.locator(`html[data-theme="${wanted}"]`).waitFor({ state: "attached", timeout: 10_000 });
    assert.equal(await customerPage.evaluate(() => localStorage.getItem("coresome-theme-preference")), wanted);
    assert.notEqual(await customerPage.evaluate(() => localStorage.getItem("coresome-theme-preference")), "system");
    assert.equal((await themeButton.innerText()).trim(), "");
    assert.equal(await themeButton.locator("svg").count(), 1);
  }
  const brandState = await customerPage.evaluate(() => {
    const logo = document.querySelector("a.logo");
    const artwork = logo?.querySelector(".brand-art");
    return {
      title: document.title,
      logoLabel: logo?.getAttribute("aria-label"),
      artwork: artwork ? getComputedStyle(artwork).backgroundImage : "",
      canonical: document.querySelector('link[rel="canonical"]')?.getAttribute("href"),
      ogUrl: document.querySelector('meta[property="og:url"]')?.getAttribute("content"),
      favicon: document.querySelector("#theme-favicon")?.getAttribute("href"),
    };
  });
  assert.match(brandState.title, /Coresome — European GPU Cloud/);
  assert.equal(brandState.logoLabel, "Coresome — European GPU Cloud");
  assert.match(brandState.artwork, /coresome-horizontal-(dark|light)-.*\.svg/);
  assert.equal(brandState.canonical, "https://coresome.eu/");
  assert.equal(brandState.ogUrl, "https://coresome.eu/");
  assert.match(brandState.favicon, new RegExp(`/favicon-${initialTheme}\\.svg$`));
  const body = await customerPage.locator("body").innerText();
  evidence.checks.theme_toggle_is_icon_only = true;
  evidence.checks.theme_has_only_light_and_dark = true;
  evidence.checks.public_coresome_eu_brand_loaded = true;
  evidence.checks.dashboard_coresome_brand_loaded = true;
  evidence.checks.official_domain_metadata_correct = true;
  evidence.checks.billing_page_live = true;
  evidence.checks.simulated_mode_disclosed = body.includes("Simulated funding mode") && /simulated/i.test(body);
  evidence.checks.add_credits_visible = (await customerPage.getByRole("button", { name: "Add credits", exact: true }).count()) === 1;
  evidence.checks.invoice_and_ledger_sections_visible = body.includes("Invoices") && body.includes("Financial ledger");
  await customerPage.getByRole("button", { name: "Add credits", exact: true }).click();
  await customerPage.getByRole("heading", { name: "Add USD service credits", exact: true }).waitFor();
  await customerPage.getByText("Real payments are not active", { exact: true }).waitFor();
  const modalText = await customerPage.locator(".modal").innerText();
  evidence.checks.modal_rendered = true;
  evidence.checks.payments_disabled_live = /Real payments are not active/.test(modalText);
  await customerPage.getByRole("button", { name: /Continue/ }).click();
  await customerPage.getByRole("heading", { name: "Billing details", exact: true }).waitFor();
  evidence.checks.checkout_gate_closed = await customerPage.getByRole("button", { name: /Review final amount/ }).isDisabled();
  await customerPage.locator(".modal .icon-button").click();

  await setTheme(customerPage, "dark");
  await setTheme(customerPage, "light");
  await customerPage.setViewportSize({ width: 390, height: 844 });
  await customerPage.waitForTimeout(250);
  evidence.checks.customer_mobile_no_overflow = await customerPage.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth + 1);

  for (const [route, heading, marker] of [["/terms", "Terms of Service", "ZECE LA GRILE S.R.L."], ["/privacy", "Privacy Policy", "ZECE LA GRILE S.R.L."], ["/payment-credit-policy", "Payment, Billing and Credit Policy", "ZECE LA GRILE S.R.L."], ["/legal", "Legal Notice and Consumer Information", "ZECE LA GRILE S.R.L."]]) {
    await customerPage.goto(`${publicUrl}${route}`, { waitUntil: "domcontentloaded", timeout: 30_000 });
    await customerPage.getByRole("heading", { name: heading, exact: true }).waitFor({ timeout: 20_000 });
    assert.ok((await customerPage.locator("body").innerText()).includes(marker), `missing ${marker} on ${route}`);
  }
  evidence.checks.legal_company_pages_live = true;
  await customerContext.close();

  const adminContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const adminPage = await adminContext.newPage();
  attach(
    adminPage,
    (pathname, status) => pathname === "/api/v1/admin/financial/overview" && status === 403,
    (text) => text.includes("403 (Forbidden)"),
  );
  await login(adminPage, privateUrl, admin);
  const financialResponse = adminPage.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/v1/admin/financial/overview",
    { timeout: 30_000 }
  );
  await adminPage.goto(`${privateUrl}/admin?tab=financial`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await adminPage.getByRole("heading", { name: "Financial administration", exact: true }).waitFor({ timeout: 30_000 });
  assert.equal((await financialResponse).status(), 403);
  await adminPage.getByText(/Administrator MFA|MFA enrollment is required/i).first().waitFor({ timeout: 30_000 });
  const adminText = await adminPage.locator("body").innerText();
  evidence.checks.financial_admin_route_private = true;
  evidence.checks.financial_admin_fails_closed_until_admin_mfa = /MFA/i.test(adminText) && /required|enroll/i.test(adminText);
  await adminContext.close();

  evidence.checks.zero_unexpected_browser_errors = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
} finally {
  await browser.close();
  fs.mkdirSync(path.dirname(outputPath), { recursive: true, mode: 0o700 });
  fs.writeFileSync(outputPath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify({ checks: evidence.checks, errors: evidence.browser_events }));
console.log(JSON.stringify({ passed: true, checks: evidence.checks, expected_denials: evidence.expected_denials }));
