import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const privateUrl = (process.env.CORESOME_PHASE41_ADMIN_URL ?? "http://100.119.169.43:8443").replace(/\/$/, "");
const adminPath = process.env.CORESOME_PHASE41_ADMIN_ACCOUNT ?? "/tmp/coresome-phase3a-accounts-5ed72a7/admin.account.json";
const outputPath = process.env.CORESOME_PHASE41_OUTPUT ?? path.join(repoRoot, "docs/evidence/phase4_1-security-alerts-browser.json");
const screenshotDir = process.env.CORESOME_PHASE41_SCREENSHOT_DIR ?? path.join(repoRoot, "screenshots/phase4_1/security-alerts");
const admin = JSON.parse(fs.readFileSync(adminPath, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });
fs.mkdirSync(path.dirname(outputPath), { recursive: true });

const result = {
  phase: "4.1-security-alerts-browser",
  passed: false,
  credentials_recorded: false,
  browser_events: [],
  checks: {},
  test_request: null,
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
    if (message.type() === "error") {
      result.browser_events.push({ kind: "console", text: message.text().slice(0, 300) });
    }
  });
  page.on("pageerror", (error) => {
    result.browser_events.push({ kind: "pageerror", text: String(error).slice(0, 300) });
  });
  page.on("response", (response) => {
    if (response.status() >= 400) {
      result.browser_events.push({
        kind: "http",
        status: response.status(),
        url: response.url().replace(privateUrl, "<private-admin>"),
      });
    }
  });

  await page.goto(`${privateUrl}/login`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.locator('input[type="email"]').fill(admin.email);
  await page.locator('input[type="password"]').fill(admin.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });

  await page.goto(`${privateUrl}/admin?tab=notifications`, { waitUntil: "domcontentloaded", timeout: 30_000 });
  await page.getByRole("heading", { name: "Security & alerts", exact: true }).waitFor({ timeout: 40_000 });
  await page.getByRole("heading", { name: "Operational email delivery", exact: true }).waitFor({ timeout: 30_000 });
  const body = await page.locator("body").innerText();

  result.checks.security_alerts_navigation = true;
  result.checks.fixed_owner_recipient_visible = body.includes("paul.somesan02@gmail.com");
  result.checks.credential_pending_visible = /pending credentials/i.test(body);
  result.checks.phase5_sender_note_visible = body.includes("Phase 5 credentials");
  result.checks.all_four_alert_groups_visible = [
    "Hardware and fleet",
    "Customer workloads",
    "Platform operations",
    "Backup and security",
  ].every((label) => body.includes(label));
  result.checks.alert_categories_visible = (await page.locator('input[aria-label^="Enable "]').count()) === 48;
  result.checks.mfa_enrollment_action_visible = (await page.getByRole("button", { name: /Start MFA enrollment|Rotate authenticator/ }).count()) === 1;
  result.checks.send_test_button_visible = (await page.getByRole("button", { name: "Send test email", exact: true }).count()) === 1;
  result.checks.operations_support_tabs_preserved = (await page.getByRole("tab", { name: /Fleet & health/ }).count()) === 1
    && (await page.getByRole("tab", { name: /Support/ }).count()) === 1;

  const themeButton = page.locator("button.theme-toggle").first();
  async function setResolvedTheme(wanted) {
    for (let attempt = 0; attempt < 4; attempt += 1) {
      if ((await page.locator("html").getAttribute("data-theme")) === wanted) return;
      await themeButton.click();
      await page.waitForTimeout(120);
    }
  }
  await setResolvedTheme("light");
  const lightBackground = await page.evaluate(
    () => getComputedStyle(document.documentElement).getPropertyValue("--bg").trim(),
  );
  await page.screenshot({
    path: path.join(screenshotDir, "security-alerts-light-1440.png"),
    fullPage: true,
    animations: "disabled",
  });
  result.screenshots.push("security-alerts-light-1440.png");
  await setResolvedTheme("dark");
  const darkBackground = await page.evaluate(
    () => getComputedStyle(document.documentElement).getPropertyValue("--bg").trim(),
  );
  result.checks.light_and_dark_themes_rendered = Boolean(lightBackground)
    && Boolean(darkBackground)
    && lightBackground !== darkBackground;
  await page.screenshot({
    path: path.join(screenshotDir, "security-alerts-dark-1440.png"),
    fullPage: true,
    animations: "disabled",
  });
  result.screenshots.push("security-alerts-dark-1440.png");

  const notifyPayload = await page.evaluate(async () => {
    const response = await fetch("/api/v1/admin/notifications", { credentials: "same-origin" });
    return response.json();
  });
  const existingRequest = notifyPayload.test_requests?.[0];
  let testId = existingRequest?.id ?? "";
  let testStatus = existingRequest?.status ?? "queued";
  if (testStatus !== "pending_credentials") {
    await page.getByRole("button", { name: "Send test email", exact: true }).click();
    await page.getByText(/independent Rig 2 monitor will report pending credentials/i).waitFor({ timeout: 15_000 });
    const deadline = Date.now() + 95_000;
    while (Date.now() < deadline) {
      const payload = await page.evaluate(async () => {
        const response = await fetch("/api/v1/admin/notifications", { credentials: "same-origin" });
        return response.json();
      });
      const request = payload.test_requests?.[0];
      if (request) {
        testId = request.id;
        testStatus = request.status;
        if (testStatus !== "queued") break;
      }
      await page.waitForTimeout(3000);
    }
  }
  result.checks.test_queue_acknowledged = true;
  result.test_request = { id_prefix: testId.slice(0, 8), status: testStatus };
  result.checks.pending_credentials_reporting = testStatus === "pending_credentials";

  await page.getByRole("button", { name: "Refresh status", exact: true }).click();
  await page.waitForTimeout(1000);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(500);
  result.checks.mobile_no_horizontal_overflow = await page.evaluate(
    () => document.documentElement.scrollWidth <= window.innerWidth + 1,
  );
  await page.screenshot({
    path: path.join(screenshotDir, "security-alerts-mobile-390.png"),
    fullPage: true,
    animations: "disabled",
  });
  result.screenshots.push("security-alerts-mobile-390.png");

  result.passed = Object.values(result.checks).every(Boolean) && result.browser_events.length === 0;
  await context.close();
} finally {
  await browser.close();
  fs.writeFileSync(outputPath, JSON.stringify(result, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(
  result.passed,
  true,
  JSON.stringify({ checks: result.checks, browser_events: result.browser_events, test_request: result.test_request }),
);
console.log(JSON.stringify({ passed: true, checks: result.checks, output: outputPath }));
