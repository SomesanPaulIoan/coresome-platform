// PHASE241=1 MARKET=1 ONLY='^(models|compare|review)$' node web/e2e/phase24-visual.mjs market
// The harness changes only local capacity and expiry responses. Never submits a deployment.
import { expect } from "@playwright/test";

export async function checkMarket(page, name, videos, {model, occupy, expire}) {
  if (name === "models") {
    const preview = page.getByRole("button", {name: "Preview muted sample"}).first();
    await preview.hover();
    await page.waitForTimeout(500);
    expect(videos).toEqual([]); // Reduced motion suppresses hover playback.
    await preview.press("Enter");
    await expect.poll(() => videos.length).toBeGreaterThan(0);
    await expect(page.locator("video:visible").first()).toHaveJSProperty("muted", true);
    expect(new Set(videos).size).toBe(1);
    await page.getByRole("button", {name: "Pause sample"}).press("Enter");
    const search = page.getByRole("searchbox");
    await search.fill("unknown model");
    await expect(page.getByText(/No matches/)).toBeVisible();
    await search.fill("Wan");
    await expect(preview).toBeVisible();
  }
  if (name === "compare") {
    const rows = page.locator(".compare-row");
    await expect(rows).toHaveCount(model.configurations.length);
    const matching = model.configurations.filter(c => c.performance_comparison?.rate > 0);
    for (const item of matching) {
      const row = rows.filter({has:page.locator('input[value="' + item.id + '"]')});
      const peers = matching.filter(c => JSON.stringify(c.performance_comparison.workload) === JSON.stringify(item.performance_comparison.workload));
      const cost = c => c.hourly_usd / c.performance_comparison.rate;
      if (peers.some(c=>cost(c)>cost(item)) && peers.every(c=>cost(c)>=cost(item))) await expect(row).toContainText("Lowest cost/job");
      if (peers.some(c=>c.performance_comparison.rate<item.performance_comparison.rate) &&
        peers.every(c=>c.performance_comparison.rate<=item.performance_comparison.rate)) await expect(row).toContainText("Fastest measured");
      await expect(row).toContainText(item.hourly_usd.toFixed(2)+"/hr");
    }
    const selected = await page.locator("input:checked").inputValue();
    const next = page.getByRole("link",{name:/Continue to deployment/});
    await expect(next).toBeVisible();
    occupy(selected);
    await page.evaluate(() => document.dispatchEvent(new Event("visibilitychange")));
    await expect(page.getByText(/selection is no longer available/)).toBeVisible();
    await expect(next).toHaveCount(0);
    if (model.configurations.filter(c=>c.available).length>1) {
      await page.locator(".compare-row[data-live=true]").first().click();
      await expect(next).toBeVisible();
      expect(new URL(await next.getAttribute("href"),page.url()).searchParams.get("selection")).not.toBe(selected);
    }
    occupy("");
    expire(true);
  }
  if (name === "review") {
    const launch = page.getByRole("button",{name:/Launch application · \$[\d.]+\/hr/});
    await expect(launch).toBeDisabled();
    await expect(page.getByText("Quote expired")).toBeVisible();
    await expect(page.getByText(/Estimated runtime/)).toBeVisible();
    expire(false);
    await page.getByRole("button",{name:"Try again"}).click();
    await expect(launch).toBeEnabled();
    await expect(page.getByLabel("Instance name")).toHaveValue("wan-video-5");
  }
  console.log(name, "passed");
}
