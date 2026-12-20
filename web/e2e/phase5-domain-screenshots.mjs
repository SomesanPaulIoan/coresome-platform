import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_PHASE5_PUBLIC_URL ?? "https://coresome.eu").replace(/\/$/, "");
const screenshotDir = path.join(repoRoot, "screenshots", "phase5", "domain-migration");
const evidencePath = path.join(repoRoot, "docs", "evidence", "phase5", "domain-migration-browser.json");
fs.mkdirSync(screenshotDir, { recursive: true });
fs.mkdirSync(path.dirname(evidencePath), { recursive: true, mode: 0o700 });

const cases = [
  { route: "/", name: "public-home-light-1440.png", theme: "light", width: 1440, height: 1000 },
  { route: "/", name: "public-home-dark-1440.png", theme: "dark", width: 1440, height: 1000 },
  { route: "/", name: "public-home-light-390.png", theme: "light", width: 390, height: 844 },
  { route: "/", name: "public-home-dark-360.png", theme: "dark", width: 360, height: 800 },
  { route: "/login", name: "login-light-1440.png", theme: "light", width: 1440, height: 1000 },
  { route: "/login", name: "login-dark-390.png", theme: "dark", width: 390, height: 844 },
  { route: "/register", name: "register-dark-1440.png", theme: "dark", width: 1440, height: 1000 },
  { route: "/register", name: "register-light-390.png", theme: "light", width: 390, height: 844 },
];

const evidence = {
  phase: "5-domain-migration-browser",
  public_origin: base,
  credentials_recorded: false,
  passed: false,
  checks: {},
  screenshots: [],
  browser_events: [],
};

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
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
      const url = new URL(response.url());
      evidence.browser_events.push({ kind: "http", status: response.status(), path: url.pathname });
    }
  });
}

async function setTheme(page, wanted) {
  for (let attempt = 0; attempt < 5; attempt += 1) {
    if (await page.locator("html").getAttribute("data-theme") === wanted) return;
    await page.locator("button.theme-toggle").first().click();
    await page.waitForTimeout(80);
  }
  assert.equal(await page.locator("html").getAttribute("data-theme"), wanted);
}

try {
  for (const item of cases) {
    const context = await browser.newContext({ viewport: { width: item.width, height: item.height } });
    const page = await context.newPage();
    attach(page);
    await page.goto(`${base}${item.route}`, { waitUntil: "domcontentloaded", timeout: 30_000 });
    await page.getByRole("link", { name: "Coresome — European GPU Cloud" }).first().waitFor({ timeout: 30_000 });
    await setTheme(page, item.theme);
    if (item.route === "/") {
      await page.waitForFunction(() => {
        const text = document.body.innerText;
        return !/Loading data|Reading qualified apps|Loading environments|Reading infrastructure status/.test(text);
      }, null, { timeout: 30_000 });
    }
    await page.evaluate(() => document.fonts.ready);
    await page.waitForTimeout(150);
    const auth = item.route === "/login" || item.route === "/register";
    const expected = auth
      ? `coresome-eu-stacked-${item.theme}`
      : item.width <= 365
        ? `coresome-symbol-${item.theme}`
        : `coresome-eu-horizontal-${item.theme}`;
    const state = await page.evaluate(async () => {
      const logo = document.querySelector("a.logo");
      const art = logo?.querySelector(".brand-art");
      const source = art ? getComputedStyle(art).backgroundImage.match(/url\("([^"]+)"\)/)?.[1] ?? "" : "";
      const image = new Image();
      image.src = source;
      let loaded = false;
      try {
        await image.decode();
        loaded = image.naturalWidth > 0;
      } catch (_) {}
      return {
        theme: document.documentElement.dataset.theme,
        favicon: document.querySelector("#theme-favicon")?.getAttribute("href"),
        artwork: new URL(source, location.href).pathname.split("/").pop(),
        loaded,
        overflow: document.documentElement.scrollWidth > innerWidth + 1,
        canonical: document.querySelector('link[rel="canonical"]')?.getAttribute("href"),
      };
    });
    assert.equal(state.theme, item.theme, item.name);
    assert.equal(state.favicon, `/favicon-${item.theme}.svg`, item.name);
    assert.match(state.artwork, new RegExp(`^${expected}(-[\\w-]{8})?\\.svg$`), item.name);
    assert.equal(state.loaded, true, item.name);
    assert.equal(state.overflow, false, item.name);
    assert.equal(state.canonical, "https://coresome.eu/", item.name);
    await page.screenshot({
      path: path.join(screenshotDir, item.name),
      fullPage: true,
      animations: "disabled",
    });
    evidence.screenshots.push(item.name);
    await context.close();
  }
  evidence.checks.brand_artwork_loaded = true;
  evidence.checks.light_and_dark_assets_used = true;
  evidence.checks.desktop_and_mobile_layouts_rendered = true;
  evidence.checks.favicons_follow_theme = true;
  evidence.checks.canonical_domain_is_coresome_eu = true;
  evidence.checks.zero_browser_overflow = true;
  evidence.checks.zero_unexpected_browser_errors = evidence.browser_events.length === 0;
  evidence.passed = Object.values(evidence.checks).every(Boolean);
} finally {
  await browser.close();
  fs.writeFileSync(evidencePath, JSON.stringify(evidence, null, 2) + "\n", { mode: 0o600 });
}

assert.equal(evidence.passed, true, JSON.stringify(evidence));
console.log(JSON.stringify({
  passed: true,
  public_origin: base,
  screenshots: evidence.screenshots.length,
  browser_events: evidence.browser_events.length,
}));
