// Runs rvt-prt in Pyodide, off the page's thread. Messages in: init, files, print; out: status,
// log, ready, models, result, error. The dropped files never leave this computer.
const here = (path) => new URL(path, self.location).href;
const post = (type, data = {}, transfer = []) => self.postMessage({ type, ...data }, transfer);

let py, bridge;

async function init() {
  const manifest = await (await fetch(here("manifest.json"))).json();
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
  const micropip = py.pyimport("micropip");
  for (const wheel of manifest.wheels) {
    await micropip.install.callKwargs(here("wheels/" + wheel), { deps: false });
  }
  for (const dir of ["/models", "/fonts", "/cache", "/out"]) py.FS.mkdirTree(dir);
  for (const font of manifest.fonts ?? []) {
    const data = new Uint8Array(await (await fetch(here("fonts/" + font))).arrayBuffer());
    py.FS.writeFile("/fonts/" + font, data);
  }
  py.FS.writeFile("/home/pyodide/bridge.py", await (await fetch(here("bridge.py"))).text());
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
    py.FS.writeFile("/fonts/" + font.name, new Uint8Array(await font.arrayBuffer()));
  }
  if (fonts.length) bridge.fonts_changed();
  post("models", { models: JSON.parse(bridge.analyze()) });
}

async function print({ host, sheets, format }) {
  const started = performance.now();
  const result = JSON.parse(bridge.render(host, py.toPy(sheets), format));
  const data = py.FS.readFile(result.path);
  post("result", { name: result.name, data, seconds: (performance.now() - started) / 1000 }, [data.buffer]);
}

const handlers = { init, files, print };
let queue = Promise.resolve();
self.onmessage = (event) => {
  queue = queue
    .then(() => handlers[event.data.type](event.data))
    .catch((err) => {
      const text = String(err?.message ?? err);
      post("error", { text: text.trim().split("\n").pop(), detail: text });
    });
};
