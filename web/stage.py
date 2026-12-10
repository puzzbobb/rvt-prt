"""Assemble the browser version into a folder to serve: the page, the wheels it installs in
Pyodide, optional font files, and manifest.json naming them.

    python web/stage.py OUT --wheel rvt_prt-*.whl --wheel pymupdf-*.whl --wheel shapely-*.whl \
        --wheel olefile-*.whl [--fonts DIR]

The wheels must be built for the Pyodide release below (its ABI, pyemscripten_2025_0): rvt-prt's
with `pyodide build`, shapely 2.1 or later from Pyodide's recipes (Pyodide 0.29 ships 2.0, which
lacks constrained Delaunay triangulation), PyMuPDF's from PyPI. Fonts served are fonts given to
every visitor: stage only those whose licences allow it. Visitors can drop their own instead.
"""
import argparse
import json
import pathlib
import shutil

PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.29.5/full/"
PAGE = ["index.html", "style.css", "app.js", "worker.js", "bridge.py"]
FONT_SUFFIXES = {".ttf", ".otf", ".ttc"}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("out", type=pathlib.Path, help="folder to write (emptied first)")
    ap.add_argument("--wheel", action="append", type=pathlib.Path, required=True, help="a wheel to install")
    ap.add_argument("--fonts", type=pathlib.Path, help="folder of font files to serve")
    ap.add_argument("--models-gb", type=float, default=1.5,
                    help="memory the models of a print may take before sheets are drawn in groups")
    args = ap.parse_args(argv)

    here = pathlib.Path(__file__).parent
    if args.out.exists():
        shutil.rmtree(args.out)
    (args.out / "wheels").mkdir(parents=True)
    for name in PAGE:
        shutil.copy2(here / name, args.out / name)
    for wheel in args.wheel:
        shutil.copy2(wheel, args.out / "wheels" / wheel.name)
    fonts = []
    if args.fonts:
        (args.out / "fonts").mkdir()
        for f in sorted(args.fonts.iterdir()):
            if f.suffix.lower() in FONT_SUFFIXES:
                shutil.copy2(f, args.out / "fonts" / f.name)
                fonts.append(f.name)
    manifest = {"pyodide": PYODIDE, "wheels": [w.name for w in args.wheel], "fonts": fonts,
                "models_gb": args.models_gb}
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    (args.out / ".nojekyll").write_text("")  # GitHub Pages: serve the files as they are
    print(f"staged {args.out}: {len(args.wheel)} wheels, {len(fonts)} fonts")


if __name__ == "__main__":
    main()
