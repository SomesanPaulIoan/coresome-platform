import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { chromium, firefox, webkit } from "@playwright/test";

// Read-only and signed out. Only run synthetic pricing cases on a local preview.
const base = new URL(process.env.CORESOME_E2E_URL ?? "http://127.0.0.1:4173");
const output = process.env.HOME_EVIDENCE;
const local = ["127.0.0.1", "localhost"].includes(base.hostname);
if (output) await mkdir(output, { recursive: true });
const report = { target: base.origin, browsers: [], routes: [], scans: [] };
const widths = [1920, 1440, 1280, 1024, 768, 430, 390, 360];
const screenshot = async (page, name) => {
  if (output) await page.screenshot({ path: output + "/" + name + ".png", fullPage: true });
};
async function scan(page, label) {
  if (!process.env.AXE_SOURCE) return;
  await page.evaluate((await import("node:fs")).readFileSync(process.env.AXE_SOURCE, "utf8"));
  const result = await page.evaluate(async () => {
    const { passes, violations, incomplete } = await window.axe.run();
    return { passes: passes.length, violations: violations.map(v => v.id), review: incomplete.map(v => v.id) };
  });
  report.scans.push({ label, ...result });
  assert.deepEqual(result.violations, [], label + " " + result.violations);
}

async function checkLayout(page, engine) {
  await page.evaluate(async () => {
    for (const img of document.images) img.loading = "eager";
    await Promise.all([...document.images].map(img => img.decode()));
    await document.fonts.ready;
  });
  const matrix = [];
  for (const theme of ["dark", "light"]) {
    if (theme === "light") await page.locator(".theme-toggle").click();
    assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
    for (const width of engine === "chrome" ? widths : [1440, 768, 390]) {
      await page.setViewportSize({ width, height: width >= 1024 ? 960 : 844 });
      await page.evaluate(() => window.scrollTo(0, 0));
      const layout = await page.evaluate(() => {
        const main = document.querySelector("main");
        const actions = document.querySelectorAll(".hero-copy a");
        const heading = document.querySelector("h1");
        return {
          overflow: document.documentElement.scrollWidth > innerWidth ||
            [...document.querySelectorAll(".header-inner, main article, main button, main a")].some(
              el => el.scrollWidth > el.clientWidth + 1 && getComputedStyle(el).display !== "inline"),
          lines: Math.round(heading.offsetHeight / parseFloat(getComputedStyle(heading).lineHeight)),
          ctasVisible: [...actions].every(el => el.getBoundingClientRect().bottom < innerHeight),
          motion: getComputedStyle(main.querySelector(".film-grid img")).transitionDuration,
        };
      });
      const label = engine + "-" + theme + "-" + width;
      assert.equal(layout.overflow, false, "overflow " + label);
      assert.equal(layout.lines, 2, "hero heading " + label);
      assert.ok(layout.ctasVisible, "hero links " + label);
      assert.equal(layout.motion, "0s", "reduced motion " + label);
      if (engine === "chrome") {
        await screenshot(page, label);
        if ([1440, 390].includes(width)) await scan(page, label);
      }
      matrix.push(label);
    }
  }
  return matrix;
}

async function checkPlayer(page, engine) {
  const sources = [];
  for (const trigger of [".hero-watch", ".studio-preview", ".film-grid article:last-child button"]) {
    const button = page.locator(trigger);
    await button.focus();
    await page.keyboard.press("Enter");
    await page.locator("dialog[open]").waitFor();
    await page.waitForFunction(() => document.querySelector("video")?.currentTime > .1, null, { timeout: 15000 });
    const data = await page.locator("video").evaluate(v => {
      v.pause();
      return { duration: v.duration, muted: v.muted, controls: v.controls, source: new URL(v.currentSrc).pathname };
    });
    assert.ok(data.muted && data.controls && data.duration > 5);
    sources.push(data);
    if (engine === "chrome" && trigger === ".hero-watch") await scan(page, "film-dialog");
    await page.keyboard.press("Escape");
    await page.locator("dialog").waitFor({ state: "detached" });
    assert.ok(await button.evaluate(el => document.activeElement === el), "restore focus " + engine);
  }
  return sources;
}

async function checkMenuAnchors(page) {
  const primary = ["infrastructure", "apps", "gpu-cloud", "pricing", "showcase", "docs"];
  const menu = page.locator(".mobile-menu-button");
  const original = await page.locator("main.home").elementHandle();
  for (const width of [1440, 390]) {
    await page.setViewportSize({ width, height: 844 });
    const mobile = await menu.isVisible();
    const nav = page.locator(mobile ? ".mobile-nav" : ".desktop-nav");
    const sections = mobile ? [...primary, "benchmarks", "status", "about", "faq", "support"] : primary;
    for (const id of sections) {
      if (mobile) await menu.click();
      const link = nav.locator(`[href="#${id}"]`);
      await link.focus();
      await page.keyboard.press("Enter");
      await page.waitForFunction(id => {
        const top = document.getElementById(id)?.getBoundingClientRect().top;
        const header = document.querySelector(".site-header").getBoundingClientRect();
        return location.hash === "#" + id && top >= header.bottom - 2 && top <= header.bottom + 40;
      }, id, { timeout: 5000 });
      assert.equal(new URL(page.url()).pathname, "/");
      assert(await original.evaluate(el => el.isConnected), "Homepage remounted at " + id);
      assert.equal(await menu.getAttribute("aria-expanded"), "false");
    }
  }
}

async function keyboard(page) {
  const menu = page.locator(".mobile-menu-button");
  await menu.focus();
  await page.keyboard.press("Enter");
  await page.keyboard.press("Escape");
  assert.equal(await menu.getAttribute("aria-expanded"), "false");
  assert.ok(await menu.evaluate(el => document.activeElement === el));
  await checkMenuAnchors(page);
  await page.locator(".film-grid summary").focus();
  await page.keyboard.press("Space");
  assert.match(await page.locator(".film-grid details[open]").innerText(), /832 × 480.*upscaled/s);
}

async function navigate(page) {
  const paths = await page.locator(".home-header a, main a, .site-footer a").evaluateAll(links =>
    [...new Set(links.map(a => a.getAttribute("href")))].filter(path => path.startsWith("/") && path !== "/"));
  for (const path of paths) {
    const response = await page.goto(new URL(path, base).href, { waitUntil: "domcontentloaded" });
    assert.equal(response.status(), 200, path);
    await page.locator("h1").first().waitFor({ timeout: 15000 });
    const title = await page.locator("h1").first().innerText();
    assert.doesNotMatch(title, /not found|404|something went wrong/i, path);
    report.routes.push({path, title});
  }
  await page.goto(new URL("/deploy", base).href);
  await page.waitForURL(/\/login\?next=/);
  report.unauthenticatedDeployRedirect = true;
}

async function priceCases(page) {
  const initial = await page.locator(".capacity").innerText();
  await page.route("**/*.webm", route => route.abort());
  await page.locator(".hero-watch").click();
  await page.waitForFunction(() => document.querySelector("video")?.currentTime > .1);
  assert.match(await page.locator("video").evaluate(v => v.currentSrc), /ridge\.mp4$/);
  await page.getByRole("button", { name: "Close video" }).click();
  report.mp4Fallback = true;
  await page.route("**/public/pricing", route => route.fulfill({ json: {
    models: [{ model: "NVIDIA GeForce RTX 4090", gpu_hour_usd: 2.71 }]
  } }));
  await page.route("**/public/models?view=studio", route => route.fulfill({ json: { models: [
    { template_id: "comfyui-video", qualification_state: "qualified", configurations: [false, true].map((studio_package, i) => ({
      configuration_id: "fixture" + i, creative_workspace: { studio_package, tier: "Pro", hardware_available: false },
      hourly_usd: i ? 3.14 : .01, available_count: 0,
    })) },
    { template_id: "comfyui-video", compatibility_status: "not_qualified", configurations: [
      { configuration_id: "other", creative_workspace: { studio_package: true, tier: "Pro" }, hourly_usd: .02 },
    ] },
  ] } }));
  await page.reload({ waitUntil: "networkidle" });
  assert.match(await page.locator(".studio-options").innerText(), /\$3.14/);
  assert.match(await page.locator(".home-rates").innerText(), /\$2.71/);
  assert.equal(await page.locator(".capacity").innerText(), initial);
  await page.route("**/public/**", route => route.abort());
  await page.reload({ waitUntil: "networkidle" });
  assert.equal(await page.locator(".capacity").innerText(), initial);
  assert.doesNotMatch(await page.locator(".studio-options, .home-rates").evaluateAll(els => els.map(el => el.innerText).join("")), /\$/);
  report.localPriceChangesAndOutage = true;
}

for (const [engine, runner] of [["chrome", chromium], ["firefox", firefox], ["webkit", webkit]]) {
  if (!local && engine !== "chrome") continue;
  if (process.env.HOME_ENGINE && process.env.HOME_ENGINE !== engine) continue;
  const browser = await runner.launch(engine === "chrome" ? { channel: "chrome", args: ["--disable-gpu"] } : {});
  try {
    const page = await browser.newPage({ reducedMotion: "reduce", viewport: { width: 1440, height: 960 } });
    const errors = [], requests = [];
    page.on("pageerror", e => errors.push(e.name));
    page.on("request", r => requests.push(new URL(r.url()).pathname));
    await page.goto(base.href, { waitUntil: "networkidle" });
    await page.locator(".home h1").waitFor();
    assert.equal(await page.locator("h1").count(), 1);
    assert.ok(!requests.some(s => s.endsWith("/offers") || /\.(webm|mp4)$/.test(s)));
    assert.doesNotMatch(await page.locator("main").innerText(), /\d+ available|GPU availability|mining|GPU-[0-9a-f]{8}|LTX/i);
    assert.match(await page.locator(".studio-options").innerText(), /\$\d/);
    assert.match(await page.locator(".home-rates").innerText(), /\$\d/);
    await page.keyboard.press("Tab");
    assert.ok(await page.locator(".skip-link").evaluate(el => el === document.activeElement));
    await page.keyboard.press("Enter");
    assert.equal(await page.evaluate(() => document.activeElement.id), "main-content");
    const matrix = await checkLayout(page, engine);
    await keyboard(page);
    const playback = await checkPlayer(page, engine);
    report.browsers.push({engine, version: browser.version(), matrix, playback});
    if (local && engine === "chrome") await priceCases(page);
    if (!local) await navigate(page);
    assert.deepEqual(errors, []);
    console.log(engine, "passed", matrix.length, "layouts and", playback.length, "videos");
  } finally { await browser.close(); }
}
if (output) await writeFile(output + "/acceptance.json", JSON.stringify(report, null, 2) + "\n");
