import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "@playwright/test";

const repoRoot = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../..");
const base = (process.env.CORESOME_LEGAL_TEST_URL ?? "http://127.0.0.1:4173").replace(/\/$/, "");
const outputDir = path.join(repoRoot, "docs", "evidence", "legal-center");
const screenshotDir = path.join(outputDir, "screenshots");
const legalBundle = JSON.parse(
  fs.readFileSync(path.join(repoRoot, "web/src/legalBundle.generated.json"), "utf8"),
);
fs.mkdirSync(screenshotDir, { recursive: true, mode: 0o700 });

const browserEvents = [];
const screenshots = [];
const checks = {};

const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox", "--no-proxy-server"],
});

function attach(page, events) {
  page.on("console", (message) => {
    if (message.type() === "error") events.push({ kind: "console", text: message.text().slice(0, 300) });
  });
  page.on("pageerror", (error) => events.push({ kind: "pageerror", text: String(error).slice(0, 300) }));
  page.on("response", (response) => {
    if (response.status() >= 400) {
      events.push({ kind: "http", status: response.status(), path: new URL(response.url()).pathname });
    }
  });
}

async function setTheme(page, theme) {
  await page.evaluate((value) => {
    localStorage.setItem("coresome-theme-preference", value);
    localStorage.setItem("coresome-theme", value);
  }, theme);
  await page.reload({ waitUntil: "domcontentloaded" });
  assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
}

async function mockAnonymousSession(page) {
  await page.route("**/api/v1/auth/session", async (route) => {
    await route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({ authenticated: false }),
    });
  });
}

async function assertNoOverflow(page, label) {
  assert.equal(
    await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1),
    false,
    `${label} has horizontal overflow`,
  );
}

try {
  for (const viewport of [
    { name: "desktop", width: 1440, height: 1000 },
    { name: "mobile", width: 390, height: 844 },
  ]) {
    const context = await browser.newContext({ viewport });
    const page = await context.newPage();
    const events = [];
    attach(page, events);
    await mockAnonymousSession(page);
    await page.goto(`${base}/legal-center`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: "Coresome legal framework" }).waitFor();
    assert.equal(await page.locator(".legal-center-card").count(), 9);
    const body = await page.locator("main").innerText();
    assert.match(body, /commercial-2026-12-25/i);
    for (const category of [
      "Commercial terms",
      "Payments and refunds",
      "Privacy and data protection",
      "Acceptable use",
      "Security and shared responsibility",
      "Service availability",
      "Storage and data retention",
      "Promotions and invitations",
      "Legal and consumer information",
    ]) {
      assert.match(body, new RegExp(category, "i"));
    }
    assert.doesNotMatch(body, /counsel-review edition|DRAFT_FOR_OWNER/);
    assert.equal(await page.locator("footer a[href='/legal-center']").count(), 1);
    assert.equal(await page.locator('.legal-center-card a[href^="/legal/en/"]').count(), 15);

    for (const theme of ["light", "dark"]) {
      await setTheme(page, theme);
      await assertNoOverflow(page, `${viewport.name} ${theme} legal centre`);
      const filename = `legal-center-${viewport.name}-${theme}.png`;
      await page.screenshot({ path: path.join(screenshotDir, filename), fullPage: true });
      screenshots.push(filename);
    }
    assert.deepEqual(events, [], `browser errors on ${viewport.name} Legal Centre: ${JSON.stringify(events)}`);
    await context.close();
  }
  checks.legal_center_desktop_mobile_light_dark = true;
  checks.nine_categories_and_footer_link = true;

  const languageContext = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const languagePage = await languageContext.newPage();
  await mockAnonymousSession(languagePage);
  await languagePage.goto(`${base}/legal-center?lang=ro`, { waitUntil: "domcontentloaded" });
  await languagePage.getByRole("heading", { name: "Cadrul juridic Coresome" }).waitFor();
  assert.equal(
    await languagePage.locator('.legal-center-card a[href^="/legal/ro/"]').count(),
    15,
  );
  await languagePage.goto(`${base}/legal/en/terms`, { waitUntil: "domcontentloaded" });
  await languagePage.getByRole("heading", { name: "Terms of Service", exact: true }).waitFor();
  await languagePage
    .locator(".legal-document .legal-language-switch")
    .getByRole("link", { name: "Română", exact: true })
    .click();
  await languagePage.waitForURL(`${base}/legal/ro/terms`);
  await languagePage.getByRole("heading", { name: "Termeni și condiții de utilizare", exact: true }).waitFor();
  assert.match(
    await languagePage.locator(".legal-document .legal-language-switch a[aria-current='true']").innerText(),
    /Română/,
  );
  checks.language_switching = true;
  await languageContext.close();

  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  const events = [];
  attach(page, events);
  await mockAnonymousSession(page);
  await page.goto(`${base}/terms`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Terms of Service", exact: true }).waitFor();
  const toc = page.locator(".legal-toc a");
  assert.ok((await toc.count()) > 5);
  const firstHref = await toc.first().getAttribute("href");
  assert.ok(firstHref?.startsWith("#"));
  assert.equal(await page.locator(`[id="${firstHref.slice(1)}"]`).count(), 1);
  assert.match(await page.locator(".legal-document-foot").innerText(), /commercial-2026-12-25/);
  assert.equal(await page.locator(".legal-index-group").count(), 9);
  assert.equal(await page.locator(".legal-index nav a").count(), 15);
  await assertNoOverflow(page, "Terms desktop");
  await page.goto(`${base}/privacy`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Privacy Policy", exact: true }).waitFor();
  assert.ok((await page.locator(".legal-toc a").count()) > 5);
  await page.goto(`${base}/legal`, { waitUntil: "domcontentloaded" });
  await page.getByRole("heading", { name: "Legal Notice and Consumer Information", exact: true }).waitFor();
  assert.match(await page.locator(".legal-document").innerText(), /53193948/);
  assert.match(await page.locator(".legal-document").innerText(), /J2025100876005/);
  await page.goto(`${base}/legal/en/terms`, { waitUntil: "domcontentloaded" });
  for (const theme of ["light", "dark"]) {
    await setTheme(page, theme);
    await assertNoOverflow(page, `Terms desktop ${theme}`);
    const filename = `terms-desktop-${theme}.png`;
    await page.screenshot({ path: path.join(screenshotDir, filename), fullPage: true });
    screenshots.push(filename);
  }
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${base}/legal/ro/terms`, { waitUntil: "domcontentloaded" });
  for (const theme of ["light", "dark"]) {
    await setTheme(page, theme);
    await assertNoOverflow(page, `Terms mobile ${theme}`);
    const filename = `terms-ro-mobile-${theme}.png`;
    await page.screenshot({ path: path.join(screenshotDir, filename), fullPage: true });
    screenshots.push(filename);
  }
  assert.deepEqual(events, [], `browser errors on legal detail pages: ${JSON.stringify(events)}`);
  checks.document_toc_versions_and_verified_identity = true;

  const knownLegalPaths = new Set(legalBundle.documents.map((item) => item.public_path));
  for (const item of legalBundle.documents) {
    await page.goto(`${base}${item.public_path}`, { waitUntil: "domcontentloaded" });
    await page.getByRole("heading", { name: item.title, exact: true }).waitFor();
    assert.ok((await page.locator(".legal-toc a").count()) > 0, `${item.public_path} has no contents`);
    assert.match(await page.locator(".legal-document-foot").innerText(), /commercial-2026-12-25/);
    const links = await page.locator(".legal-prose a[href^='/']").evaluateAll((nodes) =>
      nodes.map((node) => node.getAttribute("href")).filter(Boolean),
    );
    for (const href of links) {
      const pathname = href.split("#")[0];
      assert.ok(
        knownLegalPaths.has(pathname) ||
          pathname === "/legal-center" ||
          pathname === "/withdraw" ||
          pathname === "/dashboard/legal" ||
          pathname.startsWith("/docs/") ||
          [
            "/terms",
            "/privacy",
            "/acceptable-use",
            "/payment-credit-policy",
            "/refund-policy",
            "/storage-retention-policy",
            "/security-shared-responsibility",
            "/legal",
          ].includes(pathname),
        `${item.public_path} has an unresolved cross-reference: ${href}`,
      );
    }
  }
  assert.equal(knownLegalPaths.size, 30);
  assert.deepEqual(events, [], `browser errors on all 30 legal pages: ${JSON.stringify(events)}`);
  checks.all_30_public_routes_toc_and_cross_references = true;
  await context.close();

  const evidence = {
    suite: "legal-center",
    origin: base,
    checked_at: new Date().toISOString(),
    passed: true,
    checks,
    screenshots,
    browser_events: browserEvents,
  };
  fs.writeFileSync(path.join(outputDir, "browser-acceptance.json"), `${JSON.stringify(evidence, null, 2)}\n`);
  console.log(JSON.stringify(evidence));
} finally {
  await browser.close();
}
