import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const cdpUrl = process.env.CORESOME_ADMIN_CDP_URL;
if (!cdpUrl) {
  throw new Error("Set CORESOME_ADMIN_CDP_URL to an already-authenticated public owner browser");
}

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const baseUrl = (process.env.CORESOME_PUBLIC_ADMIN_URL ?? "https://coresome.eu").replace(/\/$/, "");
const outputDir = path.join(repoRoot, "docs/evidence/public-admin-access/live");
fs.mkdirSync(outputDir, { recursive: true, mode: 0o700 });

const evidence = {
  suite: "public-admin-access-live",
  origin: baseUrl,
  checked_at: new Date().toISOString(),
  credentials_recorded: false,
  passed: false,
  checks: {},
  browser_events: [],
};

const browser = await chromium.connectOverCDP(cdpUrl);
let page;
try {
  const context = browser.contexts()[0];
  assert.ok(context, "The connected browser has no context");
  page = await context.newPage();
  page.on("console", (message) => {
    if (
      message.type() === "error" &&
      !message.text().startsWith("Failed to load resource:")
    ) {
      evidence.browser_events.push(`console: ${message.text().slice(0, 300)}`);
    }
  });
  page.on("pageerror", (error) => evidence.browser_events.push(`pageerror: ${String(error).slice(0, 300)}`));
  page.on("response", (response) => {
    const pathname = new URL(response.url()).pathname;
    if (
      response.status() >= 400 &&
      !pathname.startsWith("/api/v1/admin/__fresh_mfa_probe") &&
      pathname !== "/internal/v1/workspace/authorize"
    ) {
      evidence.browser_events.push(`http:${response.status()}:${pathname}`);
    }
  });

  await page.goto(`${baseUrl}/dashboard`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator(".overview-page").waitFor({ timeout: 30_000 });
  const session = await page.evaluate(async () => {
    const response = await fetch("/api/v1/auth/session", { credentials: "same-origin" });
    return { status: response.status, body: await response.json() };
  });
  assert.equal(session.status, 200);
  assert.equal(session.body.authenticated, true);
  assert.equal(session.body.user.role, "admin");
  assert.equal(session.body.user.admin_origin, baseUrl);
  evidence.checks.existing_authenticated_owner_session = true;

  const operations = page
    .locator(".app-admin-nav")
    .getByRole("link", { name: "Operations", exact: true });
  assert.equal(await operations.getAttribute("href"), "/admin");
  assert.equal(await operations.getAttribute("target"), null);
  await operations.click();
  await page.waitForURL(`${baseUrl}/admin`, { timeout: 20_000 });
  await page.locator(".admin-page").waitFor({ timeout: 30_000 });
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor();
  evidence.checks.same_origin_admin_reuses_session = true;

  const mfa = await page.evaluate(async () => {
    const response = await fetch("/api/v1/admin/mfa", { credentials: "same-origin" });
    return { status: response.status, body: await response.json() };
  });
  assert.equal(mfa.status, 200);
  assert.equal(mfa.body.enabled, true);
  evidence.checks.owner_mfa_enabled = true;

  const tabChecks = [
    ["Fleet & health", "Operations", null],
    ["Model cache", "Shared model cache", null],
    ["Customers", "Customer accounts", null],
    ["Instances", "All customer instances", null],
    ["Pricing", "Standard GPU package policy", null],
    ["Templates", null, null],
    ["Financial", "Financial administration", "/api/v1/admin/financial/overview"],
    ["Invitations & promotions", "Invitations & promotions", "/api/v1/admin/promotions"],
    ["Events", "Security and administrative events", null],
    ["Security & alerts", "Security & alerts", "/api/v1/admin/notifications"],
    ["Support", "Support queue", "/api/v1/admin/support/tickets"],
  ];
  for (const [label, heading, endpoint] of tabChecks) {
    const tab = page.getByRole('tab', {
      name: new RegExp(`^${label.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}(?:\\s+\\d+)?$`),
    });
    const responsePromise = endpoint
      ? page.waitForResponse(
          (response) =>
            new URL(response.url()).pathname === endpoint && response.status() === 200,
          { timeout: 20_000 },
        )
      : null;
    await tab.click();
    if (responsePromise) await responsePromise;
    await tab.waitFor({ state: "visible" });
    await page.waitForTimeout(350);
    if (heading) {
      await page.getByRole("heading", { name: heading, exact: true }).first().waitFor({ timeout: 20_000 });
    }
    assert.equal(await tab.getAttribute("aria-selected"), "true");
    assert.equal(await page.getByText(/The request could not be completed|Something went wrong/i).count(), 0);
  }
  evidence.checks.all_administrative_sections = true;

  const emailResponse = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/v1/admin/email/enquiries" &&
      response.status() === 200,
    { timeout: 20_000 },
  );
  await page.getByRole("tab", { name: "Email & enquiries", exact: true }).click();
  await emailResponse;
  await page
    .getByRole("heading", { name: "Support and commercial email", exact: true })
    .waitFor({ timeout: 20_000 });
  evidence.checks.email_administration_usable = true;

  const legalResponse = page.waitForResponse(
    (response) =>
      new URL(response.url()).pathname === "/api/v1/admin/legal/overview" &&
      response.status() === 200,
    { timeout: 20_000 },
  );
  await page.getByRole("link", { name: "Legal operations", exact: true }).click();
  await page.waitForURL(`${baseUrl}/admin/legal-operations`, { timeout: 20_000 });
  await legalResponse;
  await page
    .getByRole("heading", { name: "Legal operations", exact: true })
    .waitFor({ timeout: 20_000 });
  for (const name of ["Requests", "Compensation", "Legal holds", "Retention", "Vendor register"]) {
    const innerTab = page.getByRole("tab", { name, exact: true });
    await innerTab.click();
    assert.equal(await innerTab.getAttribute("aria-selected"), "true");
  }
  evidence.checks.legal_administration_usable = true;

  const probe = await page.evaluate(async () => {
    const csrf = document.cookie
      .split(";")
      .map((part) => part.trim())
      .find((part) => part.startsWith("coresome_csrf="))
      ?.slice("coresome_csrf=".length);
    if (!csrf) return { status: 0, error: "CSRF_COOKIE_MISSING" };
    const response = await fetch("/api/v1/admin/__fresh_mfa_probe", {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRF-Token": decodeURIComponent(csrf) },
      body: "{}",
    });
    const body = await response.json().catch(() => ({}));
    return { status: response.status, error: body.error };
  });
  assert.ok(
    (probe.status === 403 && probe.error === "MFA_STEP_UP_REQUIRED") ||
      (probe.status === 404 && probe.error === "NOT_FOUND"),
    `unexpected fresh-MFA probe result: ${JSON.stringify(probe)}`,
  );
  evidence.fresh_mfa_probe = probe;
  evidence.checks.fresh_mfa_gate_live = true;

  const internalDenied = await page.evaluate(async () => {
    const response = await fetch("/internal/v1/workspace/authorize", { credentials: "same-origin" });
    return response.status;
  });
  assert.equal(internalDenied, 404);
  evidence.checks.private_infrastructure_routes_not_exposed = true;

  const jupyterAdmin = await fetch("https://jupyter.coresome.eu/admin");
  const jupyterApi = await fetch("https://jupyter.coresome.eu/api/v1/admin/overview");
  assert.equal(jupyterAdmin.status, 404);
  assert.equal(jupyterApi.status, 404);
  evidence.checks.jupyter_origin_keeps_admin_blocked = true;

  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${baseUrl}/admin`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor({ timeout: 30_000 });
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.getByRole("link", { name: "Operations", exact: true }).waitFor();
  assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1), false);
  evidence.checks.mobile_usability = true;

  assert.deepEqual(evidence.browser_events, []);
  evidence.passed = true;
} catch (error) {
  evidence.error = error instanceof Error ? error.message : String(error);
} finally {
  if (page) await page.close().catch(() => undefined);
}

const outputPath = path.join(outputDir, "acceptance.json");
fs.writeFileSync(outputPath, `${JSON.stringify(evidence, null, 2)}\n`, { mode: 0o600 });
console.log(JSON.stringify({ output: outputPath, passed: evidence.passed, checks: Object.keys(evidence.checks).length, error: evidence.error ?? null }));
process.exit(evidence.passed ? 0 : 1);
