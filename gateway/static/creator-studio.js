(function () {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const states = {
    queued: "Queued", preparing: "Preparing", generating: "Generating", encoding: "Encoding",
    completed: "Completed", failed: "Failed", cancelled: "Cancelled",
  };
  const working = new Set(["queued", "preparing", "generating", "encoding"]);
  const sceneFields = {
    title: "title", prompt: "visual_prompt", camera: "camera", subject: "subject",
    environment: "environment", lighting: "lighting", continuity: "continuity", negative: "negative_prompt",
  };

  function node(tag, label, className) {
    const element = document.createElement(tag);
    if (label !== undefined) element.textContent = label;
    if (className) element.className = className;
    return element;
  }

  function button(label, action, className = "secondary") {
    const element = node("button", label, className);
    element.type = "button";
    element.addEventListener("click", action);
    return element;
  }

  function label(name, control) {
    const element = node("label", name);
    element.append(control);
    return element;
  }

  function option(value, name) {
    const element = node("option", name);
    element.value = value;
    return element;
  }

  function show(element, visible) {
    element.classList.toggle("hidden", !visible);
  }

  const clipSeconds = (frames, fps) => `${(frames / fps).toFixed(2)} s`;
  const dollars = (amount, digits) => Number.isFinite(amount) ? `$${amount.toFixed(digits)}` : "Unavailable";

  const storyTemplates = {
    product: "Show the product in context, highlight a feature through visible motion, then end with a clean hero shot.",
    cinematic: "Establish the setting, develop visual tension and resolve it with a strong final composition.",
    social: "Lead with a clear visual hook, keep the subject easy to read on a phone and close with a memorable beat.",
    story: "Give one subject a visual goal, a small obstacle and a clear outcome. Keep their appearance consistent.",
    education: "Introduce the subject and show the steps in a clear visual sequence with an illustrative final example.",
    travel: "Establish the location, move through a point of interest and end with a wider sense of place.",
    animation: "Define a consistent medium, palette and character silhouette. Develop the action through distinct visual beats.",
  };

  function targetFrames(available, seconds, fps) {
    if (!available.length) return [];
    const target = seconds * fps;
    let best = { frames: [], distance: Infinity };
    let choices = new Map([[0, []]]);
    for (let count = 1; count <= 30; count++) {
      const next = new Map();
      for (const [sum, clips] of choices) {
        for (const frames of available) {
          const total = sum + frames;
          if (next.has(total)) continue;
          if (total > 120 * fps) continue;
          const sequence = [...clips, frames];
          next.set(total, sequence);
          const distance = Math.abs(total - target);
          if (distance < best.distance) best = { frames: sequence, distance };
        }
      }
      if (best.distance === 0 || count * Math.min(...available) > target + best.distance) break;
      choices = next;
    }
    return best.frames.sort((left, right) => right - left);
  }

  function mount({ base, caps, request, planRequest, uploadFile, message, openFiles, bytes, modelReady }) {
    const shell = $("creator-shell");
    if (shell.dataset.mounted) return window.creatorStudio;
    shell.dataset.mounted = "true";
    const imageConditioning = caps.image_conditioning !== false;
    const imageRequired = caps.image_required === true;
    const localStoryboard = caps.local_storyboard === true;
    const managedProjects = caps.project_management === true;
    const editedExports = caps.edited_exports === true;
    show($("creator-audience-settings"), managedProjects);
    show($("creator-scene-seed").closest("label"), managedProjects);
    show($("creator-caption-fields"), editedExports);
    show($("creator-export-settings"), editedExports);
    show($("caption-tool"), editedExports);
    show($("audio-tool"), editedExports);
    if (caps.advanced_exports) {
      for (const [id, value] of [["creator-export-resolution", "2160"], ["creator-export-fps", "60"]]) {
        $(id).querySelector('option[value="' + value + '"]').hidden = false;
      }
      $("creator-export-processing").textContent = "For vertical or landscape projects up to 30 seconds, choose 4K upscaling up to 30 FPS or 60 FPS motion interpolation up to 720p.";
    }
    $("creator-planner-settings").open = !localStoryboard;
    show($("creator-local-planner"), localStoryboard);
    show($("creator-simple-reference"), imageConditioning);
    show($("creator-scene-strategy").closest("label"), imageConditioning);
    if (imageRequired) $("creator-scene-strategy").querySelector('[value="none"]').hidden = true;
    if (caps.fixed_steps) {
      $("creator-steps").value = caps.fixed_steps;
      $("creator-steps").readOnly = true;
    }
    const prefix = "/api/creator/";
    const sessionKey = "creator:" + base;
    let mode = "simple";
    let project;
    let activeScene = 0;
    let dirty = false;
    let latestQueue;
    let queueMark = "";
    let selectedPreview = "";
    let followLatest = true;
    let continuedFrom = null;
    let reviewAction;
    let workingAction = false;
    let projectEdit = 0;
    let saveTimer;
    let saving;
    let dragging;
    let extension;
    let ambient;
    let followExport;
    const batch = new Set();

    const get = (path) => request(prefix + path);
    const safeMedia = (path) => typeof path === "string" &&
      /^api\/creator\/media\/[a-f0-9-]{36}\/(video|start-frame|last-frame|reference|prepared|srt|vtt)$/.test(path);

    function media(path, download) {
      return safeMedia(path) ? base + "/proxy/" + path + (download ? "?download=1" : "") : "";
    }

    async function post(path, body) {
      const serialized = JSON.stringify([path, body]);
      const binary = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(serialized));
      const key = sessionKey + ":request:" + Array.from(new Uint8Array(binary), (n) => n.toString(16).padStart(2, "0")).join("");
      const id = sessionStorage.getItem(key) || crypto.randomUUID();
      sessionStorage.setItem(key, id);
      try {
        const result = await request(prefix + path, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ ...body, request_id: id }),
        });
        sessionStorage.removeItem(key);
        return result;
      } catch (error) {
        if (error.status && error.status < 500) sessionStorage.removeItem(key);
        throw error;
      }
    }

    function announce(value, error = false) {
      message(value, error);
    }

    async function action(control, work) {
      if (workingAction) return;
      workingAction = true;
      control.disabled = true;
      try {
        announce("");
        await work();
      } catch (error) {
        announce(error.message, true);
      } finally {
        workingAction = false;
        control.disabled = false;
      }
    }

    function canvas(root, change, withDuration) {
      let selected = caps.presets[0];
      const field = node("fieldset", undefined, "creator-aspects");
      field.append(node("legend", "Aspect ratio"));
      const icons = new Map();
      for (const preset of [...caps.presets, { id: "custom", label: "Custom" }]) {
        const tile = button(undefined, () => {
          selected = preset;
          sync();
          change();
        }, "");
        const glyph = node("span", preset.id === "custom" ? "+" : undefined, "creator-aspect-icon");
        glyph.setAttribute("aria-hidden", "true");
        if (preset.output) {
          const [w, h] = preset.output;
          const frame = node("i");
          frame.style.width = Math.max(8, 24 * w / Math.max(w, h)) + "px";
          frame.style.height = Math.max(8, 22 * h / Math.max(w, h)) + "px";
          glyph.append(frame);
        }
        tile.append(glyph, node("strong", preset.id === "custom" ? "Custom" : preset.id));
        if (preset.id !== "custom") tile.append(node("span", preset.label));
        tile.title = preset.output ? `${preset.label} · ${preset.output.join(" × ")}` : "Enter a qualified native canvas";
        icons.set(preset.id, tile);
        field.append(tile);
      }
      const size = node("div", undefined, "row");
      const width = node("input");
      const height = node("input");
      for (const input of [width, height]) {
        input.type = "number";
        input.step = caps.alignment;
        input.min = Math.min(...caps.native_sizes.map((item) => item.size[input === width ? 0 : 1]));
        input.max = Math.max(...caps.native_sizes.map((item) => item.size[input === width ? 0 : 1]));
        input.addEventListener("input", () => { sync(); change(); });
      }
      [width.value, height.value] = caps.default;
      size.append(label("Width", width), label("Height", height));
      const readout = node("p", undefined, "note");
      readout.setAttribute("aria-live", "polite");
      const duration = node("select");
      duration.addEventListener("change", change);
      root.className = "form";
      root.append(field, size, readout);
      if (withDuration) root.append(label("Clip duration", duration));

      function getNative() {
        return selected.native || [Number(width.value), Number(height.value)];
      }

      function lengths() {
        const native = getNative();
        return caps.native_sizes.find((item) => item.size.every((value, index) => value === native[index]))?.frames || [];
      }

      function fill(select, preferred) {
        const available = lengths();
        select.replaceChildren(...available.map((frames) => option(frames, `${clipSeconds(frames, caps.fps)} · ${frames} frames · ${caps.fps} fps`)));
        select.value = String(available.includes(preferred) ? preferred : available[0] || "");
      }

      function sync(preferred = Number(duration.value)) {
        const custom = selected.id === "custom";
        const valid = lengths().length > 0;
        show(size, custom);
        width.disabled = !custom;
        height.disabled = !custom;
        width.setCustomValidity(valid ? "" : "Use a qualified native canvas listed below.");
        height.setCustomValidity(valid ? "" : "Use a qualified native canvas listed below.");
        for (const [id, tile] of icons) tile.setAttribute("aria-pressed", String(id === selected.id));
        readout.textContent = valid
          ? `${(selected.output || getNative()).join(" × ")} output${selected.processing === "center_crop" ? ` · center crop from ${getNative().join(" × ")} native` : " · native"}`
          : "Qualified native canvases: " + caps.native_sizes.map((item) => item.size.join(" × ")).join(", ");
        fill(duration, preferred);
      }

      function settings() {
        const [w, h] = getNative();
        if (!lengths().length) throw new Error(readout.textContent);
        return { aspect: selected.id, width: w, height: h, length: Number(duration.value) || lengths()[0] };
      }

      function set(values) {
        selected = caps.presets.find((item) => item.id === values.aspect) || (values.aspect === "custom" ? { id: "custom" } : caps.presets[0]);
        [width.value, height.value] = [values.width || caps.default[0], values.height || caps.default[1]];
        sync(values.length);
      }

      sync(caps.default_frames);
      return { fill, settings, set, lengths };
    }

    function referencePicker(root, change) {
      const drop = node("div", undefined, "creator-reference");
      const input = node("input");
      input.type = "file";
      input.accept = "image/png,image/jpeg,image/webp";
      const image = node("img");
      image.alt = "Selected reference image";
      const summary = node("figcaption", "Drop a PNG, JPEG or WebP here.", "note");
      const figure = node("figure");
      figure.append(image, summary);
      const note = node("p", "To use a generated image from another instance, download it from its Outputs and choose it here.", "note creator-reference-note");
      const progress = node("progress");
      progress.max = 100;
      progress.setAttribute("aria-label", "Reference upload progress");
      const fit = node("select");
      fit.append(option("crop", "Crop to fill without stretching"), option("fit", "Fit entire image with padding"));
      const fitLabel = label("Reference framing", fit);
      const remove = button("Remove image", () => {
        set(null);
        change(null, fit.value);
      });
      const choose = label("Choose or replace image", input);
      drop.append(figure, choose, progress, note, fitLabel, remove);
      const category = node("select");
      for (const [value, name] of [["general", "General reference"], ["character", "Character"], ["product", "Product"],
        ["environment", "Environment"], ["style", "Visual style"], ["frame", "Generated frame"]]) {
        category.append(option(value, name));
      }
      const library = node("select");
      library.append(option("", "Choose a saved reference"));
      const libraryLabel = label("Workspace references", library);
      const refresh = button("Load references", async () => {
        try {
          const result = await get("references");
          library.replaceChildren(option("", "Choose a saved reference"),
            ...result.references.map((asset) => option(asset.id,
              `${asset.name || "Image"} · ${asset.category || "general"} · ${asset.width} × ${asset.height}`)));
          show(libraryLabel, result.references.length > 0);
          if (!result.references.length) summary.textContent = "The workspace has no saved references yet.";
        } catch (error) {
          announce(error.message, true);
        }
      });
      library.addEventListener("change", async () => {
        if (!library.value || busy) return;
        try {
          const ref = await get("references/" + library.value);
          set(ref, fit.value);
          change(ref, fit.value);
        } catch (error) {
          announce(error.message, true);
        }
      });
      if (managedProjects) {
        show(libraryLabel, false);
        drop.append(label("New reference category", category), refresh, libraryLabel);
      }
      root.append(drop);
      let stored = null;
      let objectUrl = "";
      let busy = false;

      function set(ref, framing = "crop") {
        stored = ref;
        fit.value = framing;
        if (objectUrl) URL.revokeObjectURL(objectUrl);
        objectUrl = "";
        input.value = "";
        if (ref) {
          image.src = media(ref.url);
          summary.textContent = ref.caption || (ref.width ? `${ref.width} × ${ref.height} · ${bytes(ref.bytes)}` : "Saved reference");
        } else {
          image.removeAttribute("src");
          summary.textContent = "Drop a PNG, JPEG or WebP here.";
        }
        show(image, Boolean(ref));
        show(fitLabel, Boolean(ref));
        show(remove, Boolean(ref));
        show(progress, false);
        note.textContent = ref
          ? "Framing matches the native canvas. The aspect preset may crop the exported video separately."
          : "To use a FLUX image from another instance, download it from its Outputs and choose it here.";
      }

      async function fromFile(file) {
        if (busy) return;
        if (!file || !/\.(png|jpe?g|webp)$/i.test(file.name) || !file.size || file.size > 16 * 1024 ** 2) {
          summary.textContent = "Choose a PNG, JPEG or WebP image up to 16 MiB.";
          return;
        }
        const previous = stored;
        const previousFit = fit.value;
        busy = true;
        remove.disabled = true;
        input.disabled = true;
        if (objectUrl) URL.revokeObjectURL(objectUrl);
        objectUrl = URL.createObjectURL(file);
        image.src = objectUrl;
        show(image, true);
        summary.textContent = file.name;
        image.onload = () => {
          if (busy && image.naturalWidth) summary.textContent = `${image.naturalWidth} × ${image.naturalHeight} · ${bytes(file.size)}`;
        };
        show(progress, true);
        progress.value = 0;
        try {
          const uploaded = await uploadFile(file, ({ uploaded: sent, total }) => {
            progress.value = total ? Math.floor(100 * sent / total) : 0;
          });
          const ref = await request(prefix + "references/import", {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ folder: "input", name: uploaded.entry?.name || String(uploaded.path || "").split("/").pop(),
              ...(managedProjects ? { category: category.value } : {}) }),
          });
          set(ref, previousFit);
          change(ref, fit.value);
        } catch (error) {
          set(previous, previousFit);
          summary.textContent = error.message;
          announce(error.message, true);
        } finally {
          busy = false;
          remove.disabled = false;
          input.disabled = false;
          image.onload = null;
        }
      }

      set(null);
      input.addEventListener("change", () => void fromFile(input.files[0]));
      fit.addEventListener("change", () => change(stored, fit.value));
      for (const event of ["dragenter", "dragover"]) drop.addEventListener(event, (e) => {
        e.preventDefault();
        drop.classList.add("dragging");
      });
      drop.addEventListener("dragleave", (event) => {
        if (!drop.contains(event.relatedTarget)) drop.classList.remove("dragging");
      });
      drop.addEventListener("drop", (event) => {
        event.preventDefault();
        drop.classList.remove("dragging");
        void fromFile(event.dataTransfer.files[0]);
      });
      return { set, get: () => stored, fit: () => fit.value, busy: () => busy };
    }

    function preview(job) {
      if (!job?.output || job.id === selectedPreview) return;
      selectedPreview = job.id;
      const output = job.output;
      const settings = job.settings;
      const video = node("video");
      video.controls = true;
      video.playsInline = true;
      video.preload = "metadata";
      video.src = media(output.url);
      if (output.vtt_url && !output.burned_captions) {
        const captions = node("track");
        captions.kind = "captions";
        captions.label = "Project captions";
        captions.src = media(output.vtt_url);
        captions.default = true;
        video.append(captions);
      }
      $("creator-screen").replaceChildren(video);
      $("creator-preview-state").textContent = settings.title;
      $("creator-preview-details").replaceChildren(
        node("span", `${job.kind === "video" ? "Native" : job.kind === "loop" ? "Looped output" : "Output"} · ${output.width} × ${output.height}`), node("span", clipSeconds(output.frames, output.fps)),
        node("span", `${output.frames} frames · ${output.fps} fps`), node("span", bytes(output.bytes)),
        node("span", new Date(job.finished_at * 1000).toLocaleString()),
      );
      const download = node("a", "Download MP4");
      download.href = media(output.url, true);
      download.download = output.filename;
      const actions = [download];
      for (const kind of ["srt", "vtt"]) {
        if (output[kind + "_url"]) {
          const link = node("a", "Download " + kind.toUpperCase());
          link.href = media(output[kind + "_url"], true);
          actions.push(link);
        }
      }
      if (caps.video_extension && (job.kind === "video" || job.kind === "assembly")) {
        actions.push(button("Extend video", (event) => void action(event.currentTarget, () => openExtension(job, false))));
        if (settings.extension_sequence) {
          actions.push(button("Regenerate extension", (event) => void action(event.currentTarget, () => openExtension(job, true))));
        }
      }
      if (caps.ambient_loop && job.kind !== "ambient") {
        actions.push(button("Create long-form loop", () => openAmbient(job)));
      }
      if (job.kind === "video") {
        if (output.last_frame_url && !imageConditioning) {
          const frame = node("a", "Download final frame");
          frame.href = media(output.last_frame_url, true);
          frame.download = "last-frame.png";
          actions.push(frame);
        }
        if (imageConditioning && output.last_frame_url) actions.push(button("Continue video", () => {
          setMode("simple");
          simpleCanvas.set(settings);
          continuedFrom = job.id;
          simpleReference.set({ url: output.last_frame_url, caption: "Final frame from " + settings.title });
          $("creator-prompt").value = "";
          $("creator-prompt").focus();
          announce("The next clip will use this clip’s native final frame. Upload an image to replace it.");
        }));
        const details = node("details", undefined, "creator-continuity");
        details.append(node("summary", "Generation settings"),
          node("p", `${settings.width} × ${settings.height} native · ${settings.steps} steps · Seed ${settings.seed}`, "note"),
          node("p", settings.prompt, "note"));
        if (output.last_frame_url && !imageConditioning) {
          details.append(node("p", "To continue this shot, download its final frame. Upload it as a reference in an image-to-video workspace.", "note"));
        }
        actions.push(details);
      }
      $("creator-preview-actions").replaceChildren(...actions);
      show($("creator-continuity"), Boolean(output.last_frame_url));
      $("creator-continuity").open = false;
      const opening = $("creator-opening-image");
      show(opening, Boolean(output.start_frame_url));
      if (output.start_frame_url) opening.src = media(output.start_frame_url);
      else opening.removeAttribute("src");
      $("creator-continuity-image").src = media(output.last_frame_url) || "";
    }

    async function duplicate(job) {
      const settings = job.settings;
      setMode("simple");
      simpleCanvas.set(settings);
      $("creator-prompt").value = settings.prompt;
      $("creator-negative").value = settings.negative_prompt || "";
      $("creator-steps").value = settings.steps || "";
      $("creator-seed").value = settings.seed ?? "";
      continuedFrom = settings.continue_from || null;
      const reference = settings.reference ? await get("references/" + settings.reference) : null;
      const previous = continuedFrom ? await get("jobs/" + continuedFrom) : null;
      simpleReference.set(reference || (previous?.output && {
        url: previous.output.last_frame_url, caption: "Final frame from " + previous.settings.title,
      }), settings.fit);
      $("creator-prompt").focus();
    }

    function queueStatus(job) {
      if (job.state === "queued" && job.position) return `Queued · #${job.position}`;
      if (job.cancel_requested && working.has(job.state)) return "Cancelling";
      return states[job.state] || "Saved";
    }

    function renderQueue(snapshot) {
      const queue = $("creator-queue-list");
      const mark = JSON.stringify(snapshot);
      if (queueMark === mark) return;
      queueMark = mark;
      latestQueue = snapshot;
      const jobs = [...snapshot.jobs].sort((a, b) => {
        const aGroup = working.has(a.state) ? 0 : 1;
        const bGroup = working.has(b.state) ? 0 : 1;
        return aGroup - bGroup || (aGroup ? b.created_at - a.created_at : a.created_at - b.created_at);
      });
      const pending = jobs.filter((job) => working.has(job.state)).length;
      $("creator-queue-status").textContent = snapshot.paused
        ? "Queue paused. Resume to start the jobs that are waiting."
        : pending ? `${pending} in progress or waiting · one job at a time` : "No jobs are waiting.";
      show($("creator-resume"), snapshot.paused);
      show($("creator-pause"), managedProjects && !snapshot.paused && pending > 0);
      show($("creator-cancel-queued"), managedProjects && jobs.some((job) => job.state === "queued"));
      const cards = [];
      const active = document.activeElement?.dataset.queueAction;
      for (const job of jobs) {
        const card = node("article", undefined, "creator-job");
        const identity = node("div");
        const seconds = job.estimated_seconds
          ? ` · about ${job.estimated_seconds}s based on ${job.estimate_source === "workspace" ? "recent jobs" : "qualification"}` : "";
        const dimensions = job.settings.output_width ? `${job.settings.output_width} × ${job.settings.output_height}` : "";
        identity.append(node("strong", job.settings.title || "Video"),
          node("span", (job.kind === "ambient" ? "Long-form loop · " : job.kind === "assembly" ? "Final assembly · " : "") + dimensions + seconds, "note"));
        if (job.progress && job.state === "generating" && !job.cancel_requested) {
          identity.append(node("span", `Denoising step ${job.progress.step} of ${job.progress.steps}`, "note"));
        }
        if (job.error) identity.append(node("span", job.error, "note"));
        const badge = node("span", queueStatus(job), "creator-state");
        badge.dataset.state = job.state;
        card.append(identity, badge);
        const controls = node("div", undefined, "creator-actions");
        const addAction = (name, callback) => {
          const control = button(name, (event) => void action(event.currentTarget, callback));
          control.dataset.queueAction = job.id + ":" + name;
          controls.append(control);
        };
        if (working.has(job.state) && !job.cancel_requested) {
          addAction("Cancel", async () => { await post("jobs/" + job.id + "/cancel", {}); await poll(); });
        }
        if (job.kind !== "ambient" && !job.settings.extend_source && (job.state === "failed" || job.state === "cancelled")) {
          addAction("Retry", async () => { await post("jobs/" + job.id + "/retry", {}); await poll(); });
        }
        if (job.kind === "video") addAction("Duplicate settings", () => duplicate(job));
        if (job.output) {
          addAction("Preview", async () => { followLatest = false; preview(job); });
          const link = node("a", "MP4");
          link.href = media(job.output.url, true);
          link.download = job.output.filename;
          controls.append(link);
        }
        card.append(controls);
        cards.push(card);
      }
      queue.replaceChildren(...cards);
      if (active) [...queue.querySelectorAll("button")].find((item) => item.dataset.queueAction === active)?.focus({ preventScroll: true });
      const newest = jobs.find((job) => job.state === "completed");
      const completedExport = jobs.find((job) => job.id === followExport && !working.has(job.state));
      if (completedExport) {
        followExport = null;
        if (completedExport.output) preview(completedExport);
      }
      if (newest && followLatest && mode === "simple" && document.querySelector("#creator-screen video")?.paused !== false) {
        preview(newest);
      }
      const list = $("creator-project-select");
      const previous = list.value;
      list.replaceChildren(option("", "Choose a saved project"),
        ...snapshot.projects.map((item) => option(item.id, item.title + (item.archived_at ? " · Archived" : ""))));
      list.value = project?.id || previous || "";
      show($("creator-project-select-wrap"), snapshot.projects.length > 0);
    }

    async function poll() {
      if (document.hidden) return;
      try {
        const snapshot = await get("queue");
        renderQueue(snapshot);
        if (mode === "studio" && project?.id && !dirty && !saving) {
          const edit = projectEdit;
          const current = await get("projects/" + project.id);
          if (!dirty && !saving && projectEdit === edit && project?.id === current.id &&
              JSON.stringify(current) !== JSON.stringify(project)) {
            const changedVersion = project.version !== current.version;
            if (changedVersion && $("creator-project").contains(document.activeElement)) return;
            const selectedId = scene()?.id;
            project = current;
            activeScene = Math.max(0, project.scenes.findIndex(item => item.id === selectedId));
            if (changedVersion) loadProjectFields();
            else { if (!dragging) renderTimeline(); renderSceneStatus(); }
          }
        }
      } catch (error) {
        $("creator-queue-status").textContent = error.status === 401 || error.status === 403
          ? "Workspace access ended. Reopen this instance from the dashboard to reconnect."
          : "Queue status unavailable. Reconnecting…";
      }
    }

    function makeScene(first) {
      return { id: crypto.randomUUID(), title: "", visual_prompt: "", camera: "", subject: "",
        environment: "", lighting: "", continuity: "", negative_prompt: "", length: caps.default_frames,
        fit: "crop", reference: null,
        reference_strategy: imageRequired && first ? "upload" : first || !imageConditioning ? "none" : "previous_frame" };
    }

    function setMode(next) {
      mode = next;
      show($("timeline-panel"), next === "studio");
      if (next === "simple" || project) updateDraft();
      $("creator-simple-mode").setAttribute("aria-pressed", String(next === "simple"));
      $("creator-studio-mode").setAttribute("aria-pressed", String(next === "studio"));
      show($("creator-simple"), next === "simple");
      show($("creator-project"), next === "studio");
      if (next === "studio") void refreshProviders();
      if (next === "studio" && !project) {
        const previous = sessionStorage.getItem(sessionKey + ":project");
        if (previous) void loadProject(previous).catch(() => newProject());
        else newProject();
      }
    }

    function newProject() {
      clearTimeout(saveTimer);
      batch.clear();
      const preset = caps.presets.find((item) => item.id === "9:16") || caps.presets[0];
      const lengths = caps.native_sizes.find((item) => item.size.every((value, index) => value === preset.native[index])).frames;
      const first = { ...makeScene(true), length: lengths.includes(caps.default_frames) ? caps.default_frames : lengths[0] };
      project = { title: "Untitled project", instruction: "", canvas: { aspect: preset.id }, scenes: [first] };
      activeScene = 0;
      dirty = true;
      loadProjectFields();
    }

    function loadProjectFields(restoreLeft) {
      $("creator-project-title").value = project.title;
      $("creator-story-idea").value = project.instruction || "";
      $("creator-visual-guide").value = project.visual_guide || "";
      $("creator-language").value = project.language || "en";
      $("creator-platform").value = project.platform || "";
      $("creator-characters").value = project.characters || "";
      $("creator-project-select").value = project.id || "";
      if (managedProjects) $("creator-story-duration").value = String(project.target_duration || 6);
      show($("creator-project-actions"), managedProjects && Boolean(project.id));
      $("creator-archive-project").textContent = project.archived_at ? "Restore project" : "Archive project";
      show($("creator-delete-project"), caps.project_deletion === true && Boolean(project.archived_at));
      $("creator-save-state").textContent = project.archived_at ? "Archived project" : "";
      if (editedExports) loadExportOptions();
      projectCanvas.set(project.canvas);
      updateStoryLength();
      renderTimeline(undefined, restoreLeft);
      loadSceneFields();
    }

    async function loadProject(id) {
      clearTimeout(saveTimer);
      project = await get("projects/" + id);
      batch.clear();
      sessionStorage.setItem(sessionKey + ":project", id);
      let saved;
      try { saved = JSON.parse(sessionStorage.getItem(sessionKey + ":timeline:" + id)); } catch {}
      activeScene = Math.max(0, project.scenes.findIndex(item => item.id === saved?.id));
      dirty = false;
      loadProjectFields(Number.isFinite(saved?.left) ? saved.left : 0);
    }

    function scene() {
      return project.scenes[activeScene];
    }

    function updateDraft() {
      const studio = mode === "studio";
      if (studio && !project) return;
      if (studio) {
        const frames = project.scenes.reduce((sum, item) => sum + Number(item.length), 0);
        $("timeline-duration").textContent = project.scenes.length + " clips · " + clipSeconds(frames, caps.fps) + " planned";
      }
      if (!$("clip-draft")) return;
      let settings;
      try { settings = studio ? projectCanvas.settings() : simpleCanvas.settings(); }
      catch { $("draft-format").textContent = "Choose a supported canvas"; return; }
      const frames = studio ? scene().length : settings.length;
      $("draft-format").textContent = settings.width + " × " + settings.height + " · " + caps.fps + " fps · " + clipSeconds(frames, caps.fps);
      const prompt = studio ? scene().visual_prompt || project.instruction : $("creator-prompt").value;
      $("draft-copy").textContent = prompt || (studio ? "Plan a storyboard or edit a scene to begin." : "Describe a shot to plan your first clip.");
    }

    const timeline = $("creator-timeline");
    let lastSelected;
    let lastProject;
    function rememberTimeline() {
      if (!project?.id || !scene() || timeline.clientWidth === 0) return;
      try {
        sessionStorage.setItem(sessionKey + ":timeline:" + project.id,
          JSON.stringify({ id: scene().id, left: timeline.scrollLeft }));
      } catch { /* The editor also works without persistent browser storage. */ }
    }
    timeline.addEventListener("scroll", rememberTimeline, { passive: true });

    function selectScene(index) {
      if (index < 0 || index >= project.scenes.length) return;
      activeScene = index;
      renderTimeline(scene().id);
      loadSceneFields();
      if (scene().job?.output) { followLatest = false; preview(scene().job); }
    }

    timeline.addEventListener("keydown", event => {
      const current = project.scenes.findIndex(item => item.id === event.target.dataset.sceneId);
      if (current < 0 || event.altKey || event.metaKey || event.ctrlKey) return;
      const next = { ArrowRight: current + 1, ArrowLeft: current - 1, Home: 0, End: project.scenes.length - 1 }[event.key];
      if (next === undefined) return;
      event.preventDefault();
      selectScene(next);
    });

    function sceneCard(id) {
      const card = button(undefined, () => selectScene(project.scenes.findIndex(item => item.id === id)), "creator-shot");
      card.dataset.sceneId = id;
      card.append(node("figure"), node("strong"), node("small"));
      card.addEventListener("dragstart", event => {
        dragging = id;
        event.dataTransfer.setData("text/plain", id);
        event.dataTransfer.effectAllowed = "move";
      });
      card.addEventListener("dragend", () => { dragging = null; });
      card.addEventListener("dragover", event => {
        if (dragging && dragging !== id) event.preventDefault();
      });
      card.addEventListener("drop", event => {
        if (!dragging || !card.draggable) return;
        event.preventDefault();
        const from = project.scenes.findIndex(item => item.id === dragging);
        const to = project.scenes.findIndex(item => item.id === id);
        dragging = null;
        if (from < 0 || to < 0 || from === to) return;
        const [moved] = project.scenes.splice(from, 1);
        project.scenes.splice(to, 0, moved);
        repairFirst();
        selectScene(to);
        changed();
      });
      return card;
    }

    function renderTimeline(focusId, restoreLeft) {
      updateDraft();
      const focused = focusId || document.activeElement?.dataset.sceneId;
      const before = restoreLeft ?? timeline.scrollLeft;
      const existing = new Map([...timeline.children].map(card => [card.dataset.sceneId, card]));
      const selected = scene().id;
      project.scenes.forEach((shot, index) => {
        const card = existing.get(shot.id) || sceneCard(shot.id);
        existing.delete(shot.id);
        const active = shot.id === selected;
        card.tabIndex = active ? 0 : -1;
        card.draggable = managedProjects && !project.archived_at;
        card.setAttribute("aria-pressed", String(active));
        if (batch.has(shot.id)) {
          card.dataset.batch = "true";
          card.setAttribute("aria-description", "In generation batch");
        } else {
          delete card.dataset.batch;
          card.removeAttribute("aria-description");
        }
        const title = shot.title || "Untitled";
        const state = shot.stale ? "Settings changed" : shot.job ? queueStatus(shot.job) : "Draft";
        const [frame, label, detail] = card.children;
        const source = shot.job?.output?.last_frame_url;
        if (source && frame.dataset.source !== source) {
          const image = node("img");
          image.loading = "lazy";
          image.alt = "";
          image.src = media(source);
          frame.replaceChildren(image);
          frame.dataset.source = source;
        } else if (!source) {
          delete frame.dataset.source;
          frame.textContent = "Scene " + (index + 1);
        }
        card.dataset.number = String(index + 1);
        card.dataset.state = shot.stale ? "stale" : shot.job?.state || "draft";
        label.textContent = title;
        detail.textContent = state + " · " + clipSeconds(shot.length, caps.fps);
        card.setAttribute("aria-label", "Scene " + (index + 1) + " " + title + " " + detail.textContent);
        if (timeline.children[index] !== card) timeline.insertBefore(card, timeline.children[index] || null);
      });
      for (const card of existing.values()) card.remove();
      const target = timeline.children[activeScene];
      if (focused === selected) target.focus({preventScroll:true});
      timeline.scrollLeft = before;
      if (selected !== lastSelected || lastProject !== project.id || focusId || restoreLeft != null) {
        const bounds = timeline.getBoundingClientRect();
        const tile = target.getBoundingClientRect();
        if (tile.left < bounds.left) timeline.scrollLeft -= bounds.left - tile.left + 2;
        else if (tile.right > bounds.right) timeline.scrollLeft += tile.right - bounds.right + 2;
      }
      lastSelected = selected;
      lastProject = project.id;
      rememberTimeline();
      $("creator-add-scene").disabled = project.scenes.length >= 30;
      $("creator-duplicate-scene").disabled = project.scenes.length >= 30;
      $("creator-move-left").disabled = activeScene === 0;
      $("creator-move-right").disabled = activeScene === project.scenes.length - 1;
      $("creator-remove-scene").disabled = project.scenes.length < 2;
    }

    function renderSceneStatus() {
      const shot = scene();
      let status = shot.stale ? "This output uses outdated settings or a previous reference." : shot.job ? queueStatus(shot.job) : "";
      if (shot.reference_strategy === "previous_frame") {
        status += (status ? " " : "") + "Uses the native final frame from the preceding scene.";
      }
      $("creator-scene-status").textContent = status;
      const readOnly = Boolean(project.archived_at);
      const selectedForBatch = batch.has(shot.id);
      $("creator-batch-toggle").textContent = selectedForBatch ? "Remove scene from batch" : "Add scene to batch";
      $("creator-batch-toggle").setAttribute("aria-pressed", String(selectedForBatch));
      $("creator-batch-review").textContent = `Review batch (${batch.size})`;
      show($("creator-batch-toggle"), managedProjects && !readOnly);
      show($("creator-batch-review"), managedProjects && !readOnly && batch.size > 0);
      $("creator-scene-editor").querySelectorAll("input,textarea,select").forEach((input) => { input.disabled = readOnly; });
      for (const id of ["creator-project-title", "creator-story-idea", "creator-visual-guide",
        "creator-generate-story", "creator-generate-project", "creator-regenerate-scene", "creator-save-project",
        "creator-add-scene", "creator-import-story"]) {
        $(id).disabled = readOnly || (id === "creator-add-scene" && project.scenes.length >= 30);
      }
      if (readOnly) {
        for (const id of ["creator-move-left", "creator-move-right", "creator-duplicate-scene", "creator-remove-scene"]) $(id).disabled = true;
      }
      const variant = $("creator-variant");
      const variantId = variant.value;
      const variants = shot.variants || [];
      variant.replaceChildren(...variants.map((job, index) => option(job.id,
        `Take ${variants.length - index}${shot.job?.id === job.id ? " · Selected" : ""}`)));
      variant.value = variants.some((job) => job.id === variantId) ? variantId : shot.job?.id || variants[0]?.id || "";
      show($("creator-variants"), variants.length > 1);
      $("creator-use-variant").disabled = dirty || readOnly || !variant.value || shot.job?.id === variant.value || working.has(shot.job?.state);
      const exports = project.exports || [];
      const exportList = $("creator-exports");
      const exportId = exportList.value;
      exportList.replaceChildren(option("", "Choose a video to preview"), ...exports.map((job) =>
        option(job.id, new Date(job.finished_at * 1000).toLocaleString())));
      if (exports.some((job) => job.id === exportId)) exportList.value = exportId;
      show($("creator-exports-wrap"), Boolean(exports.length));
      $("creator-regenerate-scene").textContent = shot.job?.output ? "Regenerate scene" : "Generate selected scene";
      $("creator-assemble").disabled = readOnly || dirty || !project.scenes.every((item) => !item.stale && item.job?.state === "completed");
      if (project.assembly?.output) {
        $("creator-assemble").textContent = project.assembly_stale ? "Assemble updated MP4" : "View final MP4";
      } else {
        $("creator-assemble").textContent = "Assemble MP4";
      }
    }

    function loadSceneFields() {
      const shot = scene();
      for (const [field, key] of Object.entries(sceneFields)) $("creator-scene-" + field).value = shot[key];
      $("creator-scene-seed").value = shot.seed ?? "";
      $("creator-scene-caption").value = shot.caption || "";
      $("creator-narration-text").value = shot.narration_text || "";
      $("creator-caption-start").value = shot.caption_start_ms == null ? "" : shot.caption_start_ms / 1000;
      $("creator-caption-end").value = shot.caption_end_ms == null ? "" : shot.caption_end_ms / 1000;
      $("creator-variant").value = "";
      const strategy = $("creator-scene-strategy");
      strategy.querySelector('[value="previous_frame"]').disabled = activeScene === 0;
      strategy.value = shot.reference_strategy;
      projectCanvas.fill($("creator-scene-length"), shot.length);
      show($("creator-scene-reference"), imageConditioning && shot.reference_strategy === "upload");
      sceneReference.set(null, shot.fit);
      if (shot.reference) {
        void get("references/" + shot.reference).then((ref) => {
          if (scene() === shot && shot.reference === ref.id) sceneReference.set(ref, shot.fit);
        }).catch((error) => announce(error.message, true));
      }
      renderSceneStatus();
    }

    function changed() {
      updateDraft();
      projectEdit++;
      dirty = true;
      renderSceneStatus();
      if (managedProjects && !project.archived_at) {
        $("creator-save-state").textContent = "Unsaved changes";
        clearTimeout(saveTimer);
        saveTimer = setTimeout(autoSave, 850);
      }
    }

    function autoSave() {
      if (workingAction || saving || sceneReference.busy()) {
        saveTimer = setTimeout(autoSave, 850);
        return;
      }
      if (dirty && project?.title.trim()) {
        void saveProject().catch((error) => { $("creator-save-state").textContent = error.message; });
      }
    }

    async function saveProject() {
      clearTimeout(saveTimer);
      if (saving) await saving;
      if (!dirty && project.id) return;
      if (sceneReference.busy()) throw new Error("Wait for the scene reference to finish uploading.");
      const draft = project;
      const edit = projectEdit;
      const canvasSettings = projectCanvas.settings();
      const scenes = project.scenes.map(({ job, stale, job_id, variants, ...sceneData }) => sceneData);
      const operation = async () => {
        if (managedProjects) $("creator-save-state").textContent = "Saving…";
        const saved = await post("projects/save", { id: project.id, version: project.version,
        canvas: canvasSettings, title: project.title, instruction: project.instruction,
        visual_guide: project.visual_guide || "", target_duration: project.target_duration,
        ...(managedProjects && { language: project.language || "en", platform: project.platform || "",
          characters: project.characters || "" }),
        export_options: project.export_options, scenes });
        const current = await get("projects/" + saved.id);
        if (project !== draft) return;
        sessionStorage.setItem(sessionKey + ":project", current.id);
        if (projectEdit !== edit) {
          project.id = current.id;
          project.version = current.version;
          return;
        }
        project = current;
        dirty = false;
        if (!managedProjects || !$("creator-project").contains(document.activeElement)) loadProjectFields();
        else {
          show($("creator-project-actions"), true);
          renderTimeline();
          renderSceneStatus();
        }
        if (managedProjects) $("creator-save-state").textContent = "Saved";
      };
      saving = operation();
      try { await saving; } finally { saving = undefined; }
    }

    const exportFields = {
      "creator-export-preset": ["preset", "project", String],
      "creator-export-resolution": ["resolution", 0, Number],
      "creator-export-fps": ["fps", 0, Number],
      "creator-export-quality": ["quality", "high", String],
      "creator-export-burn": ["burn", false, (value) => value === "true"],
      "creator-export-style": ["style", "outline", String],
    };

    function exportOptions() {
      return project.export_options ||= { audio: [] };
    }

    const voices = caps.narration_voices || [];
    const narrationVoice = $("creator-narration-voice");
    const narrationText = $("creator-narration-text");
    const narrationPlayer = $("creator-narration-player");
    show($("creator-narration"), editedExports && voices.length > 0);
    narrationVoice.replaceChildren(...voices.map((voice) => option(voice.id, voice.language + " · " + voice.name)));
    const voiceNotice = () => {
      $("creator-narration-notice").textContent = voices.find((voice) => voice.id === narrationVoice.value)?.notice || "";
    };
    narrationVoice.addEventListener("change", voiceNotice);
    voiceNotice();
    narrationText.addEventListener("input", () => { scene().narration_text = narrationText.value; changed(); });
    const narrationSettings = () => ({ voice: narrationVoice.value, rate: $("creator-narration-rate").valueAsNumber });
    const audioUrl = (file) => base + "/files/download?" + new URLSearchParams({ path: "/ComfyUI/input/" + file, inline: "1" });
    $("creator-narration-preview").addEventListener("click", (event) => {
      void action(event.currentTarget, async () => {
        const result = await post("narration", { ...narrationSettings(), preview: true });
        narrationPlayer.src = audioUrl(result.file);
        show(narrationPlayer, true);
        await narrationPlayer.play().catch(() => {});
      });
    });

    function generateNarration(control, entireProject) {
      void action(control, async () => {
        if (project?.archived_at) throw new Error("Restore this archived project before editing it.");
        const draft = project;
        const selected = scene();
        const scope = entireProject ? "project" : selected.id;
        const tracks = exportOptions().audio || [];
        const index = tracks.findIndex((track) => track.narration_scope === scope);
        if (index < 0 && tracks.length >= 4) throw new Error("Remove an audio track before adding narration.");
        const fps = Number(caps.fps);
        const selectedFrame = project.scenes.slice(0, activeScene).reduce((sum, shot) => sum + shot.length, 0);
        const shots = entireProject ? project.scenes : [selected];
        let frame = 0;
        const items = shots.flatMap((shot) => {
          const start = Math.round(frame * 1000 / fps);
          frame += shot.length;
          const end = Math.round(frame * 1000 / fps);
          const text = shot.narration_text?.trim();
          return text ? [{ shot, text, start_ms: start, end_ms: end }] : [];
        });
        if (!items.length) throw new Error("Enter narration text for at least one scene.");
        const result = await post("narration", { ...narrationSettings(), segments: items.map(({ shot, ...segment }) => segment) });
        if (project !== draft) return;
        const track = { file: result.file, kind: "narration", volume: 1, narration_scope: scope,
          offset_ms: entireProject ? 0 : Math.round(selectedFrame * 1000 / fps),
          trim_ms: 0, length_ms: result.duration_ms, fade_in_ms: 0, fade_out_ms: 0 };
        if (index < 0) tracks.push(track);
        else tracks[index] = track;
        exportOptions().audio = tracks;
        if ($("creator-narration-captions").checked) {
          result.cues.forEach((cue, cueIndex) => {
            const item = items[cueIndex];
            Object.assign(item.shot, { caption: cue.text, caption_start_ms: cue.start_ms - item.start_ms,
              caption_end_ms: cue.end_ms - item.start_ms });
          });
        }
        changed();
        loadSceneFields();
        renderAudioTracks();
        $("creator-audio-status").textContent = "Narration added.";
      });
    }

    for (const [id, entireProject] of [["creator-narration-scene", false], ["creator-narration-project", true]]) {
      $(id).addEventListener("click", (event) => generateNarration(event.currentTarget, entireProject));
    }

    function loadExportOptions() {
      for (const [id, [key, fallback]] of Object.entries(exportFields)) {
        $(id).value = String(project.export_options?.[key] ?? fallback);
        $(id).disabled = Boolean(project.archived_at);
      }
      updateExportChoices();
      renderAudioTracks();
    }

    function updateExportChoices() {
      if (!caps.advanced_exports) return;
      const { resolution = 0, fps = 0 } = project.export_options || {};
      $("creator-export-fps").querySelector('option[value="60"]').disabled = resolution > 720;
      for (const value of ["1080", "2160"]) {
        $("creator-export-resolution").querySelector('option[value="' + value + '"]').disabled = fps === 60;
      }
    }

    function renderAudioTracks() {
      const tracks = project.export_options?.audio || [];
      const locked = Boolean(project.archived_at);
      $("creator-audio-upload").disabled = locked || tracks.length >= 4;
      const rows = tracks.map((track, index) => {
        const section = node("div", undefined, "form");
        section.append(node("strong", track.file));
        const audio = node("audio");
        audio.controls = true;
        audio.preload = "none";
        audio.style.maxWidth = "100%";
        audio.src = audioUrl(track.file);
        section.append(audio);
        const fields = node("div", undefined, "row");
        const kind = node("select");
        kind.append(option("narration", "Narration"), option("background", "Background"));
        kind.value = track.kind;
        kind.disabled = locked;
        kind.addEventListener("change", () => { track.kind = kind.value; changed(); });
        fields.append(label("Track type", kind));
        for (const [title, key, multiplier, max, step] of [
          ["Volume (%)", "volume", 0.01, 200, 1],
          ["Start on timeline (s)", "offset_ms", 1000, 120, 0.01],
          ["Trim start (s)", "trim_ms", 1000, 120, 0.01],
          ["Play up to (s)", "length_ms", 1000, 120, 0.01],
          ["Fade in (s)", "fade_in_ms", 1000, 120, 0.01],
          ["Fade out (s)", "fade_out_ms", 1000, 120, 0.01],
        ]) {
          const control = node("input");
          control.type = "number";
          control.min = key === "length_ms" ? step : 0;
          control.max = max;
          control.step = step;
          control.value = String(track[key] / multiplier);
          control.disabled = locked;
          control.addEventListener("change", () => {
            if (!control.value || !control.reportValidity()) return;
            track[key] = multiplier === 1000 ? Math.round(control.valueAsNumber * multiplier) : control.valueAsNumber * multiplier;
            changed();
          });
          fields.append(label(title, control));
        }
        const remove = button("Remove track", () => {
          tracks.splice(index, 1);
          renderAudioTracks();
          changed();
        });
        remove.disabled = locked;
        section.append(fields, remove);
        return section;
      });
      $("creator-audio-tracks").replaceChildren(...rows);
    }

    for (const [id, [key, , convert]] of Object.entries(exportFields)) {
      $(id).addEventListener("change", (event) => {
        exportOptions()[key] = convert(event.target.value);
        updateExportChoices();
        changed();
      });
    }
    $("creator-audio-upload").addEventListener("change", (event) => {
      const control = event.currentTarget;
      const file = control.files[0];
      if (!file) return;
      void action(control, async () => {
        if (file.size > 32 * 1024 ** 2) throw new Error("Choose an audio file up to 32 MiB.");
        const status = $("creator-audio-status");
        try {
          const uploaded = await uploadFile(file, ({ uploaded: size, total }) => {
            status.textContent = `Uploaded ${bytes(size)} of ${bytes(total)}`;
          });
          exportOptions().audio.push({ file: uploaded.entry.name, kind: "background", volume: 0.5,
            offset_ms: 0, trim_ms: 0, length_ms: 120000, fade_in_ms: 0, fade_out_ms: 0 });
          changed();
          status.textContent = "Audio added.";
        } finally {
          control.value = "";
        }
      }).then(() => renderAudioTracks());
    });

    function setDetail(list, name, value) {
      list.append(node("dt", name), node("dd", value));
    }

    async function openExtension(job, replaceLast) {
      extension = { id: job.id, replaceLast };
      $("creator-extension-title").textContent = replaceLast ? "Regenerate extension" : "Extend video";
      $("creator-extension-prompt").value = "";
      const estimate = await post("extensions/estimate", { source_id: job.id, replace_last: replaceLast });
      $("creator-extension-length").replaceChildren(...estimate.qualified_lengths.map((frames) =>
        option(frames, `${clipSeconds(frames, estimate.fps)} · ${frames} native frames`)));
      $("creator-extension-length").value = String(estimate.frames);
      $("creator-extension").showModal();
      await updateExtensionEstimate(estimate);
    }

    async function updateExtensionEstimate(previous) {
      const current = extension;
      const status = $("creator-extension-estimate");
      const frames = Number($("creator-extension-length").value);
      try {
        const estimate = previous || await post("extensions/estimate", {
          source_id: current.id, replace_last: current.replaceLast, length: frames,
        });
        if (extension !== current || Number($("creator-extension-length").value) !== frames) return;
        if (!estimate.generation_seconds) {
          status.textContent = "Generation time has not been measured at these settings.";
          return;
        }
        const response = await fetch(base + "/creator-budget?" + new URLSearchParams({ seconds: estimate.generation_seconds }),
          { credentials: "same-origin" });
        const budget = response.ok ? await response.json() : {};
        if (extension !== current || Number($("creator-extension-length").value) !== frames) return;
        status.textContent = `Measured generation estimate · about ${estimate.generation_seconds} seconds`
          + (Number.isFinite(budget.estimated_cost_usd) ? ` · ${dollars(budget.estimated_cost_usd, 4)} of instance time` : "")
          + ". Queue wait and assembly are additional instance time.";
      } catch {
        status.textContent = "Estimate unavailable. The current instance rate still applies.";
      }
    }

    function openAmbient(job) {
      ambient = job;
      const { duration_seconds: seconds, bytes: sourceSize } = job.output;
      if (!(seconds > 0) || !(sourceSize > 0)) { announce("The source clip has no verified playback duration.", true); return; }
      const limit = Math.min(Math.floor(10800 / seconds), Math.floor((4 * 1024 ** 3 - 32 * 1024 ** 2) / (sourceSize + 65536)));
      if (limit < 2) { announce("This video is too large to repeat within the export limit.", true); return; }
      const input = $("creator-ambient-repeats");
      input.max = limit;
      input.value = 2;
      const duration = $("creator-ambient-duration");
      duration.value = "";
      for (const option of duration.options) {
        const repeats = Math.floor(Number(option.value) / seconds);
        option.disabled = Boolean(option.value) && (repeats < 2 || repeats > limit);
      }
      updateAmbientEstimate();
      const seam = $("creator-ambient-seam");
      seam.textContent = "Checking the loop cut…";
      $("creator-ambient").showModal();
      void post("exports/loop-estimate", { source_id: job.id }).then((result) => {
        if (ambient !== job) return;
        seam.textContent = result.preview_busy ? "The queue is busy. Preview the opening and closing frames to check the cut."
          : result.visible_cut_likely ? "The opening and closing frames differ. Expect a visible cut on each repeat."
          : "The opening and closing frames have similar color and composition. Preview motion at the cut.";
      }).catch(() => { if (ambient === job) seam.textContent = "The loop cut preview is unavailable."; });
    }

    function updateAmbientEstimate() {
      const input = $("creator-ambient-repeats");
      const estimate = $("creator-ambient-estimate");
      if (!input.validity.valid) {
        estimate.textContent = `Choose between 2 and ${input.max} repeats for this source.`;
        return;
      }
      const repeats = input.valueAsNumber;
      const seconds = ambient.output.duration_seconds * repeats;
      const hours = Math.floor(seconds / 3600);
      const minutes = Math.floor((seconds % 3600) / 60);
      const remainder = Math.floor(seconds % 60);
      estimate.textContent = `${hours}h ${minutes}m ${remainder}s · approximately ${bytes(ambient.output.bytes * repeats)}`;
    }

    $("creator-extension-length").addEventListener("change", () => void updateExtensionEstimate());
    $("creator-extension-close").addEventListener("click", () => $("creator-extension").close());
    $("creator-extension-run").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      const result = await post("extensions", { source_id: extension.id, replace_last: extension.replaceLast,
        length: Number($("creator-extension-length").value), prompt: $("creator-extension-prompt").value });
      followLatest = false;
      followExport = result.assembly_id;
      $("creator-extension").close();
      announce("Continuation queued. Studio will append it automatically.");
      await poll();
    }));
    $("creator-ambient-duration").addEventListener("change", (event) => {
      if (event.target.value) {
        $("creator-ambient-repeats").value = Math.floor(Number(event.target.value) / ambient.output.duration_seconds);
      }
      updateAmbientEstimate();
    });
    $("creator-ambient-repeats").addEventListener("input", () => {
      $("creator-ambient-duration").value = "";
      updateAmbientEstimate();
    });
    $("creator-ambient-close").addEventListener("click", () => $("creator-ambient").close());
    $("creator-ambient-run").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      if (!$("creator-ambient-repeats").reportValidity()) return;
      const result = await post("exports/loop", { source_id: ambient.id, repeats: Number($("creator-ambient-repeats").value) });
      followLatest = false;
      followExport = result.id;
      $("creator-ambient").close();
      announce("Long-form export queued.");
      await poll();
    }));

    async function review(shotId, sceneIds) {
      await saveProject();
      const scope = { id: project.id, version: project.version, scene_id: shotId, scene_ids: sceneIds };
      const estimate = await post("projects/estimate", scope);
      if (!estimate.new_jobs) {
        announce("All current scenes have completed or are already queued.");
        return;
      }
      const pending = (latestQueue?.jobs || []).filter((job) => working.has(job.state));
      const queueSeconds = pending.every((job) => Number.isFinite(job.estimated_seconds))
        ? pending.reduce((total, job) => total + job.estimated_seconds, 0) : null;
      // The reference export encoded and validated 7.458 seconds in 1.692 seconds.
      const assemblySeconds = shotId || sceneIds ? 0 : Math.ceil(estimate.playback_seconds * 0.25);
      const measured = estimate.generation_seconds;
      const seconds = measured == null ? null : measured + (queueSeconds ?? 0) + assemblySeconds;
      const budgetResponse = await fetch(base + "/creator-budget" + (seconds == null ? "" : `?seconds=${seconds}`));
      const budget = budgetResponse.ok ? await budgetResponse.json() : {};
      const details = $("creator-review-details");
      details.replaceChildren();
      setDetail(details, shotId || sceneIds ? "Selected scenes" : "New scenes", String(estimate.new_jobs));
      setDetail(details, "Assembled playback", `${estimate.playback_seconds.toFixed(2)} s`);
      setDetail(details, "Storage planning allowance", bytes(192 * 1024 ** 2 + Math.ceil(estimate.playback_seconds * 2 * 1024 ** 2)));

      setDetail(details, "Instance hourly price", dollars(budget.instance_hourly_usd, 2));
      setDetail(details, "Estimated production time", seconds == null ? "More measured runs needed"
        : `About ${Math.floor(seconds / 60)} min ${seconds % 60} s${queueSeconds == null ? " plus queue wait" : ""}`);
      setDetail(details, "Estimated compute cost", dollars(budget.estimated_cost_usd, 4));
      setDetail(details, "Available service credit", dollars(budget.available_credit_usd, 2));
      const remaining = budget.estimated_remaining_seconds;
      setDetail(details, "Estimated account runtime", Number.isFinite(remaining) ? `About ${Math.floor(remaining / 60)} min` : "Unavailable");
      if (Number.isFinite(remaining) && Number.isFinite(seconds) && remaining < seconds) {
        $("creator-review-error").textContent = "Estimated account runtime is shorter than this generation sequence.";
        show($("creator-review-error"), true);
        $("creator-review-error").classList.add("show");
      } else {
        $("creator-review-error").classList.remove("show");
      }
      reviewAction = scope;
      $("creator-review").showModal();
    }

    const simpleReference = referencePicker($("creator-simple-reference"), (ref) => {
      if (!ref || ref.id) continuedFrom = null;
    });
    const sceneReference = referencePicker($("creator-scene-reference"), (ref, fit) => {
      scene().reference = ref?.id || null;
      scene().fit = fit;
      changed();
    });
    const simpleCanvas = canvas($("creator-simple-canvas"), () => queueMicrotask(updateDraft), true);
    $("creator-prompt").addEventListener("input", updateDraft);
    queueMicrotask(updateDraft);
    const projectCanvas = canvas($("creator-project-canvas"), () => {
      const lengths = projectCanvas.lengths();
      if (lengths.length) {
        for (const shot of project.scenes) if (!lengths.includes(shot.length)) shot.length = lengths[0];
      }
      renderTimeline();
      loadSceneFields();
      updateStoryLength();
      changed();
    }, false);

    $("creator-simple-mode").addEventListener("click", () => setMode("simple"));
    $("creator-studio-mode").addEventListener("click", () => setMode("studio"));
    $("creator-files-toggle").addEventListener("click", (event) => {
      const expanded = event.currentTarget.getAttribute("aria-expanded") === "true";
      event.currentTarget.setAttribute("aria-expanded", String(!expanded));
      openFiles(!expanded);
      if (!expanded) $("files-title").scrollIntoView({block:"start"});
    });
    $("creator-simple").addEventListener("submit", (event) => {
      event.preventDefault();
      void action($("creator-generate"), async () => {
        if (simpleReference.busy()) throw new Error("Wait for the reference image to finish uploading.");
        if (!modelReady()) throw new Error("The shared model is still preparing on this instance.");
        if (imageRequired && !simpleReference.get()?.id && !continuedFrom) throw new Error("Choose a reference image before generating.");
        const settings = { ...simpleCanvas.settings(), prompt: $("creator-prompt").value,
          negative_prompt: $("creator-negative").value, fit: simpleReference.fit() };
        if (simpleReference.get()?.id) settings.reference = simpleReference.get().id;
        else if (continuedFrom) settings.continue_from = continuedFrom;
        if ($("creator-steps").value) settings.steps = Number($("creator-steps").value);
        if ($("creator-seed").value) settings.seed = Number($("creator-seed").value);
        await post("jobs", settings);
        followLatest = true;
        announce("Clip added to the queue.");
        await poll();
      });
    });
    $("creator-new-project").addEventListener("click", () => {
      if (workingAction || saving) return;
      if (!dirty || window.confirm("Discard unsaved project edits?")) newProject();
    });
    $("creator-delete-project").addEventListener("click", (event) => {
      if (!project?.archived_at || !window.confirm("Permanently delete this archived project record?")) return;
      void action(event.currentTarget, async () => {
        await post("projects/manage", { id: project.id, version: project.version, action: "delete", confirm: true });
        sessionStorage.removeItem(sessionKey + ":project");
        newProject();
        await poll();
        announce("Project deleted.");
      });
    });
    $("creator-project-select").addEventListener("change", (event) => {
      const id = event.target.value;
      if (!id) return;
      if (workingAction || saving || (dirty && !window.confirm("Discard unsaved project edits?"))) {
        event.target.value = project.id || "";
        return;
      }
      void action(event.currentTarget, () => loadProject(id));
    });
    $("creator-copy-project").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      if (dirty) await saveProject();
      const saved = await post("projects/manage", { id: project.id, version: project.version,
        action: "duplicate", title: project.title.slice(0, 83) + " (copy)" });
      await loadProject(saved.id);
      await poll();
      announce("Project duplicated.");
    }));
    $("creator-archive-project").addEventListener("click", (event) => {
      const archive = !project.archived_at;
      if (archive && !window.confirm("Archive this project? You can restore it from Saved projects.")) return;
      void action(event.currentTarget, async () => {
        if (dirty) await saveProject();
        await post("projects/manage", { id: project.id, version: project.version, action: archive ? "archive" : "restore" });
        await loadProject(project.id);
        await poll();
      });
    });
    $("creator-variant").addEventListener("change", (event) => {
      const job = scene().variants?.find((item) => item.id === event.target.value);
      if (job) { followLatest = false; preview(job); }
      renderSceneStatus();
    });
    $("creator-use-variant").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      await post("projects/select-variant", { id: project.id, version: project.version,
        scene_id: scene().id, job_id: $("creator-variant").value });
      const selected = scene().id;
      await loadProject(project.id);
      activeScene = project.scenes.findIndex((shot) => shot.id === selected);
      renderTimeline(selected);
      loadSceneFields();
    }));
    $("creator-exports").addEventListener("change", (event) => {
      const job = project.exports?.find((item) => item.id === event.target.value);
      if (job) { followLatest = false; preview(job); }
    });
    for (const [id, key] of [["creator-project-title", "title"], ["creator-story-idea", "instruction"],
      ["creator-visual-guide", "visual_guide"], ["creator-language", "language"],
      ["creator-platform", "platform"], ["creator-characters", "characters"]]) {
      $(id).addEventListener("input", (event) => { project[key] = event.target.value; changed(); });
    }
    for (const [field, key] of Object.entries(sceneFields)) {
      $("creator-scene-" + field).addEventListener("input", (event) => {
        scene()[key] = event.target.value;
        if (field === "title") renderTimeline();
        changed();
      });
    }
    $("creator-scene-length").addEventListener("change", (event) => { scene().length = Number(event.target.value); renderTimeline(); changed(); });
    $("creator-scene-seed").addEventListener("input", (event) => {
      scene().seed = event.target.value === "" ? null : event.target.valueAsNumber;
      changed();
    });
    $("creator-scene-caption").addEventListener("input", (event) => {
      scene().caption = event.target.value;
      changed();
    });
    for (const [id, key] of [["creator-caption-start", "caption_start_ms"], ["creator-caption-end", "caption_end_ms"]]) {
      $(id).addEventListener("input", (event) => {
        if (event.target.value === "") delete scene()[key];
        else scene()[key] = Math.round(event.target.valueAsNumber * 1000);
        changed();
      });
    }
    $("creator-scene-strategy").addEventListener("change", (event) => {
      scene().reference_strategy = event.target.value;
      show($("creator-scene-reference"), event.target.value === "upload");
      changed();
    });
    $("creator-add-scene").addEventListener("click", () => {
      const lengths = projectCanvas.lengths();
      project.scenes.push({ ...makeScene(false), length: lengths.includes(caps.default_frames) ? caps.default_frames : lengths[0] });
      activeScene = project.scenes.length - 1;
      renderTimeline();
      loadSceneFields();
      $("creator-scene-title").focus({preventScroll:true});
      changed();
    });
    function repairFirst() {
      if (project.scenes[0].reference_strategy === "previous_frame") project.scenes[0].reference_strategy = imageRequired ? "upload" : "none";
    }
    function move(delta) {
      const target = activeScene + delta;
      [project.scenes[activeScene], project.scenes[target]] = [project.scenes[target], project.scenes[activeScene]];
      activeScene = target;
      repairFirst();
      renderTimeline(scene().id);
      loadSceneFields();
      changed();
    }
    $("creator-move-left").addEventListener("click", () => move(-1));
    $("creator-move-right").addEventListener("click", () => move(1));
    $("creator-remove-scene").addEventListener("click", () => {
      batch.delete(scene().id);
      project.scenes.splice(activeScene, 1);
      activeScene = Math.min(activeScene, project.scenes.length - 1);
      repairFirst();
      renderTimeline(scene().id);
      loadSceneFields();
      changed();
    });
    $("creator-duplicate-scene").addEventListener("click", () => {
      if (project.scenes.length >= 30) return;
      const { id, job, job_id, stale, variants, ...settings } = scene();
      project.scenes.splice(++activeScene, 0, {
        ...settings, id: crypto.randomUUID(), title: (settings.title || "Scene").slice(0, 83) + " (copy)",
      });
      renderTimeline(scene().id);
      loadSceneFields();
      changed();
    });

    function storyLengths() {
      return targetFrames(projectCanvas.lengths(), Number($("creator-story-duration").value), caps.fps);
    }

    function updateStoryLength() {
      const lengths = storyLengths();
      const seconds = lengths.reduce((sum, frames) => sum + frames, 0) / caps.fps;
      $("creator-story-length").textContent = lengths.length
        ? `${lengths.length} native clips · about ${seconds.toFixed(1)} seconds after assembly at ${caps.fps} fps`
        : "Choose a supported canvas to estimate the scene count.";
    }

    async function refreshProviders() {
      const select = $("creator-story-provider");
      const previous = select.value;
      const local = localStoryboard ? [option("local", "This instance · included CPU")] : [];
      select.replaceChildren(...local);
      $("creator-refresh-providers").disabled = true;
      try {
        const result = await planRequest();
        select.append(...result.workspaces.map(({ id, name }) => option(id, name || `Ollama · ${id.slice(-8)}`)));
        if (result.workspaces.some(({ id }) => id === previous)) select.value = previous;
        if (!localStoryboard && !result.workspaces.length) select.append(option("", "No open Ollama workspace"));
      } catch {
        if (!localStoryboard) select.append(option("", "Unable to check Ollama workspaces"));
      } finally {
        $("creator-refresh-providers").disabled = false;
      }
    }

    function replaceScenes(scenes) {
      batch.clear();
      project.scenes = scenes;
      activeScene = 0;
      renderTimeline();
      loadSceneFields();
      changed();
    }

    function confirmReplace() {
      return !project.scenes.some((shot) => shot.visual_prompt || shot.job)
        || window.confirm("Replace the current scene list? Existing clips stay in your queue and Outputs.");
    }

    async function validatedScenes(plan, canvas, lengths, offset) {
      const result = await post("storyboard/validate", { plan: { scenes: plan.scenes }, canvas });
      return result.scenes.map(({ number, duration_seconds, ...shot }, index) => {
        const earlier = offset + index > 0;
        return {
          ...makeScene(!earlier), ...shot,
          ...(imageConditioning && offset && index === 0 && { reference_strategy: "previous_frame" }),
          length: lengths?.[index] ?? Math.round(duration_seconds * caps.fps),
        };
      });
    }

    $("creator-story-duration").addEventListener("change", (event) => {
      updateStoryLength();
      if (managedProjects) {
        project.target_duration = Number(event.target.value);
        changed();
      } else {
        projectEdit++;
      }
    });
    $("creator-story-template").addEventListener("change", () => { projectEdit++; });
    $("creator-refresh-providers").addEventListener("click", () => void refreshProviders());
    $("creator-generate-story").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      const idea = $("creator-story-idea").value.trim();
      const workspace = $("creator-story-provider").value;
      const length = storyLengths();
      const status = $("creator-story-status");
      status.textContent = "";
      if (!idea) throw new Error("Enter a story idea.");
      if (!workspace) throw new Error("Open an existing Ollama workspace in this account, then refresh workspaces.");
      if (!length.length) throw new Error("Choose a supported aspect ratio.");
      if (!confirmReplace()) return;
      const current = project;
      const edit = projectEdit;
      const canvas = projectCanvas.settings();
      const template = storyTemplates[$("creator-story-template").value] || "";
      const scenes = [];
      let usedFallback = false;
      try {
        while (scenes.length < length.length) {
          if (project !== current || projectEdit !== edit) throw new Error("The project changed. Generate a new storyboard for the updated project.");
          const offset = scenes.length;
          const part = length.slice(offset, offset + 3);
          const last = scenes.at(-1);
          const instructions = [
            `Storyboard shots ${offset + 1}–${offset + part.length} of ${length.length}. Canvas ${canvas.aspect}. ${template}`,
            project.visual_guide ? "Shared visual direction: " + project.visual_guide : "",
            project.characters ? "Recurring characters: " + project.characters : "",
            project.language && project.language !== "en"
              ? "Write scene titles in " + $("creator-language").selectedOptions[0].textContent + " and visual prompts in English." : "",
            project.platform ? "Destination: " + $("creator-platform").selectedOptions[0].textContent + "." : "",
            offset ? `Continue after ${last.title}. Keep ${last.subject} and ${last.environment}.` : "",
            offset + part.length === length.length ? "Resolve the sequence in this group." : "Leave room for the story to continue.",
          ].filter(Boolean).join(" ");
          const prompt = instructions + "\nStory: " + idea.slice(0, 1992 - instructions.length);
          status.textContent = `Planning scenes ${offset + 1}–${offset + part.length} of ${length.length}…`;
          const plan = workspace === "local" ? await post("storyboard/generate", { prompt, canvas, lengths: part }) : await planRequest({
            workspace, prompt, count: part.length, durations: [...new Set(part.map((frames) => Number((frames / caps.fps).toFixed(4))))],
          });
          usedFallback ||= plan.source === "fallback";
          scenes.push(...await validatedScenes(plan, canvas, part, offset));
        }
        if (project !== current || projectEdit !== edit) throw new Error("The project changed. Generate a new storyboard for the updated project.");
        replaceScenes(scenes);
        status.textContent = `${scenes.length} scenes are ready to edit.${usedFallback ? " Some shots use the built-in storyboard outline." : ""}`;
      } catch (error) {
        status.textContent = "Storyboard did not finish. You can try again.";
        throw error;
      }
    }));

    $("creator-import-story").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      let plan;
      try { plan = JSON.parse($("creator-story-json").value); }
      catch { throw new Error("Paste valid storyboard JSON."); }
      if (!Array.isArray(plan?.scenes) || !plan.scenes.length || plan.scenes.length > 30) throw new Error("Enter a storyboard with 1–30 scenes.");
      const imported = [];
      for (let offset = 0; offset < plan.scenes.length; offset += 8) {
        const part = plan.scenes.slice(offset, offset + 8).map((shot, index) => {
          if (shot?.number !== offset + index + 1) throw new Error("Scene numbers must match timeline order.");
          return { ...shot, number: index + 1, ...(offset && !index && shot.reference_strategy === "previous_frame" ? { reference_strategy: "none" } : {}) };
        });
        const validated = await validatedScenes({ scenes: part }, projectCanvas.settings(), null, 0);
        if (offset && imageConditioning) validated[0].reference_strategy = plan.scenes[offset].reference_strategy;
        imported.push(...validated);
      }
      if (!confirmReplace()) return;
      replaceScenes(imported);
      announce("Storyboard imported. Review each scene before generating.");
    }));

    $("creator-export-story").addEventListener("click", () => {
      const scenes = project.scenes.map((shot, index) => ({
        ...Object.fromEntries(Object.values(sceneFields).map((field) => [field, shot[field] || (field === "negative_prompt" ? "" : "Unspecified")])),
        number: index + 1, reference_strategy: shot.reference_strategy,
        duration_seconds: Number((shot.length / caps.fps).toFixed(4)),
      }));
      $("creator-story-json").value = JSON.stringify({ scenes }, null, 2);
      $("creator-story-json").select();
      announce("Storyboard JSON is ready to copy.");
    });
    $("creator-save-project").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      await saveProject();
      announce("Project saved.");
      await poll();
    }));
    $("creator-generate-project").addEventListener("click", (event) => void action(event.currentTarget, () => review()));
    $("creator-regenerate-scene").addEventListener("click", (event) => void action(event.currentTarget, () => review(scene().id)));
    $("creator-batch-toggle").addEventListener("click", () => {
      if (batch.has(scene().id)) batch.delete(scene().id);
      else batch.add(scene().id);
      renderTimeline();
      renderSceneStatus();
    });
    $("creator-batch-review").addEventListener("click", (event) =>
      void action(event.currentTarget, () => review(undefined, project.scenes.filter((shot) => batch.has(shot.id)).map((shot) => shot.id))));
    window.addEventListener("beforeunload", (event) => {
      if (managedProjects && dirty && project?.id) event.preventDefault();
    });
    $("creator-review-cancel").addEventListener("click", () => $("creator-review").close());
    $("creator-review-confirm").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      try {
        await post("projects/generate", reviewAction);
        $("creator-review").close();
        await loadProject(reviewAction.id);
        announce("Scenes added to the generation queue.");
        await poll();
      } catch (error) {
        const box = $("creator-review-error");
        box.textContent = error.message;
        box.classList.add("show");
      }
    }));
    $("creator-assemble").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      if (project.assembly?.output && !project.assembly_stale) { followLatest = false; preview(project.assembly); return; }
      await post("projects/assemble", { id: project.id, version: project.version });
      announce("Final MP4 assembly added to the queue.");
      await poll();
    }));
    $("creator-resume").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      await post("queue/resume", {});
      await poll();
    }));
    $("creator-pause").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      await post("queue/pause", {});
      await poll();
    }));
    $("creator-cancel-queued").addEventListener("click", (event) => {
      if (!window.confirm("Cancel all waiting jobs? The current job will continue.")) return;
      void action(event.currentTarget, async () => {
        const result = await post("queue/cancel-queued", {});
        announce(`Cancelled ${result.cancelled} queued jobs.`);
        await poll();
      });
    });

    void poll();
    window.setInterval(() => { if (!workingAction) void poll(); }, 4200);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) void poll(); });
    window.creatorStudio = {
      async useWorkspaceImage(entry, folder) {
        const ref = await request(prefix + "references/import", { method: "POST",
          headers: { "Content-Type": "application/json" }, body: JSON.stringify({ folder, name: entry.name }) });
        setMode("simple");
        continuedFrom = null;
        simpleReference.set(ref);
        $("creator-prompt").focus();
      },
    };
    return window.creatorStudio;
  }

  window.mountCreatorStudio = mount;
})();
