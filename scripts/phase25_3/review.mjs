// Isolated UI review on captured controller data. No credentials, writes, or remote navigation.
import { createRequire } from "node:module";
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { resolve } from "node:path";
import { createHash } from "node:crypto";
import assert from "node:assert/strict";
const web = resolve("web");
const require = createRequire(web + "/package.json");
const { chromium, firefox, webkit } = require("playwright");
const { build } = require("esbuild");
const [source, out] = process.argv.slice(2);
mkdirSync(out, { recursive: true });
const data = JSON.parse(readFileSync(source));
for (const board of data.boards) {
  board.uuid = "GPU-" + createHash("sha256").update(board.uuid).digest("hex").slice(0, 12);
  delete board.instance_id;
}
const artifacts = await build({
  stdin: {
    contents: `
  import React from 'react';
  import {createRoot} from 'react-dom/client';
  import './styles.css'; import './tokens.css'; import './product.css';
  import {ThermalPanel} from './ThermalPanel';
  createRoot(document.querySelector("main")).render(<ThermalPanel/>);
  `,
    loader: "tsx",
    resolveDir: web + "/src",
  },
  bundle: true,
  write: false,
  outdir: "review",
  minify: true,
  define: { "process.env.NODE_ENV": '"production"' },
  loader: { ".woff2": "dataurl", ".svg": "dataurl", ".png": "dataurl" },
});
const content = (ext) => artifacts.outputFiles.find((f) => f.path.endsWith(ext)).text;
const result = [];
for (const [name, engine] of Object.entries({ chromium, firefox, webkit })) {
  const browser = await engine.launch({ headless: true });
  try {
    for (const [width, height, theme] of [
      [1440, 1000, "dark"],
      [1280, 900, "light"],
      [390, 844, "dark"],
    ]) {
      const page = await browser.newPage({ viewport: { width, height } });
      const errors = [];
      page.on("pageerror", (error) => errors.push(String(error)));
      await page.route("**/*", (route) => {
        const req = route.request(),
          u = new URL(req.url());
        if (u.host === "thermal.invalid" && req.method() === "GET") {
          if (u.pathname === "/api/v1/admin/thermal") return route.fulfill({ json: data });
          if (u.pathname === "/")
            return route.fulfill({
              contentType: "text/html",
              body: `<!doctype html><html data-theme="${theme}"><meta name="viewport" content="width=device-width, initial-scale=1"><meta charset="utf-8"><title>Operations · Local review</title><body style="padding:${width > 800 ? 24 : 8}px"><main class="admin-grid" style="max-width:1370px;margin:auto"></main></body></html>`,
            });
        }
        return route.abort();
      });
      await page.goto("https://thermal.invalid/");
      await page.addStyleTag({ content: content(".css") });
      await page.addScriptTag({ content: content(".js") });
      await page.waitForSelector(".thermal-list tbody tr", { timeout: 5000 });
      assert.equal(await page.locator("tbody tr").count(), data.boards.length);
      await page.getByLabel("Filter by rig").selectOption("rig2");
      assert.equal(
        await page.locator("tbody tr").count(),
        data.boards.filter((b) => b.host_id === "rig2").length,
      );
      await page.getByRole("button", { name: /ec074a8c/ }).click();
      assert.match(await page.locator(".thermal-heading code").textContent(), /ec074a8c/);
      await page.locator(".thermal-events summary").click();
      assert.equal(await page.locator("figure svg").count(), 2);
      await page.evaluate(() => document.fonts.ready);
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
      assert.ok(!overflow);
      if (name === "chromium")
        await page.screenshot({ path: out + "/thermal-" + width + ".png", fullPage: true });
      await page.locator(".thermal-settings summary").focus();
      await page.keyboard.press("Enter");
      await page.locator("input[name=target]").fill("80");
      assert.equal(await page.locator("form").evaluate((f) => f.checkValidity()), false);
      await page.getByLabel("Search model or UUID").fill("ec074a8c");
      assert.equal(await page.locator("tbody tr").count(), 1);
      assert.deepEqual(errors, []);
      result.push({
        engine: name,
        version: browser.version(),
        width,
        height,
        theme,
        rigFilter: true,
        uuidSearch: true,
        chartCount: 2,
        overflow,
        events: true,
        keyboard: true,
        localSnapshot: true,
      });
      await page.close();
    }
  } finally {
    await browser.close();
  }
}
writeFileSync(out + "/browser.json", JSON.stringify(result, null, 2) + "\n");
