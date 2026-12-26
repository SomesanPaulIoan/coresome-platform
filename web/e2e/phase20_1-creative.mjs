import assert from "node:assert/strict";
import { mkdir, writeFile } from "node:fs/promises";
import { chromium } from "@playwright/test";

const [base, output] = process.argv.slice(2);
assert(base && output, "Usage: node e2e/phase20_1-creative.mjs BASE_URL OUTPUT_DIR");
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  args: ["--no-sandbox", "--no-proxy-server"],
});
const cases = [
  { width: 390, theme: "dark", label: "FLUX.2 Klein 4B FP8", gpu: "5080", price: "$0.27", file: "flux" },
  { width: 1440, theme: "light", label: "Wan 2.2 TI2V 5B", gpu: "4090", price: "$0.35", file: "wan" },
];
const results = [];
await mkdir(output + "/screenshots", { recursive: true });

try {
  for (const { width, theme, label, gpu, price, file } of cases) {
    const context = await browser.newContext({ viewport: { width, height: 900 }, colorScheme: theme });
    await context.addInitScript((value) => localStorage.setItem("coresome-theme-preference", value), theme);
    const page = await context.newPage();
    await page.goto(new URL("/docs/model-catalog", base).href);
    const card = page.locator(".docs-model-card").filter({
      has: page.getByRole("heading", { name: label, exact: true }),
    });
    await card.waitFor();
    await page.getByRole("searchbox", { name: "Search qualified models" }).fill(label);
    await card.getByText("Ready to deploy", { exact: true }).waitFor();
    await card.getByText("Tested configurations (1)").click();
    const configure = card.getByRole("link", { name: /^Choose/ });
    const target = new URL(await configure.getAttribute("href"), base);
    assert.equal(target.searchParams.get("count"), "1");
    assert.ok(target.searchParams.get("offer"));
    assert.ok(target.searchParams.get("configuration"));
    assert.match(await configure.getAttribute("aria-label"), new RegExp(gpu));
    assert.ok((await card.innerText()).includes(price));
    assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
    await card.evaluate((element) => element.scrollIntoView({ block: "center" }));
    await page.evaluate(() => document.fonts.ready);
    await card.screenshot({ path: output + "/screenshots/" + file + "-live-card.png" });
    results.push({ model: label, exact_configuration_handoff: true, gpu, price, width, theme });
    await context.close();
  }
} finally {
  await browser.close();
  await writeFile(output + "/creative-public-browser.json", JSON.stringify(results, null, 2) + "\n");
}
