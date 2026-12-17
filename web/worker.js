// Runs rvt-prt in Pyodide, off the page's thread. Messages in: init, files, fonts, computerFonts,
// print; out: status, step, log, ready, models, fonts, result, error. The dropped files never leave this computer.
const here = (path) => new URL(path, self.location).href;
const post = (type, data = {}, transfer = []) => self.postMessage({ type, ...data }, transfer);
// the wheels keep their names from one build of the site to the next (rvt_prt-0.2.0-...): asked
// for afresh each time, a page loaded after a deploy gets the new ones, not a cached copy of the
// old (an unchanged file costs a 304, not a download)
const FRESH = { cache: "no-cache" };

let py, bridge;

const MB = 1e6;
const mb = (bytes) => (bytes / MB).toFixed(bytes < 10 * MB ? 1 : 0) + " MB";
const rate = (bytes, ms) => (ms > 0 ? ` at ${(bytes / MB / (ms / 1000)).toFixed(1)} MB/s` : "");

// Fetch urls whole, posting how much has come and how fast: [Uint8Array] in their order.
async function download(urls) {
  const responses = await Promise.all(urls.map((url) => fetch(url, FRESH)));
  for (const r of responses) if (!r.ok) throw new Error(`${r.url}: ${r.status} ${r.statusText}`);
  const total = responses.reduce((sum, r) => sum + Number(r.headers.get("content-length") ?? 0), 0);
  const started = performance.now();
  let got = 0;
  let shown = 0;
  const show = () => post("step", { text: `${mb(got)}${total ? ` of ${mb(total)}` : ""}${rate(got, performance.now() - started)}` });
  return Promise.all(responses.map(async (r) => {
    const parts = [];
    for await (const part of r.body) {
      parts.push(part);
      got += part.length;
      if (performance.now() - shown > 250) {
        shown = performance.now();
        show();
      }
    }
    show();
    const data = new Uint8Array(parts.reduce((n, p) => n + p.length, 0));
    let at = 0;
    for (const p of parts) {
      data.set(p, at);
      at += p.length;
    }
    return data;
  }));
}

// Count what Python reads from the dropped files (WORKERFS reads them where they lie), so the page
// can show how fast: read.watch(label) starts a count under that label, read.watch(null) ends it.
const read = { bytes: 0, started: 0, shown: 0, label: null };
read.watch = (label) => {
  Object.assign(read, { bytes: 0, started: performance.now(), shown: 0, label });
  if (label) post("step", { text: label });
};
function countReads() {
  const ops = py.FS.filesystems.WORKERFS.stream_ops;
  const original = ops.read;
  ops.read = function (...args) {
    const n = original.apply(this, args);
    read.bytes += n;
    const now = performance.now();
    if (read.label && now - read.shown > 250) {
      read.shown = now;
      // posted from inside the Python call: the page gets it at once, the worker is busy reading
      post("step", { text: `${read.label}: ${mb(read.bytes)} read${rate(read.bytes, now - read.started)}` });
    }
    return n;
  };
}

async function init() {
  const manifest = await (await fetch(here("manifest.json"), FRESH)).json();
  post("status", { text: "Loading Python…" });
  const { loadPyodide } = await import(manifest.pyodide + "pyodide.mjs");
  py = await loadPyodide({
    indexURL: manifest.pyodide,
    env: {
      HOME: "/home/pyodide",
      RVT_PRT_CACHE: "/cache",
      RVT_PRT_FONTS: "/fonts",
      RVT_PRT_GEOMETRY_JOBS: "1",
      // a tab has at most 4 GB, and no /proc to tell what is free: sheets drawn in groups past this
      RVT_PRT_MODELS_GB: String(manifest.models_gb ?? 1.5),
    },
    stdout: (line) => post("log", { line }),
    stderr: (line) => post("log", { line }),
  });
  post("status", { text: "Loading packages…" });
  await py.loadPackage(["numpy", "fonttools", "micropip"], { messageCallback: () => {} });
  post("status", { text: "Downloading rvt-prt…" });
  const wheels = await download(manifest.wheels.map((wheel) => here("wheels/" + wheel)));
  post("status", { text: "Installing rvt-prt…" });
  const micropip = py.pyimport("micropip");
  py.FS.mkdirTree("/tmp/wheels");
  for (const [i, wheel] of manifest.wheels.entries()) {
    py.FS.writeFile("/tmp/wheels/" + wheel, wheels[i]);
    await micropip.install.callKwargs("emfs:/tmp/wheels/" + wheel, { deps: false });
    py.FS.unlink("/tmp/wheels/" + wheel);
  }
  countReads();
  for (const dir of ["/models", "/fonts/dropped", "/fonts/computer", "/cache", "/out"]) py.FS.mkdirTree(dir);
  for (const font of manifest.fonts ?? []) {
    const data = new Uint8Array(await (await fetch(here("fonts/" + font))).arrayBuffer());
    py.FS.writeFile("/fonts/" + font, data);
  }
  py.FS.writeFile("/home/pyodide/bridge.py", await (await fetch(here("bridge.py"), FRESH)).text());
  py.runPython("import sys; sys.path.insert(0, '/home/pyodide')");
  bridge = py.pyimport("bridge");
  post("ready", { version: py.pyimport("rvt_prt").__version__ });
}

let mounted = false;

async function files({ models, fonts }) {
  post("status", { text: "Reading the models…" });
  if (mounted) py.FS.unmount("/models");
  // read where they lie, a block at a time: not copied into Python's memory
  py.FS.mount(py.FS.filesystems.WORKERFS, { files: models }, "/models");
  mounted = true;
  for (const font of fonts) {
    py.FS.writeFile("/fonts/dropped/" + font.name, new Uint8Array(await font.arrayBuffer()));
  }
  if (fonts.length) bridge.fonts_changed();
  const count = models.length;
  const each = (i, name) => {
    const size = models.find((f) => f.name === name)?.size ?? 0;
    read.watch(`${name}${count > 1 ? ` (${i + 1} of ${count}, ${mb(size)})` : ` (${mb(size)})`}`);
  };
  try {
    post("models", { models: JSON.parse(bridge.analyze(each)) });
  } finally {
    read.watch(null);
  }
}

async function print({ host, sheets, format, clean, colour, layers, name }) {
  const started = performance.now();
  const result = JSON.parse(bridge.render(host, py.toPy(sheets), format, Boolean(clean), colour || "colour",
                                          Boolean(layers), name || ""));
  const data = py.FS.readFile(result.path);
  post("result", { name: result.name, data, seconds: (performance.now() - started) / 1000 }, [data.buffer]);
}

// The font families the model `host` names, each found (and where) or missing.
async function fonts({ host }) {
  post("fonts", { host, fonts: JSON.parse(bridge.fonts(host)) });
}

// Font files the page read from this computer's installed fonts ([File]), then `host`'s fonts again.
async function computerFonts({ files, host }) {
  for (const font of files) {
    py.FS.writeFile("/fonts/computer/" + font.name, new Uint8Array(await font.arrayBuffer()));
  }
  bridge.fonts_changed();
  if (host) await fonts({ host });
}

const handlers = { init, files, fonts, computerFonts, print };
let queue = Promise.resolve();
self.onmessage = (event) => {
  queue = queue
    .then(() => handlers[event.data.type](event.data))
    .catch((err) => {
      const text = String(err?.message ?? err);
      post("error", { text: text.trim().split("\n").pop(), detail: text });
    });
};
