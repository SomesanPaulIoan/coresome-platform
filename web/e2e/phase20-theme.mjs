import assert from "node:assert/strict";
import { chromium } from "@playwright/test";

const base = process.argv[2];
assert(base, "Usage: node e2e/phase20-theme.mjs BASE_URL [guest]");
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome",
  args: ["--no-sandbox", "--no-proxy-server"],
});
const theme = page => page.locator("html").getAttribute("data-theme");
const toggle = (page, next) => page.getByRole("button", { name: `Switch to ${next} mode` }).press("Enter");
const waitForTheme = (page, value) => page.locator(`html[data-theme="${value}"]`).waitFor();
const results = {};

try {
  const guest = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const page = await guest.newPage();
  await page.goto(base);
  await toggle(page, "light");
  await waitForTheme(page, "light");
  await page.reload();
  await waitForTheme(page, "light");
  await toggle(page, "dark");
  await waitForTheme(page, "dark");
  results.guest_keyboard_and_reload = true;
  await page.goto(new URL("/docs", base).href);
  await waitForTheme(page, "dark");
  await toggle(page, "light");
  await page.goto(new URL("/", base).href);
  await waitForTheme(page, "light");
  results.guest_route_persistence = true;
  await guest.close();
  if (process.argv[3] !== "guest") {
    const signed = await browser.newContext({ viewport: { width: 1440, height: 900 } });
    let serverTheme = "dark";
    let releaseSession;
    const pending = new Promise(resolve => { releaseSession = resolve; });
    const writes = [];
    await signed.route("**/api/v1/auth/session", async route => {
      await pending;
      await route.fulfill({ json: {
        authenticated: true,
        user: { id: "theme-fixture", theme_preference: serverTheme, display_name: "Theme test" },
      } });
    });
    await signed.route("**/api/v1/account/preferences", async route => {
      assert.equal(route.request().method(), "PUT");
      serverTheme = route.request().postDataJSON().theme;
      writes.push(serverTheme);
      await route.fulfill({ json: { theme_preference: serverTheme } });
    });
    const docs = await signed.newPage();
    await docs.goto(new URL("/docs", base).href);
    await toggle(docs, "light");
    await waitForTheme(docs, "light");
    const saved = docs.waitForResponse(response => response.url().endsWith("/account/preferences"));
    releaseSession();
    await saved;
    assert.equal(await theme(docs), "light");
    await docs.reload();
    await waitForTheme(docs, "light");
    const savedAgain = docs.waitForResponse(async response => {
      if (!response.url().endsWith("/account/preferences")) return false;
      return (await response.json()).theme_preference === "light";
    });
    await toggle(docs, "dark");
    await toggle(docs, "light");
    await docs.waitForFunction(() => document.documentElement.dataset.theme === "light");
    await savedAgain;
    assert.deepEqual(writes, ["light", "dark", "light"]);
    results.authenticated_docs_writes_in_order = true;
    await signed.close();

    const restricted = await browser.newContext();
    await restricted.addInitScript(() => {
      Storage.prototype.getItem = Storage.prototype.setItem = () => { throw new DOMException("Storage blocked", "SecurityError"); };
    });
    const restrictedPage = await restricted.newPage();
    await restrictedPage.goto(base);
    await toggle(restrictedPage, "light");
    await waitForTheme(restrictedPage, "light");
    await toggle(restrictedPage, "dark");
    await waitForTheme(restrictedPage, "dark");
    results.storage_blocked = true;
  }
  console.log(JSON.stringify(results));
} finally {
  await browser.close();
}
