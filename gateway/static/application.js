(function () {
  "use strict";
  const base = window.location.pathname.replace(/\/$/, "");
  const $ = (id) => document.getElementById(id);
  let meta = null;
  let pollTimer = null;
  let activeJob = null;
  let uploadedImage = "";
  let syncedWorkflow = "";

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("coresome-theme", theme);
    document.querySelector('meta[name="theme-color"]').content = theme === "light" ? "#f7f9fc" : "#05070e";
    $("theme-toggle").textContent = theme === "light" ? "Dark" : "Light";
  }
  applyTheme(localStorage.getItem("coresome-theme") === "light" ? "light" : "dark");
  $("theme-toggle").addEventListener("click", () => applyTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light"));

  async function request(path, options) {
    const response = await fetch(base + "/proxy" + path, { credentials: "same-origin", ...options });
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || "Application request failed");
    return payload;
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
      const card = el("article", undefined, "model");
      const badge = el("span", model.license || "License not listed", "pill");
      card.appendChild(badge);
      card.appendChild(el("h3", model.name || model.id));
      card.appendChild(el("p", model.description || ""));
      const metaRow = el("div", undefined, "model-meta");
      const total = model.total_bytes || model.size_bytes || 0;
      metaRow.appendChild(el("span", bytes(total)));
      const state = model.state === "ready" ? "Installed" : model.state === "verifying" ? "Verifying" : model.state === "downloading" ? (model.status || "Downloading") : model.state === "failed" ? "Needs attention" : "Not downloaded";
      metaRow.appendChild(el("span", state));
      card.appendChild(metaRow);
      const progress = el("div", undefined, "progress");
      const bar = el("i");
      const downloaded = Number(model.bytes_downloaded || 0);
      const expected = Number(model.total_bytes || total || 0);
      bar.style.width = expected ? Math.max(0, Math.min(100, downloaded * 100 / expected)) + "%" : "0%";
      progress.appendChild(bar);
      card.appendChild(progress);
      if (model.error) card.appendChild(el("p", model.error));
      const actions = el("div", undefined, "model-actions");
      actions.appendChild(el("span", expected ? bytes(downloaded) + " / " + bytes(expected) : "", "note"));
      if (model.state !== "ready" && !model.installed_elsewhere) {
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
        actions.appendChild(el("span", "Ready to use", "status ok"));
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
    const compatible = (meta.models || []).find((model) => (model.workflows || []).includes(workflow));
    if (compatible) $("comfy-model").value = compatible.id;
    syncedWorkflow = workflow;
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
      $("headline").textContent = meta.kind === "comfyui" ? "Generate images and short videos" : "Run local language models";
      $("subtitle").textContent = meta.kind === "comfyui" ? "Use the approved ComfyUI workflows on your allocated GPU." : "Download a supported model, chat in your browser, or use the loopback API in Web Terminal.";
      const status = $("status");
      status.textContent = meta.upstream_healthy ? "Application ready" : "Starting application";
      status.className = "status " + (meta.upstream_healthy ? "ok" : "");
      $("setup-title").textContent = meta.kind === "comfyui" ? "Create" : "Chat with Ollama";
      renderModels();
      renderControls();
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
  function showResult(media) {
    const panel = $("result-panel");
    panel.replaceChildren();
    panel.className = "panel results has-output";
    const wrap = el("div", undefined, "result-media");
    const item = el("figure");
    if (media.kind === "video") {
      const video = el("video");
      video.controls = true;
      video.playsInline = true;
      video.src = media.url;
      item.appendChild(video);
    } else {
      const image = el("img");
      image.alt = "Generated output";
      image.src = media.url;
      item.appendChild(image);
    }
    const link = el("a", "Download result", "download");
    link.href = media.url;
    link.download = media.filename || "coresome-result";
    item.appendChild(link);
    wrap.appendChild(item);
    panel.appendChild(wrap);
  }
  async function pollJob(id) {
    try {
      const job = await request("/api/jobs/" + encodeURIComponent(id));
      const state = job.state === "succeeded" ? "Generation complete" : job.state === "failed" ? (job.error || "Generation failed") : job.state === "running" ? "Running on GPU" : "Queued";
      message(state, job.state === "failed");
      if (job.state === "succeeded" && job.outputs && job.outputs.length) {
        const output = job.outputs[0];
        showResult({ ...output, url: base + "/proxy/" + output.url });
        activeJob = null;
        $("comfy-run").disabled = false;
        return;
      }
      if (job.state === "failed") {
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
  $("comfy-workflow").addEventListener("change", () => syncComfyFields(true));
  $("comfy-model").addEventListener("change", () => {
    const model = modelById($("comfy-model").value);
    const video = $("comfy-workflow").value === "text_to_video";
    if (model && !(model.workflows || []).includes($("comfy-workflow").value)) message(video ? "Select Wan 2.1 for video generation." : "Select Stable Diffusion 1.5 for image workflows.", true);
    else message("");
  });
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
          message("Uploading image…");
          const result = await request("/api/upload?name=" + encodeURIComponent(file.name), { method: "POST", body: file });
          uploadedImage = result.name;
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
  refresh();
})();
