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
    const short = Math.min(...available);
    const long = Math.max(...available);
    const target = seconds * fps;
    let best;
    for (let count = 1; count <= 30; count++) {
      for (let longCount = 0; longCount <= (long === short ? 0 : count); longCount++) {
        const total = longCount * long + (count - longCount) * short;
        const distance = Math.abs(total - target);
        if (!best || distance < best.distance) {
          best = { frames: Array(longCount).fill(long).concat(Array(count - longCount).fill(short)), distance };
        }
      }
    }
    return available.length ? best.frames : [];
  }

  function mount({ base, caps, request, planRequest, uploadFile, message, openFiles, bytes, modelReady }) {
    const shell = $("creator-shell");
    if (shell.dataset.mounted) return window.creatorStudio;
    shell.dataset.mounted = "true";
    const imageConditioning = caps.image_conditioning !== false;
    const imageRequired = caps.image_required === true;
    const localStoryboard = caps.local_storyboard === true;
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

    const get = (path) => request(prefix + path);
    const safeMedia = (path) => typeof path === "string" &&
      /^api\/creator\/media\/[a-f0-9-]{36}\/(video|last-frame|reference|prepared)$/.test(path);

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
            body: JSON.stringify({ folder: "input", name: uploaded.entry?.name || String(uploaded.path || "").split("/").pop() }),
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
      $("creator-screen").replaceChildren(video);
      $("creator-preview-state").textContent = settings.title;
      $("creator-preview-details").replaceChildren(
        node("span", `${output.width} × ${output.height}`), node("span", clipSeconds(output.frames, output.fps)),
        node("span", `${output.frames} frames · ${output.fps} fps`), node("span", bytes(output.bytes)),
        node("span", new Date(job.finished_at * 1000).toLocaleString()),
      );
      const download = node("a", "Download MP4");
      download.href = media(output.url, true);
      download.download = output.filename;
      const actions = [download];
      if (job.kind === "video") {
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
        actions.push(details);
      }
      $("creator-preview-actions").replaceChildren(...actions);
      show($("creator-continuity"), Boolean(output.last_frame_url));
      $("creator-continuity").open = false;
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
        ? "Queue paused after the application restarted. Completed clips remain available."
        : pending ? `${pending} in progress or waiting · one job at a time` : "No jobs are waiting.";
      show($("creator-resume"), snapshot.paused);
      const cards = [];
      const active = document.activeElement?.dataset.queueAction;
      for (const job of jobs) {
        const card = node("article", undefined, "creator-job");
        const identity = node("div");
        const seconds = job.estimated_seconds
          ? ` · about ${job.estimated_seconds}s based on ${job.estimate_source === "workspace" ? "recent jobs" : "qualification"}` : "";
        const dimensions = job.settings.output_width ? `${job.settings.output_width} × ${job.settings.output_height}` : "";
        identity.append(node("strong", job.settings.title || "Video"),
          node("span", (job.kind === "assembly" ? "Final assembly · " : "") + dimensions + seconds, "note"));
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
        if (job.state === "failed" || job.state === "cancelled") {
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
      if (newest && followLatest && mode === "simple" && document.querySelector("#creator-screen video")?.paused !== false) {
        preview(newest);
      }
      const list = $("creator-project-select");
      const previous = list.value;
      list.replaceChildren(option("", "Choose a saved project"),
        ...snapshot.projects.map((item) => option(item.id, item.title)));
      list.value = project?.id || previous || "";
      show($("creator-project-select-wrap"), snapshot.projects.length > 0);
    }

    async function poll() {
      if (document.hidden) return;
      try {
        const snapshot = await get("queue");
        renderQueue(snapshot);
        if (mode === "studio" && project?.id && !dirty) {
          const current = await get("projects/" + project.id);
          if (!dirty && project.id === current.id && JSON.stringify(current) !== JSON.stringify(project)) {
            const changedVersion = project.version !== current.version;
            if (changedVersion && $("creator-project").contains(document.activeElement)) return;
            project = current;
            if (changedVersion) loadProjectFields();
            else { renderTimeline(); renderSceneStatus(); }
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
      project = { title: "Untitled project", instruction: "", canvas: { aspect: "9:16" }, scenes: [makeScene(true)] };
      activeScene = 0;
      dirty = true;
      loadProjectFields();
    }

    function loadProjectFields() {
      $("creator-project-title").value = project.title;
      $("creator-story-idea").value = project.instruction || "";
      $("creator-visual-guide").value = project.visual_guide || "";
      $("creator-project-select").value = project.id || "";
      projectCanvas.set(project.canvas);
      updateStoryLength();
      renderTimeline();
      loadSceneFields();
    }

    async function loadProject(id) {
      project = await get("projects/" + id);
      sessionStorage.setItem(sessionKey + ":project", id);
      activeScene = 0;
      dirty = false;
      loadProjectFields();
    }

    function scene() {
      return project.scenes[activeScene];
    }

    function renderTimeline(focusId) {
      const timeline = $("creator-timeline");
      const focused = focusId || document.activeElement?.dataset.sceneId;
      timeline.replaceChildren();
      project.scenes.forEach((shot, index) => {
        const card = button(undefined, () => {
          activeScene = index;
          renderTimeline();
          loadSceneFields();
          if (shot.job?.output) { followLatest = false; preview(shot.job); }
        }, "creator-shot");
        card.dataset.sceneId = shot.id;
        card.setAttribute("aria-pressed", String(index === activeScene));
        const title = shot.title || `Scene ${index + 1}`;
        card.setAttribute("aria-label", `Scene ${index + 1} · ${title}`);
        const frame = node("figure", `Scene ${index + 1}`);
        if (shot.job?.output?.last_frame_url) {
          const image = node("img");
          image.loading = "lazy";
          image.alt = "";
          image.src = media(shot.job.output.last_frame_url);
          frame.replaceChildren(image);
        }
        card.append(frame, node("strong", title), node("small", shot.stale ? "Reference or settings changed"
          : shot.job ? queueStatus(shot.job) : "Draft"));
        timeline.append(card);
      });
      if (focused) [...timeline.children].find((item) => item.dataset.sceneId === focused)?.focus({ preventScroll: true });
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
      $("creator-regenerate-scene").textContent = shot.job?.output ? "Regenerate scene" : "Generate selected scene";
      $("creator-assemble").disabled = dirty || !project.scenes.every((item) => !item.stale && item.job?.state === "completed");
      if (project.assembly?.output) {
        $("creator-assemble").textContent = project.assembly_stale ? "Assemble updated MP4" : "View final MP4";
      } else {
        $("creator-assemble").textContent = "Assemble MP4";
      }
    }

    function loadSceneFields() {
      const shot = scene();
      for (const [field, key] of Object.entries(sceneFields)) $("creator-scene-" + field).value = shot[key];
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
      projectEdit++;
      dirty = true;
      renderSceneStatus();
    }

    async function saveProject() {
      if (sceneReference.busy()) throw new Error("Wait for the scene reference to finish uploading.");
      if (!dirty && project.id) return;
      const canvasSettings = projectCanvas.settings();
      const scenes = project.scenes.map(({ job, stale, job_id, ...sceneData }) => sceneData);
      const saved = await post("projects/save", { id: project.id, version: project.version,
        canvas: canvasSettings, title: project.title, instruction: project.instruction,
        visual_guide: project.visual_guide || "", scenes });
      project = await get("projects/" + saved.id);
      if (!project.id) throw new Error("Project was not saved.");
      sessionStorage.setItem(sessionKey + ":project", project.id);
      dirty = false;
      loadProjectFields();
    }

    function setDetail(list, name, value) {
      list.append(node("dt", name), node("dd", value));
    }

    async function review(shotId) {
      await saveProject();
      const estimate = await post("projects/estimate", { id: project.id, version: project.version, scene_id: shotId });
      if (!estimate.new_jobs) {
        announce("All current scenes have completed or are already queued.");
        return;
      }
      const pending = (latestQueue?.jobs || []).filter((job) => working.has(job.state));
      const queueSeconds = pending.every((job) => Number.isFinite(job.estimated_seconds))
        ? pending.reduce((total, job) => total + job.estimated_seconds, 0) : null;
      // The reference export encoded and validated 7.458 seconds in 1.692 seconds.
      const assemblySeconds = shotId ? 0 : Math.ceil(estimate.playback_seconds * 0.25);
      const measured = estimate.generation_seconds;
      const seconds = measured == null ? null : measured + (queueSeconds ?? 0) + assemblySeconds;
      const budgetResponse = await fetch(base + "/creator-budget" + (seconds == null ? "" : `?seconds=${seconds}`));
      const budget = budgetResponse.ok ? await budgetResponse.json() : {};
      const details = $("creator-review-details");
      details.replaceChildren();
      setDetail(details, shotId ? "Selected scene" : "New scenes", String(estimate.new_jobs));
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
      reviewAction = { id: project.id, version: project.version, scene_id: shotId };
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
    const simpleCanvas = canvas($("creator-simple-canvas"), () => {}, true);
    const projectCanvas = canvas($("creator-project-canvas"), () => {
      const lengths = projectCanvas.lengths();
      if (lengths.length) {
        for (const shot of project.scenes) if (!lengths.includes(shot.length)) shot.length = lengths[0];
      }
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
      if (!dirty || window.confirm("Discard unsaved project edits?")) newProject();
    });
    $("creator-project-select").addEventListener("change", (event) => {
      const id = event.target.value;
      if (!id) return;
      if (dirty && !window.confirm("Discard unsaved project edits?")) {
        event.target.value = project.id || "";
        return;
      }
      void loadProject(id).catch((error) => announce(error.message, true));
    });
    for (const [id, key] of [["creator-project-title", "title"], ["creator-story-idea", "instruction"],
      ["creator-visual-guide", "visual_guide"]]) {
      $(id).addEventListener("input", (event) => { project[key] = event.target.value; changed(); });
    }
    for (const [field, key] of Object.entries(sceneFields)) {
      $("creator-scene-" + field).addEventListener("input", (event) => {
        scene()[key] = event.target.value;
        if (field === "title") renderTimeline();
        changed();
      });
    }
    $("creator-scene-length").addEventListener("change", (event) => { scene().length = Number(event.target.value); changed(); });
    $("creator-scene-strategy").addEventListener("change", (event) => {
      scene().reference_strategy = event.target.value;
      show($("creator-scene-reference"), event.target.value === "upload");
      changed();
    });
    $("creator-add-scene").addEventListener("click", () => {
      project.scenes.push(makeScene(false));
      activeScene = project.scenes.length - 1;
      renderTimeline();
      loadSceneFields();
      $("creator-scene-title").focus();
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
      project.scenes.splice(activeScene, 1);
      activeScene = Math.min(activeScene, project.scenes.length - 1);
      repairFirst();
      renderTimeline(scene().id);
      loadSceneFields();
      changed();
    });
    $("creator-duplicate-scene").addEventListener("click", () => {
      if (project.scenes.length >= 30) return;
      const { id, job, job_id, stale, ...settings } = scene();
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
      const result = await post("storyboard/validate", { plan, canvas });
      return result.scenes.map(({ number, duration_seconds, ...shot }, index) => {
        const earlier = offset + index > 0;
        return {
          ...makeScene(!earlier), ...shot,
          ...(imageConditioning && offset && index === 0 && { reference_strategy: "previous_frame" }),
          length: lengths?.[index] ?? Math.round(duration_seconds * caps.fps),
        };
      });
    }

    $("creator-story-duration").addEventListener("change", () => { updateStoryLength(); projectEdit++; });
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
      try {
        while (scenes.length < length.length) {
          if (project !== current || projectEdit !== edit) throw new Error("The project changed. Generate a new storyboard for the updated project.");
          const offset = scenes.length;
          const part = length.slice(offset, offset + 3);
          const last = scenes.at(-1);
          const instructions = [
            `Storyboard shots ${offset + 1}–${offset + part.length} of ${length.length}. Canvas ${canvas.aspect}. ${template}`,
            project.visual_guide ? "Shared visual direction: " + project.visual_guide : "",
            offset ? `Continue after ${last.title}. Keep ${last.subject} and ${last.environment}.` : "",
            offset + part.length === length.length ? "Resolve the sequence in this group." : "Leave room for the story to continue.",
          ].filter(Boolean).join(" ");
          const prompt = instructions + "\nStory: " + idea.slice(0, 1992 - instructions.length);
          status.textContent = `Planning scenes ${offset + 1}–${offset + part.length} of ${length.length}…`;
          const plan = workspace === "local" ? await post("storyboard/generate", { prompt, canvas, lengths: part }) : await planRequest({
            workspace, prompt, count: part.length, durations: [...new Set(part.map((frames) => Number((frames / caps.fps).toFixed(4))))],
          });
          scenes.push(...await validatedScenes(plan, canvas, part, offset));
        }
        if (project !== current || projectEdit !== edit) throw new Error("The project changed. Generate a new storyboard for the updated project.");
        replaceScenes(scenes);
        status.textContent = `${scenes.length} scenes are ready to edit.`;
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
