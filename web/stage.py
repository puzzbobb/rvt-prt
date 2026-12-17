"""Assemble the browser version into a folder to serve: the page, the wheels it installs in
Pyodide, optional font files, and manifest.json naming them.

    python web/stage.py OUT --wheel rvt_prt-*.whl --wheel pymupdf-*.whl --wheel shapely-*.whl \
        --wheel olefile-*.whl [--fonts DIR]

The wheels must be built for the Pyodide release below (its ABI, pyemscripten_2025_0): rvt-prt's
with `pyodide build`, shapely 2.1 or later from Pyodide's recipes (Pyodide 0.29 ships 2.0, which
lacks constrained Delaunay triangulation), PyMuPDF's from PyPI. Fonts served are fonts given to
every visitor: stage only those whose licences allow it. Visitors can drop their own instead.

PyMuPDF's wheel is staged slimmer (slim_pymupdf): 18.4 MB of a first visit's 32.7 MB was that
wheel, most of it fonts MuPDF's library holds for scripts a print never draws in.
"""
import argparse
import base64
import hashlib
import json
import pathlib
import re
import shutil
import struct
import zipfile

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
        if wheel.name.lower().startswith("pymupdf-"):
            print(slim_pymupdf(wheel, args.out / "wheels" / wheel.name))
        else:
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


# MuPDF's built-in fonts a print never draws with: its Noto fonts for the scripts other than CJK
# (and their emoji) and Charis SIL, for documents that name a font they do not embed. rvt-prt
# draws text in the fonts it is given, MuPDF's base-14 fonts (CFF, not sfnt: kept) and its Droid
# Sans Fallback for CJK (fonts.BUILTIN_CJK: kept).
SPARE_FONTS = ("Noto ", "Charis SIL")
# Of those, the ones MuPDF measures a character with that the font it is asked about lacks
# (fonts.text_length): symbols and maths (U+2300, the diameter sign of pipe and duct sizes, is
# Noto Sans Symbols'; U+2205 Noto Sans Math's) and Noto Serif (U+2103), and Noto Music, which
# MuPDF looks in before the symbols. Blanked, a model's note with U+2300 stopped the print
# ("FT_New_Memory_Face((null)): unknown file format"). About 1.1 MB.
KEPT_FONTS = ("Noto Sans Symbols", "Noto Sans Math", "Noto Music", "Noto Serif Regular")


def _sfnt_name(data, at, tables):
    """An sfnt's full name (name id 4), else its family (1), else ""."""
    if b"name" not in tables:
        return ""
    o = at + tables[b"name"][0]
    _fmt, count, strings = struct.unpack(">HHH", data[o:o + 6])
    found = {}
    for k in range(count):
        pid, _eid, _lid, nid, length, offset = struct.unpack(">HHHHHH", data[o + 6 + 12 * k:o + 18 + 12 * k])
        if nid in (1, 4) and nid not in found:
            raw = data[o + strings + offset:o + strings + offset + length]
            found[nid] = raw.decode("utf-16-be", "replace") if pid in (0, 3) else raw.decode("latin-1")
    return found.get(4) or found.get(1) or ""


def blank_fonts(data, spare=SPARE_FONTS, kept=KEPT_FONTS):
    """`data` (a library) with each sfnt font in it whose name begins with one of `spare` set to
    zeros, in place: the library's offsets and sizes stay as they were, and the zeros compress
    to nothing. (bytes, [(name, size)] blanked). A font is found by its header (sfnt version,
    then a table directory of 4 to 40 tables with a cmap) and runs to its last table's end."""
    out = bytearray(data)
    blanked = []
    for m in re.finditer(rb"\x00\x01\x00\x00|OTTO|true", data):
        at = m.start()
        try:
            n, = struct.unpack(">H", data[at + 4:at + 6])
            if not 4 <= n <= 40:
                continue
            tables = {}
            for k in range(n):
                tag, _sum, offset, length = struct.unpack(">4sIII", data[at + 12 + 16 * k:at + 28 + 16 * k])
                if not re.fullmatch(rb"[A-Za-z0-9/ _]{4}", tag) or at + offset + length > len(data):
                    raise ValueError
                tables[tag] = (offset, length)
            if b"cmap" not in tables:
                continue
            name = _sfnt_name(data, at, tables)
        except (struct.error, ValueError):
            continue
        if name.startswith(spare) and not name.startswith(kept):
            end = at + max(offset + length for offset, length in tables.values())
            out[at:end] = bytes(end - at)
            blanked.append((name, end - at))
    return bytes(out), blanked


def slim_pymupdf(src, dst):
    """Write PyMuPDF's wheel `src` to `dst` less what a print in the browser never uses: MuPDF's
    C headers (mupdf-devel, for building against it) and, in its library, the fonts SPARE_FONTS
    names (blank_fonts), its RECORD rewritten to match. PyMuPDF 1.28.2's wheel: 18.4 MB to about
    9 MB."""
    with zipfile.ZipFile(src) as zi, zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zo:
        record_name = next(n for n in zi.namelist() if n.endswith(".dist-info/RECORD"))
        record, blanked = [], []
        for info in zi.infolist():
            if info.filename == record_name or "/mupdf-devel/" in info.filename:
                continue
            data = zi.read(info)
            if info.filename.endswith("/libmupdf.so"):
                data, blanked = blank_fonts(data)
            out = zipfile.ZipInfo(info.filename, info.date_time)
            out.external_attr, out.compress_type = info.external_attr, zipfile.ZIP_DEFLATED
            zo.writestr(out, data, compresslevel=9)
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            record.append(f"{info.filename},sha256={digest},{len(data)}")
        zo.writestr(zipfile.ZipInfo(record_name, zi.getinfo(record_name).date_time), "\n".join(record + [f"{record_name},,"]) + "\n")
    mb = lambda n: f"{n / 1e6:.1f} MB"
    return (f"{src.name}: {mb(src.stat().st_size)} -> {mb(dst.stat().st_size)} ({len(blanked)} fonts of "
            f"{mb(sum(size for _n, size in blanked))} blanked, headers left out)")


if __name__ == "__main__":
    main()
