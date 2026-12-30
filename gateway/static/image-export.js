import {blob, render} from "./image-render.js";

const uid = () => crypto.randomUUID().replaceAll("-", "");
const count = n => n + (n === 1 ? " image" : " images");
const dims = a => a.width + " × " + a.height;
const wait = ms => new Promise(resolve => setTimeout(resolve, ms));
const types = ["Original", "Edited", "Enhanced"];
const scopes = [
  ["current", "Current image", "Visible composition", "M3 4h18v16H3z M3 16l5-5 4 4 3-3 6 6 M15 8h1"],
  ["selected", "Selected images", "Choose images · ZIP", "M4 5h16v15H4z M8 12l3 3 6-7"],
  ["all", "All project images", "All variants · ZIP", "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z"],
  ["editable", "Editable project", "Layers & masks · .csproject", "M2 7l10-5 10 5-10 5z M2 12l10 5 10-5 M2 17l10 5 10-5"]
];

function unchanged(sheet, asset) {
  const layers = sheet.layers.filter(l => !l.hidden), l = layers[0];
  return layers.length === 1 && l.type === "image" && l.src === asset.src &&
    !l.x && !l.y && !l.angle && !l.flipX && !l.flipY && !l.mask && !l.shadow &&
    l.opacity === 1 && l.blend === "source-over" && !Object.keys(l.adjust || {}).length &&
    l.w === asset.width && l.h === asset.height && dims(sheet) === dims(asset);
}

// Stored images and editable sheets have separate identities, even for equal pixels.
// Never activate a thumbnail or replace the user's layer stack to export a batch.
export function variants(doc) {
  const rows = [];
  let current;
  function edited(sheet, view, asset) {
    if (!sheet?.layers.length || (asset && unchanged(sheet, asset))) return;
    const row = {name:(asset?.name || doc.title) + " · edit", kind:"Edited",
      width:sheet.width, height:sheet.height, sheet, view, asset, key:"view-" + view};
    rows.push(row);
    if (view === "active") current = row;
  }
  doc.assets.forEach((asset, index) => {
    const operation = asset.settings?.operation;
    const kind = operation === "enhance" ? "Enhanced" :
      (asset.parent || asset.source || (operation && operation !== "generate")) ? "Edited" : "Original";
    const row = {...asset, kind, index, asset, key:asset.assetId};
    rows.push(row);
    if (asset.assetId === doc.activeAsset) {
      if (doc.layers.length) current = row;
      edited(doc, "active", asset);
    } else edited(doc.views?.[asset.assetId], asset.assetId, asset);
  });
  if (!doc.activeAsset) edited(doc, "active");
  edited(doc.views?.composition, "composition");
  if (doc.inspectAsset) current = rows.find(row => row.key === doc.inspectAsset);
  return {rows, current};
}

function target(row, resolution) {
  if (resolution === "original") return dims(row);
  const edge = (row.width === row.height ? 4096 : 3840) * (resolution === "8k" ? 2 : 1);
  const longest = Math.max(row.width, row.height);
  const minimum = edge / (resolution === "8k" ? 4 : 8);
  if (longest < minimum) throw Error("Needs a long edge of at least " + minimum + " px.");
  if (longest > edge || (longest > 4096 && longest !== edge)) throw Error("Choose Original for this larger master.");
  const round = n => {
    const v = n * edge / longest;
    return v % 2 === .5 ? Math.floor(v) : Math.round(v);
  };
  return round(row.width) + " × " + round(row.height);
}

export function exportDialog({screen, doc, selection, stage, base, feature, image, url, post, get, request,
                              downloadFile, signed, el, button, field, pick, hint, slider, notify, valid}) {
  const {rows, current} = variants(doc);
  const chosen = new Set(rows.filter(r => selection.has(r.asset?.assetId)).map(r => r.key));
  const enabled = new Set(types);
  const dialog = el("dialog", screen, undefined, "exporter");
  dialog.setAttribute("aria-labelledby", "export-heading");
  const head = el("div", dialog, undefined, "ex-head");
  const title = el("h2", head, "Export"); title.id = "export-heading";
  el("span", head, doc.title);
  const close = button(head, "×", () => dialog.close(), "icon");
  close.setAttribute("aria-label", "Close export");
  const scroll = el("div", dialog, undefined, "ex-scroll");
  const form = el("fieldset", scroll);
  const group = el("fieldset", form, undefined, "ex-options");
  el("legend", group, "Export scope", "ex-sr");
  let scope = current ? "current" : "all", format = "png", resolution = "original";
  let quality = 96, alpha = true, compression = "standard", pending, running, stopping = false;
  const radios = [];
  for (const [value, label, caption, path] of scopes) {
    const card = el("label", group);
    const input = el("input", card);
    input.type = "radio"; input.name = "export-scope"; input.value = value;
    input.setAttribute("aria-label", label);
    input.checked = value === scope;
    input.disabled = value === "current" && !current;
    radios.push(input);
    const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("aria-hidden", "true");
    const line = document.createElementNS(svg.namespaceURI, "path");
    line.setAttribute("d", path); svg.append(line); card.append(svg);
    const text = el("div", card);
    el("strong", text, label); el("small", text, caption);
    input.onchange = () => { scope = value; refresh(); };
  }
  const main = el("div", form, undefined, "ex-main");
  const left = el("div", main, undefined, "ex-left");
  const single = el("div", left, undefined, "ex-single");
  if (current) {
    const preview = el("canvas", single);
    const scale = Math.min(1, 600 / Math.max(current.width, current.height));
    preview.width = Math.max(1, Math.round(current.width * scale));
    preview.height = Math.max(1, Math.round(current.height * scale));
    preview.getContext("2d").drawImage(stage, 0, 0, preview.width, preview.height);
    preview.setAttribute("aria-label", "Current composition preview");
    el("strong", single, current.name);
    hint(single, dims(current) + " px · " + current.kind);
  }
  const batch = el("div", left, undefined, "ex-batch");
  const filters = el("div", batch, undefined, "ex-checks");
  for (const type of types) {
    field(filters, type, true, checked => {
      if (checked) enabled.add(type); else enabled.delete(type);
      refresh();
    }, {type:"checkbox"}).disabled = !rows.some(r => r.kind === type);
  }
  const actions = el("div", batch, undefined, "ex-actions");
  const selectionCount = el("strong", actions);
  function toggle(all) {
    for (const r of rows) if (enabled.has(r.kind)) {
      if (all) chosen.add(r.key); else chosen.delete(r.key);
    }
    refresh();
  }
  button(actions, "Select all", () => toggle(true));
  button(actions, "Clear", () => toggle(false));
  const gallery = el("div", batch, undefined, "ex-gallery");
  const tiles = rows.map(r => {
    const tile = el("label", gallery);
    const check = el("input", tile); check.type = "checkbox";
    check.setAttribute("aria-label", "Include " + r.name + " · " + r.kind);
    check.onchange = () => {
      if (check.checked) chosen.add(r.key); else chosen.delete(r.key);
      refresh();
    };
    const thumb = el("img", tile); thumb.alt = ""; thumb.loading = "lazy";
    const src = r.asset?.src || r.sheet?.layers.find(l => l.src)?.src;
    if (src) thumb.dataset.src = url(src, true); else thumb.hidden = true;
    const info = el("div", tile); el("strong", info, r.name);
    el("small", info, r.kind + " · " + dims(r));
    return {r, tile, check, thumb};
  });
  const settings = el("div", main, undefined, "ex-settings");
  const name = field(settings, "Filename", "", () => {}, {maxLength:100});
  let previousScope;
  const pair = el("div", settings, undefined, "ex-pair");
  pick(pair, "Format", format, [["png","PNG"],["jpeg","JPEG"],["webp","WebP"],["tiff","TIFF"]],
    v => { format = v; configure(); refresh(); });
  const compress = pick(pair, "Compression", "", [], v => { compression = v; refresh(); });
  const level = slider(settings, "Quality", quality, 1, 100, v => quality = v, true);
  const keep = field(settings, "Keep transparency", alpha, v => alpha = v, {type:"checkbox"});
  const white = hint(settings, "JPEG fills transparent areas with white.");
  pick(settings, "Resolution", resolution, [["original","Original resolution"],["4k","4K AI enhancement"],
    ["8k","8K AI enhancement"]], v => { resolution = v; refresh(); });
  const description = hint(settings, "");
  const portable = el("div", form, undefined, "ex-portable");
  el("strong", portable, "Signed editable project");
  hint(portable, "Includes images, layers, masks, metadata and saved editing state. Reopen with this account in Image Studio. Session undo history is excluded.");
  hint(portable, "The project archive supports up to 512 MiB of media. Terminating the rental removes workspace files.");
  const recent = el("details", scroll, undefined, "ex-recent"); recent.hidden = true;
  const recentTitle = el("summary", recent, "Recent exports");
  const files = el("div", recent);
  const footer = el("div", dialog, undefined, "ex-footer");
  const message = el("p", footer, "", "ex-message"); message.role = "status";
  const progress = el("progress", footer); progress.hidden = true;
  progress.setAttribute("aria-label", "Export progress");
  const controls = el("div", footer, undefined, "ex-controls");
  const summary = el("strong", controls);
  const secondary = button(controls, "Cancel", () => dialog.close());
  const go = button(controls, "Download image", run, "primary");
  const items = () => scope === "current" ? [current] : rows.filter(r =>
    enabled.has(r.kind) && (scope === "all" || chosen.has(r.key)));
  function configure() {
    const options = {
      png:[["standard","Standard"],["fast","Fast"],["small","Smallest"]],
      jpeg:[], webp:[["standard","Lossy"],["small","Lossless"]],
      tiff:[["raw","None · 8-bit"],["standard","Deflate · 8-bit"]]
    }[format];
    compress.replaceChildren(...options.map(([id,label]) => new Option(label, id)));
    compression = options[0]?.[0] || "standard";
    compress.parentElement.hidden = !options.length;
    keep.parentElement.hidden = format === "jpeg";
    white.hidden = format !== "jpeg";
  }
  function say(text, error = false) {
    message.textContent = text; message.classList.toggle("ex-error", error);
    message.hidden = !text;
  }
  function refresh() {
    pending = null;
    const editable = scope === "editable", multiple = scope === "selected" || scope === "all";
    main.hidden = editable; portable.hidden = !editable; batch.hidden = !multiple; single.hidden = multiple;
    if (previousScope !== scope) {
      name.value = ((multiple ? doc.title : current?.name) || doc.title).replace(/\.(png|jpe?g|tiff?|webp)$/i,"").slice(0,100);
      previousScope = scope;
    }
    const selected = items();
    if (multiple) {
      for (const {r, tile, check, thumb} of tiles) {
        tile.hidden = !enabled.has(r.kind);
        check.checked = scope === "all" || chosen.has(r.key);
        check.disabled = scope === "all";
        if (!tile.hidden && thumb.dataset.src && !thumb.hasAttribute("src")) thumb.src = thumb.dataset.src;
      }
    }
    selectionCount.textContent = count(selected.length);
    actions.querySelectorAll("button").forEach(b => b.hidden = scope === "all");
    level.parentElement.hidden = format !== "jpeg" && !(format === "webp" && compression === "standard");
    const ai = resolution !== "original";
    description.textContent = ai ? "Resolve · Preserve original. Matching masters are reused. New AI processing consumes rental time." :
      "Flattened at source size. Visible layers are merged. Originals stay intact.";
    summary.textContent = editable ? count(doc.assets.length) + " · Editable" :
      count(selected.length) + " · " + (multiple ? "ZIP" : format === "webp" ? "WebP" : format.toUpperCase());
    const errors = [], sizes = new Set();
    if (editable) {
      if (!feature("portable")) errors.push("Signed project transfer is unavailable on this rental.");
    } else {
      if (!selected.length) errors.push("Choose at least one image.");
      for (const r of selected) {
        try { sizes.add(target(r, resolution)); }
        catch (e) { errors.push(r.name + " (" + dims(r) + ") — " + e.message); }
      }
      if (!errors.length && sizes.size === 1) summary.textContent += " · " + [...sizes][0] + " px";
    }
    go.textContent = editable ? "Download project" : ai ? "Review enhancement" : multiple ? "Download ZIP" : "Download image";
    go.disabled = !!errors.length;
    say(errors.join("\n"), true);
  }
  function showFiles(list) {
    files.replaceChildren(); recent.hidden = !list.length;
    recentTitle.textContent = "Recent exports (" + list.length + ")";
    for (const file of list) {
      const row = el("div", files);
      el("span", row, file.filename);
      button(row, "Download again", () => downloadFile(file.filename)).title = file.filename;
    }
  }
  function lock(value) {
    form.disabled = value;
    go.hidden = value;
    secondary.textContent = value ? "Cancel export" : "Cancel";
    progress.hidden = !value;
    if (value) progress.removeAttribute("value");
    secondary.onclick = value ? cancel : () => dialog.close();
    if (value) secondary.focus();
  }
  function cancel() {
    stopping = true;
    say("Cancelling…");
    if (running) post("exports/cancel", {project:doc.id, id:running}).catch(() =>
      say("Cancellation not confirmed. Check the export status and retry.", true));
  }
  function check() {
    if (stopping || !dialog.open) throw Error("Export cancelled.");
    if (!valid()) throw Error("The project changed. Close Export and review the new selection.");
  }
  async function prepare(list) {
    const selectors = [];
    for (const [index, row] of list.entries()) {
      check();
      if (!row.sheet) { selectors.push(row.index); continue; }
      say("Rendering " + (index + 1) + " of " + list.length + " · " + row.name);
      const canvas = await render(row.sheet, image, {stale:() => stopping || !dialog.open});
      check();
      const png = await blob(canvas); canvas.width = canvas.height = 1;
      const token = uid(), size = 4 * 1024 ** 2;
      for (let offset = 0; offset < png.size; offset += size) {
        check();
        const route = ["render", doc.id, doc.version, row.view, token, offset, offset + size >= png.size ? "end" : "more"];
        await request("/api/creator/image/" + route.join("/"), {method:"POST",
          headers:{"Content-Type":"application/octet-stream"}, body:png.slice(offset, offset + size)});
      }
      selectors.push({render:token, view:row.view});
    }
    check();
    const plan = await post("exports/plan", {project:doc.id, version:doc.version, batch:scope !== "current",
      name:name.value.trim(), items:selectors, format, quality, compression, alpha, resolution});
    if (plan.problems) throw Error(plan.problems.join("\n"));
    return plan;
  }
  async function review(plan) {
    const response = await fetch(base + "/creator-budget?seconds=" + plan.seconds, {cache:"no-store", credentials:"same-origin"});
    if (!response.ok) throw Error("Rental credit unavailable. Retry or choose Original resolution.");
    const budget = await response.json();
    if (!Number.isFinite(budget.estimated_remaining_seconds) || budget.estimated_remaining_seconds < plan.seconds ||
        !Number.isFinite(budget.estimated_cost_usd) || !(budget.estimated_cost_usd > 0) ||
        !(budget.available_credit_usd >= budget.estimated_cost_usd))
      throw Error("Insufficient rental credit for this estimate. Choose fewer images or Original resolution.");
    check();
    pending = plan;
    say("Resolve will create " + plan.new + " new " + (plan.new === 1 ? "master" : "masters") + ". " +
      (plan.count - plan.new) + " already at size or reused. Allow " + plan.seconds / 60 +
      " min of rental time ($" + budget.estimated_cost_usd.toFixed(4) + " at the current rate). Actual time varies.");
    go.hidden = false; progress.hidden = true;
    go.textContent = "Start enhancement";
    secondary.textContent = "Back"; secondary.onclick = () => { lock(false); refresh(); go.focus(); };
    go.focus();
  }
  async function follow(id) {
    running = id;
    let failures = 0;
    while (dialog.open) {
      let state;
      try { state = await get("exports/" + doc.id); failures = 0; }
      catch (e) { if (++failures > 3) throw e; await wait(1000); continue; }
      if (!dialog.open) return;
      const job = state.current;
      const file = state.files.find(f => f.id === id);
      if (file) {
        showFiles(state.files);
        if (stopping) throw Error("Download cancelled. Packaging had finished. The file is in Recent exports.");
        downloadFile(file.filename);
        notify("Export ready · " + file.filename);
        dialog.close(); return;
      }
      if (job?.id !== id) throw Error("Check Recent exports before retrying.");
      if (job.state === "failed") throw Error(job.error);
      if (job.state === "cancelled") throw Error("Export cancelled. Completed masters are available for retry.");
      const ai = job.state === "processing";
      const total = ai ? job.new : job.count;
      if (total) { progress.max = total; progress.value = job.done + (job.inference || 0) / 100; }
      if (!stopping) say((ai ? "Enhancing" : "Packaging") + " · " + job.done + " of " + total +
        (job.inference ? " · " + job.inference + "%" : "") + " · You can close this dialog and return later.");
      await wait(ai ? 1100 : 450);
    }
  }
  function failed(e) {
    running = pending = null;
    lock(false); refresh();
    say(e.message || "Export interrupted. Check recent exports and retry.", true);
    go.textContent = "Retry export"; go.focus();
  }
  async function run() {
    stopping = false; lock(true);
    try {
      say("Checking project and storage…");
      check();
      if (scope === "editable") {
        say("Packaging signed project…");
        const filename = await signed();
        if (dialog.open && !stopping) { downloadFile(filename); dialog.close(); }
        else if (dialog.open) throw Error("Download cancelled. The signed file is available in Recent exports.");
        return;
      }
      const approved = pending;
      const plan = approved || await prepare(items());
      check();
      if (plan.new && !approved) return await review(plan);
      pending = null;
      await post("exports/start", {project:doc.id, id:plan.id, seconds:plan.seconds});
      running = plan.id;
      if (stopping) cancel();
      await follow(plan.id);
    } catch (e) { if (dialog.open) failed(e); }
  }
  configure(); refresh();
  dialog.onclose = () => dialog.remove();
  dialog.showModal();
  radios.find(r => r.checked).focus();
  get("exports/" + doc.id).then(state => {
    if (!dialog.open || form.disabled) return;
    showFiles(state.files);
    if (["processing","packaging"].includes(state.current?.state)) {
      lock(true); return follow(state.current.id);
    }
    if (state.current?.state === "failed") say(state.current.error, true);
  }).catch(e => { if (dialog.open) failed(e); });
}
