import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { chromium } from "@playwright/test";

const [base, output, mode] = process.argv.slice(2);
assert(base && output, "Usage: node e2e/phase19-public.mjs BASE_URL OUTPUT_DIR [smoke]");
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  args: ["--no-sandbox", "--no-proxy-server"],
});
const routes = {
  home: "/", gpus: "/gpus", pricing: "/pricing", apps: "/apps",
  models: "/docs/model-catalog", docs: "/docs", status: "/status",
  register: "/register", login: "/login", recovery: "/forgot-password",
  legal: "/legal-center", privacy: "/privacy", support: "/contact",
};
const widths = mode === "smoke" ? [390, 1440] : [375, 390, 768, 1024, 1440, 1920];
const records = [];
const captures = new Set(["home", "gpus", "apps", "models", "pricing"]);
let exactModelLinkChecked = false;
await mkdir(output, { recursive: true });

async function open(page, url) {
  for (let attempt = 0; ; attempt++) {
    try {
      return await page.goto(url, { waitUntil: "load" });
    } catch (error) {
      if (attempt === 2 || !String(error).includes("ERR_NETWORK_CHANGED")) throw error;
    }
  }
}

try {
  for (const width of widths) {
    for (const theme of ["light", "dark"]) {
      if (mode === "smoke" && (width === 390 ? theme !== "dark" : theme !== "light")) continue;
      const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: theme });
      await context.addInitScript((preference) => {
        localStorage.setItem("coresome-theme-preference", preference);
      }, theme);
      const page = await context.newPage();
      const pageErrors = [];
      page.on("pageerror", (error) => pageErrors.push(error.name));
      for (const [name, path] of Object.entries(routes)) {
        pageErrors.length = 0;
        const response = await open(page, new URL(path, base).href);
        assert.equal(response.status(), 200, path);
        await page.locator("main h1").first().waitFor({ state: "visible" });
        assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
        if (name === "models") await page.locator(".docs-model-card").first().waitFor();
        if (name === "apps") {
          await page.locator(".app-card, .apps-empty, .state-error").first().waitFor();
        }
        await page.evaluate(() => document.fonts.ready);
        records.push({
          route: path,
          width,
          theme,
          ...await page.evaluate(() => ({
            viewport: document.documentElement.clientWidth,
            scrollWidth: document.documentElement.scrollWidth,
            mainHeadings: document.querySelectorAll("main h1").length,
            errorState: Boolean(document.querySelector("main .state-error")),
            scriptsBytes: performance.getEntriesByType("resource")
              .filter((entry) => new URL(entry.name).pathname.endsWith(".js"))
              .reduce((sum, entry) => sum + entry.encodedBodySize, 0),
          })),
          errors: [...pageErrors],
        });
        if (captures.has(name) && ((width === 390 && theme === "dark") || (width === 1440 && theme === "light"))) {
          await page.screenshot({ path: `${output}/${name}-${width}-${theme}.png`, animations: "disabled" });
        }
        if (name === "models" && width === 390 && theme === "dark") {
          const filter = page.getByRole("checkbox", { name: "Ready to deploy" });
          if (await filter.count()) {
            await filter.check();
            const model = page.locator(".docs-model-card").first();
            await model.locator("summary").click();
            await model.screenshot({ path: `${output}/model-configuration-390-dark.png`, animations: "disabled" });
            const configure = model.getByRole("link", { name: /^Configure / });
            const contrast = await configure.evaluate((element) => {
              const style = getComputedStyle(element);
              const luminance = (color) => {
                const components = color.match(/\d+/g).slice(0, 3).map((value) => Number(value) / 255);
                const [r, g, b] = components.map((value) =>
                  value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4,
                );
                return 0.2126 * r + 0.7152 * g + 0.0722 * b;
              };
              const values = [luminance(style.color), luminance(style.backgroundColor)];
              return (Math.max(...values) + 0.05) / (Math.min(...values) + 0.05);
            });
            assert.ok(contrast >= 4.5, `Model Configure button contrast is ${contrast.toFixed(2)}:1`);
            await configure.focus();
            await configure.press("Enter");
            await page.waitForURL(/\/login\?next=/);
            assert.match(new URL(page.url()).searchParams.get("next"), /^\/deploy\?model=.+&offer=.+&count=/);
            exactModelLinkChecked = true;
          }
        }
      }
      await context.close();
    }
  }
} finally {
  await browser.close();
  await writeFile(`${output}/public-browser.json`, JSON.stringify(records, null, 2) + "\n");
}
const failures = records.filter(({ viewport, scrollWidth, errors, errorState }) =>
  scrollWidth > viewport + 1 || errors.length || errorState,
);
console.log(JSON.stringify({ cases: records.length, exactModelLinkChecked, failures }));
if (failures.length) process.exitCode = 1;
