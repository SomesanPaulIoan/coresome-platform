import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { randomUUID } from "node:crypto";
import { chromium, devices, expect, webkit } from "@playwright/test";

const repo = fileURLToPath(new URL("../../", import.meta.url));
const root = resolve(repo, "gateway/static");
const evidence = resolve(repo, "docs/evidence/phase21");
const scope = "/workspace/11111111111111111111111111111111";
const output = process.env.CORESOME_CREATOR_TEST_OUTPUT ?? resolve(repo, "docs/evidence/phase21-1");
mkdirSync(output, { recursive: true });
const finalVideo = readFileSync(resolve(evidence, "connected.mp4"));
const clipVideo = readFileSync(resolve(evidence, "vertical.mp4"));
const fixtureImage = readFileSync(resolve(evidence, "continuity.jpg"));
const caps = JSON.parse(execFileSync("python3", ["-c", "import json;from coresome.creator_capabilities import WAN,capability;print(json.dumps(capability(WAN,studio=True)))"], { cwd: repo }));
const localStoryboard = process.env.CORESOME_CREATOR_LOCAL_STORYBOARD === "1";
const chromiumOnly = process.env.CORESOME_CREATOR_CHROMIUM_ONLY === "1";
caps.local_storyboard = localStoryboard;
const premiumCaps = JSON.parse(execFileSync("python3", ["-c", "import json;from coresome.creator_capabilities import A14B,capability;print(json.dumps(capability(A14B,studio=True)))"], { cwd: repo }));
const premiumVideo = readFileSync(resolve(repo, "docs/evidence/phase21-2/wan-a14b-managed.mp4"));
const i2vCaps = JSON.parse(execFileSync("python3", ["-c", "import json;from coresome.creator_wan_i2v import MODEL;from coresome.creator_capabilities import capability;print(json.dumps(capability(MODEL,studio=True)))"], { cwd: repo }));
const i2vVideo = readFileSync(resolve(repo, "docs/evidence/phase21-2/wan-i2v-managed-vertical.mp4"));
let premiumMode = false;
let imageToVideoMode = false;
let proMode = false;
let parityProfile;
const parityProfiles = JSON.parse(execFileSync("python3", ["-c", `
import json
from coresome.creator_capabilities import VIDEO_SCOPES, studio_controls
from coresome.creator_narration import VOICE_PRESETS
voices = [{"id": name, "language": details[0], "name": details[1], "notice": "Voice license"}
          for name, details in VOICE_PRESETS.items()]
print(json.dumps([{"renderer": scope.renderer, "gpus": scope.count, "gpu": scope.gpu,
                   "controls": studio_controls(scope.renderer, storyboard=True, voices=voices)}
                  for scope in VIDEO_SCOPES]))
`], { cwd: repo }));
const previewVoices = [];
const jobs = new Map();
const projects = new Map();
const uploaded = new Map();
const assets = new Map();

function json(response, value, status = 200) {
  response.writeHead(status, { "Content-Type": "application/json" });
  response.end(JSON.stringify(value));
}

function videoJob(settings, state = "queued", kind = "video") {
  const id = randomUUID();
  const job = { id, settings, state, kind, created_at: Date.now() / 1000, position: 1 };
  jobs.set(id, job);
  return job;
}

function complete(job) {
  if (job.state === "cancelled") return;
  job.state = "completed";
  job.finished_at = Date.now() / 1000;
  job.output = {
    width: 468, height: 832, fps: 24, frames: job.kind === "assembly" ? 179 : 49,
    duration_seconds: (job.kind === "assembly" ? 179 : 49) / 24,
    bytes: job.kind === "assembly" ? finalVideo.length : clipVideo.length,
    filename: "amber-river.mp4", url: `api/creator/media/${job.id}/video`,
    ...(job.kind === "video" ? {
      start_frame_url: `api/creator/media/${job.id}/start-frame`,
      last_frame_url: `api/creator/media/${job.id}/last-frame`,
    } : {}),
  };
}

function queue(settings) {
  const job = videoJob(settings);
  setTimeout(() => {
    if (job.state !== "cancelled") {
      job.state = "generating";
      job.progress = { step: 7, steps: 20 };
    }
  }, 250);
  if (!settings.title.includes("Cancel")) setTimeout(() => complete(job), 1600);
  return job;
}

function serveMedia(request, response, data, mime, filename) {
  const range = /^bytes=(\d+)-(\d*)$/.exec(request.headers.range || "");
  const start = range ? Number(range[1]) : 0;
  const end = range && range[2] ? Math.min(Number(range[2]), data.length - 1) : data.length - 1;
  response.writeHead(range ? 206 : 200, {
    "Content-Type": mime, "Content-Length": end - start + 1, "Accept-Ranges": "bytes",
    ...(range ? { "Content-Range": `bytes ${start}-${end}/${data.length}` } : {}),
    ...(filename ? { "Content-Disposition": `attachment; filename="${filename}"` } : {}),
  });
  response.end(request.method === "HEAD" ? undefined : data.subarray(start, end + 1));
}

const server = createServer(async (request, response) => {
  const url = new URL(request.url, "http://127.0.0.1");
  if (!url.pathname.startsWith(scope + "/")) return json(response, { error: "Not found" }, 404);
  const route = url.pathname.slice(scope.length + 1);
  if (route === "" || /^[a-z-]+\.js$/.test(route) || /^brand\/[a-z.-]+\.svg$/.test(route)) {
    const type = route === "" ? "text/html" : route.endsWith(".js") ? "application/javascript" : "image/svg+xml";
    response.writeHead(200, { "Content-Type": type });
    return response.end(readFileSync(resolve(root, route || "application.html")));
  }
  if (route === "creator-budget") return json(response, {
    instance_hourly_usd: 0.35, available_credit_usd: 12.52, estimated_remaining_seconds: 64000,
    estimated_cost_usd: 0.009,
  });
  const chunks = [];
  for await (const chunk of request) chunks.push(chunk);
  const raw = Buffer.concat(chunks);
  const body = request.headers["content-type"]?.includes("json") && raw.length ? JSON.parse(raw) : {};
  const action = route.replace(/^proxy\/api\/creator\//, "");
  if (parityProfile && action === "narration" && body.preview) {
    assert(parityProfile.controls.narration_voices.some((voice) => voice.id === body.voice));
    previewVoices.push(body.voice);
    return json(response, { file: "studio-preview.wav", duration_ms: 750 }, 201);
  }
  if (parityProfile && route === "proxy/api/meta") {
    const { renderer, controls } = parityProfile;
    const workflows = controls.image_required ? ["image_to_video"]
      : controls.image_conditioning ? ["text_to_video", "image_to_video"] : ["text_to_video"];
    return json(response, {
      kind: "comfyui", name: "Creator Studio", profile: "video", creator_studio: controls, upstream_healthy: true,
      selected_model_id: renderer, workflows, models: [{ id: renderer, name: controls.name, state: "ready", workflows }],
    });
  }
  if (route === "creator-planners" || action === "storyboard/generate") {
    if (request.method === "GET") return json(response, { workspaces: [{ id: "ollama-fixture", name: "Story planner" }] });
    if (action === "storyboard/generate") assert(localStoryboard && body.lengths.length <= 3);
    else assert.equal(body.workspace, "ollama-fixture");
    const count = body.count ?? body.lengths.length;
    return json(response, { scenes: Array.from({ length: count }, (_, index) => ({
      number: index + 1, title: `Storyboard shot ${index + 1}`,
      visual_prompt: index === 1 ? "Hold on a single ripple near a stone." : "Glide upstream through the amber valley.", subject: "Alpine river",
      camera: "Forward dolly", environment: "Layered mountains", lighting: "Warm dawn",
      continuity: "Amber sun and dark teal valley", negative_prompt: "",
      duration_seconds: body.durations?.[0] ?? Number((body.lengths[index] / caps.fps).toFixed(4)),
      reference_strategy: index ? "previous_frame" : "none",
    })) });
  }
  if (route === "proxy/api/meta" && imageToVideoMode) return json(response, {
    kind: "comfyui", name: "Creator Studio", profile: "video", creator_studio: i2vCaps, upstream_healthy: true,
    selected_model_id: "wan22-i2v-a14b-fp8", workflows: ["image_to_video"],
    models: [{ id: "wan22-i2v-a14b-fp8", name: i2vCaps.name, state: "ready", workflows: ["image_to_video"] }],
  });
  if (route === "proxy/api/meta" && premiumMode) return json(response, {
    kind: "comfyui", name: "Creator Studio", profile: "video", creator_studio: premiumCaps, upstream_healthy: true,
    selected_model_id: "wan22-t2v-a14b-fp8", workflows: ["text_to_video"],
    models: [{ id: "wan22-t2v-a14b-fp8", name: premiumCaps.name, state: "ready",
      workflows: ["text_to_video"], resolution: premiumCaps }],
  });
  if (route === "proxy/api/meta") return json(response, {
    kind: "comfyui", name: "Creator Studio", profile: "video", creator_studio: caps, upstream_healthy: true,
    selected_model_id: "wan22-ti2v-5b", workflows: ["text_to_video", "image_to_video"],
    models: [{ id: "wan22-ti2v-5b", name: "Wan 2.2", state: "ready", workflows: ["text_to_video", "image_to_video"] }],
  });
  if (route === "files/uploads/init") return json(response, { offset: 0, max_chunk_bytes: 4194304 });
  if (route.startsWith("files/uploads/") && request.method === "PUT") {
    const name = url.searchParams.get("name");
    uploaded.set(name, raw);
    return json(response, { offset: raw.length, finalized: true, entry: { name, path: "/ComfyUI/input/" + name } });
  }
  if (action === "references/import") {
    if (!uploaded.get(body.name)) return json(response, { error: "Choose an image" }, 400);
    const id = randomUUID();
    const ref = { id, width: 480, height: 832, bytes: uploaded.get(body.name).length, url: `api/creator/media/${id}/reference` };
    assets.set(id, ref);
    return json(response, ref, 201);
  }
  if (action.startsWith("references/")) return json(response, assets.get(action.split("/")[1]));
  if (action.startsWith("media/")) {
    const [, id, type] = action.split("/");
    if (type === "reference" && assets.has(id)) return serveMedia(request, response, fixtureImage, "image/jpeg");
    const job = jobs.get(id);
    if (!job?.output) return json(response, { error: "Not found" }, 404);
    if (imageToVideoMode) return serveMedia(request, response, i2vVideo, "video/mp4",
      url.searchParams.has("download") ? job.output.filename : null);
    if (premiumMode) return serveMedia(request, response, premiumVideo, "video/mp4");
    return ["start-frame", "last-frame"].includes(type) ? serveMedia(request, response, fixtureImage, "image/jpeg")
      : serveMedia(request, response, job.kind === "assembly" ? finalVideo : clipVideo, "video/mp4", url.searchParams.has("download") ? job.output.filename : null);
  }
  if (action === "queue") return json(response, {
    jobs: [...jobs.values()], paused: false, projects: [...projects.values()].map(({ id, title }) => ({ id, title })),
  });
  if (action === "jobs" && request.method === "POST") {
    const title = body.prompt;
    return json(response, queue({ ...body, output_width: 468, output_height: 832, title, steps: 20 }));
  }
  if (action.startsWith("jobs/")) {
    const [, id, operation] = action.split("/");
    const job = jobs.get(id);
    if (operation === "cancel") job.state = "cancelled";
    if (operation === "retry") return json(response, queue({ ...job.settings, title: "Retry study" }));
    return json(response, job);
  }
  if (action === "storyboard/validate") return body.plan?.scenes?.length
    ? json(response, body.plan) : json(response, { error: "An AI storyboard needs one to eight scenes." }, 400);
  if (action === "extensions/estimate") return json(response, {
    sequence_options: [{target_seconds:10,count:3},{target_seconds:15,count:4}],
    generation_seconds: 40, frames: body.length || 81, fps: 24, qualified_lengths: [49, 81],
  });
  if (action === "extensions") {
    assert.equal(body.target_seconds, 10);
    assert.equal(body.length, 81);
    assert.match(body.prompt, /Glide forward at the same speed/);
    assert.match(body.prompt, /constant|steady forward glide/);
    assert.match(body.prompt, /subject, geometry, light and color/);
    const source = jobs.get(body.source_id);
    const clip = queue({ ...source.settings, title: "Flight continuation" });
    const assembly = videoJob({ ...source.settings, title: "Extended preview", extension_sequence: true }, "encoding", "assembly");
    setTimeout(() => complete(assembly), 1750);
    return json(response, { clip_id: clip.id, assembly_id: assembly.id }, 202);
  }
  if (action === "exports/loop-estimate") {
    assert.ok(jobs.has(body.source_id));
    return json(response, { mean_rgb_delta: 24.5, visible_cut_likely: true });
  }
  if (action === "exports/loop") {
    assert.equal(body.repeats, 4);
    const loop = videoJob({ ...jobs.get(body.source_id).settings, title: "Ambient loop" }, "encoding", "ambient");
    setTimeout(() => complete(loop), 400);
    return json(response, loop, 202);
  }
  if (action === "projects/save") {
    const { id = randomUUID(), ...rest } = body;
    const old = projects.get(id);
    const project = { ...rest, id, version: (old?.version || 0) + 1,
      scenes: rest.scenes.map((scene) => ({ ...scene, stale: false, job: proMode ? old?.scenes.find((item) => item.id === scene.id)?.job : null })) };
    if (proMode && old?.assembly) project.assembly = old.assembly;
    projects.set(id, project);
    return json(response, project);
  }
  if (action === "projects/estimate") return json(response, {
    new_jobs: projects.get(body.id).scenes.length, playback_seconds: 7.4583, generation_seconds: 92,
  });
  if (action === "projects/generate") {
    const project = projects.get(body.id);
    project.version += 1;
    project.scenes.forEach((scene) => {
      scene.job = queue({
        ...project.canvas, title: scene.title, prompt: scene.visual_prompt, steps: 16,
        output_width: 468, output_height: 832,
      });
    });
    return json(response, { id: body.id, jobs: project.scenes.map((scene) => scene.job.id) });
  }
  if (action === "projects/assemble") {
    const project = projects.get(body.id);
    project.assembly = videoJob({ title: "Amber river · final cut", output_width: 468, output_height: 832 }, "encoding", "assembly");
    project.version += 1;
    setTimeout(() => complete(project.assembly), 350);
    return json(response, project.assembly);
  }
  if (action.startsWith("projects/")) {
    const project = projects.get(action.split("/")[1]);
    return project ? json(response, project) : json(response, { error: "Not found" }, 404);
  }
  return json(response, { error: "Fixture route not found" }, 404);
});

await new Promise((resolveListen) => server.listen(0, "127.0.0.1", resolveListen));
const origin = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch({
  channel: process.env.CREATOR_BROWSER_CHANNEL || "chrome",
  args: ["--no-sandbox", "--disable-gpu"],
});
try {
  const desktop = await browser.newContext({
    viewport: { width: 1440, height: 1100 }, acceptDownloads: true,
    ...(process.env.CORESOME_CREATOR_RECORD && { recordVideo: { dir: output, size: { width: 1024, height: 784 } } }),
  });
  const page = await desktop.newPage();
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto(origin + scope + "/");
  await expect(page.getByRole("heading", { name: "New clip" })).toBeVisible();
  await page.getByRole("button", { name: "3:4 Portrait" }).click();
  await expect(page.getByText("672 × 896 output · native")).toBeVisible();
  await page.getByRole("button", { name: "Custom" }).click();
  await page.locator("#creator-simple").getByLabel("Width", { exact: true }).fill("672");
  await page.locator("#creator-simple").getByLabel("Height", { exact: true }).fill("896");
  await expect(page.getByText("672 × 896 output · native")).toBeVisible();
  await page.locator("#creator-simple").getByLabel("Height", { exact: true }).fill("900");
  await expect(page.getByText("Qualified native canvases:", { exact: false })).toBeVisible();
  await page.getByRole("button", { name: "9:16 Vertical" }).click();
  await expect(page.getByText("468 × 832 output · center crop from 480 × 832 native")).toBeVisible();
  await page.locator("#creator-simple").getByLabel("Choose or replace image").setInputFiles(resolve(evidence, "portrait.jpg"));
  await expect(page.locator("#creator-simple").getByAltText("Selected reference image")).toBeVisible();
  await page.locator("#creator-simple").getByLabel("Reference framing").selectOption("fit");
  await page.locator("#creator-simple").getByLabel("Choose or replace image").setInputFiles(resolve(evidence, "continuity.jpg"));
  await expect(page.getByRole("button", { name: "Remove image" })).toBeVisible();
  await page.getByRole("button", { name: "Remove image" }).click();
  await expect(page.locator("#creator-simple").getByAltText("Selected reference image")).toBeHidden();
  await page.locator("#creator-simple").getByLabel("Choose or replace image").setInputFiles(resolve(evidence, "continuity.jpg"));
  await expect(page.getByRole("button", { name: "Remove image" })).toBeVisible();
  await page.locator("#creator-prompt").fill("Amber river preview");
  await page.getByRole("button", { name: "Generate clip" }).focus();
  await page.keyboard.press("Enter");
  const player = page.locator("#creator-screen video");
  await expect(player).toBeVisible({ timeout: 12000 });
  await page.waitForFunction(() => document.querySelector("#creator-screen video")?.videoHeight === 832);
  await page.getByText("Inspect clip frames", { exact: true }).click();
  await page.waitForFunction(() => document.querySelector("#creator-opening-image")?.naturalWidth > 0
    && document.querySelector("#creator-continuity-image")?.naturalWidth > 0);
  await player.evaluate(async (video) => { video.muted = true; await video.play(); });
  await page.waitForFunction(() => document.querySelector("#creator-screen video")?.currentTime > 0.15);
  await player.evaluate((video) => { video.pause(); video.currentTime = 0.4; });
  const download = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download MP4" }).click();
  assert.equal((await download).suggestedFilename(), "amber-river.mp4");
  await page.screenshot({ path: resolve(output, "studio-simple-dark.jpg"), type: "jpeg", quality: 87 });
  await page.locator("#creator-prompt").fill("Cancel this practice shot");
  await page.getByRole("button", { name: "Generate clip" }).click();
  const cancelCard = page.locator(".creator-job").filter({ hasText: "Cancel this practice shot" });
  await cancelCard.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(cancelCard.getByText("Cancelled", { exact: true })).toBeVisible();
  await cancelCard.getByRole("button", { name: "Retry", exact: true }).click();
  await expect(page.locator(".creator-job").filter({ hasText: "Retry study" })).toBeVisible();

  await page.getByRole("button", { name: "Switch to light mode" }).click();
  await page.getByRole("button", { name: "Studio", exact: true }).click();
  await page.getByLabel("Project title").fill("Amber river");
  await page.locator("#creator-story-idea").fill("A silent alpine river journey at sunrise");
  await page.getByLabel("Visual direction").fill("Teal ridges, amber dawn and a slow forward dolly.");
  await page.getByLabel("Story template").selectOption("cinematic");
  await page.getByLabel("Target video duration").selectOption("15");
  await expect(page.getByText(/native clips · about/)).toBeVisible();
  if (localStoryboard) {
    await expect(page.getByText("The local planner uses this instance’s included CPU when video generation is idle.")).toBeVisible();
    await expect(page.getByLabel("Storyboard workspace")).toBeHidden();
  } else {
    await expect(page.getByLabel("Storyboard workspace").locator("option:checked")).toHaveText("Story planner");
  }
  await page.getByRole("button", { name: "Generate storyboard" }).click();
  await expect(page.getByText(/scenes are ready to edit/)).toBeVisible();
  await page.getByRole("button", { name: /^Scene 2 Storyboard shot 2 / }).click();
  await page.getByLabel("Visual prompt").fill("Follow the quiet current beneath the teal ridge.");
  await page.getByRole("button", { name: "Duplicate scene" }).click();
  await expect(page.getByRole("button", { name: /Storyboard shot 2 \(copy\)/ })).toBeVisible();
  await page.getByRole("button", { name: "Move earlier" }).click();
  await expect(page.getByRole("button", { name: "Scene 2 Storyboard shot 2 (copy)" })).toBeVisible();
  await page.getByRole("button", { name: "Remove scene" }).click();
  await page.screenshot({ path: resolve(output, "studio-storyboard.jpg"), type: "jpeg", quality: 87 });
  await page.locator('[data-tool="creator-story-idea"]').click();
  await page.getByText("Import or export storyboard JSON", { exact: true }).click();
  await page.getByRole("button", { name: "Export storyboard" }).click();
  await expect(page.locator("#creator-story-json")).toHaveValue(/Storyboard shot 1/);
  await page.locator("#creator-story-json").fill("{}");
  await page.getByRole("button", { name: "Import storyboard" }).click();
  await expect(page.getByText("Enter a storyboard with 1–30 scenes.")).toBeVisible();
  page.once("dialog", (dialog) => void dialog.accept());
  const plan = { scenes: ["Approach", "Drift", "Rise"].map((title, i) => ({
    number: i + 1, title, visual_prompt: "Glide upstream through the amber valley, tracing the dark teal mountain silhouettes.",
    subject: "Alpine river", camera: "Forward dolly", environment: "Layered mountains", lighting: "Warm dawn",
    continuity: "Amber sun and dark teal valley", negative_prompt: "", duration_seconds: i === 2 ? 3.375 : 2.0417,
    reference_strategy: i ? "previous_frame" : "none",
  })) };
  await page.locator("#creator-storyboard").getByLabel("Storyboard JSON", { exact: true }).fill(JSON.stringify(plan));
  await page.getByRole("button", { name: "Import storyboard" }).click();
  await page.getByRole("button", { name: /^Scene 2 Drift / }).click();
  await page.getByRole("button", { name: "Move earlier" }).click();
  await expect(page.getByRole("button", { name: "Scene 1 Drift" })).toBeVisible();
  await page.getByRole("button", { name: "Move later" }).click();
  await page.getByRole("button", { name: "Review & generate" }).click();
  await expect(page.getByRole("dialog")).toBeVisible();
  await expect(page.getByText("$0.35", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Queue generation" }).click();
  await expect(page.getByRole("dialog")).toBeHidden();
  await page.locator("#audio-tool").click();
  await expect(page.getByRole("button", { name: "Assemble MP4" })).toBeEnabled({ timeout: 12000 });
  await page.getByRole("button", { name: "Assemble MP4" }).click();
  await expect(page.getByRole("button", { name: "View final MP4" })).toBeEnabled({ timeout: 12000 });
  await page.getByRole("button", { name: "View final MP4" }).click();
  await page.waitForFunction(() => document.querySelector("#creator-screen video")?.videoWidth === 468);
  await page.locator('[data-tool="creator-story-idea"]').click();
  await page.getByText("Import or export storyboard JSON", { exact: true }).click();
  await page.screenshot({ path: resolve(output, "studio-project-light.jpg"), type: "jpeg", quality: 87, fullPage: true });

  await page.reload();
  await page.getByRole("button", { name: "Studio", exact: true }).click();
  await page.locator('[data-tool="creator-project-title"]').click();
  await expect(page.getByLabel("Project title")).toHaveValue("Amber river");
  await page.locator("#audio-tool").click();
  await expect(page.getByRole("button", { name: "View final MP4" })).toBeVisible();
  const mobile = await browser.newContext(devices["Pixel 7"]);
  const phone = await mobile.newPage();
  await phone.goto(origin + scope + "/");
  await expect(phone.getByRole("heading", { name: "New clip" })).toBeVisible();
  await expect(phone.locator("#creator-screen video")).toBeVisible();
  await phone.waitForFunction(() => document.querySelector("#creator-screen video")?.duration >= 2);
  await phone.locator("#creator-screen video").evaluate(async (video) => { video.muted = true; await video.play(); });
  await phone.waitForFunction(() => document.querySelector("#creator-screen video")?.currentTime > 0.1);
  const androidDownload = phone.waitForEvent("download");
  await phone.getByRole("link", { name: "Download MP4" }).click();
  assert.equal((await androidDownload).suggestedFilename(), "amber-river.mp4");
  assert(await phone.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  await phone.getByRole("button", { name: "Switch to light mode" }).click();
  await phone.screenshot({ path: resolve(output, "studio-mobile-light.jpg"), type: "jpeg", quality: 87, fullPage: true });
  const safari = chromiumOnly ? null : await webkit.launch();
  if (safari) try {
    const ios = await safari.newContext(devices["iPhone 13"]);
    const tablet = await ios.newPage();
    await tablet.goto(origin + scope + "/");
    await expect(tablet.getByRole("heading", { name: "New clip" })).toBeVisible();
    await tablet.waitForFunction(() => document.querySelector("#creator-screen video")?.videoHeight === 832);
    await tablet.locator("#creator-screen video").evaluate(async (video) => { video.muted = true; await video.play(); });
    await tablet.waitForFunction(() => document.querySelector("#creator-screen video")?.currentTime > 0.1);
    const iosDownload = tablet.waitForEvent("download");
    await tablet.getByRole("link", { name: "Download MP4" }).click();
    assert.equal((await iosDownload).suggestedFilename(), "amber-river.mp4");
    assert(await tablet.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
    await tablet.getByRole("button", { name: "Studio", exact: true }).click();
    await expect(tablet.getByRole("button", { name: "Generate storyboard" })).toBeVisible();
    await tablet.screenshot({ path: resolve(output, "studio-ios-webkit.jpg"), type: "jpeg", quality: 87, fullPage: true });
  } finally {
    await safari.close();
  }
  assert.deepEqual(pageErrors, []);
  premiumMode = true;
  jobs.clear();
  const premiumJob = videoJob({ title: "Amber lantern", width: 832, height: 480, steps: 20 }, "completed");
  premiumJob.finished_at = Date.now() / 1000;
  premiumJob.output = { width: 832, height: 480, frames: 49, fps: 16, bytes: premiumVideo.length,
    url: `api/creator/media/${premiumJob.id}/video`, filename: "wan-a14b-managed.mp4" };
  await page.reload();
  await expect(page.getByText(/Wan 2.2 T2V-A14B FP8 · Generate clips from text/)).toBeVisible();
  await expect(page.getByText("High Quality", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "New clip" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Continue video" })).toHaveCount(0);
  await expect(page.locator("#creator-simple-reference")).toBeHidden();
  await page.getByRole("button", { name: "9:16 Vertical" }).click();
  await expect(page.getByText("468 × 832 output · center crop from 480 × 832 native")).toBeVisible();
  await expect(page.getByText(/81 frames/).first()).toBeAttached();
  await page.getByRole("button", { name: "9:16 Compact Vertical" }).click();
  await expect(page.getByText("378 × 672 output · center crop from 384 × 672 native")).toBeVisible();
  await expect(page.getByText(/161 frames/).first()).toBeAttached();
  await page.getByRole("button", { name: "9:16 Long Vertical long" }).click();
  await expect(page.getByText("288 × 512 output · native")).toBeVisible();
  await expect(page.getByText(/241 frames/).first()).toBeAttached();
  await page.getByRole("button", { name: "16:9 HD 720p landscape" }).click();
  await expect(page.getByText("1280 × 720 output · native")).toBeVisible();
  await page.getByRole("button", { name: "16:9 Landscape" }).click();
  await expect(page.getByText(/121 frames/).first()).toBeAttached();
  await page.waitForFunction(() => document.querySelector("#creator-screen video")?.videoWidth === 832);
  await page.screenshot({ path: resolve(output, "studio-premium.jpg"), type: "jpeg", quality: 87 });
  imageToVideoMode = true;
  jobs.clear();
  const i2vJob = videoJob({ title: "Lantern passage", width: 468, height: 832, steps: 20 }, "completed", "assembly");
  i2vJob.finished_at = Date.now() / 1000;
  i2vJob.output = { width: 468, height: 832, frames: 98, fps: 16, bytes: i2vVideo.length,
    url: `api/creator/media/${i2vJob.id}/video`, filename: "wan-i2v-managed-vertical.mp4" };
  await page.reload();
  await expect(page.getByText(/Wan 2.2 I2V-A14B FP8 · Animate a reference image/)).toBeVisible();
  await expect(page.getByText("High Quality", { exact: true })).toBeVisible();
  await expect(page.locator("#creator-simple-reference")).toBeVisible();
  await page.getByRole("button", { name: "9:16 Vertical" }).click();
  await page.locator("#creator-prompt").fill("Pass an amber lantern across a moonlit room");
  await page.getByRole("button", { name: "Generate clip" }).click();
  await expect(page.getByText("Choose a reference image before generating.")).toBeVisible();
  await page.locator("#creator-simple").getByLabel("Choose or replace image").setInputFiles(resolve(evidence, "continuity.jpg"));
  await expect(page.locator("#creator-simple").getByAltText("Selected reference image")).toBeVisible();
  await page.waitForFunction(() => document.querySelector("#creator-screen video")?.videoHeight === 832);
  const i2vDownload = page.waitForEvent("download");
  await page.getByRole("link", { name: "Download MP4" }).click();
  assert.equal((await i2vDownload).suggestedFilename(), "wan-i2v-managed-vertical.mp4");
  await page.screenshot({ path: resolve(output, "studio-i2v.jpg"), type: "jpeg", quality: 87 });
  let testedPro = false;
  const accessibility = [];
  if (process.env.CORESOME_CREATOR_PRO === "1") {
    imageToVideoMode = false;
    premiumMode = false;
    proMode = true;
    jobs.clear();
    complete(videoJob({ title: "Amber river preview", output_width: 468, output_height: 832 }));
    Object.assign(caps, { project_management: true, edited_exports: true, advanced_exports: true, video_extension: true, ambient_loop: true });
    await page.reload();
    await expect(page.getByRole("button", { name: "Extend video", exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Extend video", exact: true }).click();
    await expect(page.getByRole("dialog", { name: "Extend video" })).toBeVisible();
    await page.getByLabel("Additional duration").selectOption("10");
    await expect(page.locator("#creator-sequence-info")).toContainText("3 separate generations");
    await page.getByRole("combobox", {name:"Camera movement",exact:true}).selectOption({label:"Forward glide"});
    await page.getByLabel("Continuation prompt").fill("Glide forward at the same speed.");
    await expect(page.getByText(/0[.]009 of instance time/)).toBeVisible();
    await page.screenshot({ path: resolve(output, "studio-extend-dialog.jpg"), type: "jpeg", quality: 87 });
    await page.getByRole("button", { name: "Extend and append" }).click();
    await expect(page.locator("#creator-preview-state")).toHaveText("Extended preview", { timeout: 12000 });
    await expect(page.getByRole("button", { name: "Regenerate extension" })).toBeVisible();
    await page.getByRole("button", { name: "Create long-form loop" }).click();
    await page.getByLabel("Target length").selectOption("300");
    await expect(page.getByRole("spinbutton", { name: "Repeat count" })).toHaveValue("40");
    await page.getByRole("spinbutton", { name: "Repeat count" }).fill("4");
    await expect(page.locator("#creator-ambient-duration")).toHaveValue("");
    await expect(page.getByRole("dialog", { name: "Long-form & Ambient Studio" })).toBeVisible();
    await expect(page.getByText(/Expect a visible cut on each repeat/)).toBeVisible();
    await page.screenshot({ path: resolve(output, "studio-ambient-dialog.jpg"), type: "jpeg", quality: 87 });
    await page.getByRole("button", { name: "Export loop" }).click();
    await expect(page.locator("#creator-preview-state")).toHaveText("Ambient loop", { timeout: 12000 });
    await page.getByRole("button", { name: "Studio", exact: true }).click();
    await expect(page.locator("#creator-timeline .creator-shot").first()).toBeVisible();
    await page.locator('[data-tool="creator-project-title"]').click();
    await page.getByLabel("Project title").fill("Saved automatically");
    await page.getByText("Audience and characters", { exact: true }).click();
    await page.getByLabel("Storyboard language").selectOption("ro");
    await page.getByLabel("Destination").selectOption("reels");
    await page.getByLabel("Recurring characters").fill("A keeper in a blue coat.");
    await expect(page.locator("#creator-save-state")).toHaveText("Saved");
    await page.locator("#caption-tool").click();
    await page.getByLabel("Scene caption", { exact: true }).fill("This scene opens over the river.");
    await page.locator("#audio-tool").click();
    const resolution = page.locator("#creator-export-resolution");
    const frameRate = page.locator("#creator-export-fps");
    await resolution.selectOption("2160");
    await expect(frameRate.locator('option[value="60"]')).toHaveJSProperty("disabled", true);
    await page.getByLabel("Resolution").selectOption("720");
    await frameRate.selectOption("60");
    await expect(resolution.locator('option[value="2160"]')).toHaveJSProperty("disabled", true);
    await frameRate.selectOption("24");
    await expect(page.locator("#creator-save-state")).toHaveText("Saved");
    await page.reload();
    await page.getByRole("button", { name: "Studio", exact: true }).click();
    await expect(page.getByLabel("Project title")).toHaveValue("Saved automatically");
    await page.locator("#caption-tool").click();
    await expect(page.getByLabel("Scene caption", { exact: true })).toBeVisible();
    await page.locator("#audio-tool").click();
    await expect(page.getByLabel("Resolution")).toHaveValue("720");
    if (process.env.CORESOME_AXE_PATH) await page.addScriptTag({ path: process.env.CORESOME_AXE_PATH });
    for (const [width, height] of [[1440, 1000], [1140, 850], [820, 900], [390, 844]]) {
      await page.setViewportSize({ width, height });
      for (const theme of ["light", "dark"]) {
        await page.evaluate((value) => document.documentElement.dataset.theme = value, theme);
        assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
        if (process.env.CORESOME_AXE_PATH) {
          const violations = await page.evaluate(async () => (await window.axe.run("#creator-shell"))
            .violations.map(({ id, impact, nodes }) => ({ id, impact, targets: nodes.map((entry) => entry.target) })));
          accessibility.push({ width, theme, violations });
        }
      }
    }
    assert.deepEqual(accessibility.flatMap(({ violations }) => violations), []);
    await page.screenshot({ path: resolve(output, "studio-export-mobile.jpg"), type: "jpeg", quality: 87, fullPage: true });
    testedPro = true;
  }
  const parity = [];
  if (testedPro) {
    jobs.clear();
    projects.clear();
    for (const profile of parityProfiles) {
      parityProfile = profile;
      const { controls } = profile;
      await page.reload();
      await page.getByRole("button", { name: "Studio", exact: true }).click();
      await expect(page.locator("#creator-timeline .creator-shot").first()).toBeVisible();
      await page.locator('[data-tool="creator-project-title"]').click();
      await expect(page.getByText("The local planner uses this instance’s included CPU when video generation is idle.")).toBeVisible();
      await expect(page.getByLabel("Storyboard workspace")).toBeHidden();
      const audioExport = page.getByText("Audio and export settings", { exact: true });
      const voice = page.locator("#creator-narration-voice");
      if (!await voice.isVisible()) await page.locator("#audio-tool").click();
      await expect(audioExport).toBeVisible();
      await expect(voice.locator("option")).toHaveCount(5);
      await voice.selectOption("fr_FR-gilles-medium");
      await page.getByRole("button", { name: "Preview voice" }).click();
      await expect(page.locator("#creator-narration-player")).toBeVisible();
      for (const width of [1440, 390]) {
        await page.setViewportSize({ width, height: 900 });
        for (const theme of ["light", "dark"]) {
          await page.evaluate((value) => document.documentElement.dataset.theme = value, theme);
          await expect(voice).toBeVisible();
          assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
        }
      }
      parity.push({ renderer: profile.renderer, gpus: profile.gpus, gpu: profile.gpu,
        voices: controls.narration_voices.length, local_storyboard: true });
    }
    assert.deepEqual(previewVoices, parityProfiles.map(() => "fr_FR-gilles-medium"));
  }
  assert.deepEqual(pageErrors, []);
  const recording = page.video();
  await desktop.close();
  if (recording) {
    await recording.saveAs(resolve(output, "creator-studio-demo.webm"));
    await recording.delete();
  }
  writeFileSync(resolve(output, "creator-browser.json"), JSON.stringify({
    browser: browser.version(), desktop: "1440 × 1100",
    mobile: chromiumOnly ? ["Pixel 7 Chromium emulation"] : ["Pixel 7 Chromium emulation", "iPhone 13 WebKit emulation"],
    settings: ["qualified manual portrait", "invalid custom width or height", "exact vertical crop",
      "reference preview, replacement and removal", "native opening and final frame decoding"],
    queue: ["keyboard submission", "cancellation", "retry", "MP4 playback", "MP4 download"],
    studio: ["direct storyboard and template", "target duration", "scene duplication and editing", "invalid storyboard feedback", "JSON import and export", "keyboard controls", "ordering", "cost review", "assembly", "reconnect"],
    screenshots: ["studio-simple-dark.jpg", "studio-project-light.jpg", "studio-mobile-light.jpg", "studio-storyboard.jpg",
      ...(chromiumOnly ? [] : ["studio-ios-webkit.jpg"])],
    physical_devices: false, uses_browser_fixture: true, video_source: "Physical RTX 4090 canary H.264 export",
    storyboard_provider: localStoryboard ? "Local CPU route with browser fixture" : "Customer Ollama route with browser fixture",
    premium_playback: "Physical four-GPU MP4 with model-specific controls",
    image_to_video_playback: "Physical five-GPU vertical MP4, reference required and vertical preset verified",
    pro_controls_fixture: testedPro, accessibility, parity,
  }, null, 2) + "\n");
} finally {
  await browser.close();
  server.close();
}
