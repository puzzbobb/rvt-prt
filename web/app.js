// The page: files dropped, sheets chosen, the print run in worker.js and its file downloaded.
const $ = (id) => document.getElementById(id);

const state = {
  models: new Map(), // name -> File (.rvt)
  fonts: new Map(), // name -> File
  analysis: [], // bridge.analyze()'s entries
  host: null,
  hostChosen: false, // picked by the user, not by chooseHost
  selected: new Set(),
  ready: false,
  busy: false,
  download: null, // object URL of the last result
  fontCheck: [], // bridge.fonts() of the host: [{family, source, substitute}]
  afterFonts: null, // the status shown once the fonts are checked
  computerGranted: false, // the page may read this computer's fonts without asking
  shown: [], // the sheet table's columns shown (keys), kept in localStorage
  sort: null, // {key, dir: 1 or -1} of the column the rows are sorted by, or null: the model's order
  triedComputer: new Set(), // families looked for among this computer's fonts
  notOnComputer: [], // of those, the ones it does not have
};

// Chrome and Edge let a page read the installed fonts' files (Local Font Access), once allowed
const COMPUTER_FONTS = "queryLocalFonts" in window;

let worker;
let timer;

function startWorker() {
  const w = new Worker("worker.js", { type: "module" });
  worker = w;
  // a stopped worker's messages already on their way are dropped: they belong to the print stopped
  w.onmessage = (event) => w === worker && onMessage(event.data);
  w.onerror = (event) => w === worker && fail(event.message || "The worker could not start.");
  state.ready = false;
  work("Starting…");
  worker.postMessage({ type: "init" });
}

function onMessage(msg) {
  switch (msg.type) {
    case "status":
      work(msg.text);
      break;
    case "step":
      if (state.busy) state.step = msg.text;
      break;
    case "log":
      log(msg.line);
      break;
    case "ready":
      state.ready = true;
      $("version").textContent = `rvt-prt ${msg.version}`;
      if (state.models.size) sendFiles();
      else done("Ready. Drop a model to begin.");
      break;
    case "models": {
      state.analysis = msg.models;
      chooseHost();
      const text = (state.stopped ? "Stopped. " : "") + (state.analysis.length ? "Choose the sheets to print." : "Drop a .rvt file to begin.");
      render();
      if (state.host) checkFonts(text);
      else done(text);
      break;
    }
    case "fonts":
      if (msg.host === state.host) {
        state.fontCheck = msg.fonts;
        renderFonts();
      }
      done(state.afterFonts ?? "Choose the sheets to print.");
      if (msg.host === state.host && state.computerGranted) useComputerFonts(false);
      break;
    case "result":
      showResult(msg);
      break;
    case "error":
      log(msg.detail);
      fail(msg.text);
      break;
  }
}

// --- progress ---------------------------------------------------------------------------------

function work(text) {
  state.busy = true;
  const started = performance.now();
  clearInterval(timer);
  state.step = "";
  const show = () => {
    const s = Math.round((performance.now() - started) / 1000);
    // after Stop the page starts Python afresh and reads the models again: said, lest it look
    // like the print going on
    $("status").textContent = (state.stopped ? "Stopped. Starting again: " : "") + text + (state.step ? ` ${state.step}` : "") + (s >= 2 ? ` · ${s} s` : "");
  };
  show();
  timer = setInterval(show, 1000);
  $("status").classList.remove("error");
  updateButtons();
}

function done(text) {
  state.busy = false;
  state.printing = false; // printed, failed or stopped
  state.stopped = false; // started again
  $("sheet-progress").hidden = true;
  clearInterval(timer);
  $("status").textContent = text;
  $("status").classList.remove("error");
  updateButtons();
}

function fail(text) {
  done(text);
  $("status").classList.add("error");
}

function log(line) {
  const pre = $("log");
  pre.textContent += line + "\n";
  pre.scrollTop = pre.scrollHeight;
  const step = line.match(/^\[\s*[\d.]+ s(?:\s+[\d.]+ GB)?\]\s+(.*)$/);
  if (step && state.busy) state.step = step[1].replace(/ \(once per file.*\)$/, "");
  // render/pool.py's progress, a line per stage and per sheet drawn; a print too large for the
  // tab's memory draws its sheets in groups, each counted from 1, so sheets are counted here
  if (step && state.printing) {
    if (/^drawing \d+ sheet\(s\)/.test(step[1])) state.sheets.drawing = true;
    else if (/^sheet .+ drawn \(\d+\/\d+\)$/.test(step[1])) state.sheets.done++;
    sheetProgress();
  }
}

// The bar above Details while printing: empty while the model is read, then "Sheet X of N".
function sheetProgress() {
  const { total, done, drawing } = state.sheets;
  const bar = $("sheet-bar");
  $("sheet-progress").hidden = !state.printing;
  if (!drawing) {
    bar.removeAttribute("value"); // indeterminate: what is left to read is not known
    $("sheet-label").textContent = `Preparing ${plural(total, "sheet")}`;
    return;
  }
  bar.max = total;
  bar.value = Math.min(done, total);
  $("sheet-label").textContent = done < total ? `Sheet ${done + 1} of ${total}` : `${plural(total, "sheet")} drawn`;
}

// --- files ------------------------------------------------------------------------------------

function addFiles(list) {
  let models = 0;
  for (const file of list) {
    const ext = file.name.toLowerCase().split(".").pop();
    if (ext === "rvt") {
      state.models.set(file.name, file);
      models++;
    } else if (["ttf", "otf", "ttc"].includes(ext)) {
      state.fonts.set(file.name, file);
    }
  }
  if (!models && !state.fonts.size) {
    fail("Drop .rvt files (and, if you like, .ttf or .otf fonts).");
    return;
  }
  if (state.ready) sendFiles();
}

function sendFiles() {
  work("Reading the models…");
  worker.postMessage({ type: "files", models: [...state.models.values()], fonts: [...state.fonts.values()] });
}

function chooseHost() {
  // the model that links the most of the others dropped (discipline models often link each other,
  // so "linked by none" would not tell), then the one with the most sheets
  const dropped = new Set(state.analysis.map((m) => m.name));
  const linksDropped = (m) => m.links.filter((l) => dropped.has(l.file)).length;
  const printable = state.analysis
    .filter((m) => m.sheets.length)
    .sort((a, b) => linksDropped(b) - linksDropped(a) || b.sheets.length - a.sheets.length);
  const keep = state.hostChosen ? printable.find((m) => m.name === state.host) : null;
  const host = keep ?? printable[0];
  if (host?.name !== state.host) {
    state.host = host?.name ?? null;
    state.selected = new Set(host ? host.sheets.map((s) => s.number) : []);
  }
}

// --- view -------------------------------------------------------------------------------------

function render() {
  const list = $("model-list");
  list.replaceChildren();
  const printable = state.analysis.filter((m) => m.sheets.length);
  for (const m of state.analysis) {
    const li = document.createElement("li");
    if (m.error) {
      li.innerHTML = `<span class="error"></span>`;
      li.firstChild.textContent = `${m.name}: ${m.error}`;
    } else if (m.sheets.length && printable.length > 1) {
      const label = document.createElement("label");
      const radio = Object.assign(document.createElement("input"), { type: "radio", name: "host", checked: m.name === state.host });
      radio.onchange = () => {
        state.host = m.name;
        state.hostChosen = true;
        state.selected = new Set(m.sheets.map((s) => s.number));
        render();
        checkFonts("Choose the sheets to print.");
      };
      label.append(radio, ` ${m.name} `, muted(`${plural(m.sheets.length, "sheet")}`));
      li.append(label);
    } else {
      li.append(`${m.name} `, muted(m.sheets.length ? plural(m.sheets.length, "sheet") : linkedNote(m.name)));
    }
    list.append(li);
  }
  $("models").hidden = !state.analysis.length;

  const host = state.analysis.find((m) => m.name === state.host);
  const warnings = $("warnings");
  warnings.replaceChildren();
  for (const l of host?.links.filter((l) => !l.found) ?? []) {
    const li = document.createElement("li");
    li.textContent = `Linked model ${l.file} is missing: its elements are left out of the sheets. Drop it here too.`;
    warnings.append(li);
  }
  if (state.analysis.length && !printable.length) {
    const li = document.createElement("li");
    li.textContent = "None of these models has sheets.";
    warnings.append(li);
  }

  $("sheets").hidden = !host;
  renderSheets(host);
}

// The sheet table's columns: the number, name and size, each sheet parameter the model has
// (RevitModel.sheet_parameters: Current Revision, Sheet Issue Date, Drawn By, project ones, ...)
// and every revision a sheet lists. Which are shown, and the order rows are sorted in, are kept
// in this browser.
const SHOWN_KEY = "rvt-prt.columns";
const DEFAULT_SHOWN = ["Number", "Name", "Current Revision", "Current Revision Date", "Size"];
const collator = new Intl.Collator(undefined, { numeric: true, sensitivity: "base" });

function columnsOf(host) {
  const cols = [
    { key: "Number", text: (s) => s.number },
    { key: "Name", text: (s) => s.name },
  ];
  const names = [];
  for (const s of host.sheets) for (const n of Object.keys(s.params ?? {})) if (!names.includes(n)) names.push(n);
  for (const n of names) cols.push({ key: n, text: (s) => s.params?.[n] ?? "" });
  cols.push({
    key: "Revisions",
    text: (s) => (s.revisions ?? []).map(([num, date]) => [num, date].filter(Boolean).join(" ")).join(", "),
    title: (s) => (s.revisions ?? []).map(([num, date, what]) => [num, date, what].filter(Boolean).join("  ")).join("\n"),
  });
  cols.push({ key: "Size", text: (s) => `${fmt(s.width_in)} × ${fmt(s.height_in)} in`, order: (s) => s.width_in * s.height_in, quiet: true });
  for (const c of cols) c.dates = c.order ? null : dateOrder(host.sheets.map(c.text));
  return cols;
}

// Whether a column's values are all dates ("12/07/22", "20/10/2020"): null if not, else the
// order their parts are in, day first where a first part is over 12, else month first.
function dateOrder(values) {
  const parts = values.filter(Boolean).map((v) => v.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})$/));
  if (!parts.length || parts.some((m) => !m)) return null;
  return parts.some((m) => +m[1] > 12) ? "dmy" : "mdy";
}

function sortValue(col, s) {
  if (col.order) return col.order(s);
  const v = col.text(s);
  if (!col.dates || !v) return v;
  const [, a, b, y] = v.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2}|\d{4})$/);
  const [d, m] = col.dates === "dmy" ? [a, b] : [b, a];
  return (y.length === 2 ? 2000 + +y : +y) * 10000 + +m * 100 + +d;
}

function shownKeys(cols) {
  let keys;
  try { keys = JSON.parse(localStorage.getItem(SHOWN_KEY)); } catch { keys = null; }
  const have = new Set(cols.map((c) => c.key));
  keys = (Array.isArray(keys) ? keys : DEFAULT_SHOWN).filter((k) => have.has(k));
  return keys.length ? keys : DEFAULT_SHOWN.filter((k) => have.has(k));
}

function setShown(keys) {
  try { localStorage.setItem(SHOWN_KEY, JSON.stringify(keys)); } catch { /* private browsing: kept for this page only */ }
  state.shown = keys;
}

// The host's sheets the filter keeps (matched against the shown columns), in the sort's order.
function shownSheets(host, cols) {
  const shown = cols.filter((c) => state.shown.includes(c.key));
  const filter = $("filter").value.trim().toLowerCase();
  let sheets = host.sheets.filter((s) => !filter || shown.some((c) => c.text(s).toLowerCase().includes(filter)));
  const col = cols.find((c) => c.key === state.sort?.key);
  if (col) {
    const dir = state.sort.dir;
    sheets = [...sheets].sort((p, q) => {
      const a = sortValue(col, p), b = sortValue(col, q);
      if (a === "" || b === "") return (a === "") - (b === "");  // blanks last, either way
      return dir * (typeof a === "number" && typeof b === "number" ? a - b : collator.compare(String(a), String(b)));
    });
  }
  return sheets;
}

function renderColumnMenu(cols) {
  const list = $("column-list");
  list.replaceChildren();
  for (const c of cols) {
    const box = Object.assign(document.createElement("input"), { type: "checkbox", checked: state.shown.includes(c.key) });
    box.onchange = () => {
      // kept in the table's order, not the order they were ticked in
      const keys = cols.map((x) => x.key).filter((k) => (k === c.key ? box.checked : state.shown.includes(k)));
      setShown(keys.length ? keys : [c.key]);
      renderSheets(state.analysis.find((m) => m.name === state.host));
    };
    const label = document.createElement("label");
    label.className = "check";
    label.append(box, c.key);
    list.append(label);
  }
}

function renderSheets(host) {
  const rows = $("sheet-rows");
  const head = $("sheet-head");
  rows.replaceChildren();
  head.replaceChildren();
  if (!host) return;
  const cols = columnsOf(host);
  state.shown = shownKeys(cols);
  renderColumnMenu(cols);
  const shown = cols.filter((c) => state.shown.includes(c.key));
  const tr = document.createElement("tr");
  tr.append(document.createElement("th"));
  for (const c of shown) {
    const th = document.createElement("th");
    const sorted = state.sort?.key === c.key;
    th.setAttribute("aria-sort", sorted ? (state.sort.dir > 0 ? "ascending" : "descending") : "none");
    const button = Object.assign(document.createElement("button"), { type: "button", className: "sort" });
    button.append(c.key, Object.assign(document.createElement("span"), { className: "arrow", textContent: sorted ? (state.sort.dir > 0 ? "▲" : "▼") : "" }));
    button.title = sorted && state.sort.dir < 0 ? "Back to the model's order" : `Sort by ${c.key}`;
    // ascending, descending, then the model's own order again
    button.onclick = () => {
      state.sort = !sorted ? { key: c.key, dir: 1 } : state.sort.dir > 0 ? { key: c.key, dir: -1 } : null;
      renderSheets(host);
    };
    th.append(button);
    tr.append(th);
  }
  head.append(tr);
  for (const s of shownSheets(host, cols)) {
    const tr = document.createElement("tr");
    const box = Object.assign(document.createElement("input"), { type: "checkbox", checked: state.selected.has(s.number) });
    box.setAttribute("aria-label", `Print ${s.number}`);
    box.onclick = (e) => e.stopPropagation();
    box.onchange = () => {
      box.checked ? state.selected.add(s.number) : state.selected.delete(s.number);
      updateButtons();
    };
    tr.onclick = () => box.click();
    const td = document.createElement("td");
    td.append(box);
    tr.append(td);
    for (const c of shown) {
      const td = document.createElement("td");
      td.textContent = c.text(s);
      if (c.title) td.title = c.title(s);
      if (c.quiet) td.className = "quiet-cell";
      tr.append(td);
    }
    rows.append(tr);
  }
  updateButtons();
}

// --- fonts ------------------------------------------------------------------------------------

function checkFonts(then) {
  state.afterFonts = then;
  state.fontCheck = [];
  renderFonts();
  work("Checking the model's fonts…");
  worker.postMessage({ type: "fonts", host: state.host });
}

const SOURCES = { computer: "from this computer", dropped: "dropped here", page: "served with this page" };

// The host's fonts, each found (and where from) or missing (and what is drawn instead).
function renderFonts() {
  const check = state.fontCheck;
  const missing = check.filter((f) => !f.source);
  $("fonts").hidden = !check.length;
  $("font-count").textContent = check.length ? `${check.length - missing.length} of ${check.length} found` : "";
  const list = $("font-list");
  list.replaceChildren();
  for (const f of check) {
    const li = document.createElement("li");
    li.className = f.source ? "found" : "missing";
    const mark = Object.assign(document.createElement("span"), { className: "mark", textContent: f.source ? "Found" : "Missing" });
    const why = f.source
      ? muted(SOURCES[f.source] ?? f.source)
      : Object.assign(document.createElement("span"), { className: "why", textContent: `drawn in ${f.substitute}, so its widths and line breaks can differ from Revit's` });
    li.append(mark, `${f.family} `, why);
    list.append(li);
  }
  $("computer-fonts").hidden = !(COMPUTER_FONTS && missing.some((f) => !state.triedComputer.has(f.family.toLowerCase())));
  const absent = state.notOnComputer.filter((family) => missing.some((f) => f.family === family));
  $("font-note").textContent = !missing.length
    ? ""
    : absent.length
      ? `Not installed on this computer: ${absent.join(", ")}. Drop their font files (.ttf, .otf) here.`
      : COMPUTER_FONTS
        ? "Read the missing fonts from this computer's installed fonts, or drop their files (.ttf, .otf) here."
        : "Drop the missing fonts' files (.ttf, .otf) here. In Chrome or Edge, this page can also read them from this computer's installed fonts.";
}

// Read the host's missing families from this computer's installed fonts (asking leave the first
// time) and hand their files to the worker, which checks the fonts again. `asked`: from the button.
async function useComputerFonts(asked) {
  const missing = state.fontCheck.filter((f) => !f.source && !state.triedComputer.has(f.family.toLowerCase()));
  if (!COMPUTER_FONTS || !missing.length) return;
  let faces;
  try {
    faces = await window.queryLocalFonts();
  } catch (err) {
    if (asked) $("font-note").textContent = `This computer's fonts could not be read: ${err.message || err}.`;
    return;
  }
  state.computerGranted = true;
  const want = new Set(missing.map((f) => f.family.toLowerCase()));
  for (const family of want) state.triedComputer.add(family);
  // a face of the family (its bold, its italic) by family name; a family named with its weight
  // (Myriad Set Medium) by the face's full name
  const chosen = faces.filter((f) => want.has(f.family.toLowerCase()) || want.has(f.fullName.toLowerCase()));
  const found = new Set(chosen.flatMap((f) => [f.family.toLowerCase(), f.fullName.toLowerCase()]));
  state.notOnComputer = [...state.notOnComputer, ...missing.map((f) => f.family).filter((family) => !found.has(family.toLowerCase()))];
  if (!chosen.length) {
    renderFonts();
    return;
  }
  const files = await Promise.all(chosen.map(async (face) => {
    const blob = await face.blob();
    const tag = String.fromCharCode(...new Uint8Array(await blob.slice(0, 4).arrayBuffer()));
    const ext = tag === "ttcf" ? "ttc" : tag === "OTTO" ? "otf" : "ttf";
    return new File([blob], `${face.postscriptName}.${ext}`);
  }));
  state.afterFonts = $("status").textContent;
  work("Loading this computer's fonts…");
  worker.postMessage({ type: "computerFonts", files, host: state.host });
}

function visibleNumbers() {
  const host = state.analysis.find((m) => m.name === state.host);
  return host ? shownSheets(host, columnsOf(host)).map((s) => s.number) : [];
}

function updateButtons() {
  const host = state.analysis.find((m) => m.name === state.host);
  const chosen = host ? host.sheets.filter((s) => state.selected.has(s.number)).length : 0;
  $("sheet-count").textContent = host ? `${chosen} of ${host.sheets.length} chosen` : "";
  $("print").disabled = !state.ready || state.busy || !chosen;
  $("print").textContent = chosen ? `Print ${plural(chosen, "sheet")}` : "Print";
  $("stop").hidden = !(state.busy && state.printing);
}

function showResult({ name, data, seconds }) {
  state.printing = false;
  if (state.download) URL.revokeObjectURL(state.download);
  const type = name.endsWith(".pdf") ? "application/pdf" : name.endsWith(".zip") ? "application/zip" : "application/vnd.ms-xpsdocument";
  state.download = URL.createObjectURL(new Blob([data], { type }));
  const a = Object.assign(document.createElement("a"), { href: state.download, download: name, textContent: `Download ${name}` });
  $("result").replaceChildren(a, ` (${(data.byteLength / 1e6).toFixed(1)} MB)`);
  $("result").hidden = false;
  done(`Printed in ${seconds.toFixed(1)} s.`);
  a.click();
}

const muted = (text) => Object.assign(document.createElement("span"), { className: "muted", textContent: text });
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;
const fmt = (x) => (Math.round(x * 100) / 100).toString();

function linkedNote(name) {
  const by = state.analysis.filter((m) => m.links.some((l) => l.file === name)).map((m) => m.name);
  return by.length ? `linked from ${by.join(", ")}` : "no sheets";
}

// --- events -----------------------------------------------------------------------------------

const drop = $("drop");
for (const name of ["dragenter", "dragover"]) {
  drop.addEventListener(name, (e) => {
    e.preventDefault();
    drop.classList.add("over");
  });
}
for (const name of ["dragleave", "drop"]) drop.addEventListener(name, () => drop.classList.remove("over"));
drop.addEventListener("drop", (e) => {
  e.preventDefault();
  addFiles(e.dataTransfer.files);
});
// a file dropped beside the zone opens in the tab otherwise, leaving the page
window.addEventListener("dragover", (e) => e.preventDefault());
window.addEventListener("drop", (e) => {
  e.preventDefault();
  addFiles(e.dataTransfer.files);
});
$("pick").addEventListener("change", (e) => {
  addFiles(e.target.files);
  e.target.value = "";
});

$("filter").addEventListener("input", () => renderSheets(state.analysis.find((m) => m.name === state.host)));
$("all").onclick = () => {
  for (const n of visibleNumbers()) state.selected.add(n);
  renderSheets(state.analysis.find((m) => m.name === state.host));
};
$("none").onclick = () => {
  for (const n of visibleNumbers()) state.selected.delete(n);
  renderSheets(state.analysis.find((m) => m.name === state.host));
};

$("columns-reset").onclick = () => {
  try { localStorage.removeItem(SHOWN_KEY); } catch { /* nothing kept */ }
  state.sort = null;
  renderSheets(state.analysis.find((m) => m.name === state.host));
};
// the column menu closes on a click outside it, or Escape
document.addEventListener("click", (e) => { if (!$("columns").contains(e.target)) $("columns").open = false; });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") $("columns").open = false; });

$("print").onclick = () => {
  const host = state.analysis.find((m) => m.name === state.host);
  const sheets = host.sheets.filter((s) => state.selected.has(s.number)).map((s) => s.number);
  $("result").hidden = true;
  $("log").textContent = "";
  state.printing = true;
  state.sheets = { total: sheets.length, done: 0, drawing: false };
  sheetProgress();
  work(`Printing ${plural(sheets.length, "sheet")} of ${host.name}…`);
  worker.postMessage({ type: "print", host: host.name, sheets, format: $("format").value, settings: printSettings() });
};

// The print settings: rvt_prt.settings.PrintSettings by name, as `rvt-prt print --save-settings`
// writes them, so a file saved here or there loads in either. Kept in this browser with the format.
const OPTIONS_KEY = "rvt-prt.print";
const SETTINGS_FILE = "rvt-prt print settings";
const BOXES = ["hide_unreferenced_tags", "halftone_thin_lines", "links_blue", "clean_lines", "thin_lines", "layers", "raster"];
const CHOICES = ["raster_quality", "colour", "orientation"];
const TEXTS = ["file_name", "date_format", "invalid_char"];
const NAMED_PAPERS = () => [...$("s-paper").options].map((o) => o.value).filter((v) => v && v !== "custom");
const checkedValue = (name) => document.querySelector(`input[name=${name}]:checked`).value;

function printSettings() {
  const out = {};
  for (const k of BOXES) out[k] = $(`s-${k}`).checked;
  for (const k of CHOICES) out[k] = $(`s-${k}`).value || null;
  out.colour = out.colour || "colour";
  for (const k of TEXTS) out[k] = $(`s-${k}`).value.trim() || null;
  const invalid = $("s-invalid_char").value; // "" leaves the characters out
  out.invalid_char = invalid === "_" ? null : invalid; // "_" is the default: names as without it
  const paper = $("s-paper").value;
  out.paper = paper === "custom" ? $("paper-custom").value.trim() || null : paper || null;
  out.zoom = checkedValue("zoom") === "fit" ? null : String($("zoom-percent").value || 100);
  out.placement = checkedValue("placement") === "center" ? null : `${$("offset-x").value || 0}mm,${$("offset-y").value || 0}mm`;
  return out;
}

function showSettings(set) {
  for (const k of BOXES) $(`s-${k}`).checked = Boolean(set[k]);
  for (const k of CHOICES) $(`s-${k}`).value = set[k] || (k === "colour" ? "colour" : "");
  for (const k of TEXTS) $(`s-${k}`).value = set[k] ?? (k === "invalid_char" ? "_" : "");
  const paper = set.paper || "";
  const named = NAMED_PAPERS().find((n) => n.toLowerCase() === paper.toLowerCase());
  $("s-paper").value = !paper ? "" : named || "custom";
  $("paper-custom").value = paper && !named ? paper : "";
  const zoom = set.zoom && set.zoom !== "fit" ? set.zoom : null;
  document.querySelector(`input[name=zoom][value=${zoom ? "percent" : "fit"}]`).checked = true;
  if (zoom) $("zoom-percent").value = parseFloat(zoom);
  const at = set.placement && !/^cent(er|re)$/i.test(set.placement) ? set.placement.split(",") : null;
  document.querySelector(`input[name=placement][value=${at ? "offset" : "center"}]`).checked = true;
  // a saved offset in mm (as this page writes it), or as a number of mm
  if (at) [$("offset-x").value, $("offset-y").value] = at.map((v) => parseFloat(v) || 0);
  settingsShown();
}

function settingsShown() {
  const format = $("format").value;
  $("s-raster").disabled = format === "dwfx"; // a PDF's; DWFx stays lines
  // PDF layers; DWFx groups lines by element already, and an image has none
  $("s-layers").disabled = format === "dwfx" || $("s-raster").checked;
  $("paper-custom-field").hidden = $("s-paper").value !== "custom";
}

function keepSettings() {
  try {
    localStorage.setItem(OPTIONS_KEY, JSON.stringify({ format: $("format").value, settings: printSettings() }));
  } catch { /* private browsing */ }
  settingsShown();
}

try {
  const kept = JSON.parse(localStorage.getItem(OPTIONS_KEY) || "{}");
  if ([...$("format").options].some((o) => o.value === kept.format)) $("format").value = kept.format;
  // kept before the settings were one: {clean, colour, layers, name}
  showSettings(kept.settings || { clean_lines: kept.clean, colour: kept.colour, layers: kept.layers, file_name: kept.name });
} catch { showSettings({}); }
for (const el of document.querySelectorAll("#settings input, #settings select, #format")) {
  if (el.id !== "settings-file") el.addEventListener("change", keepSettings);
}
$("settings-toggle").onclick = () => {
  const open = $("settings").hidden;
  $("settings").hidden = !open;
  $("settings-toggle").setAttribute("aria-expanded", String(open));
};
$("settings-reset").onclick = () => { showSettings({}); keepSettings(); };
$("settings-save").onclick = () => {
  const data = JSON.stringify({ [SETTINGS_FILE]: 1, ...printSettings() }, null, 2) + "\n";
  const url = URL.createObjectURL(new Blob([data], { type: "application/json" }));
  Object.assign(document.createElement("a"), { href: url, download: "print-settings.json" }).click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
};
$("settings-load").onclick = () => $("settings-file").click();
$("settings-file").onchange = async () => {
  const file = $("settings-file").files[0];
  $("settings-file").value = "";
  if (!file) return;
  try {
    const data = JSON.parse(await file.text());
    if (!(SETTINGS_FILE in data)) throw new Error("not a settings file of rvt-prt's");
    showSettings(data);
    keepSettings();
    log(`Loaded the print settings in ${file.name}.`);
  } catch (e) {
    log(`Could not load ${file.name}: ${e.message}`);
  }
};

$("stop").onclick = () => {
  // Python cannot be interrupted mid-call: the worker is ended and started afresh (its caches go)
  worker.terminate();
  state.printing = false;
  state.stopped = true;
  $("sheet-progress").hidden = true;
  $("log").textContent = "";
  log("Stopped.");
  $("computer-fonts").onclick = () => useComputerFonts(true);

if (COMPUTER_FONTS) {
  // allowed before: the missing fonts are read from this computer without a click
  navigator.permissions?.query({ name: "local-fonts" })
    .then((status) => { state.computerGranted = status.state === "granted"; })
    .catch(() => {});
}

startWorker();
};

$("computer-fonts").onclick = () => useComputerFonts(true);

if (COMPUTER_FONTS) {
  // allowed before: the missing fonts are read from this computer without a click
  navigator.permissions?.query({ name: "local-fonts" })
    .then((status) => { state.computerGranted = status.state === "granted"; })
    .catch(() => {});
}

startWorker();
