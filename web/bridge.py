"""The page's Python side, run by worker.js in Pyodide: the dropped models are mounted at /models,
fonts at /fonts; caches go to /cache (kept while the page is open), prints to /out."""
import functools
import json
import pathlib
import shutil
import zipfile

from rvt_prt.api import RevitModel
from rvt_prt.core import progress
from rvt_prt.geometry import links

MODELS = pathlib.Path("/models")
OUT = pathlib.Path("/out")


def analyze(each=None):
    """JSON [{name, sheets: [{number, name, width_in, height_in}], links: [{file, found}], error}]
    for each dropped .rvt; each(index, name), if given, is called as each is begun."""
    out = []
    for i, path in enumerate(sorted(p for p in MODELS.iterdir() if p.suffix.lower() == ".rvt")):
        if each is not None:
            each(i, path.name)
        entry = {"name": path.name, "sheets": [], "links": [], "error": None}
        try:
            m = RevitModel(path)
            entry["sheets"] = [{"number": s.number, "name": s.name,
                                "width_in": round(s.size[0] * 12, 2), "height_in": round(s.size[1] * 12, 2)}
                               for s in m.sheets]
            found = {}
            for link in links.read(m.rf, m.path):
                found[link.file_name] = found.get(link.file_name, False) or link.path is not None
            entry["links"] = [{"file": f, "found": ok} for f, ok in found.items()]
        except Exception as e:  # noqa: BLE001 - shown beside the file
            entry["error"] = str(e) or type(e).__name__
        out.append(entry)
    return json.dumps(out)


def fonts_changed():
    """Forget the font files looked up so far, so that fonts dropped since are found."""
    from rvt_prt.model import fonts
    for value in vars(fonts).values():
        if isinstance(value, functools._lru_cache_wrapper):
            value.cache_clear()


def render(host, numbers, fmt):
    """Print the sheets `numbers` of the model `host`: JSON {name, path} of the file to download."""
    numbers = list(numbers)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    stem = pathlib.Path(host).stem
    model = RevitModel(MODELS / host)
    progress.enable()
    if fmt == "dwfx":
        path = OUT / f"{stem}.dwfx"
        model.render_to_dwfx(path, numbers)
    elif fmt == "pdf-each":
        folder = OUT / stem
        model.render_to_pdf(folder, numbers)
        path = OUT / f"{stem}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # the PDFs are compressed already
            for f in sorted(folder.iterdir()):
                z.write(f, f.name)
    else:
        path = OUT / f"{stem}.pdf"
        model.render_to_pdf(path, numbers)
    return json.dumps({"name": path.name, "path": str(path)})
