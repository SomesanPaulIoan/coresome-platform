import assert from "node:assert/strict";
import { mkdir } from "node:fs/promises";
import { chromium } from "@playwright/test";

const [base, output] = process.argv.slice(2);
assert(base && output, "Usage: node e2e/phase20-product.mjs BASE_URL OUTPUT_DIR");
await mkdir(output, { recursive: true });
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  args: ["--no-sandbox", "--no-proxy-server"],
});
const benchmarkChecks = [];
const open = (pathname) => new URL(pathname, base).href;
try {
  for (const width of [375, 390, 768, 1024, 1440, 1920]) {
    for (const theme of ["dark", "light"]) {
      const context = await browser.newContext({ viewport: { width, height: 900 } });
      await context.addInitScript((value) => localStorage.setItem("coresome-theme-preference", value), theme);
      const page = await context.newPage();
      const errors = [];
      page.on("pageerror", (error) => errors.push(error.name));
      const response = await page.goto(open("/docs/compute-benchmarks"));
      assert.equal(response.status(), 200);
      await page.getByRole("heading", { name: "Coresome Compute Benchmarks", level: 1 }).waitFor();
      assert.equal(await page.locator("html").getAttribute("data-theme"), theme);
      const table = page.locator("main .docs-table-wrap").first();
      assert.ok(await table.getByRole("table").isVisible());
      if (width >= 1440) {
        assert.ok(await table.evaluate((element) => element.scrollWidth <= element.clientWidth + 1));
      }
      const samples = page.locator("main img[src^='/docs/benchmarks/']");
      assert.equal(await samples.count(), 2);
      for (const sample of await samples.all()) {
        await sample.scrollIntoViewIfNeeded();
        await sample.evaluate((image) => image.decode());
        assert.ok((await sample.getAttribute("alt")).length > 20);
      }
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= document.documentElement.clientWidth + 1));
      assert.deepEqual(errors, []);
      if ((width === 390 && theme === "dark") || (width === 1440 && theme === "light")) {
        await page.evaluate(() => window.scrollTo(0, 0));
        await page.screenshot({ path: `${output}/benchmarks-${width}-${theme}.png`, animations: "disabled" });
      }
      benchmarkChecks.push({ width, theme });
      await context.close();
    }
  }

  let feedback = null;
  if (new URL(base).hostname === "127.0.0.1") {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const user = { id: "feedback-fixture", theme_preference: "dark", display_name: "Beta Tester", role: "customer",
      status: "APPROVED", email_verified: true, can_deploy: true };
    await context.route("**/api/v1/auth/session", (route) => route.fulfill({ json: { authenticated: true, user } }));
    await context.route("**/api/v1/account/notifications", (route) => route.fulfill({ json: { items: [], unread_count: 0 } }));
    await context.route("**/api/v1/dashboard", (route) => route.fulfill({ json: {
      recent_instances: [], notifications: [], recent_activity: [],
    } }));
    const note = "I found the revised deployment controls easy to use.";
    let submitted = null;
    await context.route("**/api/v1/support/tickets**", (route) => {
      if (route.request().method() === "POST") {
        submitted = route.request().postDataJSON();
        return route.fulfill({ status: 201, json: { id: "feedback-fixture" } });
      }
      return route.fulfill({ json: { tickets: [], total: 0, has_more: false, categories: {}, statuses: {} } });
    });
    const page = await context.newPage();
    await page.goto(open("/dashboard"));
    await page.getByRole("link", { name: "Beta feedback" }).press("Enter");
    const dialog = page.getByRole("dialog", { name: "Share Founding Beta feedback" });
    const field = dialog.getByRole("textbox", { name: "Feedback" });
    await field.waitFor();
    await page.waitForFunction(() => document.activeElement?.id === "support-description");
    assert.equal(await dialog.getByRole("combobox").count(), 0);
    await page.keyboard.press("Escape");
    await dialog.waitFor({ state: "hidden" });
    assert.equal(new URL(page.url()).search, "");
    await page.goto(open("/dashboard/support?feedback=dashboard"));
    await field.fill(note);
    await page.screenshot({ path: `${output}/beta-feedback-390-dark.png`, animations: "disabled" });
    await dialog.getByRole("button", { name: "Send feedback" }).press("Enter");
    await page.waitForURL(/\/dashboard\/support\/feedback-fixture$/);
    assert.deepEqual(submitted, { feedback_context: "dashboard", description: note });
    feedback = true;
    await context.close();
  }
  console.log(JSON.stringify({ benchmarkChecks, feedbackFixturePassed: feedback }));
} finally {
  await browser.close();
}
