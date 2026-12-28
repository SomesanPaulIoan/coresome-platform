import assert from "node:assert/strict";
import { createServer } from "node:http";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, devices, expect } from "@playwright/test";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const root = resolve(repo, "gateway/static");
const evidence = resolve(repo, "docs/evidence/phase23/training-blackwell-lora.json");
const measured = JSON.parse(readFileSync(evidence)).workload.resumed_run;
const scope = "/workspace/33333333333333333333333333333333";
const output = process.env.CORESOME_TRAINING_TEST_OUTPUT || "/tmp/coresome-phase23-training-browser";
mkdirSync(output, { recursive: true });

let run, resumes = 0;
const server = createServer(async (req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  if (!url.pathname.startsWith(scope + "/")) { res.writeHead(404).end(); return; }
  const path = url.pathname.slice(scope.length + 1);
  if (path === "" || /^[a-z-]+[.]js$/.test(path) || /^brand\/[a-z.-]+[.]svg$/.test(path)) {
    const type = path === "" ? "text/html" : path.endsWith(".js") ? "application/javascript" : "image/svg+xml";
    res.writeHead(200, { "Content-Type": type }).end(readFileSync(resolve(root, path || "application.html")));
    return;
  }
  const send = (payload, status = 200) => res.writeHead(status, { "Content-Type": "application/json" }).end(JSON.stringify(payload));
  const input = [];
  for await (const chunk of req) input.push(chunk);
  const raw = Buffer.concat(input);
  const body = req.headers["content-type"]?.includes("json") && raw.length ? JSON.parse(raw) : {};
  if (path === "proxy/api/meta") return send({ name: "Training Studio", kind: "training", upstream_healthy: true,
    models: [], workflows: ["lora"], storage: { total_bytes: 128e9, used_bytes: 2e9, free_bytes: 126e9 } });
  if (path === "files/uploads/init") return send({ offset: 0, max_chunk_bytes: 4194304 });
  if (path.startsWith("files/uploads/") && req.method === "PUT") {
    const name = url.searchParams.get("name");
    return send({ offset: raw.length, finalized: true, entry: { name, path: "/Training/input/" + name } });
  }
  if (path === "proxy/api/training/dataset") {
    assert.equal(body.file, "instructions.jsonl");
    return send({ training_rows: 19, validation_rows: 5, duplicates: 1, invalid: 0,
      preview: [[{ role: "user", content: "<img src=sample.png>" },
        { role: "assistant", content: "Authorized synthetic example." }]] });
  }
  if (path === "proxy/api/training/runs" && req.method === "POST") {
    run = { id: body.id, state: "running", model: "Qwen3 0.6B", method: "LoRA", created_at: Date.now() / 1000,
      progress: { step: 3, planned_steps: body.steps, metrics: { loss: measured.loss_samples[2], learning_rate: 0.0002 } } };
    return send(run, 202);
  }
  if (path === "proxy/api/training/runs") return send({ runs: run ? [run] : [] });
  const runPath = "proxy/api/training/runs/" + run?.id;
  if (path === runPath + "/stop") {
    run.state = "interrupted";
    run.result = { ...measured, checkpoint_bytes: { "checkpoint-3": 72400445 } };
    return send(run, 202);
  }
  if (path === runPath + "/resume") {
    resumes++;
    assert.equal(body.steps, 12);
    run.state = "completed";
    run.progress = { step: 12, planned_steps: 12, metrics: { loss: measured.loss_samples.at(-1) } };
    run.result = measured;
    run.artifacts = [{ name: "adapter_config.json", bytes: 257 }];
    return send(run, 202);
  }
  if (path === runPath) return send(run);
  return send({ error: "Fixture route not found" }, 404);
});

await new Promise((done) => server.listen(0, "127.0.0.1", done));
const browser = await chromium.launch({ channel: "chrome", args: ["--no-sandbox", "--disable-gpu"] });
const base = "http://127.0.0.1:" + server.address().port + scope + "/";
try {
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const errors = [];
  page.on("pageerror", (error) => errors.push(error.message));
  await page.goto(base);
  await expect(page.getByRole("heading", { name: "Train a model adapter" })).toBeVisible();
  await page.getByLabel("Dataset", { exact: true }).setInputFiles({
    name: "instructions.jsonl", mimeType: "application/jsonl",
    buffer: Buffer.from('{"instruction":"Use one sentence.","output":"This is a test."}\n'),
  });
  await page.getByRole("button", { name: "Validate dataset" }).click();
  await expect(page.getByText("19 training · 5 validation · 1 duplicates · 0 invalid")).toBeVisible();
  await expect(page.locator("#result-panel img")).toHaveCount(0);
  await page.getByRole("button", { name: "Start LoRA training" }).click();
  await expect(page.getByText("Step 3 of 12")).toBeVisible();
  await page.screenshot({ path: resolve(output, "training-studio-desktop.png") });
  await page.getByRole("button", { name: "Checkpoint and stop" }).click();
  await expect(page.getByText("Qwen3 0.6B · LoRA · interrupted")).toBeVisible();
  await page.getByRole("button", { name: "Resume from checkpoint" }).click();
  await expect(page.getByText("Step 12 of 12")).toBeVisible();
  await expect(page.getByRole("link", { name: /Download adapter_config.json/ })).toBeVisible();
  await page.getByRole("button", { name: "Resume from checkpoint" }).click();
  await expect(page.locator("#training-steps")).toBeFocused();
  assert.equal(resumes, 1, "A completed checkpoint cannot replay the same step budget");
  await page.getByText("Base and adapter comparison").click();
  await expect(page.getByText(measured.inference_text.trim(), { exact: true })).toBeVisible();
  const checks = [];
  if (process.env.CORESOME_AXE_PATH) await page.addScriptTag({ path: process.env.CORESOME_AXE_PATH });
  for (const [width, height] of [[1440, 1000], [1140, 850], [820, 900], [390, 844]]) {
    await page.setViewportSize({ width, height });
    for (const theme of ["light", "dark"]) {
      await page.evaluate((value) => document.documentElement.dataset.theme = value, theme);
      assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      if (process.env.CORESOME_AXE_PATH) {
        const violations = await page.evaluate(async () => (await window.axe.run({ include: [["#training-form"], ["#result-panel"]] }))
          .violations.map(({ id, impact, nodes }) => ({ id, impact,
            targets: nodes.map(({target, failureSummary}) => ({ target, failureSummary })) })));
        checks.push({ width, theme, violations });
      }
    }
  }
  const violations = checks.flatMap((check) => check.violations);
  assert.deepEqual(violations, [], JSON.stringify(checks.filter((check) => check.violations.length)));
  const mobile = await browser.newContext(devices["Pixel 7"]);
  const phone = await mobile.newPage();
  await phone.goto(base);
  await expect(phone.getByText("Step 12 of 12")).toBeVisible();
  assert(await phone.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  await phone.screenshot({ path: resolve(output, "training-studio-mobile.png"), fullPage: true });
  assert.deepEqual(errors, []);
  writeFileSync(resolve(output, "training-browser.json"), JSON.stringify({
    uses_browser_fixture: true, metrics_source: "Measured single-GPU LoRA canary on physical RTX 5080",
    browser: browser.version(), tests: ["dataset upload and validation", "render data as text", "training progress",
      "checkpoint and stop", "resume", "artifact download link", "base/adapter comparison", "mobile layout"],
    physical_device_tested: false, accessibility_checks: checks, accessibility_violations: violations,
  }, null, 2) + "\n");
} finally {
  await browser.close();
  server.close();
}
