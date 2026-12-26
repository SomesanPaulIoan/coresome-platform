import assert from "node:assert/strict";
import { writeFile } from "node:fs/promises";
import { chromium } from "@playwright/test";

const [base, axePath, output] = process.argv.slice(2);
assert(base && axePath && output, "Usage: node e2e/phase20-accessibility.mjs BASE_URL AXE_JS OUTPUT_JSON");
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  args: ["--no-sandbox", "--no-proxy-server"],
});
const routes = [
  "/", "/gpus", "/pricing", "/apps", "/docs/model-catalog", "/docs/compute-benchmarks",
  "/docs", "/status", "/register", "/login", "/forgot-password", "/legal-center", "/privacy", "/contact",
];
const results = [];
try {
  for (const width of [390, 1440]) {
    for (const theme of ["light", "dark"]) {
      const context = await browser.newContext({ viewport: { width, height: 900 } });
      await context.addInitScript((value) => localStorage.setItem("coresome-theme-preference", value), theme);
      await context.addInitScript({ path: axePath });
      const page = await context.newPage();
      for (const route of routes) {
        const response = await page.goto(new URL(route, base).href);
        assert.equal(response.status(), 200);
        await page.locator("main h1").first().waitFor();
        await page.locator("main").evaluate((main) => document.fonts.ready.then(() => main.isConnected));
        if (route === "/docs/model-catalog") await page.locator(".docs-model-card").first().waitFor();
        if (route === "/apps") await page.locator(".app-card").first().waitFor();
        const audit = await page.evaluate(async () => {
          const result = await window.axe.run({
            runOnly: { type: "tag", values: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"] },
          });
          return {
            axe_version: result.testEngine.version,
            passed_rules: result.passes.length,
            violations: result.violations.map(({ id, impact, nodes }) => ({
              id, impact, selectors: nodes.map(({ target }) => target),
            })),
          };
        });
        results.push({ route, width, theme, ...audit });
      }
      await context.close();
    }
  }
} finally {
  await browser.close();
  await writeFile(output, JSON.stringify(results, null, 2) + "\n");
}
console.log(JSON.stringify({
  cases: results.length,
  cases_with_findings: results.filter(({ violations }) => violations.length > 0).length,
  finding_types: [...new Set(results.flatMap(({ violations }) => violations.map(({ id }) => id)))],
}));
