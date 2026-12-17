"""The page's Python side, run by worker.js in Pyodide: the dropped models are mounted at /models;
fonts are at /fonts (served with the page), /fonts/dropped (dropped on it) and /fonts/computer
(read from this computer's installed fonts, in browsers that let a page do so); caches go to
/cache (kept while the page is open), prints to /out."""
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
FONTS = pathlib.Path("/fonts")


def analyze(each=None):
    """JSON [{name, sheets: [{number, name, width_in, height_in, params, revisions}], links: [{file,
    found}], error}] for each dropped .rvt: params {name: value} as RevitModel.sheet_parameters
    (less the number and name), revisions [[number, date, description, issued to, issued by]] as
    RevitModel.sheet_revisions; each(index, name), if given, is called as each is begun."""
    out = []
    for i, path in enumerate(sorted(p for p in MODELS.iterdir() if p.suffix.lower() == ".rvt")):
        if each is not None:
            each(i, path.name)
        entry = {"name": path.name, "sheets": [], "links": [], "error": None}
        try:
            m = RevitModel(path)
            params, revisions = m.sheet_parameters, m.sheet_revisions
            entry["sheets"] = [{"number": s.number, "name": s.name,
                                "width_in": round(s.size[0] * 12, 2), "height_in": round(s.size[1] * 12, 2),
                                "params": {k: v for k, v in params[s.number].items() if k not in ("Sheet Number", "Sheet Name")},
                                "revisions": revisions[s.number]}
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


def fonts(host):
    """JSON [{family, source, substitute}] of the font families the model `host` names: source
    "computer", "dropped" or "page" where a file of the family is found, else None, with the
    font its text is drawn in instead."""
    out = []
    for family, path, substitute in RevitModel(MODELS / host).fonts():
        source = None
        if path is not None:
            parent = pathlib.Path(path).parent
            source = {FONTS / "computer": "computer", FONTS / "dropped": "dropped"}.get(parent, "page")
        out.append({"family": family, "source": source, "substitute": substitute})
    return json.dumps(out)


def render(host, numbers, fmt, clean=False, colour="colour", layers=False, name=""):
    """Print the sheets `numbers` of the model `host`: JSON {name, path} of the file to download.
    `clean`, `colour`, `layers`, `name`: render_to_pdf's clean_lines, colour, layers and file_name,
    the page's Clean lines and Layers boxes, its Colour choice and its File names template."""
    options = dict(clean_lines=clean, colour=colour, file_name=name or None)
    numbers = list(numbers)
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir()
    stem = pathlib.Path(host).stem
    model = RevitModel(MODELS / host)
    progress.enable()
    if fmt == "dwfx":
        path = OUT / f"{stem}.dwfx"
        model.render_to_dwfx(path, numbers, **options)
    elif fmt == "pdf-each":
        folder = OUT / stem
        model.render_to_pdf(folder, numbers, layers=layers, **options)
        path = OUT / f"{stem}.zip"
        with zipfile.ZipFile(path, "w", zipfile.ZIP_STORED) as z:  # the PDFs are compressed already
            for f in sorted(folder.iterdir()):
                z.write(f, f.name)
    else:
        path = OUT / f"{stem}.pdf"
        model.render_to_pdf(path, numbers, layers=layers, **options)
    return json.dumps({"name": path.name, "path": str(path)})
