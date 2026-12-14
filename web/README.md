# rvt-prt in the browser

A page that prints a Revit model's sheets in the browser: drop the model and its linked models,
choose sheets, print to PDF (one file, or one per sheet in a zip) or DWFx. rvt-prt runs in
[Pyodide](https://pyodide.org) (Python compiled to WebAssembly) in a Web Worker, so the files
are read where they lie and never uploaded.

| File | What it is |
|---|---|
| `index.html`, `style.css`, `app.js` | The page: files, the host model, the sheet list, printing |
| `worker.js` | Loads Pyodide and the wheels, mounts the dropped files (WORKERFS), runs prints |
| `bridge.py` | The Python side: the models' sheets and links, and the print |
| `stage.py` | Assembles a folder to serve: the page, the wheels, `manifest.json` |

`.github/workflows/pages.yml` builds the wheels and publishes the page with GitHub Pages; it is
also the reference for building them by hand (the versions there go together).

## Trying it locally

With the four wheels built for Pyodide 0.29.5 (rvt-prt, shapely 2.1 or later, PyMuPDF, olefile;
see the workflow):

```sh
python web/stage.py site --wheel rvt_prt-*.whl --wheel shapely-*.whl --wheel pymupdf-*.whl --wheel olefile-*.whl
python -m http.server --directory site 8000
```

and open <http://localhost:8000>. A page opened from `file://` cannot start its worker.

## What differs from the command line

- **One process, no threads.** Sheets are drawn one after another and the models' caches built
  one by one. A first print is several times slower than `rvt-prt print` on the same machine.
- **Caches last while the page is open.** Printing again from the same model is quicker; reloading
  the page starts afresh.
- **Memory.** A tab has at most 4 GB, and the browser does not say how much is free; past
  `models_gb` in `manifest.json` (1.5 GB by default) sheets are drawn in groups by the models
  they show.
- **Fonts.** A page cannot look through the computer's font folders. Fonts staged with `--fonts`
  or dropped onto the page are found; in Chrome and Edge (Local Font Access), "Use this
  computer's fonts" reads the families the model names from the installed fonts, once the
  visitor allows it, and without asking again after that. The Fonts list shows each family the
  chosen model names as found (with the page, dropped, or from this computer) or missing, with
  what its text is drawn in instead. Stage only fonts whose licences allow giving them to every
  visitor.
