// Run from the repository root. Only public, read-only catalog data leaves this process.
// Static React builds and managed workspace fixtures use a reserved test origin.
import { chromium } from "@playwright/test";
import {
  statSync,
  readFileSync as read,
  writeFileSync as write,
  existsSync,
  mkdirSync,
} from "node:fs";
import { execFileSync as exec } from "node:child_process";
import { resolve, sep } from "node:path";
const stage = process.argv[2] || "after";
const dest = resolve(process.env.PHASE241 ? "screenshots/phase24-1" : "screenshots/phase24", stage);
mkdirSync(dest, { recursive: true });
const dist = process.env.BASELINE || "web";
const staticRoot = process.env.BASELINE ? dist + "/static" : "gateway/static";
const scope = "/workspace/" + "1".repeat(32) + "/";
const routes = {
  home: "/",
  gpus: "/gpus",
  apps: "/apps",
  models: "/apps/video",
  compare: "/apps/video/comfyui-video-wan22-t2v-a14b-fp8",
  pricing: "/pricing",
  about: "/about",
  contact: "/contact",
  status: "/status",
  faq: "/faq",
  docs: "/docs",
  benchmarks: "/docs/compute-benchmarks",
  guide: "/docs/creator-studio-projects",
  legal: "/legal-center",
  terms: "/legal/ro/terms",
  login: "/login",
  register: "/register",
  reset: "/forgot-password",
  missing: "/missing",
  overview: "/dashboard",
  first: "/dashboard",
  instances: "/dashboard/instances",
  instance: "/dashboard/instances/dep-browser",
  deploy: "/deploy",
  support: "/dashboard/support",
  security: "/dashboard/security",
  keys: "/dashboard/ssh-keys",
  billing: "/dashboard/billing",
  admin: "/admin",
  cache: "/admin?tab=models",
  files: "/w/dep-browser/files",
  terminal: "/w/dep-browser/terminal",
  simple: scope,
  studio: scope,
  image: scope,
  training: scope,
  playground: scope,
  audio: scope,
};
Object.assign(routes, {
  connect: "/connect",
  api: "/dashboard/instances/dep-browser",
  checkout: "/dashboard/billing",
  customers: "/admin?tab=accounts",
  activity: "/admin?tab=events",
  operations: "/admin?tab=instances",
  feedback: "/dashboard/support?feedback=dashboard",
  catalog: "/docs/model-catalog",
});
if (process.env.PHASE241) {
 Object.assign(routes, {
  images:"/apps/image", llm:"/apps/llm", tuning:"/apps/training",
  speech:"/apps/audio", development:"/apps/development"
 });
}
if (process.env.CRAWL) {
  for (const group of JSON.parse(read("web/src/docs/manifest.json")).categories)
    for (const { slug } of group.articles)
      routes["docs-" + slug] = "/docs/" + slug;
  for (const { public_path: p } of JSON.parse(
    read("web/src/legalBundle.generated.json"),
  ).documents)
    routes[p.slice(1).replaceAll("/", "-")] = p;
  for (const p of [
    "verify-email",
    "reset-password",
    "withdraw",
    "legal",
    "terms",
    "privacy",
    "acceptable-use",
    "payment-credit-policy",
    "refund-policy",
    "storage-retention-policy",
    "security-shared-responsibility",
    "apps/image",
    "apps/llm",
    "apps/training",
    "apps/development",
    "apps/audio",
    "apps/deploy",
    "docs/unknown",
  ])
    routes["route-" + p.replaceAll("/", "-")] = "/" + p;
}
const json = (p) => JSON.parse(read(p));
const measured = json("docs/evidence/phase23/training-blackwell-lora.json")
  .workload.resumed_run;
const run = {
  id: "training-test",
  state: "completed",
  model: "Qwen3 0.6B",
  method: "LoRA",
  created_at: 1798194000,
  progress: {
    step: 12,
    planned_steps: 12,
    metrics: { loss: measured.loss_samples.at(-1) },
  },
  result: measured,
  artifacts: [],
};
const caps = JSON.parse(
  exec("python3", [
    "-c",
    `import json
from coresome.creator_capabilities import WAN, studio_controls
from coresome.creator_narration import VOICE_PRESETS
print(json.dumps(studio_controls(WAN,storyboard=True,voices=[dict(id=k,language=v[0],name=v[1],notice='Voice license') for k,v in VOICE_PRESETS.items()])))`,
  ]),
);
function meta(name) {
  const creator = ["simple", "studio"].includes(name);
  const kind =
    creator || name === "image"
      ? "comfyui"
      : name === "playground"
        ? "ollama"
        : name;
  const workflows = creator
    ? ["text_to_video", "image_to_video"]
    : name === "training"
      ? ["lora"]
      : ["text_to_image", "image_to_image"];
  const id = creator
    ? "wan22-ti2v-5b"
    : name === "image"
      ? "flux2-klein-4b-fp8"
      : name === "audio"
        ? "whisper-small"
        : "qwen3:8b";
  return {
    kind,
    workflows,
    name: creator
      ? "Creator Studio"
      : {
          image: "Image generation",
          playground: "Playground",
          training: "Training Studio",
          audio: "Transcription",
        }[name],
    upstream_healthy: true,
    profile: creator ? "video" : "image",
    creator_studio: creator ? caps : null,
    selected_model_id: id,
    streaming_chat: kind === "ollama",
    chat_history: kind === "ollama",
    models:
      kind === "training"
        ? []
        : [
            {
              id,
              name: creator ? "Wan 2.2 TI2V 5B" : id,
              state: "ready",
              readiness: "pre_downloaded",
              workflows,
              shared_only: true,
            },
          ],
  };
}
const inference = {
  supported: true,
  enabled: false,
  base_url: "https://example.test/inference/fixture/v1",
  model: "qwen3:8b",
  context_tokens: 4096,
  max_output_tokens: 512,
  requests: 0,
  successful: 0,
  input_tokens: null,
  output_tokens: null,
  activity: [],
  keys: [],
};
const now = "2026-12-25T20:00:00Z";
const instances = [
  {
    id: "dep-browser",
    name: "research-01",
    status: "READY",
    gpu: {
      model: "NVIDIA GeForce RTX 4090",
      count: 1,
      vram_per_gpu_mb: 24576,
      aggregate_vram_mb: 24576,
    },
    resources: { vcpus: 8, memory_mb: 24576, storage_gb: 20 },
    template_id: "pytorch-cuda",
    location: "Bistrița, Romania",
    created_at: now,
    updated_at: now,
    ready_at: now,
    estimated_cost_usd: 0.12,
    hourly_estimate_usd: 0.35,
    current_hourly_estimate_usd: 0.35,
    pricing: {
      quote_id: "fixture",
      engine_version: 6,
      pricing_version: 1,
      components: [],
      totals: {
        per_minute_usd: 0.005833,
        per_hour_usd: 0.35,
        per_24h_usd: 8.4,
        per_30d_usd: 252,
      },
      stopped_totals: { per_hour_usd: 0 },
    },
    ssh: null,
    workspace: {
      available: true,
      supported_tools: { terminal: true, files: true },
      tools: { terminal: true, files: true },
    },
    events: [],
    progress: [],
  },
];
const summary = {
  running_instances: 1,
  reserved_gpus: 1,
  balance_usd: 10,
  paid_balance_usd: 6,
  promotional_balance_usd: 4,
  open_usage_usd: 0.12,
  current_spending_rate_usd: 0.35,
  available_after_open_usage_usd: 9.88,
  estimated_remaining_seconds: 101623,
  support_unread_count: 0,
};
const admin = {
  generated_at: now,
  infrastructure: {
    summary: { hosts_online: 4, hosts_total: 4 },
    standard_package: {
      hardware_qualified_gpus: 20,
      rentable_gpus: 20,
      currently_available_gpus: 19,
      capacity_shortfall: 0,
    },
    operations: {},
    infrastructure_events: [],
    gpu_history: [],
    locations: [],
    hosts: [],
    gpus: [],
    standard_capacity: [],
    model_cache: [],
  },
  customers: [
    {
      id: "customer-test",
      spendable_balance_usd: 10,
      email: "alex@example.test",
      display_name: "Alex",
      role: "customer",
      status: "APPROVED",
      email_verified: true,
      created_at: now,
      balance_usd: 10,
    },
  ],
  instances: [],
  pricing: [],
  templates: [],
  security_events: [],
  support: { unread_tickets: 0 },
  launch_state: { blockers: [] },
};
const billing = {
  ...summary,
  currency: "USD",
  billable_reservation_count: 1,
  current_spending_totals: {
    per_hour_usd: 0.35,
    per_24h_usd: 8.4,
    per_30d_usd: 252,
  },
  usage: [],
  real: {
    ...summary,
    balance_usd: 6,
    spendable_balance_usd: 10,
    pending_usage_usd: 0.12,
    promotional_grants:[{status:"ACTIVE",remaining_credit_usd:4,expires_at:new Date(Date.now()+3600*1000*48).toISOString()}],
    usage_chart: [],
    gpu_spending_30d_usd: 0,
    storage_spending_30d_usd: 0,
    payments: [],
    transactions: [],
    invoices: [],
    billing_profiles: [],
    checkout_allowed: true,
  },
};
const cache = new Map();
const publicData = (url) => {
  const path = url.pathname + url.search;
  if (!cache.has(path)) {
    const file =
      process.env.PUBLIC_CACHE &&
      resolve(process.env.PUBLIC_CACHE, encodeURIComponent(path));
    const raw =
      file && existsSync(file)
        ? read(file)
        : exec(
            "curl",
            [
              "-4",
              ...(process.env.PUBLIC_CONNECT
                ? [
                    "--connect-to",
                    "coresome.eu:443:" + process.env.PUBLIC_CONNECT,
                  ]
                : []),
              "--max-time",
              "25",
              "--retry",
              "2",
              "-fsS",
              "https://coresome.eu" + path,
            ],
            { maxBuffer: 12e6 },
          );
    cache.set(path, JSON.parse(raw));
    if (file && !existsSync(file)) write(file, raw);
  }
  return cache.get(path);
};
if (process.env.PHASE241) {
  const {models} = publicData(new URL("https://coresome.eu/api/v1/public/models"));
  const model = models.find(m => m.id === "comfyui-video-wan22-t2v-a14b-fp8");
  const choice = model.configurations.find(c => c.available);
  if (choice) routes.review = "/apps/deploy?" + new URLSearchParams({app:model.template_id,model:model.id,selection:choice.id});
  routes.provision = routes.instance;
  routes.monitor = routes.instance + "?view=monitoring";
}
if (process.env.ALL_MODELS) {
  const category = {
    "comfyui-image": "image",
    "comfyui-video": "video",
    ollama: "llm",
    "vllm-cuda": "llm",
    "pytorch-finetune": "training",
    "jupyter-finetune": "training",
    "audio-transcribe": "audio",
  };
  const data = publicData(new URL("https://coresome.eu/api/v1/public/models"));
  for (const model of data.models) {
    const group = category[model.template_id];
    if (!group) throw Error("Review unclassified model template");
    routes["choice-" + model.id] = "/apps/" + group + "/" + model.id;
  }
  for (const id of ["jupyterlab", "pytorch-cuda", "ubuntu-cuda"])
    routes["choice-" + id] = "/apps/development/" + id;
}
const browser = await chromium.launch({
  channel: "chrome",
  args: ["--disable-gpu"],
});
const results = [];
try {
  for (const theme of (process.env.THEMES || "dark light").split(" ")) {
    const context = await browser.newContext({ reducedMotion: "reduce" });
    await context.addInitScript(
      (t) =>
        localStorage.getItem("coresome-theme-preference") ||
        localStorage.setItem("coresome-theme-preference", t),
      theme,
    );
    const page = await context.newPage();
    let name, path, errors;
    let occupied = "", expired = false;
    const videos = [];
    page.on("pageerror", (e) => errors.push(e.message.slice(0, 160)));
    await page.routeWebSocket("**/*", (ws) => ws.close());
    await page.route("**/*", async (route) => {
      const url = new URL(route.request().url()),
        p = url.pathname;
      const send = (json) => route.fulfill({ json });
      if (url.origin !== "http://localhost") return route.abort();
      if (p.endsWith(".mp4")) videos.push(p);
      if (p === "/connect")
        return route.fulfill({
          contentType: "text/html",
          body: read(staticRoot + "/connect.html", "utf8").replace(
            "<!-- CONNECT_SCRIPT -->",
            () =>
              "<script>" +
              read(staticRoot + "/connect.js", "utf8") +
              "</script>",
          ),
        });
      if (p.startsWith("/static-brand/"))
        return route.fulfill({
          path: staticRoot + "/brand/" + p.split("/").pop(),
        });
      if (p.startsWith("/api/v1/public/") && route.request().method() === "GET")
      {
        const payload = structuredClone(publicData(url));
        if (occupied && p.endsWith("/models")) {
          for (const model of payload.models)
            for (const c of model.configurations)
              if (c.id === occupied) c.available = false;
        }
        if (process.env.MARKET && p.endsWith("/quote"))
          payload.signature_expires_at = Math.floor(Date.now()/1000) + (expired ? -10 : 120);
        return send(payload);
      }
      if (p.startsWith("/api/")) {
        const role = path.startsWith("/admin") ? "admin" : "customer";
        const authenticated = /^\/(dashboard|admin|deploy)/.test(path) || name === "review";
        const data = {
          "auth/session": authenticated
            ? {
                authenticated,
                user: {
                  id: "fixture",
                  email: "alex@example.test",
                  display_name: "Alex",
                  role,
                  status: "APPROVED",
                  email_verified: true,
                  can_deploy: true,
                  theme_preference: theme,
                },
              }
            : { authenticated: false },
          "account/notifications": { unread_count: 0, items: [] },
          "account/ssh-keys": { ssh_keys: [] },
          "account/security-events": {
            events: [],
            items: [],
            total: 0,
            pagination: { has_more: false },
          },
          "support/tickets": {
            tickets: [],
            total: 0,
            categories: {},
            statuses: {},
          },
          "billing/summary": billing,
          "instance-names": {name:process.env.BASELINE ? "comfyui-5" : "wan-video-5",reservation_token:"fixture"},
          "billing/options": {
            payments_enabled: true,
            checkout_enabled: true,
            countries: [],
            minimum_credit_usd: 5,
            maximum_credit_usd: 500,
            suggested_credit_usd: [10, 25, 50],
            preset_amounts_usd: [10, 25, 50],
          },
          "billing/profiles": { profiles: [] },
          dashboard: {
            summary:
              name === "first"
                ? {
                    ...summary,
                    reserved_gpus: 0,
                    running_instances: 0,
                    current_spending_rate_usd: 0,
                    estimated_remaining_seconds: null,
                    open_usage_usd: 0,
                    available_after_open_usage_usd: 10,
                  }
                : summary,
            recent_instances: name === "first" ? [] : instances,
            recent_activity: [],
            notifications: [],
          },
          instances: { instances },
          "instances/dep-browser": {
            ...instances[0],
            ...(name === "provision" ? {
              status:"PROVISIONING",created_at:new Date(Date.now()-42000).toISOString(),
              updated_at:new Date(Date.now()-19000).toISOString(),ready_at:null,
              progress:[{id:"reserved",label:"GPU allocation",state:"complete"},{id:"prepare",label:"Preparing workspace",state:"active"},{id:"ready",label:"Application ready",state:"pending"}],
              workspace:{...instances[0].workspace,available:false,tools:{}}
            } : {}),
            inference_api_supported: name === "api",
          },
          "instances/dep-browser/inference": inference,
          "instances/dep-browser/metrics": {
            metrics: [],
            gpu: [],
            latest: null,
            limits: {
              vcpus: 8,
              memory_mb: 24576,
              storage_bytes: 20 * 1024 ** 3,
            },
          },
          "admin/overview": admin,
        };
        return send(data[p.slice(8)] ?? {});
      }
      if (p.includes("/files/api/"))
        return send({
          csrf_token: "fixture",
          entries: [],
          path: "/",
          storage: {},
          quota: {},
        });
      const workspace = p.startsWith(scope);
      if (workspace && p !== scope && !p.match(/\.(js|svg)$/)) {
        if (p.endsWith("/meta")) return send(meta(name));
        if (p.endsWith("/runs")) return send({ runs: [run] });
        if (p.endsWith("/training-test")) return send(run);
        if (p.endsWith("/history"))
          return send({
            messages: [
              {
                role: "user",
                content: "How can I check whether CUDA is available?",
              },
              {
                role: "assistant",
                content:
                  "Use **PyTorch** to check the current device.\n\n```python\nimport torch\nprint(torch.cuda.is_available())\n```",
              },
            ],
          });
        return send({
          jobs: [],
          projects: [],
          workspaces: [],
          items: [],
          entries: [],
          files: [],
          queue: [],
        });
      }
      const base = resolve(
        workspace
          ? staticRoot
          : dist + (path.startsWith("/w/") ? "/workspace-dist" : "/dist"),
      );
      const file = resolve(
        base,
        workspace
          ? p.slice(scope.length) || "application.html"
          : p.replace(/^\/workspace-ui\//, "/").slice(1),
      );
      return route.fulfill({
        path:
          file.startsWith(base + sep) &&
          existsSync(file) &&
          statSync(file).isFile() &&
          !p.endsWith("/")
            ? file
            : base + (workspace ? "/application.html" : "/index.html"),
      });
    });
    for ([name, path] of Object.entries(routes)) {
      if (process.env.ONLY && !new RegExp(process.env.ONLY).test(name))
        continue;
      errors = [];
      await page.setViewportSize({ width: 1440, height: 960 });
      await page.goto("http://localhost" + path);
      await page.waitForTimeout(240);
      if (name === "api")
        await page
          .getByRole("tab", { name: "API Access" })
          .click({ timeout: 3000 });
      if (name === "checkout")
        await page
          .getByRole("button", { name: /Add credits/i })
          .first()
          .click({ timeout: 3000 });
      if (name === "studio")
        await page.locator("#creator-studio-mode").click({ timeout: 3000 });
      if (process.env.MARKET) {
        const { checkMarket } = await import("./phase24-1-market.mjs");
        await checkMarket(page, name, videos, {
          model: publicData(new URL("https://coresome.eu/api/v1/public/models"))
            .models.find(m=>m.id==="comfyui-video-wan22-t2v-a14b-fp8"),
          occupy(id) { occupied = id; },
          expire(value) { expired = value; }
        });
        if (errors.length) throw Error(errors.join(", "));
        continue;
      }
      if (process.env.KEYBOARD) {
        const { inspectKeyboard } = await import("./phase24-keyboard.mjs");
        await inspectKeyboard(page, name);
        if (errors.length) throw Error(errors.join(", "));
        continue;
      }
      await page.evaluate(() => document.fonts.ready);
      for (const width of (
        process.env.WIDTHS || "360 390 768 1024 1440 1920 2560"
      )
        .split(" ")
        .map(Number)) {
        await page.setViewportSize({ width, height: width < 600 ? 844 : 960 });
        await page.evaluate(
          () =>
            new Promise((r) =>
              requestAnimationFrame(() => requestAnimationFrame(r)),
            ),
        );
        const check = await page.evaluate(() => ({
          overflow: document.documentElement.scrollWidth - innerWidth,
          heading: document.querySelector("main h1")?.textContent?.slice(0, 80),
          height: document.body.scrollHeight,
        }));
        if ([390, 768, 1440, ...(process.env.PHASE241 ? [1280] : [])].includes(width) && !process.env.CRAWL)
          await page.screenshot({
            path: dest + "/" + name + "-" + width + "-" + theme + ".jpg",
            quality: 84,
            animations: "disabled",
          });
        if (
          process.env.REFRESH_GUIDE &&
          name === "home" &&
          width === 1440 &&
          theme === "light"
        )
          await page.screenshot({
            path: "web/public/docs/screenshots/platform-overview-light.png",
          });
        let issues = [];
        if (process.env.CORESOME_AXE_PATH && [390, 1440].includes(width)) {
          if (!(await page.evaluate(() => !!window.axe)))
            await page.addScriptTag({ path: process.env.CORESOME_AXE_PATH });
          issues = await page.evaluate(async () =>
            (
              await window.axe.run({
                runOnly: {
                  type: "tag",
                  values: [
                    "wcag2a",
                    "wcag2aa",
                    "wcag21a",
                    "wcag21aa",
                    "wcag22aa",
                  ],
                },
              })
            ).violations.map((v) => [
              v.id,
              v.nodes.slice(0, 4).map((n) => n.target.join(" ")),
            ]),
          );
        }
        results.push({
          name,
          width,
          theme,
          ...check,
          errors: [...new Set(errors)],
          issues,
        });
        if (
          errors.length ||
          check.overflow > 1 ||
          !check.heading ||
          issues.length
        ) {
          console.log(JSON.stringify(results.at(-1)));
          process.exitCode = 1;
        }
      }
    }
    await context.close();
  }
} finally {
  await browser.close();
  write(dest + "/results.json", JSON.stringify(results, null, 1) + "\n");
}
