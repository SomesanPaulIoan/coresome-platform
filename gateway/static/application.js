(function () {
  "use strict";
  const base = window.location.pathname.replace(/\/$/, "");
  const $ = (id) => document.getElementById(id);
  let meta = null;
  let pollTimer = null;
  let activeJob = null;
  let uploadedImage = "";
  let uploadedAudio = "";
  let syncedWorkflow = "";
  let syncedModel = "";
  let currentView = "create";
  let fileView = "output";
  let fileEntries = [];
  let selectedFiles = new Set();
  let storage = null;
  let conversation = [];
  let chatRequest;
  let chatInput;
  let historyModel = "";
  let chatBook;
  let historyBusy = false;
  const uploadTasks = new Map();
  const COMFY_FILE_ROOTS = { input: "/ComfyUI/input", output: "/ComfyUI/output" };
  const AUDIO_FILE_ROOTS = { input: "/audio/input", output: "/audio/output" };
  const TRAINING_FILE_ROOTS = { input: "/Training/input", output: "/Training/runs" };
  const CREATIVE_TIERS = new Map([
    ["flux2-klein-4b", "Fast"], ["wan22-ti2v-5b", "Fast"],
    ["qwen-image-2512-fp8", "High Quality"], ["wan22-t2v-a14b-fp8", "High Quality"],
    ["wan22-i2v-a14b-fp8", "High Quality"],
  ]);
  let FILE_ROOTS = COMFY_FILE_ROOTS;
  const UPLOAD_IDS_KEY = "coresome-app-upload-ids-v1";
  const MAX_UPLOAD_BYTES = 8 * 1024 * 1024 * 1024;

  function preferredTheme() {
    var preference = document.documentElement.dataset.theme;
    try { preference = localStorage.getItem("coresome-theme-preference") || preference; } catch {}
    return preference === "light" || preference === "dark" ? preference : "dark";
  }
  function themeIcon(theme) {
    if (theme === "light") {
      return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.42-1.42M17.66 6.34l1.41-1.41"></path></svg>';
    }
    return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"></path></svg>';
  }
  function applyTheme(theme, preference) {
    if (preference === "light" || preference === "dark") theme = preference;
    if (theme !== "light" && theme !== "dark") theme = "dark";
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.colorScheme = theme;
    try {
      localStorage.setItem("coresome-theme", theme);
      localStorage.setItem("coresome-theme-preference", theme);
    } catch {}
    document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f7f8fa" : "#0b0e13";
    var toggle = $("theme-toggle");
    toggle.innerHTML = themeIcon(theme);
    toggle.setAttribute("aria-label", theme === "light" ? "Switch to dark mode" : "Switch to light mode");
  }
  applyTheme(preferredTheme());
  $("theme-toggle").addEventListener("click", () => {
    var next = preferredTheme() === "light" ? "dark" : "light";
    applyTheme(next, next);
  });
  window.addEventListener("storage", function (event) {
    if (event.key === "coresome-theme-preference" || event.key === "coresome-theme") applyTheme(preferredTheme());
  });

  // Operations use the same presentation as the console. Only completion
  // counters provided by the runtime are allowed to set a progress value.
  const notices = el("aside", undefined, "work-notices");
  notices.setAttribute("aria-label", "Activity");
  document.body.append(notices);
  function elapsed(clock) {
    const s = Math.max(0, Math.floor(Date.now()/1000 - Number(clock.dataset.started)));
    clock.textContent = Math.floor(s/60) + ":" + String(s%60).padStart(2, "0");
  }
  window.setInterval(() => {
    if (!document.hidden) document.querySelectorAll(".work-progress time[data-started]").forEach(elapsed);
  }, 1000);
  function activity(label, {started, done, total, unit, announce = false} = {}) {
    const box = el("div", undefined, "work-progress");
    const line = el("div");
    const description = el("strong", label);
    if (announce) description.setAttribute("role", "status");
    const clock = el("time");
    clock.setAttribute("role", "timer");
    clock.setAttribute("aria-label", "Elapsed time");
    clock.dataset.started = String(Number(started) > 0 ? started : Date.now()/1000);
    const bar = el("progress");
    const counter = el("small");
    line.append(description, clock);
    box.append(line, bar, counter);
    box.dataset.phase = "running";
    function update(text, value, max, noun) {
      if (text !== description.textContent) description.textContent = text;
      bar.setAttribute("aria-label", text);
      if (Number.isFinite(value) && max > 0 && value >= 0 && value <= max) {
        bar.max = max;
        bar.value = value;
        counter.textContent = noun ? value + " of " + max + " " + noun : "";
      } else {
        bar.removeAttribute("value");
        counter.textContent = "";
      }
      counter.hidden = !counter.textContent;
      elapsed(clock);
    }
    update(label, done, total, unit);
    return {box, update, finish(phase, text) {
      box.dataset.phase = phase;
      bar.remove();
      counter.remove();
      clock.remove();
      description.textContent = text;
      if (phase === "failed") description.setAttribute("role", "alert");
    }};
  }
  async function request(path, options) {
    const label = options?.method === "POST" && !path.includes("/storyboard/") && (
      path.endsWith("/narration") ? "Synthesizing speech" :
      path.endsWith("/dataset") ? "Validating dataset" :
      path.endsWith("/storyboard") ? "Planning scenes" :
      path.includes("/training/") ? "Updating training run" :
      path.includes("/audio") ? "Processing audio" :
      path.includes("/references") ? "Preparing reference" :
      path.endsWith("/projects/save") ? "Saving project" :
      path.endsWith("/estimate") ? "Checking generation cost" :
      path.endsWith("/cancel") ? "Requesting cancellation" : "Submitting request");
    if (!label) return sendRequest(path, options);
    const status = activity(label, {announce:true});
    const timer = setTimeout(() => notices.append(status.box), 350);
    try {
      const result = await sendRequest(path, options);
      status.finish("complete", label + " · request complete");
      return result;
    } catch (error) {
      status.finish("failed", label + " · request failed");
      throw error;
    } finally {
      clearTimeout(timer);
      setTimeout(() => status.box.remove(), 2200);
    }
  }

  const jobKey = "managed-job:" + base;
  let pollingSince;
  function followJob(id, type) {
    activeJob = id;
    pollingSince = Date.now()/1000;
    sessionStorage.setItem(jobKey, JSON.stringify({ id, type }));
    $(type === "audio" ? "audio-run" : "comfy-run").disabled = true;
    if (type === "audio") void pollAudioJob(id);
    else void pollJob(id);
  }
  function finishJob() {
    activeJob = null;
    sessionStorage.removeItem(jobKey);
  }
  function reconnect(jobId, error, poll) {
    if (error.status && error.status < 500 && error.status !== 429) return false;
    message("Connection interrupted. Checking the same job again…", true);
    showGenerationProgress("Reconnecting to job");
    setTimeout(() => { if (activeJob === jobId) void poll(jobId); }, 4500);
    return true;
  }
  async function sendRequest(path, options) {
    const headers = new Headers(options?.headers || {});
    if (options?.method === "POST" && (path.startsWith("/api/creator/") || path.startsWith("/api/training/") ||
        path === "/api/storyboard" || path === "/api/chat/history" || path === "/api/chat/history/clear")) {
      headers.set("X-Coresome-CSRF", csrfToken());
    }
    const response = await fetch(base + "/proxy" + path, { credentials: "same-origin", ...options, headers });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) {
      const error = new Error(payload.message || payload.error || "Application request failed");
      error.status = response.status;
      throw error;
    }
    return payload;
  }
  function csrfToken() {
    const cookie = document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith("coresome_csrf_"));
    return cookie ? decodeURIComponent(cookie.slice(cookie.indexOf("=") + 1)) : "";
  }
  async function planRequest(body) {
    const response = await fetch(base + "/creator-planners", {
      credentials: "same-origin",
      ...(body && {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Coresome-CSRF": csrfToken() },
        body: JSON.stringify(body),
      }),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.message || "Storyboard planning is temporarily unavailable.");
    return data;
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
    return /\.(png|jpe?g|webp|gif)$/i.test(String(name || ""));
  }
  function videoExtension(name) {
    return /\.(webm|mp4)$/i.test(String(name || ""));
  }
  function audioExtension(name) {
    return /\.(wav|mp3|m4a|flac|ogg|opus|webm|mp4)$/i.test(String(name || ""));
  }
  document.querySelectorAll("[data-tool]").forEach(button => button.addEventListener("click", () => {
    const target = button.id === "audio-tool" && $("creator-export-settings").classList.contains("hidden") ? $("creator-assemble") : $(button.dataset.tool);
    if (target.tagName === "DETAILS") target.open = true;
    const focus = target.querySelector("summary") || target;
    if (focus.tabIndex < 0) focus.tabIndex = -1;
    focus.focus({ preventScroll: true });
    if (target.closest("#creator-project") && innerWidth > 900) {
      const inspector = $("creator-project");
      inspector.scrollTop += target.getBoundingClientRect().top - inspector.getBoundingClientRect().top - 14;
    } else target.scrollIntoView({ block: "start" });
  }));

  let localPreview;
  function previewReference(file, entry) {
    if (localPreview) URL.revokeObjectURL(localPreview);
    localPreview = file ? URL.createObjectURL(file) : null;
    const img = $("source-preview");
    img.src = localPreview || fileDownloadUrl(entry.path, true, true);
    img.classList.remove("hidden");
    img.onerror = () => img.classList.add("hidden");
  }
  function setSourceFile(file) {
    if (!file || !imageExtension(file.name)) {
      $("source-file-note").textContent = "Choose a PNG, JPEG or WebP image.";
      return;
    }
    const transfer = new DataTransfer();
    transfer.items.add(file);
    $("comfy-image").files = transfer.files;
    previewReference(file);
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
      const sharedOnly = model.shared_only === true;
      const preDownloaded = model.state === "ready" && (model.readiness === "pre_downloaded" || model.source === "shared-cache");
      const card = el("article", undefined, "model");
      const badge = el("span", model.license || "License not listed", "pill");
      card.appendChild(badge);
      card.appendChild(el("h3", model.name || model.id));
      card.appendChild(el("p", model.description || ""));
      const metaRow = el("div", undefined, "model-meta");
      const total = model.total_bytes || model.size_bytes || 0;
      metaRow.appendChild(el("span", preDownloaded ? "Shared read-only · 0 SSD quota" : bytes(total)));
      const state = preDownloaded ? "Cached and ready" : sharedOnly ? (model.readiness === "temporarily_unavailable" ? "Temporarily unavailable" : "Preparing model") : model.state === "ready" ? "Installed" : model.state === "verifying" ? "Verifying" : model.state === "downloading" ? (model.status || "Downloading") : model.state === "failed" ? "Needs attention" : "Not downloaded";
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
      if (["downloading", "verifying"].includes(model.state)) {
        const key = "model:" + base + ":" + model.id;
        const started = Number(sessionStorage.getItem(key)) || Date.now()/1000;
        sessionStorage.setItem(key, String(started));
        card.append(activity(model.state === "verifying" ? "Verifying model" : "Downloading model", {
          started, done:model.state === "downloading" ? downloaded : undefined, total:expected,
        }).box);
      } else {
        sessionStorage.removeItem("model:" + base + ":" + model.id);
        if (model.state === "ready" && expected) card.appendChild(progress);
      }
      if (model.error) card.appendChild(el("p", model.error));
      const actions = el("div", undefined, "model-actions");
      actions.appendChild(el("span", expected ? bytes(downloaded) + " / " + bytes(expected) : "", "note"));
      if (!preDownloaded && !sharedOnly && model.state !== "ready" && !model.installed_elsewhere) {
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
        actions.appendChild(el("span", preDownloaded ? "Ready · no download required" : sharedOnly ? "Provided by the verified host cache" : "Ready to use", sharedOnly && !preDownloaded ? "note" : "status ok"));
      }
      card.appendChild(actions);
      root.appendChild(card);
    }
  }
  function syncComfyFields(resetDefaults) {
    const workflow = $("comfy-workflow").value;
    const workflowChanged = workflow !== syncedWorkflow;
    const isVideo = workflow === "text_to_video" || workflow === "image_to_video";
    const needsImage = workflow === "image_to_image" || workflow === "upscale" || workflow === "image_to_video";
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
    const currentModel = modelById($("comfy-model").value);
    const currentCompatible = currentModel && (currentModel.workflows || []).includes(workflow);
    const compatible = currentCompatible ? currentModel : (meta.models || []).find((model) => (model.workflows || []).includes(workflow));
    if (compatible && (!currentModel || !(currentModel.workflows || []).includes(workflow))) $("comfy-model").value = compatible.id;
    syncedWorkflow = workflow;
    syncModelControls(resetDefaults || workflowChanged);
  }
  function syncModelControls(resetDefaults) {
    const model = modelById($("comfy-model").value) || {};
    const modelChanged = model.id !== syncedModel;
    const useDefaults = Boolean(resetDefaults || modelChanged);
    const sdxl = model.id === "sdxl-base-1.0";
    const flux2 = model.id === "flux2-klein-4b";
    const wan22 = model.id === "wan22-ti2v-5b";
    const workflow = $("comfy-workflow").value;
    const preset = $("comfy-preset").value;
    const isVideo = workflow === "text_to_video" || workflow === "image_to_video";
    $("comfy-denoise-wrap").classList.toggle("hidden", workflow !== "image_to_image" || flux2);
    $("comfy-negative").closest("label").classList.toggle("hidden", workflow === "upscale" || flux2);
    const capabilities = model.resolution;
    const fixedImage = Boolean(capabilities?.fixed_steps && !capabilities.fps);
    for (const id of ["comfy-preset", "comfy-workflow"]) {
      $(id).closest("label").classList.toggle("hidden", fixedImage);
    }
    if (fixedImage) {
      ["comfy-size-row", "comfy-steps-row", "comfy-aspect-wrap"].forEach((id) => $(id).classList.add("hidden"));
      $("comfy-negative").closest("label").classList.add("hidden");
      $("comfy-negative").value = "";
      [$("comfy-width").value, $("comfy-height").value] = capabilities.default;
      $("comfy-steps").value = String(capabilities.fixed_steps);
      syncedModel = model.id || "";
      updateResolutionLabel();
      return;
    }
    if (capabilities) {
      for (const [index, id] of ["comfy-width", "comfy-height"].entries()) {
        const input = $(id);
        input.min = String(capabilities.minimum[index]);
        input.max = String(capabilities.maximum[index]);
        input.step = String(capabilities.alignment);
        if (useDefaults) input.value = String(capabilities.default[index]);
      }
      const aspect = $("comfy-aspect");
      const previousAspect = aspect.value;
      aspect.replaceChildren();
      for (const item of capabilities.presets) {
        const option = el("option", item.label + " · " + item.native.join(" × "));
        option.value = item.id;
        aspect.append(option);
      }
      const custom = el("option", "Custom resolution");
      custom.value = "custom";
      aspect.append(custom);
      aspect.value = !useDefaults && capabilities.presets.some((item) => item.id === previousAspect) ? previousAspect : "custom";
      if (capabilities.fps) {
        const length = $("comfy-length");
        const currentLength = Number(length.value);
        length.replaceChildren();
        for (const frames of capabilities.frames) {
          const option = el("option", (frames / capabilities.fps).toFixed(2) + " s · " + frames + " frames");
          option.value = String(frames);
          length.append(option);
        }
        length.value = String(!useDefaults && capabilities.frames.includes(currentLength) ? currentLength : capabilities.default_frames);
      }
      if (useDefaults) {
        $("comfy-steps").value = String(flux2 ? 4 : sdxl ? 25 : 20);
      }
      syncedModel = model.id || "";
      updateResolutionLabel();
      return;
    }
    if (!isVideo) {
      for (const input of [$("comfy-width"), $("comfy-height")]) {
        input.min = sdxl || flux2 ? "512" : "256";
        input.max = sdxl || flux2 ? "1536" : "1024";
        input.step = "64";
      }
      if (useDefaults) {
        const size = sdxl || flux2 ? "1024" : "512";
        $("comfy-width").value = size;
        $("comfy-height").value = size;
        $("comfy-steps").value = String(
          flux2
            ? ({ fast: 4, balanced: 8, high: 12, custom: 4 }[preset] || 4)
            : sdxl
              ? ({ fast: 12, balanced: 25, high: 35, custom: 25 }[preset] || 25)
              : ({ fast: 12, balanced: 20, high: 30, custom: 20 }[preset] || 20),
        );
      }
    } else {
      const lengths = wan22 ? [9, 17, 25, 33, 49, 81] : [9, 17, 25, 33];
      const length = $("comfy-length");
      const currentLength = Number(length.value);
      length.replaceChildren();
      for (const frames of lengths) {
        const option = el("option", frames + " frames");
        option.value = String(frames);
        length.appendChild(option);
      }
      if (useDefaults || !lengths.includes(currentLength)) {
        length.value = String(wan22 && preset !== "fast" ? 49 : 17);
      } else {
        length.value = String(currentLength);
      }
      for (const input of [$("comfy-width"), $("comfy-height")]) {
        input.min = wan22 ? "320" : "240";
        input.max = wan22
          ? (input.id === "comfy-width" ? "1280" : "704")
          : (input.id === "comfy-width" ? "832" : "480");
        input.step = wan22 ? "32" : "16";
      }
      if (useDefaults) {
        $("comfy-width").value = wan22 ? "832" : "480";
        $("comfy-height").value = wan22 ? "480" : "320";
        $("comfy-steps").value = String(
          ({ fast: 8, balanced: 20, high: 30, custom: 20 }[preset] || 20),
        );
      }
    }
    syncedModel = model.id || "";
    updateResolutionLabel();
  }
  function updateResolutionLabel() {
    $("comfy-resolution-label").textContent = $("comfy-width").value + " × " + $("comfy-height").value;
  }
  function applyAspect() {
    const model = modelById($("comfy-model").value) || {};
    if (model.resolution) {
      const preset = model.resolution.presets.find((item) => item.id === $("comfy-aspect").value);
      if (preset) [$("comfy-width").value, $("comfy-height").value] = preset.native;
      updateResolutionLabel();
      return;
    }
    const sdxl = model.id === "sdxl-base-1.0";
    const wan22 = model.id === "wan22-ti2v-5b";
    const isVideo = $("comfy-workflow").value === "text_to_video" || $("comfy-workflow").value === "image_to_video";
    const ratio = $("comfy-aspect").value;
    let width = isVideo ? (wan22 ? 832 : 480) : sdxl ? 1024 : 512;
    let height = isVideo ? (wan22 ? 480 : 320) : sdxl ? 1024 : 512;
    if (isVideo && wan22) {
      if (ratio === "1:1") { width = 512; height = 512; }
      if (ratio === "4:3") { width = 896; height = 672; }
      if (ratio === "16:9") { width = 1280; height = 704; }
      if (ratio === "3:4") { width = 512; height = 672; }
    } else if (isVideo) {
      if (ratio === "4:3") { width = 640; height = 480; }
      if (ratio === "16:9") { width = 832; height = 464; }
      if (ratio === "3:4") { width = 368; height = 480; }
    } else if (ratio === "4:3") { height = Math.round(width * 0.75 / 64) * 64; }
    else if (ratio === "16:9") { height = Math.round(width * 9 / 16 / 64) * 64; }
    else if (ratio === "3:4") { height = Math.round(width * 4 / 3 / 64) * 64; }
    $("comfy-width").value = String(width);
    $("comfy-height").value = String(height);
    updateResolutionLabel();
  }
  function syncOllamaTokenLimit() {
    const modelId = $("ollama-model").value || "";
    const deepseekReasoning = modelId.startsWith("deepseek-r1:");
    const input = $("ollama-tokens");
    input.max = deepseekReasoning ? "2048" : "512";
    if (deepseekReasoning) {
      input.value = "2048";
    } else {
      const value = Number(input.value) || 128;
      input.value = String(Math.max(1, Math.min(512, value)));
    }
  }
  function renderControls() {
    const isComfy = meta.kind === "comfyui";
    const isOllama = meta.kind === "ollama";
    const isAudio = meta.kind === "audio";
    const isTraining = meta.kind === "training";
    document.body.classList.toggle("training-active", isTraining);
    const creator = isComfy && meta.creator_studio && window.mountCreatorStudio;
    document.body.dataset.workspace = creator ? "creator" : meta.kind;
    $("workspace-jumps").classList.toggle("hidden", Boolean(creator));
    $("library-jump").classList.toggle("hidden", isTraining);
    $("models-jump").classList.toggle("hidden", !isComfy || Boolean(creator));
    $("library-jump").dataset.tool = isOllama ? "models-section" : "files-view";
    $("library-jump").textContent = isOllama ? "Models" : "Media library";
    $("result-jump").textContent = isOllama ? "Conversation" : isTraining ? "Run details" : isAudio ? "Transcript" : "Preview";
    if (isAudio) $("result-jump").dataset.tool = "audio-form";
    const tier = isComfy && !creator ? CREATIVE_TIERS.get(meta.selected_model_id) : null;
    $("creative-tier").textContent = tier || "";
    $("creative-tier").classList.toggle("hidden", !tier);
    document.body.classList.toggle("creator-active", Boolean(creator));
    $("creator-shell").classList.toggle("hidden", !creator);
    $("comfy-form").classList.toggle("hidden", !isComfy || Boolean(creator));
    $("ollama-storyboard").classList.toggle("hidden", !isOllama || !meta.storyboard_models?.length);
    if (creator) {
      $("headline").textContent = "Create videos";
      const description = meta.creator_studio.image_required
        ? "Animate a reference image or continue a scene from its final frame."
        : meta.creator_studio.image_conditioning === false
        ? "Generate clips from text and assemble them in Studio."
        : "Generate a short clip or connect scenes into a finished video.";
      $("subtitle").textContent = description;
      window.mountCreatorStudio({ base, activity, modelId:meta.selected_model_id, fileRequest, fileDownloadUrl, roots:FILE_ROOTS, caps: meta.creator_studio, request, planRequest, uploadFile: uploadStudioFile, message, bytes,
        modelReady: () => Boolean(meta.upstream_healthy && modelById(meta.selected_model_id)?.state === "ready"),
        openFiles: (opened) => {
          $("files-view").classList.toggle("hidden", !opened);
          if (opened) void loadFiles();
        },
      });
    }
    $("ollama-form").classList.toggle("hidden", !isOllama);
    $("ollama-playground-settings").classList.toggle("hidden", !isOllama || !meta.streaming_chat);
    $("chat-library").classList.toggle("hidden", !isOllama || !meta.named_conversations);
    $("chat-legacy").classList.toggle("hidden", !isOllama || !meta.chat_history || Boolean(meta.named_conversations));
    $("ollama-clear").classList.toggle("hidden", Boolean(meta.named_conversations));
    $("ollama-playground-actions").classList.toggle("hidden", !isOllama || !meta.streaming_chat);
    $("ollama-prompt").maxLength = meta.streaming_chat ? 12000 : 16000;
    $("audio-form").classList.toggle("hidden", !isAudio);
    $("training-form").classList.toggle("hidden", !isTraining);
    $("models-section").classList.toggle("hidden", isTraining);
    if (isComfy && !creator) {
      const workflowLabels = {
        text_to_image: "Generate image",
        image_to_image: "Transform an image",
        upscale: "Upscale an image",
        text_to_video: "Generate a short video",
        image_to_video: "Animate an image",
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
    } else if (isOllama) {
      const select = $("ollama-model");
      select.replaceChildren();
      for (const model of (meta.models || []).filter((item) => item.state === "ready")) {
        const option = el("option", model.name);
        option.value = model.id;
        select.appendChild(option);
      }
      if (!select.options.length) {
        const option = el("option", (meta.models || []).some((item) => item.shared_only) ? "Host model cache is preparing" : "Download a model first");
        option.value = "";
        select.appendChild(option);
      }
      syncOllamaTokenLimit();
    } else if (isAudio) {
      const select = $("audio-model");
      select.replaceChildren();
      for (const model of (meta.models || []).filter((item) => item.state === "ready")) {
        const option = el("option", model.name);
        option.value = model.id;
        select.appendChild(option);
      }
      if (!select.options.length) {
        const option = el("option", "Model unavailable");
        option.value = "";
        select.appendChild(option);
      }
    }
  }
  async function refresh() {
    try {
      meta = await request("/api/meta");
      FILE_ROOTS = meta.kind === "audio" ? AUDIO_FILE_ROOTS : meta.kind === "training" ? TRAINING_FILE_ROOTS : COMFY_FILE_ROOTS;
      const product = meta.kind !== "comfyui" ? null
        : meta.profile === "image" && meta.image_studio ? "Coresome Image Studio"
        : meta.creator_studio ? "Coresome Creator Studio" : "ComfyUI";
      $("app-name").textContent = product || meta.name || "Application workspace";
      document.title = product || `${meta.name || "Application workspace"} · Coresome`;
      if (meta.image_studio && meta.profile === "image" && meta.kind === "comfyui") {
        if (!window.imageStudio) {
          const {mount} = await import("./image-studio.js");
          window.imageStudio = await mount({base, meta, request:sendRequest, fileDownloadUrl, fileRequest,
                                           uploadFile:uploadFileChunked, roots:FILE_ROOTS});
        }
        $("status").textContent = meta.upstream_healthy ? "Ready" : "Starting";
        if (!meta.upstream_healthy) pollTimer = setTimeout(refresh, 3000);
        return;
      }
      $("headline").textContent = meta.kind === "audio"
        ? "Transcribe audio with timestamps"
        : meta.kind === "comfyui"
          ? (meta.profile === "video" ? "Generate short videos" : "Generate and transform images")
          : meta.kind === "training" ? "Train a model adapter" : "Language model playground";
      $("subtitle").textContent = meta.kind === "audio"
        ? "Use the verified Whisper model in your encrypted workspace. Download text, SRT, or VTT subtitles."
        : meta.kind === "comfyui"
          ? (meta.profile === "video"
            ? "Use the approved Wan text-to-video workflow on your allocated GPU."
            : "Use the approved image generation and editing workflows on your allocated GPU.")
          : meta.kind === "training" ? "Prepare a dataset, train an adapter and keep checkpoints in your encrypted workspace."
          : "Download a supported model, chat in your browser, or use the loopback API in Web Terminal.";
      const status = $("status");
      status.textContent = meta.upstream_healthy ? "Application ready" : "Starting application";
      status.className = "status " + (meta.upstream_healthy ? "ok" : "");
      $("setup-title").textContent = meta.kind === "audio" ? "Audio transcription" : meta.kind === "comfyui" ? "Create"
        : meta.kind === "training" ? "Configure training" : "Playground";
      if (meta.kind === "training") {
        $("setup-description").textContent = "Validate your data before starting a run.";
        const method = meta.workflows?.includes("qlora") ? "QLoRA" : "LoRA";
        $("training-profile").textContent = "Qwen3 0.6B · " + method + " · selected at deployment";
        $("training-start").textContent = `Start ${method} training`;
        if (!trainingLoaded) $("result-panel").replaceChildren(el("p", "Dataset preview and training progress appear here."));
      }
      renderModels();
      renderControls();
      if (!activeJob && (meta.kind === "audio" || (meta.kind === "comfyui" && !meta.creator_studio))) {
        let saved;
        try { saved = JSON.parse(sessionStorage.getItem(jobKey)); } catch {}
        if (saved?.type === meta.kind && /^[a-zA-Z0-9_-]{1,128}$/.test(saved.id)) followJob(saved.id, saved.type);
      }
      if (meta.chat_history) void restoreChat();
      $("files-view").classList.toggle("hidden", ["ollama", "training"].includes(meta.kind) ||
        Boolean(meta.creator_studio && $("creator-files-toggle").getAttribute("aria-expanded") !== "true"));
      if (meta.kind !== "ollama" && !fileEntries.length && fileView !== "output") {
        fileView = "output";
        configureFileView();
        void loadFiles();
      }
      const pending = (meta.models || []).some((model) => ["downloading", "verifying"].includes(model.state));
      if (meta.kind === "training" && !trainingLoaded) void loadTrainingRuns();
      clearTimeout(pollTimer);
      if (pending || !meta.upstream_healthy) pollTimer = setTimeout(refresh, 1800);
    } catch (error) {
      $("status").textContent = "Unavailable";
      $("status").className = "status bad";
      message(error.message, true);
      pollTimer = setTimeout(refresh, 3000);
    }
  }
  function showGenerationProgress(text, job) {
    const panel = $("result-panel");
    panel.replaceChildren();
    panel.className = "panel results has-output";
    const box = el("div", undefined, "generation-progress");
    const meter = activity(text || "Running on GPU", {
      started:job?.started_at || job?.created_at || pollingSince,
      done:job?.progress?.step, total:job?.progress?.steps, unit:"steps",
    });
    box.append(meter.box);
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
      video.preload = "none";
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
      if (job.state === "running" || job.state === "queued") showGenerationProgress(state, job);
      if (job.state === "succeeded" && job.outputs && job.outputs.length) {
        const output = job.outputs[0];
        showResult({ ...output, url: base + "/proxy/" + output.url }, job);
        finishJob();
        $("comfy-run").disabled = false;
        if (fileView === "output" || fileView === "all") void loadFiles();
        return;
      }
      if (job.state === "failed") {
        const panel = $("result-panel");
        panel.replaceChildren(el("strong", "Generation failed"), el("p", job.error || "The workflow could not complete.", "note"));
        finishJob();
        $("comfy-run").disabled = false;
        return;
      }
      setTimeout(() => pollJob(id), 1000);
    } catch (error) {
      if (reconnect(id, error, pollJob)) return;
      $("result-panel").replaceChildren(el("p", "Job status unavailable. Check your workspace outputs."));
      message(error.message, true);
      finishJob();
      $("comfy-run").disabled = false;
    }
  }

  function showAudioResult(job) {
    $("audio-result").classList.remove("hidden");
    $("audio-transcript").textContent = job.text || "No speech was detected.";
    const downloads = $("audio-downloads");
    downloads.replaceChildren();
    for (const output of job.outputs || []) {
      const link = el("a", "Download " + output.format.toUpperCase(), "secondary");
      link.href = fileDownloadUrl(output.path, false);
      link.download = output.filename || ("transcript." + output.format);
      downloads.appendChild(link);
    }
    const meta = el("p", undefined, "note");
    const details = [];
    if (job.language) details.push("Language: " + job.language + (job.language_probability ? " (" + Math.round(job.language_probability * 100) + "%)" : ""));
    if (job.duration_seconds !== undefined) details.push("Audio: " + Number(job.duration_seconds).toFixed(1) + " s");
    if (job.inference_seconds !== undefined) details.push("Transcribed in " + Number(job.inference_seconds).toFixed(1) + " s");
    if (job.peak_gpu_memory_mb) details.push("GPU memory: " + Math.round(job.peak_gpu_memory_mb) + " MiB");
    meta.textContent = details.join(" · ");
    downloads.appendChild(meta);
  }
  async function pollAudioJob(id) {
    try {
      const job = await request("/api/jobs/" + encodeURIComponent(id));
      if (job.state === "succeeded") {
        message("Transcription complete");
        showAudioResult(job);
        finishJob();
        $("audio-run").disabled = false;
        if (fileView === "output" || fileView === "all") void loadFiles();
        return;
      }
      if (job.state === "failed") {
        $("result-panel").replaceChildren(el("p", "Transcription failed"));
        message(job.error || "Transcription failed", true);
        finishJob();
        $("audio-run").disabled = false;
        return;
      }
      const stage = job.stage === "transcribing"
        ? "Transcribing" + (job.processed_seconds !== undefined ? " · " + Number(job.processed_seconds).toFixed(1) + " s" : "")
        : "Loading Whisper model…";
      showGenerationProgress(stage, job);
      message(stage);
      setTimeout(() => pollAudioJob(id), 1000);
    } catch (error) {
      if (reconnect(id, error, pollAudioJob)) return;
      $("result-panel").replaceChildren(el("p", "Job status unavailable. Check your workspace outputs."));
      message(error.message, true);
      finishJob();
      $("audio-run").disabled = false;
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
  async function uploadStudioFile(file, onProgress, signal) {
    if(!signal)return uploadFileChunked(file,onProgress);
    const id=uploadIdFor(file);
    try {return await uploadFileChunked(file,onProgress,signal);}
    catch(error) {
      if(!signal.aborted)throw error;
      await fileRequest("/uploads/"+id,{method:"DELETE"});
      forgetUploadId(file);
      throw new DOMException("Upload cancelled","AbortError");
    }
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
    const inputRoot = FILE_ROOTS.input + "/";
    const usable = fileView !== "output"
      ? fileEntries.find((entry) => selectedFiles.has(entry.path) && entry.path.startsWith(inputRoot) && (meta.kind === "audio" ? audioExtension(entry.name) : imageExtension(entry.name)))
      : null;
    $("files-use").disabled = !usable;
  }
  function renderFiles() {
    const grid = $("files-grid");
    grid.replaceChildren();
    const empty = $("files-empty");
    empty.classList.toggle("hidden", fileEntries.length > 0);
    $("files-empty-copy").textContent = fileView === "output"
      ? (meta.kind === "audio" ? "Transcribe audio and downloadable text, SRT, and VTT files will appear here." : "Generate an image or video and it will appear here automatically.")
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
      } else if (audioExtension(entry.name) && (meta.kind === "audio" || !videoExtension(entry.name))) {
        const audio = el("audio");
        audio.controls = true;
        audio.preload = "metadata";
        audio.src = inline;
        preview.appendChild(audio);
      } else if (videoExtension(entry.name)) {
        const video = el("video");
        video.controls = true;
        video.preload = "none";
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
      const usableInput = fileView !== "output" && entry.path.startsWith(FILE_ROOTS.input + "/");
      if (usableInput && meta.kind === "audio" && audioExtension(entry.name)) {
        const use = el("button", "Use for transcription");
        use.type = "button";
        use.addEventListener("click", () => {
          uploadedAudio = entry.name;
          $("audio-file").value = "";
          $("audio-file-note").textContent = entry.name + " · ready from Inputs";
          setView("create");
          $("audio-run").focus();
        });
        actions.appendChild(use);
      } else if (meta.creator_studio && meta.creator_studio.image_conditioning !== false &&
          window.creatorStudio && imageExtension(entry.name) &&
          entry.path.split("/").length === 4) {
        const use = el("button", "Use as video reference");
        use.type = "button";
        use.addEventListener("click", () => void window.creatorStudio.useWorkspaceImage(
          entry, usableInput ? "input" : "output"
        ).catch((error) => setFilesMessage(error.message, true)));
        actions.appendChild(use);
      } else if (!meta.creator_studio && usableInput && meta.kind === "comfyui" && imageExtension(entry.name)) {
        const use = el("button", "Use in workflow");
        use.type = "button";
        use.addEventListener("click", () => {
          uploadedImage = entry.name; previewReference(null, entry);
          $("comfy-image").value = "";
          $("source-file-note").textContent = entry.name + " · ready from Inputs";
          $("comfy-workflow").value = meta.profile === "video" ? "image_to_video" : "image_to_image";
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
      link.download = (fileView === "input" ? meta.kind + "-inputs" : fileView === "output" ? meta.kind + "-outputs" : "coresome-assets") + ".zip";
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
      button.tabIndex = button.dataset.view === view ? 0 : -1;
    }
    fileView = view === "inputs" ? "input" : view === "outputs" ? "output" : "all";
    selectedFiles = new Set();
    configureFileView();
    void loadFiles();
  }
  $("comfy-workflow").addEventListener("change", () => syncComfyFields(true));
  $("app-tabs").addEventListener("keydown", (event) => {
    const buttons = Array.from($("app-tabs").querySelectorAll("button[data-view]"));
    const index = buttons.indexOf(event.target);
    const target = { ArrowRight: index + 1, ArrowLeft: index - 1, Home: 0, End: buttons.length - 1 }[event.key];
    if (target === undefined || index < 0) return;
    event.preventDefault();
    const next = buttons[(target + buttons.length) % buttons.length];
    next.focus();
    next.click();
  });

  $("ollama-model").addEventListener("change", () => {
    syncOllamaTokenLimit();
    if (meta?.chat_history) void restoreChat();
  });
  $("comfy-model").addEventListener("change", () => {
    const model = modelById($("comfy-model").value);
    const workflow = $("comfy-workflow").value;
    const video = ["text_to_video", "image_to_video"].includes(workflow);
    if (model && !(model.workflows || []).includes(workflow)) {
      const preferred = video
        ? ((model.workflows || []).includes("text_to_video") ? "text_to_video" : (model.workflows || []).includes("image_to_video") ? "image_to_video" : "")
        : ((model.workflows || []).includes(workflow) ? workflow : (model.workflows || []).includes("text_to_image") ? "text_to_image" : "");
      if (preferred) {
        $("comfy-workflow").value = preferred;
        message("");
        syncComfyFields(true);
        return;
      }
      message(video ? "Select a model qualified for video generation." : "Select a model qualified for this image workflow.", true);
    } else message("");
    syncModelControls(true);
  });
  $("comfy-aspect").addEventListener("change", applyAspect);
  $("comfy-preset").addEventListener("change", () => {
    const model = modelById($("comfy-model").value) || {};
    const workflow = $("comfy-workflow").value;
    const preset = $("comfy-preset").value;
    const flux2 = model.id === "flux2-klein-4b";
    const sdxl = model.id === "sdxl-base-1.0";
    $("comfy-steps").value = String(
      flux2
        ? ({ fast: 4, balanced: 8, high: 12, custom: 8 }[preset] || 8)
        : sdxl
          ? ({ fast: 12, balanced: 25, high: 35, custom: 25 }[preset] || 25)
          : ({ fast: 8, balanced: 20, high: 30, custom: 20 }[preset] || 20),
    );
    if (["text_to_video", "image_to_video"].includes(workflow) && model.id === "wan22-ti2v-5b") {
      const lengths = model.resolution?.frames || [17, 49];
      $("comfy-length").value = String(preset === "fast" && lengths.includes(17) ? 17 : lengths.includes(49) ? 49 : lengths[0]);
    }
  });
  $("comfy-steps").addEventListener("input", () => { $("comfy-preset").value = "custom"; });
  $("comfy-length").addEventListener("change", () => { $("comfy-preset").value = "custom"; });
  for (const input of [$("comfy-width"), $("comfy-height")]) input.addEventListener("input", updateResolutionLabel);
  $("comfy-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (activeJob) return;
    const workflow = $("comfy-workflow").value;
    const model = modelById($("comfy-model").value);
    if (!model || model.state !== "ready") { message("Download and verify the selected model first.", true); return; }
    if (!(model.workflows || []).includes(workflow)) { message("The selected model does not support this workflow.", true); return; }
    const needsImage = workflow === "image_to_image" || workflow === "upscale" || workflow === "image_to_video";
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
          quality_preset: $("comfy-preset").value,
        }),
      });
      followJob(job.id, "comfyui");
      showGenerationProgress("Workflow queued", job);
    } catch (error) {
      message(error.message, true);
      $("comfy-run").disabled = false;
    }
  });
  $("ollama-storyboard-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const model = $("ollama-model").value;
    if (!meta.storyboard_models.includes(model)) {
      message("Select an installed Qwen model that supports structured storyboards.", true);
      return;
    }
    const submit = $("ollama-story-generate");
    if (submit.disabled) return;
    submit.disabled = true;
    message("Planning your scenes with the local Ollama model…");
    try {
      const storyboard = await request("/api/storyboard", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model, prompt: $("ollama-story-prompt").value,
          count: Number($("ollama-story-count").value), durations: [Number($("ollama-story-duration").value)] }),
      });
      $("ollama-story-result").value = JSON.stringify(storyboard, null, 2);
      message("Storyboard ready. Copy the JSON into your video project.");
    } catch (error) {
      message(error.message, true);
    } finally {
      submit.disabled = false;
    }
  });
  $("ollama-story-copy").addEventListener("click", async () => {
    const field = $("ollama-story-result");
    if (!field.value) return;
    try {
      await navigator.clipboard.writeText(field.value);
      message("Storyboard JSON copied.");
    } catch {
      field.focus();
      field.select();
    }
  });
  let trainingLoaded = false;
  let trainingData;
  let trainingRun;
  let trainingPoll;
  let trainingBusy = false;

  const trainingPost = (path, body) => request("/api/training/" + path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const trainingNumber = (suffix) => $("training-" + suffix).valueAsNumber;
  const trainingPanel = () => {
    const panel = $("result-panel");
    panel.className = "panel results has-output";
    return panel;
  };

  function trainingOptions() {
    const instruction = $("training-instruction-column").value.trim();
    const response = $("training-response-column").value.trim();
    return {
      file: trainingData?.file, steps: trainingNumber("steps"), checkpoint_steps: trainingNumber("checkpoint"),
      sequence_length: trainingNumber("sequence"), learning_rate: trainingNumber("rate"),
      rank: Number($("training-rank").value), seed: trainingNumber("seed"),
      validation_percent: trainingNumber("split"),
      ...(instruction || response ? { columns: [instruction || "instruction", response || "output"] } : {}),
    };
  }

  async function loadTrainingRuns() {
    trainingLoaded = true;
    try {
      const { runs } = await request("/api/training/runs");
      const select = $("training-runs");
      select.replaceChildren(el("option", "Choose a run"));
      select.options[0].value = "";
      for (const run of runs) {
        const option = el("option", new Date(run.created_at * 1000).toLocaleString() + " · " + run.state);
        option.value = run.id;
        select.append(option);
      }
      const saved = sessionStorage.getItem("training-run:"+base);
      select.value = trainingRun || runs.find(r => r.id === saved)?.id || runs[0]?.id || "";
      if (select.value) await showTraining(select.value);
    } catch (error) {
      message(error.message, true);
    }
  }

  async function showTraining(id) {
    clearTimeout(trainingPoll);
    trainingRun = id;
    if (!id) return;
    sessionStorage.setItem("training-run:"+base, id);
    try {
      const run = await request("/api/training/runs/" + id);
      if (trainingRun !== id) return;
      const active = ["starting", "running", "stopping"].includes(run.state);
      const panel = trainingPanel();
      const items = [el("h2", "Training run"), el("p", run.model + " · " + run.method + " · " + run.state)];
      const progress = run.progress;
      const stage = ({preparing:"Preparing dataset",loading:"Loading model",training:"Training",
        checkpoint:"Saving checkpoint",checkpoint_saved:"Checkpoint saved",evaluating:"Evaluating",exporting:"Exporting adapter"})[progress?.stage];
      const operation = run.state === "stopping" ? "Checkpoint and stop requested" : stage ||
        (progress?.metrics?.eval_loss != null ? "Evaluation reported" : progress?.step ? "Training" : "Starting training");
      if (active) items.push(activity(operation, {
        started:run.started_at || run.created_at, done:progress?.step, total:progress?.planned_steps
      }).box);
      if (progress?.planned_steps && Number.isFinite(progress.step)) {
        const meter = el("progress");
        meter.max = progress.planned_steps;
        meter.value = progress.step;
        meter.setAttribute("aria-label", "Completed training steps");
        if (!active) items.push(meter);
        items.push(el("p", `Step ${progress.step} of ${progress.planned_steps}`));
        if (Number.isFinite(progress.metrics?.loss)) items.push(el("p", `Training loss ${progress.metrics?.loss.toFixed(3)}`));
        if (Number.isFinite(progress.metrics?.eval_loss)) items.push(el("p", `Evaluation loss ${progress.metrics.eval_loss.toFixed(3)}`));
        if (Number.isFinite(progress.metrics?.learning_rate)) items.push(el("p", `Learning rate ${progress.metrics?.learning_rate}`));
      }
      const metrics = active ? null : run.result;
      if (metrics) {
        const rows = el("div", undefined, "metric");
        for (const [label, value, digits] of [["Validation loss", metrics.evaluation_loss, 3],
          ["Training tokens/s", metrics.tokens_per_second, 1], ["GPU memory peak (MiB)", metrics.peak_gpu_memory_mb, 1]]) {
          if (Number.isFinite(value)) rows.append(el("span", `${label} ${value.toFixed(digits)}`));
        }
        items.push(rows);
        const samples = Array.isArray(metrics.loss_samples) ? metrics.loss_samples.filter(Number.isFinite) : [];
        if (samples.length > 1) {
          const figure = el("figure", undefined, "loss-chart");
          figure.append(el("figcaption", "Training loss · " + samples.length + " reported samples"));
          const bars = el("div");
          const maximum = Math.max(...samples, Number.EPSILON);
          samples.forEach((value, i) => {
            const bar = el("span");
            bar.style.height = (100 * value / maximum) + "%";
            bar.title = "Sample " + (i + 1) + " · " + value;
            bars.append(bar);
          });
          bars.setAttribute("aria-hidden", "true");
          const values = el("details");
          values.append(el("summary", "Loss values in sample order"), el("p", samples.join(" · ")));
          figure.append(bars, values);
          items.push(figure);
        }
        const comparison = el("details", undefined, "advanced-settings");
        comparison.append(el("summary", "Base and adapter comparison"), el("strong", "Base"),
          el("div", metrics.base_output, "output"), el("strong", "Adapter"), el("div", metrics.inference_text, "output"));
        items.push(comparison);
      }
      if (active && run.state !== "stopping") {
        const stop = el("button", "Checkpoint and stop", "secondary");
        stop.addEventListener("click", async () => {
          stop.disabled = true;
          try { await trainingPost("runs/" + id + "/stop", {}); await showTraining(id); }
          catch (error) { message(error.message, true); stop.disabled = false; }
        });
        items.push(stop);
      } else if (active) {
        items.push(el("p", "Waiting for the current training step to finish."));
      } else if (run.state === "failed") {
        items.push(el("p", "Training ended early. Review the dataset and try a shorter sequence length."));
      }
      if (!active && ["interrupted", "completed"].includes(run.state) && Object.keys(metrics?.checkpoint_bytes || {}).length) {
        items.push(el("h3", "Checkpoints"), el("p", Object.entries(metrics.checkpoint_bytes).map(([name,size]) =>
          name + " · " + bytes(size)).join(" · ")));
        const latest = Math.max(0, ...Object.keys(metrics.checkpoint_bytes)
          .filter(name => /^checkpoint-\d+$/.test(name)).map(name => Number(name.slice(11))));
        const planned = run.options?.steps ?? progress?.planned_steps ?? 1;
        const minimum = Math.max(planned, latest + 1, run.state === "completed" ? planned + 1 : 0);
        const guidance = minimum > 200 ? "This run has reached the 200-step limit. Start a new run."
          : `Choose a total of ${minimum}–200 steps to resume from the saved checkpoint.`;
        const resume = el("button", "Resume from checkpoint", "secondary");
        items.push(el("p", guidance));
        resume.disabled = minimum > 200;
        resume.addEventListener("click", async () => {
          const steps = trainingNumber("steps");
          if (steps < minimum || steps > 200) {
            message(guidance, true);
            document.getElementById("training-steps").focus();
            return;
          }
          resume.disabled = true;
          try { await trainingPost("runs/" + id + "/resume", { steps }); await showTraining(id); }
          catch (error) { message(error.message, true); resume.disabled = false; }
        });
        items.push(resume);
      }
      const downloads = ["completed","interrupted"].includes(run.state) ? run.artifacts || [] : [];
      if (downloads.length) items.push(el("h3", "Training artifacts"));
      for (const file of downloads) {
        if (!/^(adapter_model\.safetensors|adapter_config\.json|training-(result|contract)\.json)$/.test(file.name)) continue;
        const link = el("a", `Download ${file.name} · ${bytes(file.bytes)}`, "download");
        link.href = base + "/proxy/api/training/runs/" + id + "/artifact/" + file.name;
        link.download = file.name;
        items.push(link);
      }
      const focused = panel.contains(document.activeElement) ? document.activeElement.textContent : null;
      panel.replaceChildren(...items);
      if (focused) [...panel.querySelectorAll("button,summary,a")].find(control => control.textContent === focused)?.focus({preventScroll:true});
      if (active) trainingPoll = setTimeout(() => void showTraining(id), 2800);
    } catch (error) {
      if (trainingRun !== id) return;
      if (!error.status || error.status >= 500) {
        message("Training status unavailable. Reconnecting…", true);
        trainingPoll = setTimeout(() => void showTraining(id), 5500);
      } else message(error.message, true);
    }
  }

  $("training-runs").addEventListener("change", (event) => void showTraining(event.target.value));
  $("training-file").addEventListener("change", () => { trainingData = null; $("training-start").disabled = true; });
  $("training-form").addEventListener("input", (event) => {
    if (event.target.id !== "training-runs") $("training-start").disabled = true;
  });
  $("training-validate").addEventListener("click", async () => {
    if (trainingBusy || !$("training-form").reportValidity()) return;
    const file = $("training-file").files[0];
    if (!file || file.size > 16 * 1024 ** 2) { message("Choose a local dataset up to 16 MiB.", true); return; }
    trainingBusy = true;
    $("training-validate").disabled = true;
    $("training-start").disabled = true;
    const upload = activity("Uploading dataset", {announce:true});
    trainingPanel().replaceChildren(upload.box);
    const controls = [...$("training-form").querySelectorAll("input,select")].filter(field => !field.disabled && field.id !== "training-runs");
    controls.forEach(field => { field.disabled = true; });
    try {
      if (!trainingData) {
        const saved = await uploadFileChunked(file, ({ uploaded, total }) => upload.update(`Uploading · ${bytes(uploaded)} of ${bytes(total)}`, uploaded, total));
        trainingData = { file: saved.entry.name };
      }
      const options = trainingOptions();
      upload.update("Validating dataset");
      const result = await trainingPost("dataset", options);
      trainingData.validated = JSON.stringify(options);
      const panel = trainingPanel();
      const lengths = Object.entries(result.token_lengths || {});
      const overLimit = lengths.reduce((total, [, values]) => total + values.over_limit, 0);
      panel.replaceChildren(el("h2", "Dataset preview"),
        el("p", `${result.training_rows} training · ${result.validation_rows} validation · ${result.duplicates} duplicates · ${result.invalid} invalid`),
        el("pre", JSON.stringify(result.invalid ? result.invalid_examples : result.preview, null, 2), "output"));
      for (const [split, values] of lengths) {
        panel.append(el("p", `${split === "training" ? "Training" : "Validation"} tokens per record · ${values.minimum}–${values.maximum} · mean ${values.mean}`));
      }
      $("training-start").disabled = result.invalid !== 0 || result.training_rows < 2 || overLimit > 0;
      const issue = result.invalid ? "Review invalid records before starting training."
        : overLimit ? `${overLimit} records exceed the selected sequence length.` : "";
      const resultNote = issue || (result.training_rows < 2 ? "At least two valid training rows are required." : "Dataset validated. Review the split and sample before training.");
      panel.prepend(el("p", resultNote, "validation-note"));
      message(resultNote, Boolean(issue || result.training_rows < 2));
    } catch (error) {
      message(error.message, true);
    } finally {
      if (upload.box.isConnected) upload.finish("failed", "Dataset validation failed");
      controls.forEach(field => { field.disabled = false; });
      trainingBusy = false;
      $("training-validate").disabled = false;
    }
  });
  $("training-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const options = trainingOptions();
    if (trainingBusy || !trainingData || trainingData.validated !== JSON.stringify(options)) return;
    trainingBusy = true;
    $("training-start").disabled = true;
    const starting = activity("Submitting training run", {announce:true});
    trainingPanel().prepend(starting.box);
    try {
      trainingData.requestId ||= crypto.randomUUID().replace(/-/g, "");
      const run = await trainingPost("runs", { id: trainingData.requestId, ...options });
      delete trainingData.requestId;
      trainingRun = run.id;
      await loadTrainingRuns();
    } catch (error) {
      message(error.message, true);
      $("training-start").disabled = false;
    } finally {
      starting.box.remove();
      trainingBusy = false;
    }
  });

  function chatControls() {
    const locked = Boolean(chatRequest) || historyBusy;
    const unavailable = locked || (meta?.named_conversations && !chatBook);
    $("ollama-run").disabled = Boolean(unavailable);
    for (const id of ["chat-picker","chat-new","chat-rename","chat-delete"]) $(id).disabled = Boolean(unavailable);
    $("ollama-stop").disabled = !chatRequest || chatRequest.signal.aborted;
    $("ollama-regenerate").disabled = locked || !chatInput;
    $("ollama-clear").disabled = locked || !chatInput;
    $("ollama-model").disabled = locked;
  }

  // Text-only rendering. Never interpret model-provided HTML, links or attributes.
  function renderAnswer(output, content) {
    output.replaceChildren();
    content.split(/^\x60\x60\x60[^\S\r\n]*[\w+-]*\r?$/m).forEach((block, index) => {
      if (index % 2) {
        const code = block.replace(/^\r?\n|\r?\n$/g, "");
        const pre = el("pre");
        const copy = el("button", "Copy code", "secondary");
        copy.type = "button";
        copy.addEventListener("click", async () => {
          try { await navigator.clipboard.writeText(code); message("Code copied."); }
          catch { message("Select the code and copy it manually.", true); }
        });
        pre.append(el("code", code));
        output.append(pre, copy);
        return;
      }
      const text = el("div");
      for (const token of block.trim().split(/(\*\*[^*\n]+\*\*|\x60[^\x60\n]+\x60)/g)) {
        if (token.startsWith("**") && token.endsWith("**") && token.length > 4) text.append(el("strong", token.slice(2,-2)));
        else if (token.startsWith("\x60") && token.endsWith("\x60") && token.length > 2) text.append(el("code", token.slice(1,-1)));
        else text.append(document.createTextNode(token));
      }
      output.append(text);
    });
  }

  function copyReply(content) {
    const copy = el("button", "Copy response", "secondary");
    copy.type = "button";
    copy.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(content); message("Response copied."); }
      catch { message("Clipboard access is unavailable in this browser.", true); }
    });
    return copy;
  }

  function chatTurn(role, value) {
    const article = el("article", undefined, "chat-turn");
    article.dataset.speaker = role;
    const output = el("div", value, "output");
    article.append(el("strong", role), output);
    if (role === "Assistant" && value) {
      renderAnswer(output, value);
      article.append(copyReply(value));
    }
    return { article, output };
  }

  function updateTurnList() {
    const list = $("turn-list");
    const prompts = $("result-panel").querySelectorAll('[data-speaker="You"]');
    list.classList.toggle("hidden", !prompts.length);
    list.replaceChildren(el("strong", "In this conversation"));
    prompts.forEach((turn, i) => {
      const jump = el("button", (i + 1) + " · " + turn.querySelector(".output").textContent.slice(0, 100));
      jump.type = "button";
      jump.addEventListener("click", () => {
        turn.tabIndex = -1;
        turn.focus({preventScroll:true});
        turn.scrollIntoView({block:"start"});
      });
      list.append(jump);
    });
  }

  async function changeConversation(action, options = {}) {
    if (!chatBook || historyBusy || chatRequest) return;
    const model = historyModel;
    const discard = action !== "rename" && $("ollama-prompt").value.trim();
    if (discard && !window.confirm("Discard your unsent message?")) {
      $("chat-picker").value = chatBook.active;
      return;
    }
    historyBusy = true;
    chatControls();
    message("Updating conversations…");
    try {
      const mutation = {method:"POST",
        headers:{"Content-Type":"application/json"},
        body:JSON.stringify({model,version:chatBook.version,action,...options})};
      let updated;
      // Aborting a stream in the browser can precede release of the model's
      // chat lock. Only this explicit pre-write refusal is safe to retry.
      for (const delay of [0, 300, 700, 1400, 2400]) {
        if (delay) await new Promise(resolve => setTimeout(resolve, delay));
        try {
          updated = await request("/api/chat/history", mutation);
          break;
        } catch (error) {
          if (error.status !== 409 || error.message !== "Stop the active response before changing conversations.") throw error;
          message("Waiting for the previous response to stop…");
        }
      }
      if (!updated) throw new Error("The previous response is still stopping. Try your conversation change again shortly.");
      if (model !== $("ollama-model").value) return;
      if (action !== "rename") $("ollama-prompt").value = "";
      historyModel = "";
      await restoreChat(updated);
      message("Conversation saved.");
    } catch (error) {
      $("chat-picker").value = chatBook.active;
      message(error.message, true);
    } finally {
      historyBusy = false;
      chatControls();
    }
  }

  $("chat-picker").addEventListener("change", event => void changeConversation("open",{id:event.target.value}));
  for (const [id, action] of [["chat-new","create"], ["chat-rename","rename"]]) {
    $(id).addEventListener("click", () => {
      const name = window.prompt("Conversation name (up to 64 characters)", action === "rename" ?
        $("chat-picker").selectedOptions[0]?.textContent : "")?.trim();
      if (name) void changeConversation(action,{name});
    });
  }
  $("chat-delete").addEventListener("click", () => {
    if (chatBook && window.confirm("Delete this conversation and all its saved messages?")) {
      void changeConversation("delete",{id:chatBook.active});
    }
  });

  async function restoreChat(updated) {
    const model = $("ollama-model").value;
    if (!model || model === historyModel || chatRequest) return;
    historyModel = model;
    historyBusy = true;
    chatBook = null;
    $("chat-picker").replaceChildren();
    conversation = [];
    chatInput = null;
    chatControls();
    try {
      $("result-panel").replaceChildren(activity("Restoring conversation", {announce:true}).box);
      updateTurnList();
      const saved = updated || await request("/api/chat/history?" + new URLSearchParams({ model }));
      if (historyModel !== model || chatRequest) return;
      if (meta.named_conversations) {
        chatBook = saved;
        $("chat-picker").replaceChildren(...saved.chats.map(chat => new Option(chat.name,chat.id)));
        $("chat-picker").value = saved.active;
      }
      const items = Array.isArray(saved.messages) ? saved.messages : [];
      conversation = items.filter(item => ["user", "assistant"].includes(item?.role) && typeof item.content === "string");
      const system = items.find(item => item?.role === "system" && typeof item.content === "string");
      $("ollama-system").value = system?.content || "";
      const panel = $("result-panel");
      if (conversation.at(-2)?.role === "user" && conversation.at(-1)?.role === "assistant") {
        chatInput = { prompt: conversation.at(-2).content, history: conversation.slice(0, -2) };
      }
      if (conversation.length) {
        panel.className = "panel results has-output chat-results";
        panel.replaceChildren(...conversation.map(item => chatTurn(item.role === "user" ? "You" : "Assistant", item.content).article));
      } else {
        panel.className = "panel results";
        panel.replaceChildren(el("p", "Start a new conversation."));
      }
      updateTurnList();
      chatControls();
    } catch (error) {
      if (historyModel === model && !chatRequest) {
        historyModel = "";
        const retry = el("button", "Retry history", "secondary");
        retry.type = "button";
        retry.addEventListener("click", () => void restoreChat());
        $("result-panel").replaceChildren(el("p", "Conversation history unavailable."), retry);
        message(error.message, true);
      }
    } finally {
      historyBusy = false;
      chatControls();
    }
  }

  function finishChatTurn(turn, content, metrics, model, firstText) {
    renderAnswer(turn.output, content);
    const facts = el("div", undefined, "metric");
    facts.append(el("span", model + " · Ollama"));
    if (Number.isFinite(firstText)) facts.append(el("span", `First text ${firstText.toFixed(2)} s`));
    if (Number.isFinite(metrics.input_tokens)) facts.append(el("span", `${metrics.input_tokens} input tokens · ${metrics.context_limit} context limit`));
    if (Number.isFinite(metrics.output_tokens)) facts.append(el("span", `${metrics.output_tokens} output tokens`));
    if (Number.isFinite(metrics.tokens_per_second)) facts.append(el("span", `${metrics.tokens_per_second} tokens/s`));
    const loadTime = metrics.load_seconds;
    if (Number.isFinite(loadTime)) facts.append(el("span", `Model load ${loadTime.toFixed(2)} s`));
    turn.article.append(facts, copyReply(content));
  }

  async function streamChat(regenerate = false) {
    if (chatRequest || historyBusy || (meta?.named_conversations && !chatBook)) return;
    const model = $("ollama-model").value;
    const prompt = regenerate ? chatInput?.prompt : $("ollama-prompt").value.trim();
    if (!model || !prompt) { message("Choose an installed model and enter a message.", true); return; }
    const system = $("ollama-system").value.trim();
    let history = regenerate ? chatInput.history.slice() : conversation.slice();
    while (history.length > 22 || (history.length && system.length + prompt.length +
        history.reduce((size, item) => size + item.content.length, 0) > 12000)) history = history.slice(2);
    if (system.length + prompt.length > 12000) {
      message("Shorten the message or system instructions to a total of 12,000 characters.", true);
      return;
    }
    chatInput = { prompt, history };
    const user = { role: "user", content: prompt };
    const body = {
      model, messages: [...(system ? [{ role: "system", content: system }] : []), ...history, user],
      max_tokens: Number($("ollama-tokens").value),
      temperature: Number($("ollama-temperature").value), top_p: Number($("ollama-top-p").value),
    };
    if (chatBook) body.history_version = chatBook.version;
    if ($("ollama-seed").value !== "") body.seed = $("ollama-seed").valueAsNumber;
    const panel = $("result-panel");
    panel.className = "panel results has-output chat-results";
    const previousTurns = history.map((item) => chatTurn(item.role === "user" ? "You" : "Assistant", item.content));
    const answer = chatTurn("Assistant", "");
    panel.replaceChildren(...previousTurns.map((turn) => turn.article), chatTurn("You", prompt).article, answer.article);
    updateTurnList();
    const controller = new AbortController();
    const streaming = activity("Waiting for response", {announce:true});
    answer.article.prepend(streaming.box);
    chatRequest = controller;
    chatControls();
    let content = "";
    let firstText;
    let metrics;
    let reader;
    try {
      message("Waiting for " + model + "…");
      const response = await fetch(base + "/proxy/api/chat/stream", {
        method: "POST", credentials: "same-origin", signal: controller.signal,
        headers: { "Content-Type": "application/json", "X-Coresome-CSRF": csrfToken() },
        body: JSON.stringify(body),
      });
      if (!response.ok) {
        const detail = await response.json().catch(() => ({}));
        throw new Error(detail.error || detail.message || "Chat is unavailable. Reopen this workspace and retry.");
      }
      if (!response.body) throw new Error("Streaming is unavailable in this browser.");
      reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      while (true) {
        const chunk = await reader.read();
        if (chunk.done) break;
        const lines = (buffer + decoder.decode(chunk.value, { stream: true })).split("\n");
        buffer = lines.pop();
        if (buffer.length > 65536) throw new Error("The inference response exceeded its stream limit.");
        for (const line of lines) {
          if (!line) continue;
          const item = JSON.parse(line);
          if (item.type === "delta") {
            if (item.first_text_seconds !== undefined) {
              firstText = item.first_text_seconds;
              streaming.update("Receiving response");
              message("Receiving response…");
            }
            content += item.text;
            answer.output.textContent = content;
          } else if (item.type === "done") {
            metrics = item;
          } else if (item.type === "loading") {
            streaming.update("Loading " + model);
            message("Loading " + model + "…");
          } else if (item.type === "error") {
            throw new Error(item.message);
          }
        }
        if (metrics) break;
      }
      if (!metrics || !content.trim()) throw new Error("The model returned no complete text. Try a higher output token limit.");
      if (chatBook && metrics.history_version) chatBook.version = metrics.history_version;
      conversation = [...history, user, { role: "assistant", content }];
      if (!regenerate && $("ollama-prompt").value.trim() === prompt) $("ollama-prompt").value = "";
      message(metrics.history_saved === false ? "Response complete. Workspace history could not be saved." : "Response complete.");
    } catch (error) {
      if (controller.signal.aborted) message("Response stopped.");
      else message(error.message, true);
    } finally {
      streaming.box.remove();
      if (reader) void reader.cancel().catch(() => {});
      if (content) finishChatTurn(answer, content, metrics || {}, model, firstText);
      chatRequest = null;
      chatControls();
    }
  }

  $("ollama-stop").addEventListener("click", () => { chatRequest?.abort(); chatControls(); });
  $("ollama-regenerate").addEventListener("click", () => void streamChat(true));
  $("ollama-clear").addEventListener("click", async () => {
    if (chatRequest || historyBusy || meta?.named_conversations) return;
    if (!window.confirm("Clear all messages for this conversation?")) return;
    if (meta?.chat_history) {
      try {
        await request("/api/chat/history/clear", { method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ model: $("ollama-model").value }) });
      } catch (error) {
        message(error.message, true);
        return;
      }
    }
    conversation = [];
    chatInput = null;
    const panel = $("result-panel");
    panel.className = "panel results";
    panel.replaceChildren(el("p", "Start a new conversation."));
    updateTurnList();
    $("ollama-prompt").focus();
    chatControls();
  });
  $("ollama-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (meta.streaming_chat) { await streamChat(); return; }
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
  function setAudioFile(file) {
    if (!file) return;
    if (!audioExtension(file.name)) {
      $("audio-file-note").textContent = "Choose a supported audio file.";
      return;
    }
    const transfer = new DataTransfer();
    transfer.items.add(file);
    $("audio-file").files = transfer.files;
    uploadedAudio = "";
    $("audio-file-note").textContent = file.name + " · " + bytes(file.size) + " · " + formatSpeed(0);
  }
  $("audio-file").addEventListener("change", () => {
    const file = $("audio-file").files && $("audio-file").files[0];
    if (file) setAudioFile(file);
  });
  const audioZone = $("audio-file-wrap");
  for (const type of ["dragenter", "dragover"]) {
    audioZone.addEventListener(type, (event) => {
      event.preventDefault();
      audioZone.classList.add("dragging");
    });
  }
  audioZone.addEventListener("dragleave", (event) => {
    if (!audioZone.contains(event.relatedTarget)) audioZone.classList.remove("dragging");
  });
  audioZone.addEventListener("drop", (event) => {
    event.preventDefault();
    audioZone.classList.remove("dragging");
    const file = event.dataTransfer.files && event.dataTransfer.files[0];
    if (file) setAudioFile(file);
  });
  $("audio-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    if (activeJob) return;
    const model = $("audio-model").value;
    if (!model) { message("The transcription model is unavailable on this host.", true); return; }
    const file = $("audio-file").files && $("audio-file").files[0];
    $("audio-run").disabled = true;
    $("audio-result").classList.add("hidden");
    try {
      if (file) {
        const result = await uploadFileChunked(
          file,
          (progress) => {
            const percent = progress.total ? Math.round(progress.uploaded * 100 / progress.total) : 0;
            const text = "Uploading " + file.name + " · " + percent + "% · " + formatSpeed(progress.speed);
            message(text);
            $("audio-file-note").textContent = text;
          },
          null,
        );
        uploadedAudio = result.entry?.name || String(result.path || "").split("/").pop();
        $("audio-file").value = "";
      }
      if (!uploadedAudio) throw new Error("Choose an audio file first.");
      message("Submitting transcription…");
      const job = await request("/api/transcribe", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ model_id: model, language: $("audio-language").value, audio_name: uploadedAudio }),
      });
      followJob(job.id, "audio");
    } catch (error) {
      message(error.message, true);
      $("audio-run").disabled = false;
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
    if (meta.kind === "audio") {
      const entry = fileEntries.find((item) => selectedFiles.has(item.path) && audioExtension(item.name));
      if (!entry) return;
      uploadedAudio = entry.name;
      $("audio-file").value = "";
      $("audio-file-note").textContent = entry.name + " · ready from Inputs";
      setView("create");
      $("audio-run").focus();
      return;
    }
    const entry = fileEntries.find((item) => selectedFiles.has(item.path) && imageExtension(item.name));
    if (!entry) return;
    if (meta.creator_studio && window.creatorStudio) {
      void window.creatorStudio.useWorkspaceImage(entry, "input").catch((error) => setFilesMessage(error.message, true));
      return;
    }
    uploadedImage = entry.name; previewReference(null, entry);
    $("comfy-image").value = "";
    $("source-file-note").textContent = entry.name + " · ready from Inputs";
    $("comfy-workflow").value = meta.profile === "video" ? "image_to_video" : "image_to_image";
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
