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
  const other = await guest.newPage();
  await other.goto(new URL("/pricing", base).href);
  await waitForTheme(other, "light");
  await other.evaluate(() => {
    const write = Storage.prototype.setItem;
    window.themeWrites = [];
    Storage.prototype.setItem = function (key, value) {
      if (key.startsWith("coresome-theme")) window.themeWrites.push([key, value]);
      return write.call(this, key, value);
    };
  });
  const lightHeader = await other.locator(".site-header").evaluate(el => getComputedStyle(el).backgroundColor);
  await toggle(page, "dark");
  await waitForTheme(other, "dark");
  assert.deepEqual(await other.evaluate(() => window.themeWrites), [], "receiving tab wrote back to storage");
  assert.notEqual(await other.locator(".site-header").evaluate(el => getComputedStyle(el).backgroundColor), lightHeader);
  await toggle(other, "light");
  await waitForTheme(page, "light");
  await page.reload();
  await waitForTheme(page, "light");
  await toggle(page, "dark");
  await waitForTheme(other, "dark");
  results.two_way_tab_sync_without_writes = true;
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

    // A slow session in another tab must not undo the newer choice or save it again.
    const loading = await signed.newPage();
    let finishSession;
    const delayed = new Promise(resolve => { finishSession = resolve; });
    await loading.route("**/api/v1/auth/session", async route => {
      await delayed;
      await route.fulfill({ json: {
        authenticated: true,
        user: { id: "theme-fixture", theme_preference: "light", display_name: "Theme test" },
      } });
    });
    const sessionStarted = loading.waitForRequest("**/api/v1/auth/session");
    await loading.goto(base);
    await sessionStarted;
    await waitForTheme(loading, "light");
    const savedDark = docs.waitForResponse("**/api/v1/account/preferences");
    await toggle(docs, "dark");
    await savedDark;
    await waitForTheme(loading, "dark");
    finishSession();
    await loading.locator(".header-actions a[href='/dashboard']").waitFor();
    assert.equal(await theme(loading), "dark");
    assert.equal(await theme(docs), "dark");
    assert.deepEqual(writes, ["light", "dark", "light", "dark"]);
    results.delayed_session_in_second_tab = true;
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
    await restricted.close();

    const readOnly = await browser.newContext();
    await readOnly.addInitScript(() => {
      localStorage.setItem("coresome-theme-preference", "dark");
      Storage.prototype.setItem = () => { throw new DOMException("Storage full", "QuotaExceededError"); };
    });
    const readOnlyPage = await readOnly.newPage();
    await readOnlyPage.goto(base);
    await toggle(readOnlyPage, "light");
    await waitForTheme(readOnlyPage, "light");
    await toggle(readOnlyPage, "dark");
    await waitForTheme(readOnlyPage, "dark");
    results.storage_read_only = true;
    await readOnly.close();
  }
  console.log(JSON.stringify(results));
} finally {
  await browser.close();
}
