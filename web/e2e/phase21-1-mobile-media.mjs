import assert from "node:assert/strict";
import { readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, devices, webkit } from "@playwright/test";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const evidence = resolve(repo, "docs/evidence/phase21-1");
const video = readFileSync(resolve(evidence, "vertical-60s.mp4"));
const server = createServer((request, response) => {
  if (request.url === "/") {
    response.writeHead(200, { "Content-Type": "text/html" });
    return response.end('<!doctype html><meta name="viewport" content="width=device-width"><video style="width:100%" controls playsinline muted src="/video.mp4"></video><a href="/download.mp4" download>Download MP4</a>');
  }
  if (!["/video.mp4", "/download.mp4"].includes(request.url)) return response.writeHead(404).end();
  const range = /^bytes=(\d+)-(\d*)$/.exec(request.headers.range ?? "");
  const start = range ? Number(range[1]) : 0;
  const end = range?.[2] ? Math.min(Number(range[2]), video.length - 1) : video.length - 1;
  response.writeHead(range ? 206 : 200, {
    "Content-Type": "video/mp4", "Content-Length": end - start + 1, "Accept-Ranges": "bytes",
    ...(range ? { "Content-Range": `bytes ${start}-${end}/${video.length}` } : {}),
    ...(request.url === "/download.mp4" ? { "Content-Disposition": 'attachment; filename="vertical-60s.mp4"' } : {}),
  });
  response.end(request.method === "HEAD" ? undefined : video.subarray(start, end + 1));
});
await new Promise((done) => server.listen(0, "127.0.0.1", done));
const results = [];
try {
  for (const [label, engine, viewport, launch] of [
    ["Pixel 7 Chromium", chromium, devices["Pixel 7"], { channel: "chrome" }],
    ["iPhone 13 WebKit", webkit, devices["iPhone 13"], {}],
  ]) {
    const browser = await engine.launch(launch);
    try {
      const context = await browser.newContext(viewport);
      const page = await context.newPage();
      await page.goto(`http://127.0.0.1:${server.address().port}/`);
      await page.waitForFunction(() => document.querySelector("video")?.duration > 60);
      const player = page.locator("video");
      await player.evaluate(async (element) => { element.currentTime = 59; await element.play(); });
      await page.waitForFunction(() => document.querySelector("video")?.currentTime > 59.15);
      const duration = await player.evaluate((element) => element.duration);
      const download = page.waitForEvent("download");
      await page.getByRole("link", { name: "Download MP4" }).click();
      assert.equal((await download).suggestedFilename(), "vertical-60s.mp4");
      results.push({ label, browser_version: browser.version(), duration, sought_to_end: true, download_verified: true });
    } finally {
      await browser.close();
    }
  }
  writeFileSync(resolve(evidence, "long-video-mobile.json"), JSON.stringify({
    results, physical_mobile_devices: false, asset: "vertical-60s.mp4",
  }, null, 2) + "\n");
} finally {
  server.close();
}
