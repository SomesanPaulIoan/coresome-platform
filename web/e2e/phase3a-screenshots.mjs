import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const BASE_URL = process.env.CORESOME_PHASE3A_PUBLIC_URL ?? "https://31.97.46.227:8443";
const accountFile = process.env.CORESOME_PHASE3A_ACCOUNT_A;
const screenshotDir = process.env.CORESOME_PHASE3A_SCREENSHOT_DIR ?? "screenshots/phase3a";
if (!accountFile) throw new Error("Set CORESOME_PHASE3A_ACCOUNT_A");
const account = JSON.parse(fs.readFileSync(accountFile, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });

async function setTheme(page, theme) {
  const current = await page.locator("html").getAttribute("data-theme");
  if (current !== theme) {
    await page.getByRole("button", { name: `Use ${theme} mode` }).click();
    await page.waitForTimeout(120);
  }
}

async function capture(page, name, fullPage = false) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: path.join(screenshotDir, `${name}.png`),
    fullPage,
    animations: "disabled",
    timeout: 20_000,
  });
}

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});
const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
const page = await context.newPage();
try {
  await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**");

  for (const [route, name] of [
    ["/dashboard", "dashboard-overview"],
    ["/dashboard/instances", "instances"],
    ["/dashboard/billing", "billing"],
    ["/dashboard/security", "security"],
    ["/dashboard/ssh-keys", "ssh-keys"],
    ["/gpus", "gpu-cloud-app"],
    ["/dashboard/support", "support-list"],
  ]) {
    await page.goto(`${BASE_URL}${route}`, { waitUntil: "domcontentloaded" });
    await page.locator("main").first().waitFor();
    if (route === "/gpus") {
      await page.locator(".offer-line:not(.columns)").first().waitFor();
    } else if (route === "/dashboard") {
      await page.locator(".overview-runway").waitFor();
    } else if (route === "/dashboard/instances") {
      await page.locator(".instance-list").waitFor();
    } else if (route === "/dashboard/billing") {
      await page.locator(".billing-insights").waitFor();
    } else if (route === "/dashboard/security") {
      await page.locator(".security-filters").waitFor();
    } else if (route === "/dashboard/ssh-keys") {
      await page.locator(".keys-list").waitFor();
    } else if (route === "/dashboard/support") {
      await page.locator(".support-list-card").waitFor();
    }
    await page.waitForTimeout(200);
    await setTheme(page, "light");
    await capture(page, `${name}-light-1440`, route === "/gpus" || route === "/dashboard" ? true : false);
  }

  await page.goto(`${BASE_URL}/dashboard/support`, { waitUntil: "domcontentloaded" });
  const ticket = page.locator(".support-ticket-row").first();
  await ticket.waitFor();
  await setTheme(page, "dark");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture(page, "support-list-dark-390");
  await ticket.click();
  await page.getByRole("heading", { name: /Phase3A live support/ }).waitFor();
  await capture(page, "support-conversation-dark-390");
  await page.setViewportSize({ width: 1440, height: 1000 });
  await setTheme(page, "light");
  await capture(page, "support-conversation-light-1440");

  await page.goto(`${BASE_URL}/dashboard`, { waitUntil: "domcontentloaded" });
  await page.setViewportSize({ width: 390, height: 844 });
  await setTheme(page, "light");
  await capture(page, "dashboard-overview-light-390");
  await setTheme(page, "dark");
  await page.getByRole("button", { name: "Open navigation" }).click();
  await page.locator(".app-shell.mobile-nav-open").waitFor();
  await capture(page, "dashboard-mobile-navigation-dark-390");

  await page.setViewportSize({ width: 1440, height: 1000 });
  await page.goto(`${BASE_URL}/deploy`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Create instance" }).waitFor();
  await page.locator(".quantity-picker").waitFor({ timeout: 30_000 });
  await setTheme(page, "light");
  await capture(page, "deploy-step1-light-1440");
  await setTheme(page, "dark");
  await page.setViewportSize({ width: 390, height: 844 });
  await capture(page, "deploy-step1-dark-390");
  console.log("PHASE3A_SCREENSHOTS_OK");
} finally {
  await context.close();
  await browser.close();
}
