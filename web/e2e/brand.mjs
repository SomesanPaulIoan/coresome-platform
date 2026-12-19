import assert from "node:assert/strict";
import { chromium } from "@playwright/test";

// Read-only browser checks. Run against a Vite preview or the published site.
const origin = new URL(process.env.CORESOME_E2E_URL ?? "http://127.0.0.1:4173");
const browser = await chromium.launch({
  executablePath: process.env.CORESOME_CHROME ?? "/usr/bin/google-chrome"
});

try {
  const page = await browser.newPage();
  const widths = [320, 365, 366, 390, 768, 820, 821, 1024, 1280, 1440, 1920];
  const failures = [];
  page.on("pageerror", error => failures.push(error.name));

  for (const route of ["/", "/gpus", "/login", "/register"]) {
    await page.goto(new URL(route, origin).href);
    const logo = page.getByRole("link", { name: "Coresome.ai home" }).first();
    await logo.waitFor();
    await page.evaluate(() => document.fonts.ready);
    for (const theme of ["dark", "light"]) {
      if (await page.locator("html").getAttribute("data-theme") !== theme) {
        await page.getByRole("button", { name: `Use ${theme} mode` }).click();
      }
      for (const width of widths) {
        await page.setViewportSize({ width, height: 844 });
        const state = await logo.evaluate(async link => {
          const root = document.documentElement;
          const el = link.querySelector(".brand-art");
          const src = getComputedStyle(el).backgroundImage.match(/url\("([^"]+)"\)/)[1];
          const image = new Image();
          image.src = src;
          await image.decode();
          const row = link.closest(".header-inner");
          return {
            file: new URL(src).pathname.split("/").pop(),
            theme: root.dataset.theme,
            toolbar: document.querySelector('meta[name="theme-color"]').content,
            canvas: getComputedStyle(root).getPropertyValue("--bg").trim(),
            overflow: root.scrollWidth > innerWidth || Boolean(row && row.scrollWidth > row.clientWidth)
          };
        });
        const auth = route === "/login" || route === "/register";
        const expected = auth && theme === "light" ? "stacked"
          : !auth && width <= 365 ? (theme === "light" ? "symbol" : "symbol-dark")
          : "on-" + theme;
        const label = `${route} ${theme} ${width}px`;
        assert.equal(state.theme, theme, label);
        assert.equal(state.toolbar, state.canvas, label);
        assert.equal(state.overflow, false, label);
        assert.match(state.file, new RegExp(`^${expected}(-[\\w-]{8})?\\.webp$`), label);
      }
    }
  }

  for (const [rel, size] of [["icon", 64], ["apple-touch-icon", 180]]) {
    const dimensions = await page.locator(`link[rel="${rel}"]`).evaluate(async link => {
      const image = new Image();
      image.src = link.href;
      await image.decode();
      return [image.naturalWidth, image.naturalHeight];
    });
    assert.deepEqual(dimensions, [size, size]);
  }
  assert.deepEqual(failures, []);
  console.log("Brand variants, theme switching and browser icons passed");
} finally {
  await browser.close();
}
