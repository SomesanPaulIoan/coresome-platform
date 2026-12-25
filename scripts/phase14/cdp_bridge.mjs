#!/usr/bin/env node

import http from "node:http";
import process from "node:process";
import { chromium } from "../../web/node_modules/@playwright/test/index.mjs";

const cdpUrl = process.env.CORESOME_CDP_URL ?? "http://127.0.0.1:9222";
const bind = process.env.CORESOME_BRIDGE_BIND ?? "127.0.0.1";
const port = Number(process.env.CORESOME_BRIDGE_PORT ?? "9333");
const token = process.env.CORESOME_BRIDGE_TOKEN ?? "";
const publicOrigin = "https://coresome.eu";
const privateOrigin = "http://100.119.169.43:8443";
const inertPath = "/robots.txt";
const allowedGatewayOrigins = new Set([
  "https://coresome.eu",
  "https://jupyter.coresome.eu",
]);

if (!token || token.length < 32) {
  throw new Error("CORESOME_BRIDGE_TOKEN must be at least 32 characters");
}

const browser = await chromium.connectOverCDP(cdpUrl);
const context = browser.contexts()[0];
if (!context) throw new Error("CDP browser context is unavailable");

async function publicPage() {
  let page = context.pages().find((item) => {
    try {
      const url = new URL(item.url());
      return url.origin === publicOrigin && url.pathname === inertPath;
    } catch {
      return false;
    }
  });
  if (!page) {
    page = await context.newPage();
  }
  if (page.url() !== `${publicOrigin}${inertPath}`) {
    await page.goto(`${publicOrigin}${inertPath}`, {
      waitUntil: "domcontentloaded",
      timeout: 30_000,
    });
  }
  return page;
}

async function privatePage() {
  let page = context.pages().find((item) => {
    try {
      const url = new URL(item.url());
      return url.origin === privateOrigin && url.pathname === inertPath;
    } catch {
      return false;
    }
  });
  if (!page) page = await context.newPage();
  if (page.url() !== `${privateOrigin}${inertPath}`) {
    await page.goto(`${privateOrigin}${inertPath}`, {
      waitUntil: "domcontentloaded",
      timeout: 30_000,
    });
  }
  return page;
}

async function browserRequest(page, method, path, rawBody, headers = {}) {
  if (!path.startsWith("/")) throw new Error("request path must be absolute");
  const result = await page.evaluate(
    async ({ method, path, bodyBase64, headers }) => {
      const cookie = (name) =>
        document.cookie
          .split(";")
          .map((part) => part.trim())
          .find((part) => part.startsWith(`${name}=`))
          ?.split("=")
          .slice(1)
          .join("=") ?? "";
      const requestHeaders = {
        Accept: "application/json, */*",
        Origin: window.location.origin,
        ...headers,
      };
      if (!["GET", "HEAD"].includes(method.toUpperCase())) {
        const csrf = cookie("coresome_csrf");
        if (csrf && !requestHeaders["X-CSRF-Token"]) {
          requestHeaders["X-CSRF-Token"] = decodeURIComponent(csrf);
        }
      }
      let body;
      if (bodyBase64) {
        const binary = atob(bodyBase64);
        const bytes = new Uint8Array(binary.length);
        for (let index = 0; index < binary.length; index += 1) {
          bytes[index] = binary.charCodeAt(index);
        }
        body = bytes;
      }
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 45_000);
      let response;
      try {
        response = await fetch(path, {
          method,
          credentials: "same-origin",
          headers: requestHeaders,
          body,
          redirect: "manual",
          signal: controller.signal,
        });
      } finally {
        clearTimeout(timeout);
      }
      const bytes = new Uint8Array(await response.arrayBuffer());
      let encoded = "";
      for (let offset = 0; offset < bytes.length; offset += 0x8000) {
        encoded += String.fromCharCode(...bytes.subarray(offset, offset + 0x8000));
      }
      return {
        status: response.status,
        headers: {
          contentType: response.headers.get("content-type") ?? "",
          location: response.headers.get("location") ?? "",
        },
        bodyBase64: btoa(encoded),
      };
    },
    {
      method,
      path,
      bodyBase64: rawBody?.toString("base64") ?? "",
      headers,
    },
  );
  return result;
}

async function grantUrl(page, deploymentId, tool) {
  const body = Buffer.from(JSON.stringify({ tool }), "utf8");
  const response = await browserRequest(
    page,
    "POST",
    `/api/v1/instances/${encodeURIComponent(deploymentId)}/workspace/grants`,
    body,
    { "Content-Type": "application/json" },
  );
  const payload = JSON.parse(Buffer.from(response.bodyBase64, "base64").toString("utf8"));
  if (![200, 201].includes(response.status) || !payload.connect_url) {
    throw new Error(`${tool} grant failed: HTTP ${response.status}`);
  }
  const url = new URL(payload.connect_url);
  if (!allowedGatewayOrigins.has(url.origin)) {
    throw new Error(`${tool} grant returned an unexpected origin`);
  }
  return payload.connect_url;
}

async function consumeGrant(urlText, expectedPathPrefix = "/w/") {
  const url = new URL(urlText);
  if (!allowedGatewayOrigins.has(url.origin)) {
    throw new Error("gateway grant origin is not allowlisted");
  }
  const page = await context.newPage();
  try {
    await page.goto(urlText, { waitUntil: "domcontentloaded", timeout: 30_000 });
    await page.waitForURL(
      (candidate) => candidate.pathname.startsWith(expectedPathPrefix),
      { timeout: 30_000, waitUntil: "domcontentloaded" },
    );
    return { origin: new URL(page.url()).origin, pathname: new URL(page.url()).pathname };
  } finally {
    await page.close();
  }
}

async function terminalProbe(deploymentId, marker) {
  if (!/^[A-Z0-9_-]{8,80}$/.test(marker)) throw new Error("invalid terminal marker");
  const page = await publicPage();
  const connectUrl = await grantUrl(page, deploymentId, "terminal");
  const terminalPage = await context.newPage();
  try {
    await terminalPage.goto(connectUrl, { waitUntil: "domcontentloaded", timeout: 30_000 });
    await terminalPage.waitForURL(
      (candidate) => candidate.pathname.startsWith(`/w/${deploymentId}/terminal`),
      { timeout: 30_000, waitUntil: "domcontentloaded" },
    );
    await terminalPage.locator(".connection-state.connected").first().waitFor({ timeout: 30_000 });
    const input = terminalPage.locator(".terminal-pane.active .xterm-helper-textarea").first();
    await input.focus();
    await terminalPage.keyboard.insertText(
      `printf '${marker}' > /workspace/phase14-terminal-marker.txt`,
    );
    await terminalPage.keyboard.press("Enter");
    await terminalPage.waitForTimeout(1200);
    return { connected: true };
  } finally {
    await terminalPage.close();
  }
}

async function jupyterProbe(deploymentId, expectedDevices, marker) {
  if (!/^[A-Z0-9_-]{8,80}$/.test(marker)) throw new Error("invalid Jupyter marker");
  const page = await publicPage();
  const connectUrl = await grantUrl(page, deploymentId, "jupyter");
  const jupyterPage = await context.newPage();
  try {
    await jupyterPage.goto(connectUrl, { waitUntil: "domcontentloaded", timeout: 30_000 });
    await jupyterPage.waitForURL(
      (candidate) => candidate.origin === "https://jupyter.coresome.eu",
      { timeout: 30_000, waitUntil: "domcontentloaded" },
    );
    await jupyterPage.locator(".jp-LabShell").waitFor({ timeout: 60_000 });
    const result = await jupyterPage.evaluate(
      async ({ expectedDevices, marker }) => {
        const base = window.location.pathname.match(/^\/workspace\/[0-9a-f]{32}\//)?.[0];
        if (!base) throw new Error("Jupyter base URL was not found");
        const xsrf = document.cookie
          .split(";")
          .map((part) => part.trim())
          .find((part) => part.startsWith("_xsrf="))
          ?.split("=")
          .slice(1)
          .join("=") ?? "";
        const request = async (relative, options = {}) => {
          const response = await fetch(base + relative, {
            credentials: "same-origin",
            ...options,
            headers: {
              ...(options.body ? { "Content-Type": "application/json" } : {}),
              ...(xsrf ? { "X-XSRFToken": decodeURIComponent(xsrf) } : {}),
              ...(options.headers ?? {}),
            },
          });
          if (!response.ok) throw new Error(`${relative}: HTTP ${response.status}`);
          return response.json().catch(() => ({}));
        };
        const kernel = await request("api/kernels", {
          method: "POST",
          body: JSON.stringify({ name: "python3" }),
        });
        const sessionId = crypto.randomUUID();
        const messageId = crypto.randomUUID();
        const scheme = window.location.protocol === "https:" ? "wss:" : "ws:";
        const output = await new Promise((resolve, reject) => {
          const socket = new WebSocket(
            `${scheme}//${window.location.host}${base}api/kernels/${kernel.id}/channels?session_id=${sessionId}`,
          );
          let text = "";
          const timeout = setTimeout(() => {
            socket.close();
            reject(new Error("kernel timeout"));
          }, 45_000);
          socket.onopen = () =>
            socket.send(
              JSON.stringify({
                header: {
                  msg_id: messageId,
                  username: "phase14",
                  session: sessionId,
                  msg_type: "execute_request",
                  version: "5.3",
                  date: new Date().toISOString(),
                },
                parent_header: {},
                metadata: {},
                content: {
                  code: `import pathlib, torch; assert torch.cuda.is_available(); assert torch.cuda.device_count() == ${Number(expectedDevices)}; print('${marker}', torch.__version__, torch.cuda.device_count()); pathlib.Path('/workspace/jupyter-marker.txt').write_text('${marker}')`,
                  silent: false,
                  store_history: false,
                  user_expressions: {},
                  allow_stdin: false,
                  stop_on_error: true,
                },
                buffers: [],
                channel: "shell",
              }),
            );
          socket.onmessage = (event) => {
            const message = JSON.parse(event.data);
            if (message.parent_header?.msg_id !== messageId) return;
            if (message.header?.msg_type === "stream") text += message.content.text;
            if (message.header?.msg_type === "error") reject(new Error(message.content.evalue));
            if (message.header?.msg_type === "execute_reply") {
              clearTimeout(timeout);
              socket.close();
              if (message.content.status !== "ok") reject(new Error(message.content.evalue));
              else resolve(text);
            }
          };
          socket.onerror = () => reject(new Error("kernel websocket failed"));
        });
        return { output };
      },
      { expectedDevices, marker },
    );
    return { connected: true, output: String(result.output || "").trim().slice(0, 300) };
  } finally {
    await jupyterPage.close();
  }
}

function json(response, status, payload) {
  const body = Buffer.from(JSON.stringify(payload));
  response.writeHead(status, {
    "Content-Type": "application/json",
    "Content-Length": body.length,
  });
  response.end(body);
}

async function readJson(request) {
  const chunks = [];
  let size = 0;
  for await (const chunk of request) {
    size += chunk.length;
    if (size > 4 * 1024 * 1024) throw new Error("bridge request too large");
    chunks.push(chunk);
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8") || "{}");
}

const server = http.createServer(async (request, response) => {
  try {
    if (request.headers["x-bridge-token"] !== token) {
      json(response, 401, { error: "bridge authorization required" });
      return;
    }
    const path = new URL(request.url, "http://127.0.0.1").pathname;
    const body = await readJson(request);
    if (path === "/healthz") {
      json(response, 200, { ok: true });
      return;
    }
    if (path === "/request") {
      const page = body.surface === "admin" ? await privatePage() : await publicPage();
      const raw = body.body_base64 ? Buffer.from(body.body_base64, "base64") : null;
      json(
        response,
        200,
        await browserRequest(page, body.method || "GET", body.path, raw, body.headers || {}),
      );
      return;
    }
    if (path === "/consume") {
      json(response, 200, await consumeGrant(body.url, body.expected_prefix || "/w/"));
      return;
    }
    if (path === "/terminal-probe") {
      json(response, 200, await terminalProbe(body.deployment_id, body.marker));
      return;
    }
    if (path === "/jupyter-probe") {
      json(
        response,
        200,
        await jupyterProbe(body.deployment_id, Number(body.expected_devices || 1), body.marker),
      );
      return;
    }
    if (path === "/shutdown") {
      json(response, 200, { stopping: true });
      setImmediate(async () => {
        server.close();
        await browser.close().catch(() => {});
        process.exit(0);
      });
      return;
    }
    json(response, 404, { error: "not found" });
  } catch (error) {
    json(response, 500, { error: String(error?.message || error).slice(0, 300) });
  }
});

server.listen(port, bind, () => {
  process.stdout.write(`PHASE14_CDP_BRIDGE_READY ${bind}:${port}\n`);
});

process.on("SIGTERM", async () => {
  server.close();
  await browser.close().catch(() => {});
  process.exit(0);
});
