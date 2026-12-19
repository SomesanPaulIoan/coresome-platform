import fs from "node:fs";
import path from "node:path";
import { chromium } from "@playwright/test";

const BASE_URL = (process.env.CORESOME_PHASE3B_PUBLIC_URL ?? "https://31.97.46.227:8443").replace(/\/$/, "");
const accountPath = process.env.CORESOME_PHASE3B_ACCOUNT_A;
const screenshotDir = process.env.CORESOME_PHASE3B_SCREENSHOT_DIR ?? "/tmp/coresome-phase3b-screenshots";
if (!accountPath) throw new Error("Set CORESOME_PHASE3B_ACCOUNT_A");
const account = JSON.parse(fs.readFileSync(accountPath, "utf8"));
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

async function theme(page, wanted) {
  const current = await page.locator("html").getAttribute("data-theme");
  if (current !== wanted) {
    await page.getByRole("button", { name: `Use ${wanted} mode` }).click();
    await page.waitForTimeout(100);
  }
}

async function capture(page, name, fullPage = true) {
  await page.evaluate(async () => {
    const height = document.documentElement.scrollHeight;
    for (let position = 0; position < height; position += 700) {
      window.scrollTo(0, position);
      await new Promise((resolve) => setTimeout(resolve, 35));
    }
    window.scrollTo(0, 0);
  });
  await page.evaluate(async () => {
    const images = [...document.images];
    for (const image of images) {
      image.loading = "eager";
      if (!image.complete) {
        await new Promise((resolve) => {
          image.addEventListener("load", resolve, { once: true });
          image.addEventListener("error", resolve, { once: true });
          image.decode().then(resolve).catch(resolve);
        });
      } else if (image.naturalWidth > 0) {
        await image.decode().catch(() => {});
      }
    }
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  });
  await page.waitForTimeout(120);
  await page.screenshot({
    path: path.join(screenshotDir, `${name}.png`),
    fullPage,
    animations: "disabled",
    timeout: 20_000,
  });
}

try {
  const publicContext = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const publicPage = await publicContext.newPage();
  await publicPage.goto(`${BASE_URL}/`, { waitUntil: "domcontentloaded" });
  await publicPage.locator(".home-app-card").first().waitFor({ timeout: 30_000 });
  await theme(publicPage, "light");
  await capture(publicPage, "homepage-light-1440");
  await theme(publicPage, "dark");
  await capture(publicPage, "homepage-dark-1440");
  await publicPage.setViewportSize({ width: 390, height: 844 });
  await theme(publicPage, "light");
  await capture(publicPage, "homepage-mobile-light-390");
  await theme(publicPage, "dark");
  await capture(publicPage, "homepage-mobile-dark-390");
  await publicContext.close();

  const context = await browser.newContext({ viewport: { width: 1440, height: 1000 } });
  const page = await context.newPage();
  await page.goto(`${BASE_URL}/login`, { waitUntil: "domcontentloaded" });
  await page.locator('input[type="email"]').fill(account.email);
  await page.locator('input[type="password"]').fill(account.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.waitForURL("**/dashboard**", { timeout: 30_000 });

  for (const [route, name, readySelector] of [
    ["/dashboard", "dashboard-overview", ".overview-runway"],
    ["/dashboard/instances", "instances", ".instance-list"],
    ["/gpus", "gpu-cloud", ".offer-line:not(.columns)"],
    ["/apps", "apps-catalog", ".app-card"],
    ["/dashboard/billing", "billing", ".billing-insights"],
    ["/dashboard/security", "security", ".security-filters"],
    ["/dashboard/ssh-keys", "ssh-keys", ".keys-list"],
    ["/dashboard/support", "support-list", ".support-list-card"],
  ]) {
    await page.goto(`${BASE_URL}${route}`, { waitUntil: "domcontentloaded" });
    await page.locator(readySelector).first().waitFor({ timeout: 30_000 });
    await theme(page, "light");
    await capture(page, `${name}-light-1440`, route === "/apps" || route === "/gpus");
    if (route === "/apps") {
      await theme(page, "dark");
      await capture(page, "apps-catalog-dark-1440");
      await page.setViewportSize({ width: 390, height: 844 });
      await theme(page, "light");
      await capture(page, "apps-catalog-light-390");
      await theme(page, "dark");
      await capture(page, "apps-catalog-dark-390");
      await page.setViewportSize({ width: 1440, height: 1000 });
    }
  }

  await page.goto(`${BASE_URL}/apps/deploy?app=comfyui-image`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Continue" }).waitFor({ timeout: 30_000 });
  await page.getByText("Recommended", { exact: true }).waitFor({ timeout: 30_000 });
  await theme(page, "light");
  await capture(page, "app-deploy-gpu-light-1440");
  await theme(page, "dark");
  await capture(page, "app-deploy-gpu-dark-1440");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("heading", { name: "Choose a model or workflow" }).waitFor();
  await theme(page, "light");
  await capture(page, "app-deploy-model-light-1440");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.locator("#app-storage").waitFor({ timeout: 30_000 });
  await capture(page, "app-deploy-storage-light-1440");
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByRole("heading", { name: "Review and deploy" }).waitFor();
  await page.locator("#app-instance-name").fill("comfyui-studio");
  await page.getByText("No personal SSH key is needed").waitFor();
  await capture(page, "app-deploy-review-light-1440");
  await theme(page, "dark");
  await capture(page, "app-deploy-review-dark-1440");
  await page.setViewportSize({ width: 390, height: 844 });
  await theme(page, "light");
  await capture(page, "app-deploy-review-light-390");
  await page.goto(`${BASE_URL}/apps/deploy?app=comfyui-image`, { waitUntil: "domcontentloaded" });
  await page.getByRole("button", { name: "Continue" }).waitFor({ timeout: 30_000 });
  await theme(page, "dark");
  await capture(page, "app-deploy-gpu-mobile-dark-390");
  console.log("PHASE3B_SCREENSHOTS_OK");
} finally {
  await browser.close();
}
