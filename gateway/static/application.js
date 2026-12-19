(function () {
  "use strict";
  const base = window.location.pathname.replace(/\/$/, "");
  const $ = (id) => document.getElementById(id);
  let meta = null;
  let pollTimer = null;
  let activeJob = null;
  let uploadedImage = "";
  let syncedWorkflow = "";
  let currentView = "create";
  let fileView = "output";
  let fileEntries = [];
  let selectedFiles = new Set();
  let storage = null;
  const uploadTasks = new Map();
  const FILE_ROOTS = { input: "/ComfyUI/input", output: "/ComfyUI/output" };
  const UPLOAD_IDS_KEY = "coresome-app-upload-ids-v1";
  const MAX_UPLOAD_BYTES = 8 * 1024 * 1024 * 1024;

  function preferredTheme() {
    var preference = localStorage.getItem("coresome-theme-preference") || "system";
    if (preference !== "light" && preference !== "dark" && preference !== "system") preference = "system";
    return preference === "system"
      ? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light")
      : preference;
  }
  function applyTheme(theme, preference) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("coresome-theme", theme);
    if (preference) localStorage.setItem("coresome-theme-preference", preference);
    document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f7f9fc" : "#05070e";
    var current = localStorage.getItem("coresome-theme-preference") || "system";
    $("theme-toggle").textContent = current === "system" ? "System" : theme === "light" ? "Light" : "Dark";
  }
  applyTheme(preferredTheme());
  $("theme-toggle").addEventListener("click", () => {
    var current = localStorage.getItem("coresome-theme-preference") || "system";
    var order = ["system", "light", "dark"];
    var next = order[(order.indexOf(current) + 1) % order.length];
    applyTheme(next === "system" ? (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light") : next, next);
  });
  window.addEventListener("storage", function (event) {
    if (event.key === "coresome-theme-preference" || event.key === "coresome-theme") applyTheme(preferredTheme());
  });

  async function request(path, options) {
    const response = await fetch(base + "/proxy" + path, { credentials: "same-origin", ...options });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.message || payload.error || "Application request failed");
    return payload;
  }
  function csrfToken() {
    const cookie = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("coresome_csrf_"));
    return cookie ? decodeURIComponent(cookie.slice(cookie.indexOf("=") + 1)) : "";
  }
  async function fileRequest(path, options) {
    const { json, headers: extraHeaders, ...fetchOptions } = options || {};
    const method = String(fetchOptions.method || "GET").toUpperCase();
    const headers = new Headers(extraHeaders || {});
    let body = fetchOptions.body;
    if (json !== undefined) {
      headers.set("Content-Type", "application/json");
      body = JSON.stringify(json);
    }
    if (method !== "GET" && method !== "HEAD") headers.set("X-Coresome-CSRF", csrfToken());
    const response = await fetch(base + "/files" + path, {
      ...fetchOptions,
      method,
      headers,
      body,
      credentials: "same-origin",
    });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.message || payload.error || "File request failed");
    return payload;
  }
  function fileDownloadUrl(path, inline, cacheBust) {
    const params = new URLSearchParams({ path });
    if (inline) params.set("inline", "1");
    if (cacheBust) params.set("v", String(Date.now()));
    return base + "/files/download?" + params.toString();
  }
  function formatSpeed(bytesPerSecond) {
    const value = Number(bytesPerSecond || 0);
    if (!Number.isFinite(value) || value <= 0) return "—";
    return bytes(value) + "/s";
  }
  function setFilesMessage(text, error) {
    const node = $("files-message");
    node.textContent = text || "";
    node.className = "message files-message" + (text ? " show" : "") + (error ? " error" : "");
  }
  function imageExtension(name) {
    return /.(png|jpe?g|webp|gif)$/i.test(String(name || ""));
  }
  function videoExtension(name) {
    return /.(webm|mp4)$/i.test(String(name || ""));
  }
  function setSourceFile(file) {
    if (!file || !imageExtension(file.name)) {
      $("source-file-note").textContent = "Choose a PNG, JPEG or WebP image.";
      return;
    }
    const transfer = new DataTransfer();
    transfer.items.add(file);
    $("comfy-image").files = transfer.files;
    uploadedImage = "";
    $("source-file-note").textContent = file.name + " · " + bytes(file.size) + " · " + formatSpeed(0);
  }
  function el(tag, text, className) {
    const node = document.createElement(tag);
    if (text !== undefined) node.textContent = text;
    if (className) node.className = className;
    return node;
  }
  function bytes(value) {
    const n = Number(value || 0);
    if (!n) return "0 MB";
    if (n >= 1024 ** 3) return (n / 1024 ** 3).toFixed(1) + " GB";
    if (n >= 1024 ** 2) return (n / 1024 ** 2).toFixed(1) + " MB";
    return Math.round(n / 1024) + " KB";
  }
  function message(text, error) {
    const node = $("message");
    node.textContent = text || "";
    node.className = "message" + (text ? " show" : "") + (error ? " error" : "");
  }
  function modelById(id) {
    return (meta.models || []).find((model) => model.id === id);
  }
  function renderModels() {
    const root = $("models");
    root.replaceChildren();
    for (const model of meta.models || []) {
      const preDownloaded = model.readiness === "pre_downloaded" || model.source === "shared-cache";
      const card = el("article", undefined, "model");
      const badge = el("span", model.license || "License not listed", "pill");
      card.appendChild(badge);
      card.appendChild(el("h3", model.name || model.id));
      card.appendChild(el("p", model.description || ""));
      const metaRow = el("div", undefined, "model-meta");
      const total = model.total_bytes || model.size_bytes || 0;
      metaRow.appendChild(el("span", preDownloaded ? "Shared read-only · 0 SSD quota" : bytes(total)));
      const state = preDownloaded ? "Pre-downloaded" : model.state === "ready" ? "Installed" : model.state === "verifying" ? "Verifying" : model.state === "downloading" ? (model.status || "Downloading") : model.state === "failed" ? "Needs attention" : "Not downloaded";
      metaRow.appendChild(el("span", state));
      card.appendChild(metaRow);
      const progress = el("div", undefined, "progress");
      const bar = el("i");
      const downloaded = Number(model.bytes_downloaded || 0);
      const expected = Number(model.total_bytes || total || 0);
      const percent = expected ? Math.max(0, Math.min(100, downloaded * 100 / expected)) : 0;
      bar.style.width = percent + "%";
      bar.setAttribute("role", "progressbar");
      bar.setAttribute("aria-label", `${model.name || model.id} download progress`);
      bar.setAttribute("aria-valuemin", "0");
      bar.setAttribute("aria-valuemax", "100");
      bar.setAttribute("aria-valuenow", String(Math.round(percent)));
      progress.appendChild(bar);
      card.appendChild(progress);
      if (model.error) card.appendChild(el("p", model.error));
      const actions = el("div", undefined, "model-actions");
      actions.appendChild(el("span", expected ? bytes(downloaded) + " / " + bytes(expected) : "", "note"));
      if (!preDownloaded && model.state !== "ready" && !model.installed_elsewhere) {
        const button = el("button", model.state === "downloading" || model.state === "verifying" ? "Working…" : model.state === "failed" ? "Retry download" : downloaded ? "Resume download" : "Download model", "secondary");
        button.type = "button";
        button.disabled = model.state === "downloading" || model.state === "verifying";
        button.addEventListener("click", async () => {
          button.disabled = true;
          message("Starting model download…");
          try {
            await request("/api/models/download", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ model_id: model.id }) });
            await refresh();
          } catch (error) {
            message(error.message, true);
            button.disabled = false;
          }
        });
        actions.appendChild(button);
      } else {
        actions.appendChild(el("span", preDownloaded ? "Ready · no download required" : "Ready to use", "status ok"));
      }
      card.appendChild(actions);
      root.appendChild(card);
    }
  }
  function syncComfyFields(resetDefaults) {
    const workflow = $("comfy-workflow").value;
    const workflowChanged = workflow !== syncedWorkflow;
    const isVideo = workflow === "text_to_video";
    const needsImage = workflow === "image_to_image" || workflow === "upscale";
    $("comfy-image-wrap").classList.toggle("hidden", !needsImage);
    $("comfy-frame-wrap").classList.toggle("hidden", !isVideo);
    $("comfy-denoise-wrap").classList.toggle("hidden", workflow !== "image_to_image");
    $("comfy-size-row").classList.toggle("hidden", workflow === "upscale");
    $("comfy-steps-row").classList.toggle("hidden", workflow === "upscale");
    $("comfy-aspect-wrap").classList.toggle("hidden", workflow === "upscale");
    $("comfy-resolution-meta").classList.toggle("hidden", workflow === "upscale");
    $("comfy-prompt").closest("label").classList.toggle("hidden", workflow === "upscale");
    $("comfy-negative").closest("label").classList.toggle("hidden", workflow === "upscale");
    $("comfy-prompt").required = workflow !== "upscale";
    for (const input of [$("comfy-width"), $("comfy-height")]) {
      input.min = isVideo ? "240" : "256";
      input.max = isVideo ? (input.id === "comfy-width" ? "832" : "480") : "1024";
      input.step = isVideo ? "16" : "64";
    }
    if (resetDefaults || workflowChanged) {
      $("comfy-width").value = isVideo ? "480" : "512";
      $("comfy-height").value = isVideo ? "320" : "512";
      $("comfy-steps").value = "20";
    }
    const currentModel = modelById($("comfy-model").value);
    const compatible = (meta.models || []).find((model) => (model.workflows || []).includes(workflow));
    if (compatible && (!currentModel || !(currentModel.workflows || []).includes(workflow))) $("comfy-model").value = compatible.id;
    syncedWorkflow = workflow;
    syncModelControls(resetDefaults);
  }
  function syncModelControls(resetDefaults) {
    const model = modelById($("comfy-model").value) || {};
    const sdxl = model.id === "sdxl-base-1.0";
    const isVideo = $("comfy-workflow").value === "text_to_video";
    if (!isVideo) {
      for (const input of [$("comfy-width"), $("comfy-height")]) {
        input.min = sdxl ? "512" : "256";
        input.max = sdxl ? "1536" : "1024";
        input.step = "64";
      }
      if (sdxl && (resetDefaults || Number($("comfy-width").value) < 512)) {
        $("comfy-width").value = "1024";
        $("comfy-height").value = "1024";
      }
    }
    updateResolutionLabel();
  }
  function updateResolutionLabel() {
    $("comfy-resolution-label").textContent = $("comfy-width").value + " × " + $("comfy-height").value;
  }
  function applyAspect() {
    const model = modelById($("comfy-model").value) || {};
    const sdxl = model.id === "sdxl-base-1.0";
    const isVideo = $("comfy-workflow").value === "text_to_video";
    const ratio = $("comfy-aspect").value;
    let width = isVideo ? 480 : sdxl ? 1024 : 512;
    let height = isVideo ? 320 : sdxl ? 1024 : 512;
    if (ratio === "4:3") { if (isVideo) { width = 640; height = 480; } else { height = Math.round(width * 0.75 / 64) * 64; } }
    if (ratio === "16:9") { if (isVideo) { width = 832; height = 464; } else { height = Math.round(width * 9 / 16 / 64) * 64; } }
    if (ratio === "3:4") { if (isVideo) { width = 368; height = 480; } else { height = Math.round(width * 4 / 3 / 64) * 64; } }
    $("comfy-width").value = String(width);
    $("comfy-height").value = String(height);
    updateResolutionLabel();
  }
  function renderControls() {
    const isComfy = meta.kind === "comfyui";
    $("comfy-form").classList.toggle("hidden", !isComfy);
    $("ollama-form").classList.toggle("hidden", isComfy);
    if (isComfy) {
      const workflowLabels = {
        text_to_image: "Generate image",
        image_to_image: "Transform an image",
        upscale: "Upscale an image",
        text_to_video: "Generate a short video",
      };
      const workflowSelect = $("comfy-workflow");
      const currentWorkflow = workflowSelect.value;
      workflowSelect.replaceChildren();
      for (const workflow of meta.workflows || []) {
        const option = el("option", workflowLabels[workflow] || workflow);
        option.value = workflow;
        workflowSelect.appendChild(option);
      }
      if ((meta.workflows || []).includes(currentWorkflow)) workflowSelect.value = currentWorkflow;
      else if ((meta.workflows || []).includes("text_to_image")) workflowSelect.value = "text_to_image";
      else if ((meta.workflows || []).includes("text_to_video")) workflowSelect.value = "text_to_video";
      const select = $("comfy-model");
      select.replaceChildren();
      for (const model of meta.models || []) {
        const option = el("option", model.name);
        option.value = model.id;
        select.appendChild(option);
      }
      if (meta.selected_model_id && (meta.models || []).some((item) => item.id === meta.selected_model_id)) {
        select.value = meta.selected_model_id;
      }
      syncComfyFields(false);
    } else {
      const select = $("ollama-model");
      select.replaceChildren();
      for (const model of (meta.models || []).filter((item) => item.state === "ready")) {
        const option = el("option", model.name);
        option.value = model.id;
        select.appendChild(option);
      }
      if (!select.options.length) {
        const option = el("option", "Download a model first");
        option.value = "";
        select.appendChild(option);
      }
    }
  }
  async function refresh() {
    try {
      meta = await request("/api/meta");
      $("app-name").textContent = meta.name || "Application workspace";
      document.title = `${meta.name || "Application workspace"} · Coresome.ai`;
      $("headline").textContent = meta.kind === "comfyui"
        ? (meta.profile === "video" ? "Generate short videos" : "Generate and transform images")
        : "Run local language models";
      $("subtitle").textContent = meta.kind === "comfyui"
        ? (meta.profile === "video"
          ? "Use the approved Wan text-to-video workflow on your allocated GPU."
          : "Use the approved Stable Diffusion workflows on your allocated GPU.")
        : "Download a supported model, chat in your browser, or use the loopback API in Web Terminal.";
      const status = $("status");
      status.textContent = meta.upstream_healthy ? "Application ready" : "Starting application";
      status.className = "status " + (meta.upstream_healthy ? "ok" : "");
      $("setup-title").textContent = meta.kind === "comfyui" ? "Create" : "Chat with Ollama";
      renderModels();
      renderControls();
      $("files-view").classList.toggle("hidden", meta.kind !== "comfyui");
      if (meta.kind === "comfyui" && !fileEntries.length && fileView !== "output") {
        fileView = "output";
        configureFileView();
        void loadFiles();
      }
      const pending = (meta.models || []).some((model) => ["downloading", "verifying"].includes(model.state));
      clearTimeout(pollTimer);
      if (pending || !meta.upstream_healthy) pollTimer = setTimeout(refresh, 1800);
    } catch (error) {
      $("status").textContent = "Unavailable";
      $("status").className = "status bad";
      message(error.message, true);
      pollTimer = setTimeout(refresh, 3000);
    }
  }
  function showGenerationProgress(text) {
    const panel = $("result-panel");
    panel.replaceChildren();
    panel.className = "panel results has-output";
    const box = el("div", undefined, "generation-progress");
    box.appendChild(el("strong", text || "Running on GPU"));
    const progress = el("progress");
    progress.removeAttribute("value");
    progress.setAttribute("aria-label", "Generation in progress");
    box.appendChild(progress);
    box.appendChild(el("span", "The preview appears automatically when the workflow completes.", "note"));
    panel.appendChild(box);
  }
  function showResult(media, job) {
    const panel = $("result-panel");
    panel.replaceChildren();
    panel.className = "panel results has-output";
    const relative = [media.subfolder, media.filename].filter(Boolean).join("/");
    const outputPath = relative ? "/ComfyUI/output/" + relative : "";
    const inlineUrl = outputPath
      ? fileDownloadUrl(outputPath, true, true)
      : base + "/proxy/" + media.url;
    const downloadUrl = outputPath
      ? fileDownloadUrl(outputPath, false)
      : base + "/proxy/" + media.url;
    const wrap = el("div", undefined, "result-media");
    const item = el("figure");
    if (media.kind === "video") {
      const video = el("video");
      video.controls = true;
      video.playsInline = true;
      video.preload = "metadata";
      video.src = inlineUrl;
      item.appendChild(video);
    } else {
      const image = el("img");
      image.alt = "Generated output";
      image.src = inlineUrl;
      item.appendChild(image);
    }
    const link = el("a", "Download result", "download");
    link.href = downloadUrl;
    link.download = media.filename || "coresome-result";
    item.appendChild(link);
    wrap.appendChild(item);
    panel.appendChild(wrap);
    const metaRow = el("div", undefined, "result-meta");
    if (media.filename) metaRow.appendChild(el("span", media.filename));
    if (job && job.created_at && job.finished_at) {
      metaRow.appendChild(el("span", "Generated in " + Math.max(0, job.finished_at - job.created_at).toFixed(1) + " s"));
    }
    if (job && job.model_id) metaRow.appendChild(el("span", "Model: " + job.model_id));
    panel.appendChild(metaRow);
  }
  async function pollJob(id) {
    try {
      const job = await request("/api/jobs/" + encodeURIComponent(id));
      const state = job.state === "succeeded" ? "Generation complete" : job.state === "failed" ? (job.error || "Generation failed") : job.state === "running" ? "Running on GPU" : "Queued";
      message(state, job.state === "failed");
      if (job.state === "running" || job.state === "queued") showGenerationProgress(state);
      if (job.state === "succeeded" && job.outputs && job.outputs.length) {
        const output = job.outputs[0];
        showResult({ ...output, url: base + "/proxy/" + output.url }, job);
        activeJob = null;
        $("comfy-run").disabled = false;
        if (fileView === "output" || fileView === "all") void loadFiles();
        return;
      }
      if (job.state === "failed") {
        const panel = $("result-panel");
        panel.replaceChildren(el("strong", "Generation failed"), el("p", job.error || "The workflow could not complete.", "note"));
        activeJob = null;
        $("comfy-run").disabled = false;
        return;
      }
      setTimeout(() => pollJob(id), 1000);
    } catch (error) {
      message(error.message, true);
      activeJob = null;
      $("comfy-run").disabled = false;
    }
  }

  function uploadRecords() {
    try {
      const value = JSON.parse(localStorage.getItem(UPLOAD_IDS_KEY) || "{}");
      return value && typeof value === "object" ? value : {};
    } catch (_error) {
      return {};
    }
  }
  function uploadFingerprint(file) {
    return [file.name, file.size, file.lastModified, file.type].join("|");
  }
  function uploadIdFor(file) {
    const records = uploadRecords();
    const key = uploadFingerprint(file);
    if (/^[a-f0-9]{32}$/.test(records[key] || "")) return records[key];
    const random = crypto.getRandomValues(new Uint8Array(16));
    const id = Array.from(random, (value) => value.toString(16).padStart(2, "0")).join("");
    records[key] = id;
    localStorage.setItem(UPLOAD_IDS_KEY, JSON.stringify(records));
    return id;
  }
  function forgetUploadId(file) {
    const records = uploadRecords();
    delete records[uploadFingerprint(file)];
    localStorage.setItem(UPLOAD_IDS_KEY, JSON.stringify(records));
  }
  async function uploadFileChunked(file, onProgress, signal) {
    if (file.size <= 0) throw new Error("Empty files cannot be uploaded.");
    if (file.size > MAX_UPLOAD_BYTES) throw new Error("This file is larger than the 8 GB single-file upload limit.");
    const uploadId = uploadIdFor(file);
    const initialized = await fileRequest("/uploads/init", {
      method: "POST",
      json: {
        upload_id: uploadId,
        name: file.name,
        size: file.size,
        directory: "input",
      },
      signal,
    });
    let offset = Number(initialized.offset || 0);
    if (offset > file.size) {
      await fileRequest("/uploads/" + uploadId, { method: "DELETE", signal });
      forgetUploadId(file);
      return uploadFileChunked(file, onProgress, signal);
    }
    if (initialized.completed && offset === file.size) {
      forgetUploadId(file);
      return {
        finalized: true,
        entry: {
          name: String(initialized.path || "").split("/").pop() || file.name,
          path: initialized.path,
          size: file.size,
        },
      };
    }
    const chunkSize = Math.max(
      65536,
      Math.min(4 * 1024 * 1024, Number(initialized.max_chunk_bytes || 4 * 1024 * 1024)),
    );
    let speed = 0;
    onProgress({ uploaded: offset, total: file.size, speed });
    while (offset < file.size) {
      if (signal && signal.aborted) throw new DOMException("Upload cancelled", "AbortError");
      const end = Math.min(file.size, offset + chunkSize);
      const params = new URLSearchParams({
        name: file.name,
        directory: "input",
        offset: String(offset),
        size: String(file.size),
        final: end === file.size ? "true" : "false",
      });
      const startedAt = performance.now();
      const result = await fileRequest("/uploads/" + uploadId + "?" + params.toString(), {
        method: "PUT",
        headers: { "Content-Type": "application/octet-stream" },
        body: file.slice(offset, end),
        signal,
      });
      const nextOffset = Number(result.offset || end);
      const elapsed = Math.max(0.001, (performance.now() - startedAt) / 1000);
      const instant = Math.max(0, nextOffset - offset) / elapsed;
      speed = speed ? speed * 0.65 + instant * 0.35 : instant;
      offset = nextOffset;
      onProgress({ uploaded: offset, total: file.size, speed });
      if (result.finalized) {
        forgetUploadId(file);
        return result;
      }
    }
    return { finalized: true, entry: { name: file.name, path: "/ComfyUI/input/" + file.name, size: file.size } };
  }
  function renderUploads() {
    const panel = $("transfer-panel");
    const tasks = Array.from(uploadTasks.values());
    panel.replaceChildren();
    panel.classList.toggle("hidden", !tasks.length || fileView === "output");
    if (!tasks.length || fileView === "output") return;
    for (const task of tasks) {
      const row = el("div", undefined, "transfer-row");
      const detail = el("div");
      const nameRow = el("div", undefined, "transfer-name");
      const name = el("strong", task.name);
      name.title = task.name;
      const statusText = task.state === "complete"
        ? bytes(task.total) + " · Complete"
        : task.state === "error"
          ? (task.error || "Interrupted")
          : task.state === "cancelled"
            ? "Cancelled"
            : task.state === "cancelling"
              ? "Cancelling…"
              : bytes(task.uploaded) + " / " + bytes(task.total) + " · " + formatSpeed(task.speed);
      nameRow.appendChild(name);
      nameRow.appendChild(el("span", statusText));
      detail.appendChild(nameRow);
      const progress = el("div", undefined, "transfer-progress");
      const bar = el("i");
      const percent = task.total ? Math.max(0, Math.min(100, task.uploaded * 100 / task.total)) : 0;
      bar.style.width = percent + "%";
      progress.setAttribute("role", "progressbar");
      progress.setAttribute("aria-label", task.name + " upload progress");
      progress.setAttribute("aria-valuemin", "0");
      progress.setAttribute("aria-valuemax", "100");
      progress.setAttribute("aria-valuenow", String(Math.round(percent)));
      progress.appendChild(bar);
      detail.appendChild(progress);
      const controls = el("div", undefined, "transfer-controls");
      if (["queued", "uploading"].includes(task.state)) {
        const cancel = el("button", "Cancel", "secondary");
        cancel.type = "button";
        cancel.addEventListener("click", () => void cancelUpload(task));
        controls.appendChild(cancel);
      } else if (["error", "cancelled"].includes(task.state)) {
        const retry = el("button", task.state === "cancelled" ? "Retry" : "Resume", "secondary");
        retry.type = "button";
        retry.addEventListener("click", () => void runUploadTask(task));
        controls.appendChild(retry);
      }
      row.appendChild(detail);
      row.appendChild(controls);
      panel.appendChild(row);
    }
  }
  async function runUploadTask(task) {
    if (task.state === "uploading" || task.state === "cancelling") return;
    task.state = "uploading";
    task.error = "";
    task.cancelled = false;
    task.controller = new AbortController();
    renderUploads();
    try {
      const result = await uploadFileChunked(
        task.file,
        (progress) => {
          task.uploaded = progress.uploaded;
          task.speed = progress.speed;
          renderUploads();
        },
        task.controller.signal,
      );
      task.uploaded = task.total;
      task.state = "complete";
      task.entry = result.entry;
      renderUploads();
      setFilesMessage(task.name + " uploaded and verified.");
      await loadFiles();
    } catch (error) {
      task.state = task.cancelled ? "cancelled" : "error";
      task.error = task.cancelled ? "Cancelled" : (error.message || "Upload interrupted");
      renderUploads();
      setFilesMessage(task.error, task.state !== "cancelled");
    } finally {
      task.controller = null;
    }
  }
  async function startUploads(files) {
    const selected = Array.from(files || []);
    if (!selected.length) return;
    const tasks = [];
    for (const file of selected) {
      if (uploadTasks.has(uploadIdFor(file))) continue;
      const id = uploadIdFor(file);
      const task = {
        id,
        file,
        name: file.name,
        total: file.size,
        uploaded: 0,
        speed: 0,
        state: "queued",
        error: "",
        controller: null,
        cancelled: false,
      };
      uploadTasks.set(id, task);
      tasks.push(task);
    }
    renderUploads();
    let next = 0;
    async function worker() {
      while (next < tasks.length) {
        const task = tasks[next];
        next += 1;
        await runUploadTask(task);
      }
    }
    await Promise.all(Array.from({ length: Math.min(3, tasks.length) }, () => worker()));
  }
  async function cancelUpload(task) {
    task.cancelled = true;
    task.state = "cancelling";
    renderUploads();
    if (task.controller) task.controller.abort();
    try {
      await fileRequest("/uploads/" + task.id, { method: "DELETE" });
    } catch (_error) {
      // The partial file may already be gone; the upload can still be retried.
    }
    task.state = "cancelled";
    task.error = "Cancelled";
    renderUploads();
  }
  function renderStorage(usage) {
    storage = usage || null;
    const total = Number(storage?.total_bytes || 0);
    const used = Number(storage?.used_bytes || 0);
    const free = Number(storage?.free_bytes || Math.max(0, total - used));
    const percent = total ? Math.max(0, Math.min(100, used * 100 / total)) : 0;
    $("files-capacity-title").textContent = "Encrypted workspace storage";
    $("files-capacity-text").textContent = total
      ? bytes(used) + " used of " + bytes(total) + " · " + bytes(free) + " available"
      : "Capacity unavailable";
    $("files-capacity-bar").style.width = percent + "%";
    $("files-capacity-bar").parentElement.setAttribute("role", "progressbar");
    $("files-capacity-bar").parentElement.setAttribute("aria-label", "Workspace storage used");
    $("files-capacity-bar").parentElement.setAttribute("aria-valuemin", "0");
    $("files-capacity-bar").parentElement.setAttribute("aria-valuemax", "100");
    $("files-capacity-bar").parentElement.setAttribute("aria-valuenow", String(Math.round(percent)));
  }
  function updateFileToolbar() {
    const count = selectedFiles.size;
    $("files-selected-count").textContent = count + " selected";
    $("files-select-all").checked = fileEntries.length > 0 && fileEntries.every((entry) => selectedFiles.has(entry.path));
    $("files-select-all").indeterminate = count > 0 && !$("files-select-all").checked;
    $("files-delete").disabled = count === 0;
    $("files-zip").disabled = count === 0;
    const usable = fileView !== "output"
      ? fileEntries.find((entry) => selectedFiles.has(entry.path) && imageExtension(entry.name) && entry.path.startsWith("/ComfyUI/input/"))
      : null;
    $("files-use").disabled = !usable;
  }
  function renderFiles() {
    const grid = $("files-grid");
    grid.replaceChildren();
    const empty = $("files-empty");
    empty.classList.toggle("hidden", fileEntries.length > 0);
    $("files-empty-copy").textContent = fileView === "output"
      ? "Generate an image or video and it will appear here automatically."
      : "Drop source files here or choose files from your device.";
    for (const entry of fileEntries) {
      const card = el("article", undefined, "file-card" + (selectedFiles.has(entry.path) ? " selected" : ""));
      const preview = el("div", undefined, "file-preview");
      const inline = fileDownloadUrl(entry.path, true, true);
      if (imageExtension(entry.name)) {
        const image = el("img");
        image.loading = "lazy";
        image.decoding = "async";
        image.alt = entry.display_name || entry.name;
        let previewAttempts = 0;
        image.addEventListener("error", () => {
          if (previewAttempts >= 2) return;
          previewAttempts += 1;
          window.setTimeout(() => {
            image.src = fileDownloadUrl(entry.path, true, true);
          }, 350 * previewAttempts);
        });
        image.src = inline;
        preview.appendChild(image);
      } else if (videoExtension(entry.name)) {
        const video = el("video");
        video.controls = true;
        video.preload = "metadata";
        video.playsInline = true;
        video.src = inline;
        preview.appendChild(video);
      } else {
        preview.appendChild(el("span", (entry.name.split(".").pop() || "file").slice(0, 8), "file-kind"));
      }
      card.appendChild(preview);
      const body = el("div", undefined, "file-card-body");
      const title = el("div", undefined, "file-card-title");
      const checkbox = el("input");
      checkbox.type = "checkbox";
      checkbox.checked = selectedFiles.has(entry.path);
      checkbox.setAttribute("aria-label", "Select " + (entry.display_name || entry.name));
      checkbox.addEventListener("change", () => {
        if (checkbox.checked) selectedFiles.add(entry.path);
        else selectedFiles.delete(entry.path);
        card.classList.toggle("selected", checkbox.checked);
        updateFileToolbar();
      });
      const strong = el("strong", entry.display_name || entry.name);
      strong.title = entry.display_name || entry.name;
      title.appendChild(checkbox);
      title.appendChild(strong);
      body.appendChild(title);
      const metaRow = el("div", undefined, "file-card-meta");
      metaRow.appendChild(el("span", bytes(entry.size)));
      const date = entry.modified_at ? new Date(entry.modified_at * 1000) : null;
      metaRow.appendChild(el("span", date && !Number.isNaN(date.getTime()) ? date.toLocaleString() : ""));
      body.appendChild(metaRow);
      const actions = el("div", undefined, "file-card-actions");
      const download = el("a", "Download", "primary");
      download.href = fileDownloadUrl(entry.path, false);
      download.download = entry.name;
      actions.appendChild(download);
      if (fileView !== "output" && imageExtension(entry.name) && entry.path.startsWith("/ComfyUI/input/")) {
        const use = el("button", "Use in workflow");
        use.type = "button";
        use.addEventListener("click", () => {
          uploadedImage = entry.name;
          $("comfy-image").value = "";
          $("source-file-note").textContent = entry.name + " · ready from Inputs";
          $("comfy-workflow").value = "image_to_image";
          syncComfyFields(true);
          $("comfy-prompt").focus();
        });
        actions.appendChild(use);
      }
      const remove = el("button", "Delete");
      remove.type = "button";
      remove.addEventListener("click", () => void deletePaths([entry.path]));
      actions.appendChild(remove);
      body.appendChild(actions);
      card.appendChild(body);
      grid.appendChild(card);
    }
    updateFileToolbar();
  }
  async function loadFiles() {
    try {
      const roots = fileView === "all" ? [FILE_ROOTS.input, FILE_ROOTS.output] : [FILE_ROOTS[fileView]];
      const results = [];
      for (const root of roots) results.push(await fileRequest("/list?path=" + encodeURIComponent(root)));
      renderStorage((results.find((item) => item.storage) || {}).storage);
      fileEntries = results
        .flatMap((result) => result.entries || [])
        .filter((entry) => entry.type === "file")
        .sort((left, right) => Number(right.modified_at || 0) - Number(left.modified_at || 0));
      const available = new Set(fileEntries.map((entry) => entry.path));
      selectedFiles = new Set(Array.from(selectedFiles).filter((path) => available.has(path)));
      renderFiles();
      setFilesMessage("");
    } catch (error) {
      setFilesMessage(error.message || "Files could not be loaded.", true);
    }
  }
  async function deletePaths(paths) {
    if (!paths || !paths.length) return;
    if (!window.confirm("Delete " + paths.length + " selected file" + (paths.length === 1 ? "" : "s") + "? This cannot be undone.")) return;
    try {
      const result = await fileRequest("/delete", { method: "POST", json: { paths } });
      for (const path of paths) selectedFiles.delete(path);
      if (result.storage) renderStorage(result.storage);
      setFilesMessage(result.deleted + " file" + (result.deleted === 1 ? "" : "s") + " deleted.");
      await loadFiles();
    } catch (error) {
      setFilesMessage(error.message || "Files could not be deleted.", true);
    }
  }
  async function downloadZip() {
    const paths = Array.from(selectedFiles);
    if (!paths.length) return;
    $("files-zip").disabled = true;
    setFilesMessage("Preparing ZIP download…");
    try {
      const result = await fileRequest("/archive", { method: "POST", json: { paths } });
      const link = document.createElement("a");
      link.href = result.url;
      link.download = (fileView === "input" ? "comfyui-inputs" : fileView === "output" ? "comfyui-outputs" : "coresome-assets") + ".zip";
      document.body.appendChild(link);
      link.click();
      link.remove();
      setFilesMessage("ZIP download started for " + result.count + " file" + (result.count === 1 ? "" : "s") + ".");
    } catch (error) {
      setFilesMessage(error.message || "The ZIP download could not start.", true);
    } finally {
      updateFileToolbar();
    }
  }
  function configureFileView() {
    const input = fileView === "input";
    const output = fileView === "output";
    const all = fileView === "all";
    $("files-title").textContent = input ? "Inputs" : output ? "Outputs" : "All files";
    $("files-description").textContent = input
      ? "Drag and drop source files. Uploads resume in bounded chunks."
      : output
        ? "Generated assets appear automatically. Preview, download or reuse them as inputs."
        : "Inputs and generated outputs from the same encrypted workspace.";
    $("files-upload-button").classList.toggle("hidden", output);
    $("files-drop-zone").classList.toggle("hidden", output);
    $("files-use").classList.toggle("hidden", output);
    fileEntries = [];
    selectedFiles = new Set();
    $("files-grid").replaceChildren();
    $("files-empty").classList.add("hidden");
    renderUploads();
    updateFileToolbar();
    setFilesMessage("Loading files…");
  }
  function setView(view) {
    if (view === "create") {
      $("comfy-prompt").focus();
      return;
    }
    if (!["inputs", "outputs", "all"].includes(view)) return;
    for (const button of $("app-tabs").querySelectorAll("button[data-view]")) {
      button.setAttribute("aria-selected", String(button.dataset.view === view));
    }
    fileView = view === "inputs" ? "input" : view === "outputs" ? "output" : "all";
    selectedFiles = new Set();
    configureFileView();
    void loadFiles();
  }
  $("comfy-workflow").addEventListener("change", () => syncComfyFields(true));
  $("comfy-model").addEventListener("change", () => {
    const model = modelById($("comfy-model").value);
    const video = $("comfy-workflow").value === "text_to_video";
    if (model && !(model.workflows || []).includes($("comfy-workflow").value)) message(video ? "Select a model qualified for video generation." : "Select a model qualified for this image workflow.", true);
    else message("");
    syncModelControls(true);
  });
  $("comfy-aspect").addEventListener("change", applyAspect);
  for (const input of [$("comfy-width"), $("comfy-height")]) input.addEventListener("input", updateResolutionLabel);
  $("comfy-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (activeJob) return;
    const workflow = $("comfy-workflow").value;
    const model = modelById($("comfy-model").value);
    if (!model || model.state !== "ready") { message("Download and verify the selected model first.", true); return; }
    if (!(model.workflows || []).includes(workflow)) { message("The selected model does not support this workflow.", true); return; }
    const needsImage = workflow === "image_to_image" || workflow === "upscale";
    if (needsImage) {
      const file = $("comfy-image").files && $("comfy-image").files[0];
      if (!file && !uploadedImage) { message("Choose a source image first.", true); return; }
      if (file) {
        try {
          $("comfy-run").disabled = true;
          message("Uploading source image…");
          const result = await uploadFileChunked(
            file,
            (progress) => {
              const percent = progress.total ? Math.round(progress.uploaded * 100 / progress.total) : 0;
              const text = "Uploading " + file.name + " · " + percent + "% · " + formatSpeed(progress.speed);
              message(text);
              $("source-file-note").textContent = text;
            },
            null,
          );
          uploadedImage = result.entry?.name || String(result.path || "").split("/").pop();
          $("comfy-image").value = "";
          $("source-file-note").textContent = uploadedImage + " · uploaded";
        } catch (error) {
          message(error.message, true);
          $("comfy-run").disabled = false;
          return;
        }
      }
    }
    $("comfy-run").disabled = true;
    message("Submitting workflow…");
    try {
      const job = await request("/api/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          workflow, model_id: model.id, prompt: $("comfy-prompt").value, negative_prompt: $("comfy-negative").value,
          width: Number($("comfy-width").value), height: Number($("comfy-height").value), steps: Number($("comfy-steps").value),
          denoise: Number($("comfy-denoise").value), length: Number($("comfy-length").value), image_name: uploadedImage,
        }),
      });
      activeJob = job.id;
      showGenerationProgress("Workflow queued");
      pollJob(job.id);
    } catch (error) {
      message(error.message, true);
      $("comfy-run").disabled = false;
    }
  });
  $("ollama-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const model = $("ollama-model").value;
    const prompt = $("ollama-prompt").value.trim();
    if (!model || !prompt) { message("Choose an installed model and enter a message.", true); return; }
    $("ollama-run").disabled = true;
    message("Ollama is generating a response…");
    try {
      const result = await request("/api/generate", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ model, prompt, max_tokens: Number($("ollama-tokens").value) }) });
      const panel = $("result-panel");
      panel.className = "panel results has-output";
      panel.replaceChildren();
      panel.appendChild(el("div", result.response, "output"));
      const metrics = el("div", undefined, "metric");
      if (result.eval_count) metrics.appendChild(el("span", result.eval_count + " output tokens"));
      if (result.tokens_per_second) metrics.appendChild(el("span", result.tokens_per_second + " tokens/s"));
      if (result.load_duration_s) metrics.appendChild(el("span", "Model load " + result.load_duration_s + " s"));
      panel.appendChild(metrics);
      message("Response complete");
    } catch (error) {
      message(error.message, true);
    } finally {
      $("ollama-run").disabled = false;
    }
  });
  $("app-tabs").addEventListener("click", (event) => {
    const button = event.target.closest("button[data-view]");
    if (button) setView(button.dataset.view);
  });
  function chooseUploadFiles() {
    if (fileView !== "output") $("files-picker").click();
  }
  $("files-upload-button").addEventListener("click", chooseUploadFiles);
  $("drop-choose").addEventListener("click", (event) => {
    event.stopPropagation();
    chooseUploadFiles();
  });
  $("files-refresh").addEventListener("click", () => void loadFiles());
  $("files-picker").addEventListener("change", (event) => {
    const files = Array.from(event.target.files || []);
    event.target.value = "";
    if (files.length && fileView !== "output") void startUploads(files);
  });
  const dropZone = $("files-drop-zone");
  dropZone.addEventListener("click", (event) => {
    if (!event.target.closest("button")) chooseUploadFiles();
  });
  dropZone.addEventListener("keydown", (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      chooseUploadFiles();
    }
  });
  for (const type of ["dragenter", "dragover"]) {
    dropZone.addEventListener(type, (event) => {
      event.preventDefault();
      dropZone.classList.add("dragging");
    });
  }
  dropZone.addEventListener("dragleave", (event) => {
    if (!dropZone.contains(event.relatedTarget)) dropZone.classList.remove("dragging");
  });
  dropZone.addEventListener("drop", (event) => {
    event.preventDefault();
    dropZone.classList.remove("dragging");
    if (fileView !== "output") void startUploads(event.dataTransfer.files);
  });
  $("files-select-all").addEventListener("change", (event) => {
    if (event.target.checked) selectedFiles = new Set(fileEntries.map((entry) => entry.path));
    else selectedFiles = new Set();
    renderFiles();
  });
  $("files-use").addEventListener("click", () => {
    const entry = fileEntries.find((item) => selectedFiles.has(item.path) && imageExtension(item.name));
    if (!entry) return;
    uploadedImage = entry.name;
    $("comfy-image").value = "";
    $("source-file-note").textContent = entry.name + " · ready from Inputs";
    $("comfy-workflow").value = "image_to_image";
    syncComfyFields(true);
    setView("create");
    $("comfy-prompt").focus();
  });
  $("files-delete").addEventListener("click", () => void deletePaths(Array.from(selectedFiles)));
  $("files-zip").addEventListener("click", () => void downloadZip());
  $("comfy-image").addEventListener("change", () => {
    const file = $("comfy-image").files && $("comfy-image").files[0];
    if (file) setSourceFile(file);
  });
  const sourceZone = $("comfy-image-wrap");
  for (const type of ["dragenter", "dragover"]) {
    sourceZone.addEventListener(type, (event) => {
      event.preventDefault();
      sourceZone.classList.add("dragging");
    });
  }
  sourceZone.addEventListener("dragleave", (event) => {
    if (!sourceZone.contains(event.relatedTarget)) sourceZone.classList.remove("dragging");
  });
  sourceZone.addEventListener("drop", (event) => {
    event.preventDefault();
    sourceZone.classList.remove("dragging");
    const file = event.dataTransfer.files && event.dataTransfer.files[0];
    if (file) setSourceFile(file);
  });
  refresh();
})();
