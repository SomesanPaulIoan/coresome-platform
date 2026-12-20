import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const privateUrl = (process.env.CORESOME_PHASE4_ADMIN_URL ?? "http://100.119.169.43:8443").replace(/\/$/, "");
const adminPath = process.env.CORESOME_PHASE4_ADMIN_ACCOUNT ?? "/tmp/coresome-phase3a-accounts-5ed72a7/admin.account.json";
const screenshotDir = process.env.CORESOME_PHASE4_SCREENSHOT_DIR ?? path.join(repoRoot, "screenshots/phase4/operations");
const outputPath = process.env.CORESOME_PHASE4_OPERATIONS_OUTPUT ?? path.join(repoRoot, "docs/evidence/phase4-operations-browser.json");
const admin = JSON.parse(fs.readFileSync(adminPath, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

const result = {
  phase: "4-operations-browser",
  passed: false,
  credentials_recorded: false,
  browser_events: [],
  checks: {},
  screenshots: [],
};

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

try {
  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  page.on("console", (message) => {
    if (message.type() === "error") result.browser_events.push({ kind: "console", text: message.text().slice(0, 300) });
  });
  page.on("pageerror", (error) => result.browser_events.push({ kind: "pageerror", text: String(error).slice(0, 300) }));
  page.on("response", (response) => {
    if (response.status() >= 400) result.browser_events.push({ kind: "http", status: response.status(), url: response.url().replace(privateUrl, "<private-admin>") });
  });

  await page.goto(`${privateUrl}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(admin.email);
  await page.locator('input[type="password"]').fill(admin.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });
  await page.goto(`${privateUrl}/admin`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator(".admin-page").waitFor({ timeout: 40_000 });
  await page.getByRole("heading", { name: "Operations", exact: true }).waitFor({ timeout: 30_000 });

  result.checks.drain_controls_visible = (await page.getByRole("button", { name: /^Drain/ }).count()) >= 4;
  result.checks.maintenance_controls_visible = (await page.getByRole("button", { name: /^Maintenance/ }).count()) >= 4;
  result.checks.gpu_quarantine_controls_visible = (await page.getByRole("button", { name: /^Quarantine/ }).count()) >= 20;
  result.checks.sanitization_status_visible = /qualified_unsanitized/.test(await page.locator("body").innerText());

  await page.getByRole("button", { name: /^Drain/ }).first().click();
  const drainDialog = page.getByRole("dialog");
  await drainDialog.getByRole("heading", { name: "Drain host" }).waitFor();
  result.checks.drain_non_interrupting_notice = /Existing workloads remain active/.test(await drainDialog.innerText());
  const hostId = await drainDialog.locator("input").first().getAttribute("placeholder");
  assert.ok(hostId);
  const confirmButton = drainDialog.getByRole("button", { name: "Confirm", exact: true });
  assert.equal(await confirmButton.isDisabled(), true);
  await drainDialog.locator("input").nth(0).fill(hostId);
  await drainDialog.locator("input").nth(1).fill("phase 4 browser verification only");
  result.checks.exact_confirmation_enables_control = !(await confirmButton.isDisabled());
  await drainDialog.getByRole("button", { name: "Cancel", exact: true }).click();
  result.checks.control_action_not_mutated = true;

  await page.getByRole("button", { name: /^Quarantine/ }).first().click();
  const quarantineDialog = page.getByRole("dialog");
  await quarantineDialog.getByRole("heading", { name: "Quarantine GPU" }).waitFor();
  result.checks.quarantine_requires_confirmation = await quarantineDialog.getByRole("button", { name: "Confirm", exact: true }).isDisabled();
  await quarantineDialog.getByRole("button", { name: "Cancel", exact: true }).click();

  await page.getByRole("tab", { name: /^Events/ }).click();
  await page.getByRole("heading", { name: "GPU state and health history" }).waitFor({ timeout: 20_000 });
  result.checks.gpu_history_visible = true;

  await page.screenshot({
    path: path.join(screenshotDir, "operations-controls-light-1440.png"),
    fullPage: true,
    animations: "disabled",
  });
  result.screenshots.push("operations-controls-light-1440.png");
  result.passed = Object.values(result.checks).every(Boolean) && result.browser_events.length === 0;
  await context.close();
} finally {
  await browser.close();
  fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(result.passed, true, JSON.stringify({ checks: result.checks, browser_events: result.browser_events }));
console.log(JSON.stringify({ passed: true, checks: result.checks, output: outputPath }));
