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
  const dollars = (amount, digits) => Number.isFinite(amount)
    ? amount.toLocaleString("en-US", {style:"currency", currency:"USD", minimumFractionDigits:2, maximumFractionDigits:digits})
    : "Unavailable";

  const storyTemplates = {
    ambient: "Establish a single quiet landscape. Isolate small movements in foliage, water or clouds. Finish with a wide, restful composition.",
    product: "Show the product in context, highlight a feature through visible motion, then end with a clean hero shot.",
    tracking: "Move forward along one route at a constant height and speed. Keep the same horizon, location, subjects, weather and light. Describe the next visible movement without changing viewpoint.",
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

  function mount({ base, activity, modelId, fileRequest, fileDownloadUrl, roots, caps, request, planRequest, uploadFile, message, openFiles, bytes, modelReady }) {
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
    if (!editedExports) $("audio-tool").textContent = "Export";
    show($("audio-tool"), true);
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
    show($("creator-condition-label"), imageConditioning);
    $("creator-conditioning").textContent = imageConditioning
      ? "Only a previous-frame reference continues the previous clip. Movement and detail can drift."
      : "Independent shots from text. The timeline joins them with cuts.";
    const prefix = "/api/creator/";
    const sessionKey = "creator:" + base;
    let editor;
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
    const inspector = $("creator-project");
    const scrollPositions = new Map();
    const draftPreview = $("clip-draft");
    function inspect(section) {
      const previous = inspector.dataset.inspector;
      if (section !== previous) {
        scrollPositions.set(previous, inspector.scrollTop);
        inspector.dataset.inspector = section;
        inspector.scrollTop = scrollPositions.get(section) || 0;
      }
      $("inspector-heading").textContent = section === "plan" ? "Video project" :
        section === "audio" ? "Sound & delivery" : "Scene " + (activeScene + 1);
      $("creator-export-settings").open = section === "audio";
      document.querySelectorAll(".tool-rail [data-tool]").forEach(item => {
        item.setAttribute("aria-pressed", String(item.dataset.tool ===
          ({plan:"creator-story-idea",scene:"creator-scene-title",audio:"creator-export-settings"})[section]));
      });
    }
    function syncPreview() {
      if (mode !== "studio" || !scene()) return;
      if (scene().job?.output) {
        followLatest = false;
        preview(scene().job);
      } else {
        selectedPreview = "";
        $("creator-screen").replaceChildren(draftPreview);
        $("creator-preview-state").textContent = "Scene " + (activeScene + 1) + " · " + (scene().title || "Draft");
        $("creator-preview-details").replaceChildren();
        $("creator-preview-actions").replaceChildren();
        show($("creator-continuity"), false);
        updateDraft();
      }
    }
    document.querySelectorAll(".tool-rail [data-tool]").forEach(item => item.addEventListener("click", () => {
      const id = item.dataset.tool;
      if (["creator-project-title","creator-story-idea"].includes(id)) inspect("plan");
      if (["creator-scene-title","creator-scene-caption"].includes(id)) inspect("scene");
      if (id === "creator-export-settings") inspect("audio");
    }, true));

    const get = (path) => request(prefix + path);
    const safeMedia = (path) => typeof path === "string" &&
      /^api\/creator\/media\/[a-f0-9-]{36}\/(video|start-frame|last-frame|filmstrip|frame-[0-9]{1,9}|reference|prepared|srt|vtt)$/.test(path);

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
      if (workingAction) { announce("A request is in progress. Please wait for confirmation."); return; }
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
        // Explicit qualified sizes can have different alignment (e.g. 720px).
        input.step = 1;
        input.min = Math.min(...caps.native_sizes.map((item) => item.size[input === width ? 0 : 1]));
        input.max = Math.max(...caps.native_sizes.map((item) => item.size[input === width ? 0 : 1]));
        input.addEventListener("input", () => { sync(); change(); });
      }
      [width.value, height.value] = caps.default;
      size.append(label("Width", width), label("Height", height));
      const readout = node("p", undefined, "note");
      readout.setAttribute("aria-live", "polite");
      const duration = node("select");
      const durationLabel = label("Clip duration", duration);
      const takes = node("fieldset", undefined, "native-takes hidden");
      const limit = $("creator-shot-limit");

      function showSelection() {
        for (const input of takes.querySelectorAll("input")) input.checked = input.value === duration.value;
        if (!withDuration) return;
        const selected = duration.selectedOptions[0];
        const choices = [...duration.options].map(item => Number(item.value));
        limit.textContent = selected
          ? `${getNative().join(" × ")} native · ${caps.fps} fps · ${clipSeconds(Number(selected.value), caps.fps)} selected. ` +
            (choices.length === 1 ? "Only this duration is qualified here." : "Choose one native take below.") +
            " No stitching or loops. Motion can vary."
          : "Choose a tested canvas to see its native durations.";
      }

      function showTakes(enabled) {
        show(durationLabel, !enabled);
        show(takes, enabled);
        showSelection();
      }

      duration.addEventListener("change", () => { showSelection(); change(); });
      takes.addEventListener("change", event => {
        duration.value = event.target.value;
        showSelection();
        change();
      });
      root.className = "form";
      root.append(field, size, readout);
      if (withDuration) root.append(durationLabel, takes);

      function getNative() {
        return selected.native || [Number(width.value), Number(height.value)];
      }

      function lengths() {
        const native = getNative();
        // Native dimensions identify a profile. Cropped delivery sizes and
        // the defaults of other GPU configurations must never add choices.
        return [...new Set(caps.native_sizes
          .filter(item => item.size.length === 2 && item.size[0] === native[0] && item.size[1] === native[1])
          .flatMap(item => item.frames)
          .filter(frames => Number.isSafeInteger(frames) && frames > 0))].sort((a, b) => a - b);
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
        if (withDuration) {
          takes.replaceChildren(node("legend", "Clip duration"), ...[...duration.options].map(item => {
            const radio = node("input");
            radio.type = "radio";
            radio.name = "native-take";
            radio.value = item.value;
            const choice = node("label");
            choice.append(radio, node("strong", clipSeconds(Number(item.value), caps.fps)),
              node("span", item.value + " frames"));
            return choice;
          }));
          showSelection();
        }
      }

      function settings() {
        const [w, h] = getNative();
        const length = Number(duration.value);
        if (!lengths().includes(length)) throw new Error("Choose a supported canvas and native duration.");
        return { aspect: selected.id, width: w, height: h, length };
      }

      function set(values) {
        selected = caps.presets.find((item) => item.id === values.aspect) || (values.aspect === "custom" ? { id: "custom" } : caps.presets[0]);
        [width.value, height.value] = [values.width || caps.default[0], values.height || caps.default[1]];
        sync(values.length);
      }

      sync(caps.default_frames);
      return { fill, settings, set, lengths, showTakes };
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
      const note = node("p", "", "note creator-reference-note");
      const compact = root.classList.contains("cut-ref");
      input.hidden = true;
      input.setAttribute("aria-label","Choose or replace image");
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
      const choose = button("Upload image",()=>input.click());
      const actions = node("div",undefined,"cut-actions");
      actions.append(choose,remove);
      drop.append(figure,input,actions,progress,fitLabel,note);
      const category = node("select");
      for (const [value, name] of [["general", "General reference"], ["character", "Character"], ["product", "Product"],
        ["environment", "Environment"], ["style", "Visual style"], ["frame", "Generated frame"]]) {
        category.append(option(value, name));
      }
      const library = node("select");
      library.append(option("", "Choose a saved reference"));
      const libraryLabel = label("Workspace references", library);
      const refresh = button(compact?"Saved images":"Load references", async () => {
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
        if(compact)actions.insertBefore(refresh,remove);
        else drop.append(label("New reference category", category),refresh);
        drop.append(libraryLabel);
      }
      root.append(drop);
      let stored = null;
      let objectUrl = "";
      let busy = false;

      function set(ref, framing = compact ? "fit" : "crop") {
        choose.textContent=ref?"Replace":"Upload image";
        drop.classList.toggle("has-image",Boolean(ref));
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
        note.textContent=ref&&fit.value==="crop"?"Crop to fill can remove the edges of your image.":"";
        show(note,Boolean(note.textContent));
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
        input.disabled = choose.disabled = library.disabled = refresh.disabled = true;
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
          input.disabled = choose.disabled = library.disabled = refresh.disabled = false;
          image.onload = null;
        }
      }

      set(null);
      input.addEventListener("change", () => void fromFile(input.files[0]));
      fit.addEventListener("change", () => {
        set(stored,fit.value);
        change(stored,fit.value);
      });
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

    function importedDelivery(job) {
      // Older project summaries omit "imported" but retain the null completion
      // time. An imported MP4 has no local sequence of clips to extend.
      return job.kind === "assembly" && (job.imported || job.finished_at === null);
    }

    function deliveryLabel(job) {
      if (importedDelivery(job)) return "Imported MP4";
      if (job.imported) return "Imported clip";
      return new Date(job.finished_at * 1000).toLocaleString();
    }

    function preview(job) {
      if (!job?.output || job.id === selectedPreview) return;
      editor?.remember(job);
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
        node("span", job.kind === "video" ? `Native · ${settings.width} × ${settings.height}` +
          (settings.width !== output.width || settings.height !== output.height ? ` · Crop ${output.width} × ${output.height}` : "") :
          `${job.kind === "ambient" ? "Looped output" : "Output"} · ${output.width} × ${output.height}`), node("span", clipSeconds(output.frames, output.fps)),
        node("span", `${output.frames} frames · ${output.fps} fps`), node("span", bytes(output.bytes)),
        node("span", deliveryLabel(job)),
      );
      const download = node("a", "Download MP4");
      download.href = media(output.url, true);
      download.download = output.filename;
      const actions = [download];
      if (editor && job.kind === "video") {
        actions.push(button("Add to timeline", () => editor.add(job)), button("Continue this shot", () => editor.next(job)));
      }
      if (!editor && !imageConditioning && job.kind === "video") {
        const help = node("details", undefined, "creator-continuity");
        help.append(node("summary", "How to extend this shot"),
          node("p", "This model takes text only. Download the final frame and use it in Wan 2.2 I2V-A14B or TI2V 5B. Compare availability in Apps. A new rental requires your confirmation.", "note"));
        actions.push(help);
      }
      for (const kind of ["srt", "vtt"]) {
        if (output[kind + "_url"]) {
          const link = node("a", "Download " + kind.toUpperCase());
          link.href = media(output[kind + "_url"], true);
          actions.push(link);
        }
      }
      if (caps.video_extension && (job.kind === "video" || (job.kind === "assembly" && !importedDelivery(job)))) {
        actions.push(button("Extend video", (event) => void action(event.currentTarget, () => openExtension(job, false)), "primary"));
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

    function updateRemaining(label) {
      const remaining = Math.ceil((Number(label.dataset.eta) - Date.now()/1000)/10)*10;
      label.textContent = remaining > 0 ? "About " + Math.floor(remaining/60) + "m " + remaining%60 +
        "s left · " + label.dataset.source : "Taking longer than the estimate";
    }
    function renderQueue(snapshot) {
      const queue = $("creator-queue-list");
      const mark = JSON.stringify(snapshot);
      if (queueMark === mark) return;
      queueMark = mark;
      latestQueue = snapshot;
      syncDirectorImages();
      editor?.queue(snapshot);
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
      const primary = jobs.find(job => working.has(job.state) && job.state !== "queued") || jobs.find(job => job.state === "queued");
      const voiceBusy = jobs.some(job => working.has(job.state) && job.state !== "queued");
      if (voiceBusy !== narrationHold.disabled) {
        narrationHold.disabled = voiceBusy;
        narrationWait.textContent = voiceBusy
          ? "Voice preview and narration will be available when the current video operation finishes." : "";
        show(narrationWait, voiceBusy);
      }
      const activityHost = $("creator-activity");
      if (!primary) activityHost.replaceChildren();
      for (const job of jobs) {
        const card = node("article", undefined, "creator-job");
        const identity = node("div");
        const seconds = job.estimated_seconds
          ? ` · about ${job.estimated_seconds}s based on ${job.estimate_source === "workspace" ? "recent jobs" : "qualification"}` : "";
        const dimensions = job.kind === "mixdown" ? "WAV · stereo · 48 kHz" : job.settings.output_width ? `${job.settings.output_width} × ${job.settings.output_height}` : "";
        identity.append(node("strong", job.settings.title || "Video"),
          node("span", (job.kind === "ambient" ? "Long-form loop · " : job.kind === "assembly" ? "Final assembly · " : "") + dimensions + seconds, "note"));
        for(const note of job.output?.review||[]) identity.append(node("small",note,"note"));
        if (job.progress && ["generating","encoding"].includes(job.state) && !job.cancel_requested) {
          identity.append(node("span", `${job.progress.unit === "frames" ? "Encoded frame" : "Denoising step"} ${job.progress.step} of ${job.progress.steps}`, "note"));
        }
        if (job.progress?.throughput) identity.append(node("span",
          job.progress.throughput+" frames/s · "+job.progress.seconds+" s rendered", "note"));
        if (job.state === "encoding" && !job.cancel_requested && job.progress?.frames_remaining_s) {
          const left = job.progress.frames_remaining_s;
          const estimate = left < 60 ? Math.ceil(left/5)*5+" s" : Math.ceil(left/60)+" min";
          identity.append(node("span", "About "+estimate+" of rendering left at this pace. Final checks follow.", "note"));
        }
        if (job === primary) {
          const settings = job.settings;
          const name = job.kind === "mixdown" ? "Audio mix" : job.kind === "effect" ? "Sound effect" : job.kind === "music" ? "Instrumental soundtrack" : job.kind === "assembly" ? "Assembling MP4" : job.kind === "ambient" ? "Exporting loop" :
            settings.continue_from || settings.extend_source ? "Continuing scene" : "Video";
          const steps = ["generating","encoding"].includes(job.state) && !job.cancel_requested ? job.progress : null;
          const encoding = job.state === "encoding" && !job.cancel_requested;
          const effects = encoding && settings.edit ? [
            settings.edit.resolution > Math.min(settings.width,settings.height) && "upscaling",
            settings.edit.interpolate && "frame interpolation",
            settings.edit.audio?.length && "audio mix",
          ].filter(Boolean).join(", ") : "";
          const operation = job.cancel_requested ? "Cancelling" : job.operation || queueStatus(job);
          const title = [job.kind === "timeline" ? "Timeline export" : name, operation, effects, settings.title].filter(Boolean).join(" · ");
          const activeWork = activity(title, {started:job.started_at || job.created_at, done:steps?.step, total:steps?.steps, unit:steps?.unit || "denoising steps"});
          if (job.started_at && job.estimated_seconds > 0 && !job.cancel_requested && job.state !== "queued") {
            const remaining = node("small");
            remaining.dataset.eta = String(job.started_at + job.estimated_seconds);
            remaining.dataset.source = job.estimate_source === "workspace" ? "similar jobs" : "qualification run";
            activeWork.box.append(remaining);
            updateRemaining(remaining);
          }
          const focused = activityHost.contains(document.activeElement);
          activityHost.replaceChildren(activeWork.box);
          if (!job.cancel_requested) {
            const cancel = button("Cancel job", event => void action(event.currentTarget, async () => {
              await post("jobs/" + job.id + "/cancel", {}); await poll();
            }));
            activityHost.append(cancel);
            if (focused) cancel.focus({preventScroll:true});
          }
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
        if (job.kind === "video" && !editor) addAction("Duplicate settings", () => duplicate(job));
        if (["music","effect","mixdown"].includes(job.kind) && job.output) {
          addAction("Open audio", () => editor?.pane("Media"));
          const link = node("a", "WAV");
          link.href = fileDownloadUrl(roots.input + "/" + job.output.file, false);
          controls.append(link);
        } else if (job.output) {
          addAction("Preview", async () => { followLatest = false; preview(job); editor?.pane("Source"); });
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
      const newest = jobs.find((job) => job.state === "completed" && !["music","effect","mixdown"].includes(job.kind));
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

    let polling = false, disconnectedAt;
    async function poll() {
      if (document.hidden || polling) return;
      polling = true;
      try {
        const snapshot = await get("queue");
        renderQueue(snapshot);
        disconnectedAt = undefined;
        if (!planning && mode === "studio" && project?.id && !dirty && !saving) {
          const edit = projectEdit;
          const current = await get("projects/" + project.id);
          if (!dirty && !saving && projectEdit === edit && project?.id === current.id &&
              JSON.stringify(current) !== JSON.stringify(project)) {
            const wasOutput = scene()?.job?.output;
            const changedVersion = project.version !== current.version;
            if (changedVersion && $("creator-project").contains(document.activeElement)) return;
            const selectedId = scene()?.id;
            project = current;
            activeScene = Math.max(0, project.scenes.findIndex(item => item.id === selectedId));
            if (changedVersion) loadProjectFields();
            else { if (!dragging) renderTimeline(); renderSceneStatus(); if (!project.timeline) editor?.sync(project); }
            if (!wasOutput && scene()?.job?.output) syncPreview();
          }
        }
      } catch (error) {
        queueMark = "";
        const ended = error.status === 401 || error.status === 403;
        const host = $("creator-activity");
        disconnectedAt ||= Date.now() / 1000;
        if (ended) host.replaceChildren();
        else host.replaceChildren(activity("Reconnecting to Studio · job status unknown", {started:disconnectedAt}).box);
        $("creator-queue-status").textContent = ended
          ? "Workspace access ended. Reopen this instance from the dashboard to reconnect."
          : "Queue status unavailable. Reconnecting…";
      } finally { polling = false; }
    }

    function makeScene(first) {
      return { id: crypto.randomUUID(), title: "", visual_prompt: "", camera: "", subject: "",
        environment: "", lighting: "", continuity: "", negative_prompt: "", length: caps.default_frames,
        fit: "crop", reference: null,
        reference_strategy: imageRequired && first ? "upload" : first || !imageConditioning ? "none" : "previous_frame" };
    }

    let continuous = false;
    function setMode(next, singleTake = false) {
      continuous = singleTake;
      simpleCanvas.showTakes(continuous);
      show($("creator-motion"), continuous);
      $("creator-shot-mode").setAttribute("aria-pressed", String(continuous));
      $("creator-clip-title").textContent = continuous ? "One native take" : "New clip";
      $("creator-generate").textContent = continuous ? "Generate continuous shot" : "Generate clip";
      mode = next;
      show($("creator-insights"), next === "studio");
      show($("timeline-panel"), next === "studio");
      if (next === "simple" || project) updateDraft();
      $("creator-simple-mode").setAttribute("aria-pressed", String(next === "simple" && !continuous));
      $("creator-studio-mode").setAttribute("aria-pressed", String(next === "studio"));
      show($("creator-simple"), next === "simple");
      show($("creator-project"), next === "studio");
      if (next === "simple" && latestQueue) {
        const latest = latestQueue.jobs.find(job => job.output?.url);
        if (latest) preview(latest);
      }
      if (next === "studio") {
        inspect(inspector.dataset.inspector);
        if (project) syncPreview();
        void refreshProviders();
      }
      if (next === "studio" && !project) {
        const previous = sessionStorage.getItem(sessionKey + ":project");
        if (previous) void loadProject(previous).catch(() => newProject());
        else newProject();
      }
    }

    function newProject() {
      inspect("plan");
      $("creator-feedback").value = $("creator-exclusions").value = "";
      clearTimeout(saveTimer);
      batch.clear();
      const preset = caps.presets.find((item) => item.id === (caps.timeline_schema === 1 ? "16:9" : "9:16")) || caps.presets[0];
      const lengths = caps.native_sizes.find((item) => item.size.every((value, index) => value === preset.native[index])).frames;
      const first = { ...makeScene(true), length: lengths.includes(caps.default_frames) ? caps.default_frames : lengths[0] };
      project = { title: "Untitled project", instruction: "", canvas: { aspect: preset.id }, scenes: [first] };
      activeScene = 0;
      // A fresh tab after Stop/Start has no edits to discard. The first
      // change marks it dirty, and the first save still creates the project.
      dirty = !(caps.timeline_schema === 1 && window.mountCreatorEditor);
      loadProjectFields();
      syncPreview();
    }

    function loadProjectFields(restoreLeft) {
      if (directorOwner !== project && (!project.id || directorOwner?.id !== project.id)) directorImages.value = "";
      directorOwner = project;
      syncDirectorImages();
      editor?.sync(project);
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
      const previous = project?.id;
      project = await get("projects/" + id);
      if (previous !== id) {
        $("creator-feedback").value = $("creator-exclusions").value = "";
        scrollPositions.clear();
        inspect("plan");
      }
      batch.clear();
      sessionStorage.setItem(sessionKey + ":project", id);
      let saved;
      try { saved = JSON.parse(sessionStorage.getItem(sessionKey + ":timeline:" + id)); } catch {}
      activeScene = Math.max(0, project.scenes.findIndex(item => item.id === saved?.id));
      dirty = false;
      loadProjectFields(Number.isFinite(saved?.left) ? saved.left : 0);
      if (saved?.id && activeScene > 0) inspect("scene");
      syncPreview();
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
      if (studio) $("creator-preview-state").textContent = "Scene " + (activeScene+1) + " · " + (scene().title || "Draft");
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
      if (inspector.dataset.inspector !== "audio") inspect("scene");
      syncPreview();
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
      const ids = [...card.children].map((element,i) => element.id = "scene-" + id + "-" + i);
      card.setAttribute("aria-labelledby", ids.join(" "));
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
          image.alt = "Scene " + (index + 1);
          image.src = media(source);
          frame.replaceChildren(image);
          frame.dataset.source = source;
        } else if (!source) {
          delete frame.dataset.source;
          frame.textContent = "Scene " + (index + 1) + " ";
        }
        card.dataset.number = frame.dataset.index = String(index + 1);
        frame.setAttribute("aria-label", "Scene " + (index + 1));
        card.dataset.state = shot.stale ? "stale" : shot.job?.state || "draft";
        label.textContent = title + " ";
        detail.textContent = state + " · " + clipSeconds(shot.length, caps.fps);
        if (source && frame.firstChild) frame.firstChild.alt = "Scene " + (index+1);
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
      if (inspector.dataset.inspector === "scene") $("inspector-heading").textContent = "Scene " + (activeScene+1);
      const done = project.scenes.filter(s => s.job?.state === "completed" && !s.stale).length;
      const failed = project.scenes.filter(s => s.job?.state === "failed").length;
      const active = project.scenes.some(s => working.has(s.job?.state));
      const progress = done + " of " + project.scenes.length + " scenes ready" + (failed ? " · " + failed + " failed" : "");
      if ($("creator-project-progress").textContent !== progress) $("creator-project-progress").textContent = progress;
      show($("creator-retry-failed"), failed > 0 && !project.archived_at);
      show($("creator-all"), managedProjects && done > 0 && !active && !project.archived_at);
      $("creator-generate-project").textContent = done > 0 ? "Generate missing scenes" : "Review & generate";
      if (editedExports) updateExportChoices();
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
      const excerpt=project.scenes.filter(item=>batch.has(item.id));
      show($("creator-batch-export"), managedProjects && !readOnly && !!latestQueue?.video_tools?.scene_export && excerpt.length>0);
      $("creator-batch-export").disabled=dirty||excerpt.some(item=>item.stale||item.job?.state!=="completed");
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
      $("creator-new-project").disabled = $("creator-project-select").disabled = planning;
      if (planning) $("creator-generate-story").disabled = true;
      $("creator-regenerate-scene").disabled = readOnly || working.has(shot.job?.state);
      $("creator-generate-project").disabled = readOnly || planning || active;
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
        option(job.id, deliveryLabel(job))));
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
      if (workingAction || saving || planning || sceneReference.busy()) {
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
        export_options: project.export_options, timeline: project.timeline, scenes });
        const current = await get("projects/" + saved.id);
        if (project !== draft) return;
        sessionStorage.setItem(sessionKey + ":project", current.id);
        if (projectEdit !== edit) {
          project.id = current.id;
          project.version = current.version;
          return;
        }
        draft.id = current.id;
        if (directorOwner === draft) directorOwner = current;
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
    // Video operations and speech synthesis share the workspace execution slot.
    // Keep script editing available and preserve each action's own disabled state.
    const narrationHold = node("fieldset");
    narrationHold.setAttribute("aria-label", "Narration actions");
    narrationHold.style.cssText = "border:0;padding:0;margin:0;min-width:0";
    const narrationWait = node("p", "", "note hidden");
    narrationWait.setAttribute("role", "status");
    const voiceActions = $("creator-narration-preview").parentElement;
    voiceActions.before(narrationWait, narrationHold);
    narrationHold.append(voiceActions);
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
        editor?.narration(track, $("creator-narration-captions").checked ? result.cues : []);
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
      const {resolution = 0, fps = 0, preset = "project"} = project.export_options || {};
      let canvas;
      try { canvas = projectCanvas.settings(); } catch { return; }
      const duration = project.scenes.reduce((n, shot) => n + shot.length,0) / caps.fps;
      const [width, height] = caps.presets.find(item => item.id === canvas.aspect)?.output || [canvas.width,canvas.height];
      const wide = ["vertical","landscape"].includes(preset) || (preset === "project" &&
        (width * 9 === height * 16 || height * 9 === width * 16));
      const output = resolution ? resolution + "p" + (resolution > Math.min(width,height) ? " upscaled" : resolution < Math.min(width,height) ? " resized" : "") :
        preset === "project" ? width + " × " + height : preset + " crop";
      $("creator-export-summary").textContent = "Native " + canvas.width + " × " + canvas.height + " · " + caps.fps + " fps. MP4 · " + output + " · " + (fps || caps.fps) +
        (fps === 60 ? " fps interpolated" : fps ? " fps converted" : " fps native") + " · " + duration.toFixed(2) + " s assembled.";
      if (!caps.advanced_exports) return;
      const short = duration <= 30 && wide;
      $("creator-export-fps").querySelector('option[value="60"]').disabled = !short || resolution > 720 ||
        width * height > 832 * 480 || project.scenes.some(shot => shot.length < 9 || shot.length > 180);
      $("creator-export-resolution").querySelector('option[value="1080"]').disabled = fps === 60;
      $("creator-export-resolution").querySelector('option[value="2160"]').disabled = !short || fps === 60;
      $("creator-export-processing").textContent = "4K upscaling requires a landscape or vertical project up to 30 s. 60 fps uses motion interpolation on short 480p sources, up to 720p output.";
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

    const portability = $("creator-transfer");
    show(portability, caps.project_portability === true);
    if (caps.project_portability === true) {
      const transfer = $("creator-transfer-status");
      const choose = $("creator-transfer-file");
      const confirm = $("creator-transfer-confirm");
      const pack = $("creator-transfer-export");
      let pending;
      const run = (control, title, task) => {
        if (workingAction || planning) return;
        return action(control, async () => {
          const status = activity(title,{announce:true});
          transfer.replaceChildren(status.box);
          choose.disabled = confirm.disabled = pack.disabled = true;
          try {
            await task(status);
          } catch (error) {
            status.finish("failed", error.message);
          } finally {
            choose.disabled = confirm.disabled = pack.disabled = false;
          }
        });
      };
      pack.addEventListener("click", () => run(pack, "Checking project and media", async status => {
        if (dirty || saving) await saveProject();
        const draft = project;
        const identity = {id:draft.id,version:draft.version};
        const plan = await post("portable/prepare",identity);
        if (draft !== project || dirty) throw new Error("Save changes and prepare this version again.");
        status.update("Packing " + plan.files + " files · " + bytes(plan.bytes));
        const result = await post("portable/export",{...identity,digest:plan.digest});
        if (!/^project-[0-9a-f]{64}\.csproject$/.test(result.filename)) throw new Error("Archive name unavailable.");
        const link = node("a","Download project · " + bytes(result.bytes));
        link.download = result.filename;
        link.href = fileDownloadUrl(roots.output+"/"+result.filename,false);
        status.finish("complete", "Project saved in Outputs");
        transfer.append(link);
      }));
      choose.addEventListener("change", () => {
        const file = choose.files[0];
        if (!file) return;
        choose.value = "";
        pending = null;
        show(confirm,false);
        void run(choose, "Checking project file", async status => {
          const header = new TextDecoder().decode(await file.slice(0,72).arrayBuffer());
          if (!/^CORESP01[a-f0-9]{64}$/.test(header) || file.size > 513*1024**2 || !file.name.endsWith(".csproject"))
            throw new Error("Choose a supported .csproject archive with up to 512 MiB of media.");
          const uploaded = await uploadFile(file, ({uploaded,total}) =>
            status.update("Uploading · " + bytes(uploaded) + " of " + bytes(total),uploaded,total));
          status.update("Checking ownership, integrity, storage and canvas");
          const source = {file:uploaded.entry.name, digest:header.slice(8)};
          const details = await post("portable/inspect",source);
          pending = source;
          status.finish("complete", details.title + " · " + details.scenes +
            (details.scenes === 1 ? " scene · " : " scenes · ") + bytes(details.bytes));
          for (const note of details.notices) transfer.append(node("p",note,"note"));
          show(confirm,true);
        });
      });
      confirm.addEventListener("click", () => run(confirm, "Restoring project media", async status => {
        if (!pending) throw new Error("Choose an archive and check compatibility first.");
        if (dirty || saving) await saveProject();
        const draft = project;
        const result = await post("portable/import",{...pending,confirm:true});
        show(confirm,false);
        pending = null;
        const label = result.existing ? "This archive was already imported." : "Project imported.";
        status.finish("complete",label);
        await poll();
        if (draft === project && !dirty && !saving) await loadProject(result.id);
        else announce(label + " Open it from Saved projects.");
      }));
    }

    const collection = $("creator-collection");
    const content = $("collection-body");
    let collectionRequest = 0;
    const posters = new IntersectionObserver(entries => {
      for (const {target, isIntersecting} of entries) if (isIntersecting && target.isConnected && target.dataset.poster) {
        target.poster = target.dataset.poster;
        posters.unobserve(target);
      }
    });
    $("collection-close").addEventListener("click", () => collection.close());
    collection.addEventListener("close", () => {
      collectionRequest++;
      posters.disconnect();
      content.replaceChildren();
    });
    function startCollection(title) {
      $("creator-collection-title").textContent = title;
      content.replaceChildren(activity("Reading workspace", {announce:true}).box);
      if (!collection.open) collection.showModal();
      return ++collectionRequest;
    }
    const profileNames = {
      "wan22-ti2v-5b":"1 × RTX 4090", "wan22-t2v-a14b-fp8":"4 × RTX 4090",
      "wan22-t2v-a14b-fp8-5gpu":"5 × RTX 5080", "wan22-t2v-a14b-fp8-6gpu":"6 × RTX 5080",
      "wan22-i2v-a14b-fp8":"5 × RTX 5080",
    };
    function downloadRecord(data) {
      const file = new Blob([JSON.stringify(data,null,2)], {type:"application/json"});
      const anchor = node("a");
      anchor.href = URL.createObjectURL(file);
      anchor.download = "coresome-generation-summary.json";
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(anchor.href), 5000);
    }
    $("creator-insights").addEventListener("click", async () => {
      if (!project) return;
      const sequence = startCollection("Project insights");
      const draft = project;
      const clips = draft.scenes.filter(s => s.job?.state === "completed" && s.job.output);
      const exported = draft.assembly?.state === "completed" ? draft.assembly : null;
      const elapsed = job => job?.started_at && job.finished_at > job.started_at ? job.finished_at - job.started_at : null;
      const timings = clips.map(s => elapsed(s.job));
      const total = timings.every(Number.isFinite) ? timings.reduce((n,t) => n+t,0) : null;
      const playback = clips.reduce((n,s) => n + s.job.output.frames / s.job.output.fps,0);
      let budget;
      if (total && total <= 100000) {
        try {
          const result = await fetch(base + "/creator-budget?seconds=" + Math.round(total), {credentials:"same-origin"});
          if (result.ok) budget = await result.json();
        } catch { /* The output history remains usable offline. */ }
      }
      if (sequence !== collectionRequest) return;
      const rows = node("dl");
      const measured = n => Number.isFinite(n) ? n.toFixed(2) + " s" : "Unavailable";
      const cost = Number.isFinite(budget?.estimated_cost_usd) ? budget.estimated_cost_usd : null;
      setDetail(rows, "Workspace model", caps.name);
      setDetail(rows, "Qualified setup", profileNames[modelId] || "See instance details");
      setDetail(rows, "Generated scenes", clips.length + " of " + draft.scenes.length);
      setDetail(rows, "Generated duration", measured(playback));
      setDetail(rows, "Generation jobs", measured(total));
      setDetail(rows, "Latest assembly", measured(elapsed(exported)));
      setDetail(rows, "Estimated generation cost", cost == null ? "Unavailable" : dollars(cost,4));
      const note = "Selected clips only, including older takes still on the timeline. Job time includes preparation and encoding. Your bill covers all Ready time, including editing, retries and export.";
      const details = job => ({
        title:job.settings.title, started_at:job.started_at, finished_at:job.finished_at, job_seconds:elapsed(job),
        source:job.imported ? {imported:true, model: job.origin?.model} : {imported:false, model:modelId},
        seed:job.original_settings?.seed ?? job.settings.seed, steps:job.original_settings?.steps ?? job.settings.steps, native:job.kind === "video" ? [job.settings.width,job.settings.height] : undefined,
        output:[job.output.width,job.output.height], frames:job.output.frames, fps:job.output.fps,
        interpolated:job.output.interpolated, scaled:job.output.scaled, bytes:job.output.bytes,
      });
      const summary = {schema:"coresome.generation.v1", title:draft.title, workspace_model:caps.name,
        qualified_profile:profileNames[modelId], generated_seconds:playback, generation_job_seconds:total,
        estimated_generation_usd:cost, instance_hourly_usd:budget?.instance_hourly_usd,
        note, scenes:clips.map(s => ({...details(s.job), earlier_settings:!!s.stale})), export:exported && details(exported)};
      content.replaceChildren(node("strong",draft.title),rows,node("p",note,"note"),
        button("Download generation summary", () => downloadRecord(summary),"primary"));
    });

    $("creator-library").addEventListener("click", async () => {
      const sequence = startCollection("Media library");
      const list = node("div", undefined, "media-results");
      const filter = node("select");
      const search = node("input");
      search.type = "search";
      search.placeholder = "Search by title or file name";
      const filters = node("div",undefined,"row");
      filters.append(label("Search media",search),label("Type",filter));
      const count = node("p",undefined,"note");
      count.setAttribute("role","status");
      const elements = [];
      const add = (kind, title, source, href, reuse, description, poster) => {
        if (!source || !href) return;
        const card = node("article");
        const tag = ["Clip","Export","Loop"].includes(kind) ? "video" : ["Image","Reference"].includes(kind) ? "img" : "audio";
        const asset = node(tag);
        if (tag === "img") { asset.loading = "lazy"; asset.alt = title; }
        else { asset.controls = true; asset.preload = "none"; asset.playsInline = true; asset.setAttribute("aria-label",title); }
        if (tag === "video" && poster) {
          asset.dataset.poster = poster;
          posters.observe(asset);
        }
        asset.src = source;
        const actions = node("div",undefined,"creator-actions");
        const download = node("a","Download");
        download.href = href;
        download.download = "";
        actions.append(download);
        if (reuse) actions.append(button(description, reuse));
        card.append(asset, node("strong",title), node("span",kind,"note"), actions);
        elements.push({kind,title,card});
      };
      const requests = [fileRequest("/list?path="+encodeURIComponent(roots.input)),
        fileRequest("/list?path="+encodeURIComponent(roots.output)), get("queue")];
      if (imageConditioning) requests.push(get("references"));
      const responses = await Promise.allSettled(requests);
      if (sequence !== collectionRequest) return;
      const partial = responses.some(r => r.status === "rejected");
      const [input,output,snapshot,references] = responses.map(r => r.value);
      const jobs = [...(snapshot?.jobs || [])];
      for (const scene of project?.scenes || []) if (scene.job?.output && !jobs.some(j => j.id === scene.job.id)) jobs.push(scene.job);
      for (const job of jobs.filter(j => j.state === "completed" && j.output)) {
        const kind = {assembly:"Export", ambient:"Loop",video:"Clip"}[job.kind];
        if (!kind) continue;
        add(kind, job.settings.title || job.output.filename, media(job.output.url), media(job.output.url,true),
          () => { followLatest = false; preview(job); collection.close(); }, "Open",media(job.output.start_frame_url));
      }
      for (const ref of references?.references || []) {
        const use = project && mode === "studio" && !project.archived_at ? () => {
          scene().reference_strategy = "upload";
          scene().reference = ref.id;
          loadSceneFields();
          inspect("scene");
          changed();
          collection.close();
        } : () => {
          setMode("simple");
          continuedFrom = null;
          simpleReference.set(ref);
          collection.close();
        };
        add("Reference",ref.name || "Reference",media(ref.url),media(ref.url,true),use,mode === "studio" && !project?.archived_at ? "Use in scene" : "Use in clip");
      }
      for (const group of [input,output]) for (const file of group?.entries || []) {
        if (file.type !== "file" || !file.name || !file.path.startsWith((group === input ? roots.input : roots.output) + "/")) continue;
        const image = /\.(png|jpe?g|webp)$/i.test(file.name);
        if (!image && !/\.(mp3|wav|m4a|flac|ogg|aac)$/i.test(file.name)) continue;
        const tracks = project?.export_options?.audio || [];
        const narration = tracks.some(t=>t.file===file.name && t.kind==="narration") || /narration|voice-/i.test(file.name);
        const attach = !image && group === input && project && !project.archived_at && mode === "studio" &&
          tracks.length < 4 && !tracks.some(t=>t.file===file.name) && file.size <= 32*1024**2;
        add(image ? "Image" : narration ? "Narration" : "Audio", file.name, fileDownloadUrl(file.path,true), fileDownloadUrl(file.path,false),
          attach ? () => {
            exportOptions().audio.push({file:file.name,kind:narration?"narration":"background",volume:narration?1:0.5,
              offset_ms:0,trim_ms:0,length_ms:120000,fade_in_ms:0,fade_out_ms:0});
            changed(); renderAudioTracks(); inspect("audio"); collection.close();
          } : image && imageConditioning ? () => {
            collection.close();
            void window.creatorStudio.useWorkspaceImage(file,group===input?"input":"output").catch(error=>announce(error.message,true));
          } : null, image?"Use in clip":"Add to mix");
      }
      filter.append(option("","All types"), ...[...new Set(elements.map(e=>e.kind))].map(k=>option(k,k)));
      function render() {
        const query = search.value.toLowerCase().trim();
        const matches = elements.filter(e => (!filter.value || filter.value===e.kind) && e.title.toLowerCase().includes(query));
        for (const control of list.querySelectorAll("audio,video")) control.pause();
        list.replaceChildren(...matches.map(m => m.card));
        count.textContent = (partial ? "Some folders could not be loaded. " : "") + matches.length + (matches.length===1?" item":" items") +
          " · Recent clips, saved references and workspace files";
      }
      search.addEventListener("input",render);
      filter.addEventListener("change",render);
      content.replaceChildren(filters,count,list,node("p","Manage input files in Workspace files. Keep media used by saved projects.","note"));
      render();
    });

    function setDetail(list, name, value) {
      list.append(node("dt", name), node("dd", value));
    }

    async function openExtension(job, replaceLast) {
      extension = { id: job.id, replaceLast, original:job.settings.original_prompt || job.settings.prompt || "" };
      $("creator-extension-motion").value = "";
      $("creator-extension-preserve").checked = true;
      $("creator-extension-title").textContent = replaceLast ? "Regenerate extension" : "Extend video";
      $("creator-extension-prompt").value = "";
      const estimate = await post("extensions/estimate", { source_id: job.id, replace_last: replaceLast });
      $("creator-extension-length").replaceChildren(...estimate.qualified_lengths.map((frames) =>
        option(frames, `${clipSeconds(frames, estimate.fps)} · ${frames} native frames`)));
      $("creator-extension-length").value = String(estimate.frames);
      $("creator-sequence").replaceChildren(option("", "One clip"));
      $("creator-sequence-field").hidden = true;
      $("creator-sequence-info").hidden = true;
      $("creator-extension").showModal();
      await updateExtensionEstimate(estimate);
    }

    function sequenceTarget() {
      const seconds = Number($("creator-sequence").value);
      return seconds ? {target_seconds:seconds} : {};
    }

    async function updateExtensionEstimate(previous) {
      const current = extension;
      const status = $("creator-extension-estimate");
      const sequence = $("creator-sequence");
      const target = sequence.value;
      const serial = current.serial = (current.serial || 0) + 1;
      const stale = () => extension !== current || current.serial !== serial;
      const info = $("creator-sequence-info");
      status.textContent = "Checking generation time…";
      const frames = Number($("creator-extension-length").value);
      try {
        const estimate = previous || await post("extensions/estimate", {
          source_id: current.id, replace_last: current.replaceLast, length: frames, ...sequenceTarget(),
        });
        if (stale()) return;
        const plans = estimate.sequence_options || [];
        $("creator-sequence-field").hidden = !plans.length;
        sequence.replaceChildren(option("", "One clip"), ...plans.map(({target_seconds, count}) =>
          option(target_seconds, `About ${target_seconds} s · ${count} clips · ${clipSeconds(count * frames, estimate.fps)} before joins`)));
        sequence.value = target;
        const plan = plans.find(p => p.target_seconds === Number(target));
        info.hidden = !plan;
        if (plan) info.textContent = `${plan.count} separate generations on this instance. Each starts from the previous final frame. Matching joins may lose a frame. The instance rate applies throughout.`;
        if (!estimate.generation_seconds) {
          status.textContent = "Generation time has not been measured at these settings.";
          return;
        }
        const response = await fetch(base + "/creator-budget?" + new URLSearchParams({ seconds: estimate.generation_seconds }),
          { credentials: "same-origin" });
        const budget = response.ok ? await response.json() : {};
        if (stale()) return;
        status.textContent = `Measured generation estimate · about ${estimate.generation_seconds} seconds`
          + (Number.isFinite(budget.estimated_cost_usd) ? ` · ${dollars(budget.estimated_cost_usd, 4)} of instance time` : "")
          + ". Queue wait and assembly are additional instance time.";
      } catch {
        if (!stale()) status.textContent = "Estimate unavailable. The current instance rate still applies.";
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

    $("creator-extension-length").addEventListener("change", () => {
      $("creator-sequence").replaceChildren(option("", "One clip"));
      $("creator-sequence-field").hidden = true;
      $("creator-sequence-info").hidden = true;
      void updateExtensionEstimate();
    });
    $("creator-sequence").addEventListener("change", () => void updateExtensionEstimate());
    $("creator-extension-close").addEventListener("click", () => $("creator-extension").close());
    $("creator-extension-run").addEventListener("click", (event) => void action(event.currentTarget, async () => {
      const preserve = $("creator-extension-preserve").checked;
      const custom = $("creator-extension-prompt").value.trim();
      const direction = $("creator-extension-motion").value;
      if (!preserve && !custom && !direction) {
        $("creator-extension-estimate").textContent = "Describe what should change, or select a camera movement.";
        return;
      }
      const style = "Keep the same subject, geometry, light and color. Preserve screen direction and speed unless a new movement is specified.";
      const prompt = !custom && !direction ? "" : [
        preserve && extension.original, custom, direction, preserve && style,
      ].filter(Boolean).join(" ");
      if (prompt.length > 2000) {
        $("creator-extension-estimate").textContent = "The combined prompt exceeds 2,000 characters. Shorten it or describe the visual direction yourself.";
        return;
      }
      const result = await post("extensions", { source_id: extension.id, replace_last: extension.replaceLast,
        length: Number($("creator-extension-length").value), ...sequenceTarget(), prompt });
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

    async function review(shotId, sceneIds, automatic=false) {
      await saveProject();
      const scope = { id: project.id, version: project.version, scene_id: shotId, scene_ids: sceneIds };
      if(automatic)scope.auto_assemble=true;
      const estimate = await post("projects/estimate", scope);
      if (!estimate.new_jobs) {
        announce("All current scenes have completed or are already queued.");
        return;
      }
      const pending = (latestQueue?.jobs || []).filter((job) => working.has(job.state));
      const queueSeconds = pending.every((job) => Number.isFinite(job.estimated_seconds))
        ? pending.reduce((total, job) => total + job.estimated_seconds, 0) : null;
      const measured = estimate.generation_seconds;
      const seconds = measured == null ? null : measured + (queueSeconds ?? 0);
      $("creator-review-scope").textContent = (shotId || sceneIds
        ? "Generate the selected shots again. Earlier outputs stay in your library."
        : "Generate missing or changed scenes. Completed, unchanged shots stay in place.") +
        " Estimates exclude assembly. The rental is billable for the full Ready interval.";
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
      if(automatic)$("creator-review-scope").textContent+=" After all shots succeed, assemble the storyboard into a separate MP4.";
      $("creator-review-confirm").textContent=automatic?"Render and assemble":"Queue generation";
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

    $("creator-shot-mode").addEventListener("click", () => setMode("simple", true));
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
        if (continuous) {
          const motion = $("creator-path").value;
          const view = settings.prompt.trim().replace(/\bdrone(?:'s)? (view|shot|footage|flight|perspective)\b/gi, "aerial $1");
          if (/\b(?:aerial|flyover)\b/i.test(view) && !/\b(?:drone|aircraft|helicopter|plane)s?\b/i.test(view)) {
            settings.negative_prompt = [settings.negative_prompt, "drone, propellers, aircraft, camera equipment, aircraft shadows"].filter(Boolean).join(", ");
          }
          settings.prompt = ["One continuous unbroken take.", motion, view,
            "Maintain screen direction, spatial geometry, subject identity, lighting and color throughout."].filter(Boolean).join(" ");
          settings.negative_prompt = [settings.negative_prompt, "cuts, montage, abrupt transitions, sudden changes of speed, flicker"].filter(Boolean).join(", ");
          if (settings.prompt.length > 2000 || settings.negative_prompt.length > 2000)
            throw new Error("Shorten the prompt or exclusions to leave space for the camera instructions.");
          if (!simpleCanvas.lengths().includes(settings.length)) throw new Error("Choose a supported native duration.");
        }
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
      if (workingAction || saving || planning) return;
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
      if (workingAction || saving || planning || (dirty && !window.confirm("Discard unsaved project edits?"))) {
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
      inspect("scene");
      syncPreview();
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
      syncPreview();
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
      syncPreview();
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
        syncDirectorImages();
      }
    }

    function replaceScenes(scenes) {
      batch.clear();
      project.scenes = scenes;
      activeScene = 0;
      renderTimeline();
      loadSceneFields();
      syncPreview();
      changed();
    }

    function confirmReplace() {
      return !project.scenes.some((shot) => shot.visual_prompt || shot.job)
        || window.confirm("Replace the current scene list? Existing clips stay in your queue and Outputs.");
    }

    async function validatedScenes(plan, canvas, lengths, offset) {
      if (lengths && (!Array.isArray(plan?.scenes) || plan.scenes.length !== lengths.length)) throw new Error("Missing storyboard shots.");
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
    // Build the whole shot order once. Batches share the exact same brief and
    // exclusions, and receive distinct roles even after a structured retry.
    function director(idea, feedback, exclusions, count) {
      const brief = [idea, feedback].filter(Boolean).join(". ");
      const constraints = [brief, project.visual_guide, project.characters].filter(Boolean).join(". ");
      const avoid = new Set(exclusions.split(/[,;\n]+/).map(x => x.trim()).filter(Boolean));
      const positive = constraints.replace(/\b(?:no|avoid|exclude|without|do not show|never show)\s+([^.;!\n]+)/gi, (_, clause) => {
        avoid.add(clause.trim());
        return "";
      });
      const time = [...positive.matchAll(/\b(sunrise|dawn|sunset|dusk|midday|midnight)\b/gi)].at(-1)?.[0].toLowerCase();
      const morning = ["sunrise", "dawn"].includes(time);
      const evening = ["sunset", "dusk"].includes(time);
      const templateId = $("creator-story-template").value;
      const tracking = templateId === "tracking";
      const coast = !["product","education","story","social","ambient"].includes(templateId) && /\b(coast(line)?|tropical (island|beach)|seashore|lagoon)\b/i.test(positive);
      const aerial = /\b(?:drone(?:'s)? (?:view|shot|footage|flight|perspective)|aerial|flyover)\b/i.test(positive);
      const excludeAircraft = /\b(?:drone|drones|aircraft|propellers?)\b/i.test([...avoid].join(" ")) ||
        (aerial && !/\b(?:visible|show|following|film|a) (?:a )?drone\b(?! (?:view|shot|footage|flight|perspective))/i.test(positive));
      if (excludeAircraft) avoid.add("drone, propellers, aircraft, camera equipment");
      const noDive = (tracking && aerial && !/\b(?:dive|underwater|submerge\w*)\b/i.test(positive)) ||
        /(?:remove|fewer|reduce|avoid|no|without)[^.]{0,40}underwater|above (the )?(surface|water)/i.test(constraints);
      if (noDive) avoid.add("underwater shots");
      if (morning) avoid.add("sunset, dusk, night");
      if (evening) avoid.add("sunrise, dawn");
      const negative = [...avoid].join(", ");
      if (negative.length > 500) throw new Error("Shorten exclusions to 500 characters. Your current scenes are unchanged.");
      const beats = [
        ["Establish", "Show the setting and subject together in a wide view."],
        ["Detail", "Isolate one small texture with a restrained close view."],
        ["Approach", "Follow a single movement into the middle distance."],
        ["Reflection", "Trace a shifting highlight across one surface."],
        ["Reveal", "Reveal a new detail behind a foreground edge."],
        ["Response", "Hold on one visible consequence of the action."],
        ["Depth", "Frame the subject through layers at different distances."],
        ["Rhythm", "Follow one repeating motion at ground level."],
        ["Transition", "Let a foreground shadow slide across the frame."],
        ["Distance", "Let the subject recede against the setting."],
      ];
      // Follow a single route. Keep the camera vector independent of the subject's motion.
      const forward = tracking || /\b(?:forward|onward|straight ahead|approach(?:ing)? the beach)\b/i.test(positive);
      const coastline = [
        ["Lagoon", "The pale sandbar forms a slender arc under transparent water."],
        ["Channel", "A darker blue channel winds past a shallow shelf."],
        ["First light", "Reflections flicker along the broken edge of the shallows."],
        ["Swell", "A single low swell travels toward the beach."],
        ["Crescent", "The white curve of the coastline gradually fills the frame."],
        ["Ripples", "Small ripples trace the contours of a pale reef."],
        ["Point", "A narrow spit of sand separates two coves."],
        ["Sparkle", "A band of glints crosses the sheltered water."],
        ["Shallows", "Pale patterns of sand become visible through the clear shallows."],
        ["Surf", "A single wave breaks along the outer sandbar."],
        ["Inlet", "A sheltered inlet opens beyond the first headland."],
        ["Reflection", "A dark coastal reflection undulates on the surface."],
        ["Foam line", "Lace-like foam spreads across the wet sand."],
        ["Palm shadows", "Long palm shadows stripe the beach."],
        ["Rock shelf", "A shallow sheet of water slides over smooth rock."],
        ["Tide", "A receding wave exposes a thin mirror of wet sand."],
        ["Ridge", "The forested ridgeline rises above the near canopy."],
        ["Canopy", "Palm fronds catch the light along the forest edge."],
        ["Bend", "The near shore bends gently around a rocky outcrop."],
        ["Spray", "A brief veil of sea spray drifts across the rocks."],
        ["Cove", "The sheltered water beyond the point looks almost still."],
        ["Pool", "A ripple bends the reflection in a tidal pool."],
        ["Current", "A narrow current threads between two coastal rocks."],
        ["Fringe", "Low branches cast a moving pattern on the sand."],
        ["Break", "White water curls around the far side of the point."],
        ["Cliffs", "Distant stone faces separate from the wooded hills in parallax."],
        ["Headland", "The final headland slips toward the edge of the frame."],
        ["Blue water", "The color deepens beyond the edge of the reef."],
        ["Open sea", "A long band of light reaches across the open sea."],
        ["Horizon", "The island and its pale shoreline taper toward the distant horizon."],
      ];
      const shore = [
        ["Headland", "A wooded headland curves into clear water. A slow lateral glide reveals a single sheltered cove."],
        ["Foam line", "A lace edge of foam recedes across wet sand in a low close-up."],
        ["Canopy", "Looking along the shore, light slips between wind-stirred palm fronds."],
        ["Tidal pool", "A small ripple bends the sky reflected in a still rock pool."],
        ["Point break", "One translucent wave curls around the far point in a side view."],
        ["Waterline", "A small swell lifts the viewpoint just above the surface facing the distant island."],
        ["Ridge", "A slow rise reveals a forested ridge beyond the sheltered bay."],
        ["Current", "A narrow ribbon of white water threads between dark coastal rocks."],
        ["Light path", "Low sunlight draws a narrow path of gold across open water."],
        ["Horizon", "Hold on the island silhouette as a long swell reaches the shoreline."],
      ];
      const roles = Array.from({length:count}, (_, index) => {
        if (tracking) {
          // A route advances by parallax within the given scene. Avoid inventing new places.
          const landmarks = ["nearest edge", "foreground detail", "nearby texture", "middle distance", "distant outline"];
          const changes = ["enters at the edge of the frame", "grows clearer ahead",
            "moves against the distant background", "fills more of the view", "passes alongside", "slips out of view"];
          const stage = Math.floor(index * changes.length / count);
          const landmark = landmarks[index % landmarks.length];
          return ["Tracking " + (index + 1), "The " + landmark + " " + changes[stage] + " as the view glides forward."];
        }
        if (coast && (forward || count > shore.length))
          return coastline[Math.round(index * (coastline.length - 1) / Math.max(1, count - 1))];
        if (index === count - 1 && count > 1) return coast ? shore.at(-1) : ["Resolution", "Hold a clear final view of the changed subject in its setting."];
        if (coast && index < shore.length - 1) return shore[index];
        const purpose = {
          story:["Introduce the main character","Show their goal","Reveal a small obstacle","Show their choice","Show the outcome"],
          product:["Hero silhouette","Material detail","Reveal the working feature","Show the result","Clean product view"],
          education:["Name the object visually","Isolate its parts","Demonstrate the first step","Show the change","Check the result"],
          social:["Immediate visual hook","Close moving detail","Surprise reveal","Payoff","Closing gesture"],
          travel:["Arrive at the location","Local detail","Follow a natural route","A sense of scale","Depart the viewpoint"],
          ambient:["Settle into a still vista","Subtle foliage movement","Shifting surface reflection","Soft weather detail","Quiet horizon"],
        }[templateId];
        const [title, beat] = beats[index % beats.length];
        if (purpose) {
          const stage = purpose[Math.min(purpose.length-1,Math.floor(index * purpose.length/count))];
          return [stage, stage + ". " + beat];
        }
        return [title, beat + (index >= beats.length ? " Show the next consequence from a " +
          (index < 20 ? "side angle." : "reverse angle without crossing the axis.") : "")];
      });
      const outline = (offset, n) => roles.slice(offset,offset+n).map(([name, text], i) =>
        (i+offset+1) + ". " + name + " — " + text).join("\n");
      const normalized = value => new Set(value.toLowerCase().match(/[\p{L}\p{N}]{4,}/gu) || []);
      const history = [];
      const titles = new Set();
      const clean = value => String(value || "").trim().replace(morning ? /\b(?:sunset|dusk|twilight|evening|midnight|night)\b/gi
        : evening ? /\b(?:sunrise|dawn|morning)\b/gi : /$^/, time || "");
      const direction = brief.replace(/\bdrone(?:'s)? (view|shot|footage|flight|perspective)\b/gi, "aerial $1");
      const context = clean(direction.replace(/\b(?:no|avoid|exclude|without|do not show|never show)\s+[^.;!\n]+/gi, "").replace(/\b(?:remove|fewer|reduce)\b[^.!?;]*underwater(?: shots)?/gi, "").replace(/(?:\s*\.){2,}/g,".").trim());
      // Compare whole words so excluding "text" does not reject a camera note about texture.
      const phrase = value => " " + value.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim() + " ";
      const banned = negative.split(/[,;]|\b(?:and|or)\b/i).map(phrase).filter(item => item.length > 4);
      const violates = value => {
        const words = phrase(value);
        return banned.some(term => words.includes(term));
      };
      function expand(shot, index, fallback) {
        const [role, beat] = roles[index];
        const original = clean(shot.visual_prompt);
        const tokens = normalized(original);
        const repeated = history.some(old => [...old].filter(t => tokens.has(t)).length / Math.max(1, old.size, tokens.size) >= .7);
        history.push(tokens);
        const fields = [original, shot.camera, shot.environment, shot.subject, shot.lighting].map(clean).join(". ");
        const submerged = /underwater|below the surface|submerged/i.test(fields);
        const impossible = submerged && (noDive || /palm|sky|beach|sunrise|birds|clouds/i.test(fields));
        const conflicts = violates(fields);
        const multi = /\b(?:cut to|montage|then|switch(?:es)? to|followed by|finally)\b/i.test(fields);
        const reverse = forward && /\b(?:backwards?|revers\w*|orbit\w*|pull\w* (?:out|back)|lateral|sideways|pan\w* (?:left|right))\b/i.test(fields);
        const reset = tracking && /\b(?:a new (?:location|setting)|different (?:place|scene)|zoom\w*|tilt\w*|cutaway|timelapse|time[- ]lapse|suddenly|ascend\w*|descend\w*)\b/i.test(fields);
        const repair = reset || fallback || reverse || repeated || impossible || multi || conflicts;
        const excludedBeat = violates(beat);
        const shotAction = repair ? (excludedBeat ? beats[index % beats.length][1] : beat) : original;
        const shared = [time && "Light stays at " + time + ".", tracking &&
          "Keep moving forward at the same speed and height along the same route, with a level horizon."].filter(Boolean).join(" ");
        // Keep the user's brief in the actual model input, not just planner instructions.
        const prompt = [shotAction, repair ? "" : "Shot purpose — " + role + ".", context, shared].filter(Boolean).join(" ");
        const neg = [...new Set([negative, shot.negative_prompt].filter(Boolean))].join(", ");
        if (prompt.length > 1200 || neg.length > 500) throw new Error("The shared direction is too long for a scene. Shorten it or move style notes into Visual direction.");
        let title = clean(shot.title);
        if (repair || titles.has(title.toLowerCase())) title = role + " · " + (index + 1);
        titles.add(title.toLowerCase());
        const ref = !imageConditioning ? "none" : index && $("creator-condition").checked ? "previous_frame" : imageRequired ? "upload" : "none";
        return { ...shot, title, visual_prompt:prompt, negative_prompt:neg, reference_strategy:ref,
          camera: forward ? "Steady forward tracking at constant speed and height, level horizon" : repair ? "One continuous shot, restrained natural motion" : clean(shot.camera),
          lighting: time ? time + ", consistent color temperature" : clean(shot.lighting),
          environment: repair ? "" : clean(shot.environment), subject:repair ? "" : clean(shot.subject),
          continuity: ref === "previous_frame" ? "Match the supplied frame and movement." : "Consistent palette and screen direction." };
      }
      return {outline, expand, negative, tracking};
    }

    let planning = false, directorOwner;
    const directorImages = node("input");
    directorImages.type = "file";
    directorImages.multiple = true;
    directorImages.accept = "image/png,image/jpeg,image/webp";
    const directorLabel = label("Match up to 12 images to scenes on this instance", directorImages);
    directorLabel.hidden = true;
    $("creator-planner-settings").before(directorLabel);
    function syncDirectorImages() {
      const local = $("creator-story-provider").value === "local";
      const enabled = local && latestQueue?.video_tools?.reference_matching && !project?.archived_at;
      directorLabel.hidden = !enabled;
      show(directorLabel, Boolean(enabled));
      directorImages.disabled = planning || !enabled;
    }
    $("creator-story-provider").addEventListener("change", syncDirectorImages);
    directorImages.addEventListener("change", () => { projectEdit++; });
    async function visualInputs(check, meter) {
      if (directorLabel.hidden) return [];
      const files = Array.from(directorImages.files);
      if (!files.length) {
        return [...new Set(project.scenes.map(s => s.reference_strategy === "upload" && s.reference).filter(Boolean))];
      }
      if (files.length > 12 || files.some(file => !/\.(png|jpe?g|webp)$/i.test(file.name) || !file.size || file.size > 16 * 1024 ** 2))
        throw new Error("Choose up to twelve PNG, JPEG or WebP images of 16 MiB or less per file.");
      const ids = [];
      for (const file of files) {
        check();
        const label = "Uploading reference " + (ids.length+1) + " of " + files.length;
        meter.update(label);
        const uploaded = await uploadFile(file, ({uploaded: sent, total}) => {
          if (total) meter.update(label + " · " + Math.floor(100 * sent / total) + "%");
        });
        check();
        const name = uploaded.entry?.name || String(uploaded.path || "").split("/").pop();
        const ref = await request(prefix + "references/import", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({folder:"input", name, category:"general"}),
        });
        ids.push(ref.id);
      }
      return [...new Set(ids)];
    }
    async function generatePlan() {
      if (planning || workingAction || !project || project.archived_at) return;
      const automatic = latestQueue?.video_tools?.auto_assemble && localStoryboard && $("vs-director").value==="automatic";
      const idea = $("creator-story-idea").value.trim();
      const workspace = $("creator-story-provider").value;
      const length = storyLengths();
      const status = $("creator-story-status");
      const feedback = $("creator-feedback").value.trim();
      const exclusions = $("creator-exclusions").value.trim();
      const host = $("creator-planning");
      const meter = activity("Preparing storyboard", {announce:true});
      const control = $("creator-generate-story");
      let cancelled = false;
      const stop = button("Cancel planning", () => {
        cancelled = true;
        stop.disabled = true;
        meter.update("Discarding this plan after the current request returns");
      });
      status.textContent = "";
      try {
        if (!idea) throw new Error("Enter a story idea.");
        if (!workspace) throw new Error("Select an available storyboard workspace.");
        if (!length.length || length.length > 30) throw new Error("Choose a supported aspect ratio and a duration of up to 30 scenes.");
        if (!confirmReplace()) return;
        announce("");
        const requestedProject = project, requestedEdit = projectEdit;
        planning = true;
        renderSceneStatus();
        control.disabled = true;
        host.replaceChildren(meter.box, stop);
        status.textContent = "Planning storyboard…";
        if (saving) await saving;
        if (managedProjects && dirty) await saveProject();
        if (projectEdit !== requestedEdit || (requestedProject.id && requestedProject.id !== project.id)) throw new Error("Project changed while preparing. Review your edits and try again.");
        const current = project, edit = projectEdit;
        const canvas = projectCanvas.settings();
        const template = storyTemplates[$("creator-story-template").value] || "";
        const plan = director(idea, feedback, exclusions, length.length);
        syncDirectorImages();
        const scenes = [];
        let usedFallback = false;
        const check = () => {
          if (cancelled) throw new Error("Planning cancelled. Your existing scenes are unchanged.");
          if (project !== current || projectEdit !== edit) throw new Error("The project changed. Generate a new plan for the updated project.");
          if ($("creator-story-provider").value !== workspace) throw new Error("The storyboard workspace changed. Generate a new plan.");
        };
        const planRefs = workspace === "local" ? await visualInputs(check, meter) : [];
        if (planRefs.length > 12) throw new Error("Use up to twelve references for local visual planning.");
        check();
        while (scenes.length < length.length) {
          check();
          const offset = scenes.length;
          const part = length.slice(offset, offset + 3);
          const prompt = [
            `Shots ${offset + 1}–${offset + part.length} of ${length.length}. ${canvas.aspect}. ${template}`,
            "One continuous action per shot. Keep time, setting, cast and screen direction. No montage.",
            "Story: " + idea,
            project.visual_guide, project.characters,
            feedback && "Revision: " + feedback,
            plan.negative && "Exclude: " + plan.negative,
            project.language && project.language !== "en" && "Titles in " + $("creator-language").selectedOptions[0].textContent + ", prompts in English.",
            project.platform && "Destination: " + $("creator-platform").selectedOptions[0].textContent,
            offset && "Already shown: " + scenes.slice(-3).map(shot => shot.title).join(", "),
            plan.outline(offset, part.length),
          ].filter(Boolean).join("\n");
          if (prompt.length > 2000) throw new Error("Shorten the story or shared notes to leave room for the shot outline.");
          const label = `Planning scenes ${offset + 1}–${offset + part.length} of ${length.length}`;
          meter.update(label);
          status.textContent = label + " · " + offset + " validated";
          const batchPlan = workspace === "local" ? await post("storyboard/generate", { prompt, canvas, lengths: part, ...(planRefs.length && {reference_ids: planRefs}) }) : await planRequest({
            workspace, prompt, count:part.length, durations:[...new Set(part.map(frames => Number((frames/caps.fps).toFixed(4))))],
          });
          check();
          meter.update("Validating scenes " + (offset+1) + "–" + (offset+part.length));
          if (!Array.isArray(batchPlan?.scenes) || batchPlan.scenes.length !== part.length) throw new Error("The planner returned an incomplete group. Try again.");
          const group = await validatedScenes(batchPlan, canvas, part, offset);
          check();
          if (group.length !== part.length) throw new Error("The validated plan is incomplete.");
          usedFallback ||= batchPlan.source === "fallback";
          scenes.push(...group.map((shot, i) => {
            const expanded = plan.expand(shot, offset+i, batchPlan.source === "fallback");
            const reference = batchPlan.matches?.[i];
            if (reference && planRefs.includes(reference) && (!plan.tracking || !offset && !i)) {
              expanded.reference = reference;
              expanded.reference_strategy = "upload";
              expanded.continuity = "Preserve the selected subject, materials and screen direction.";
            }
            return expanded;
          }));
        }
        check();
        const previousScenes = project.scenes, selection = activeScene;
        replaceScenes(scenes);
        if (managedProjects) {
          stop.remove();
          meter.update("Saving storyboard");
          const beforeSave = projectEdit;
          try { await saveProject(); } catch (error) {
            if (project === current && projectEdit === beforeSave) {
              clearTimeout(saveTimer);
              project.scenes = previousScenes;
              activeScene = selection;
              dirty = false;
              loadProjectFields();
              syncPreview();
              $("creator-save-state").textContent = "Save unconfirmed · reload to check the stored version";
            }
            throw error;
          }
        }
        status.textContent = scenes.length + " scenes are ready to edit." + (usedFallback ? " Includes built-in outline shots." : "") +
          (plan.tracking && scenes.length > 1 ? (scenes.slice(1).every(s => s.reference_strategy === "previous_frame")
            ? " Each following clip uses the previous final frame. Motion may vary."
            : " These clips render independently. Use Continuous shot for one native take.") : "");
        host.replaceChildren();
        if(!usedFallback) directorImages.value = "";
        if(automatic && !usedFallback)await review(undefined,undefined,true);
        else if(automatic)status.textContent+=" Review the fallback shots before rendering.";
      } catch (error) {
        status.textContent = error.message;
        host.replaceChildren();
        announce(error.message, !cancelled);
      } finally {
        planning = false;
        syncDirectorImages();
        control.disabled = !!project.archived_at;
        renderSceneStatus();
      }
    }
    $("creator-generate-story").addEventListener("click", () => void generatePlan());
    for (const id of ["creator-feedback","creator-exclusions","creator-condition"]) {
      $(id).addEventListener("input", () => { projectEdit++; });
    }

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
    $("creator-all").addEventListener("click", event => void action(event.currentTarget, () =>
      review(undefined, project.scenes.map(s => s.id))));
    $("creator-retry-failed").addEventListener("click", event => void action(event.currentTarget, () =>
      review(undefined, project.scenes.filter(s => s.job?.state === "failed").map(s => s.id))));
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
        announce(reviewAction.auto_assemble?"Shots and final MP4 queued.":"Scenes added to the generation queue.");
        if(reviewAction.auto_assemble)editor?.pane("Queue");
        await poll();
      } catch (error) {
        const box = $("creator-review-error");
        box.textContent = error.message;
        box.classList.add("show");
      }
    }));
    $("creator-batch-export").addEventListener("click", event=>void action(event.currentTarget,async()=>{
      const ids=project.scenes.filter(shot=>batch.has(shot.id)).map(shot=>shot.id);
      if(!ids.length||!window.confirm("Export "+ids.length+" selected scenes in storyboard order? This silent MP4 uses the scene export settings and omits the full-film audio mix."))return;
      await post("projects/assemble",{id:project.id,version:project.version,scene_ids:ids});
      announce("Selected scenes queued for export. The complete film stays in your project.");
      await poll();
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

    if (caps.timeline_schema === 1 && window.mountCreatorEditor) {
      setMode("studio");
      editor = window.mountCreatorEditor({
        base, caps, shell, post, get, media, node, button, label, option, action, announce, changed,
        importReference: name=>request(prefix+"references/import",{
          method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({folder:"input",name})
        }),
        project: () => project, save: saveProject, load: loadProject, poll, preview, inspect,
        referencePicker, uploadFile, fileDownloadUrl, fileRequest, roots, openFiles,
        isDirty: () => dirty || Boolean(saving),
      });
      if (project) editor.sync(project);
    }
    void poll();
    window.setInterval(() => {
      if (!document.hidden) $("creator-activity").querySelectorAll("[data-eta]").forEach(updateRemaining);
      if (!workingAction) void poll();
    }, 4200);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) void poll(); });
    window.creatorStudio = {
      async useWorkspaceImage(entry, folder) {
        const ref = await request(prefix + "references/import", { method: "POST",
          headers: { "Content-Type": "application/json" }, body: JSON.stringify({ folder, name: entry.name }) });
        if (editor) return editor.reference(ref);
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
