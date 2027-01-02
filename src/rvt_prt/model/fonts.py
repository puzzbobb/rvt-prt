"""Fonts: the family each text names in the file (RTF \\fonttbl, text types), drawn with real
font files (a .rvt names fonts but embeds none).

A font is named by a spec (family, bold, italic). The base-14 names used earlier map to Arial:
helv, hebo, heit, hebi. Font files are found in `RVT_PRT_FONTS` (folders, os.pathsep apart), a
checkout's own `fonts/`, then the user's and the system's font folders. AutoCAD's Simplex is made here
(strokefont). Without a file for the family: its free metric-compatible substitute (Arial -> Liberation Sans / Arimo, Arial Narrow ->
Liberation Sans Narrow), then Arial's; without any, PyMuPDF's built-in Helvetica (Arial's
metrics). Text the font has no glyphs for (Japanese notes in Arial) is set in a CJK font: Noto
Sans CJK where installed, else PyMuPDF's built-in Droid Sans Fallback.

A family drawn with another font is warned of once a print (warn_substituted): text set in a
substitute keeps its place but not its exact widths, so its wrapping and its runs can differ from
Revit's.
"""
import functools
import json
import os
import pathlib
import sys

from .. import pdf
from ..core import paths
from . import strokefont

BASE14 = {"helv": ("Arial", False, False), "hebo": ("Arial", True, False),
          "heit": ("Arial", False, True), "hebi": ("Arial", True, True)}
BUILTIN = {(False, False): "helv", (True, False): "hebo", (False, True): "heit", (True, True): "hebi"}
# free fonts drawn in place of a family that is not installed, metrics alike (DejaVu Sans, whose regular
# face is named Book, has Verdana's shapes: an MEP model's sheets gain up to 1.2% recall over Arial's)
SUBSTITUTES = {"arial": ("Liberation Sans", "Arimo"), "arial narrow": ("Liberation Sans Narrow",),
               "verdana": ("DejaVu Sans", "DejaVu Sans Book", "Bitstream Vera Sans"),
               "helvetica": ("Liberation Sans", "Arimo"), "times new roman": ("Liberation Serif", "Tinos"),
               "courier new": ("Liberation Mono", "Cousine")}
# fonts with the glyphs a project's own may lack, tried in order; then BUILTIN_CJK
FALLBACKS = ("Noto Sans CJK JP", "Source Han Sans JP", "Noto Sans JP")
BUILTIN_CJK = "Droid Sans Fallback"  # the PDF library's own (pdf.builtin_font("cjk")), in every wheel
SUFFIXES = (".ttf", ".otf", ".ttc")


def font_dirs():
    """The folders searched for font files, in order."""
    out = [pathlib.Path(p) for p in os.environ.get("RVT_PRT_FONTS", "").split(os.pathsep) if p]
    if paths.FONTS is not None:
        out.append(paths.FONTS)
    home = pathlib.Path.home()
    if sys.platform == "win32":
        local = os.environ.get("LOCALAPPDATA")
        out += [pathlib.Path(local) / "Microsoft" / "Windows" / "Fonts"] if local else []
        out.append(pathlib.Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts")
    elif sys.platform == "darwin":
        out += [home / "Library" / "Fonts", pathlib.Path("/Library/Fonts"), pathlib.Path("/System/Library/Fonts")]
    else:
        data = os.environ.get("XDG_DATA_HOME") or home / ".local" / "share"
        out += [pathlib.Path(data) / "fonts", home / ".fonts", pathlib.Path("/usr/local/share/fonts"),
                pathlib.Path("/usr/share/fonts")]
    return [d for d in out if d.is_dir()]


def _family_of(font):
    name = font.name
    for suffix in (" Bold Italic", " Bold", " Italic", " Regular"):
        if name.endswith(suffix):
            return name[: -len(suffix)]
    return name


@functools.cache
def registry():
    """{(family lower-case, bold, italic): font file}, the first folder's file winning. Each
    file's names are read once and kept in an index in the cache folder (a system's fonts are
    hundreds of files)."""
    index_path = paths.CACHE / "fonts.json"
    try:
        index = json.loads(index_path.read_text())
    except (OSError, ValueError):
        index = {}
    fresh, changed, out = {}, False, {}
    for d in font_dirs():
        for f in sorted(p for p in d.rglob("*") if p.suffix.lower() in SUFFIXES):
            try:
                st = f.stat()
            except OSError:
                continue
            key, stamp = str(f), [st.st_mtime_ns, st.st_size]
            entry = index.get(key)
            if entry is None or entry[0] != stamp:
                try:
                    font = pdf.font_from_file(key)
                    entry = [stamp, _family_of(font), bool(font.is_bold), bool(font.is_italic)]
                except Exception:
                    entry = [stamp, None, False, False]
                changed = True
            fresh[key] = entry
            if entry[1]:
                out.setdefault((entry[1].lower(), entry[2], entry[3]), key)
    if changed or len(fresh) != len(index):
        try:
            index_path.parent.mkdir(parents=True, exist_ok=True)
            index_path.write_text(json.dumps(fresh))
        except OSError:
            pass
    return out


def spec(font):
    """A (family, bold, italic) spec from a spec or a base-14 name."""
    if isinstance(font, str):
        return BASE14.get(font, (font, False, False))
    return font


@functools.cache
def file_for(font):
    """The font file to draw `font` with: its family's, its substitute's, Arial's (or Arial's
    substitute's); a built-in font's written to the cache folder when it is TrueType (DWFx wants
    a file); None for the built-in Helvetica."""
    family, bold, italic = spec(font)
    if family == BUILTIN_CJK:
        return _builtin_file("cjk")
    path, used = _find(family, bold, italic)
    if used is None:
        SUBSTITUTED.setdefault(family, HELVETICA)
    elif used.lower() != family.lower():
        SUBSTITUTED.setdefault(family, used)
    return path


HELVETICA = "the built-in Helvetica"


def _find(family, bold, italic):
    """(the font file to draw the family's face with, the family that file is of: its own, its
    substitute's or Arial's), or (None, None) for the built-in Helvetica."""
    reg = registry()
    if family.lower() in strokefont.NAMES and (family.lower(), False, False) not in reg and (made := strokefont.file()):
        return made, family
    for fam in (family, *SUBSTITUTES.get(family.lower(), ()), "Arial", *SUBSTITUTES["arial"]):
        for key in ((fam.lower(), bold, italic), (fam.lower(), bold, False), (fam.lower(), False, False)):
            if key in reg:
                return reg[key], fam
    return None, None


def check(families):
    """[(family, its font file, None)] for each of `families` a file is found for, else
    [(family, None, the font drawn in its place)], as file_for would draw its regular face; nothing
    is recorded for warn_substituted."""
    out = []
    for family in families:
        path, used = _find(family, False, False)
        if used is not None and used.lower() == family.lower():
            out.append((family, path, None))
        else:
            out.append((family, None, used or HELVETICA))
    return out


SUBSTITUTED = {}  # {family named in the file: the font drawn in its place} (file_for), this print's


def warn_substituted():
    """A warning, on stderr, for each family drawn with another font this print (file_for), then
    the lookups forgotten, so that the next print (the browser's, in the same process, perhaps of
    another model, with fonts dropped since) warns of its own. A sheet process sends its own
    SUBSTITUTED back with its sheet (render.pool), its fonts looked up after the fork."""
    for family, used in sorted(SUBSTITUTED.items()):
        print(f"rvt-prt: warning: font {family} not found; its text is drawn in {used}, so its widths and "
              f"line breaks can differ from Revit's (install {family}, or name a folder holding it in "
              f"RVT_PRT_FONTS)", file=sys.stderr)
    SUBSTITUTED.clear()
    file_for.cache_clear()
    font_object.cache_clear()
    _advances.cache_clear()
    widening.cache_clear()
    from . import gdi
    gdi.forget()


@functools.cache
def _builtin_file(name):
    """A PyMuPDF built-in font written out as a file, if TrueType or OpenType, else None."""
    buf = pdf.builtin_font(name).buffer
    if not buf or buf[:4] not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        return None
    f = paths.CACHE / "fonts" / f"{name}.ttf"
    try:
        if not f.exists() or f.stat().st_size != len(buf):
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(buf)
    except OSError:
        return None
    return str(f)


def builtin(font):
    """The PyMuPDF built-in font name to draw `font` with when it has no file."""
    family, bold, italic = spec(font)
    return "cjk" if family == BUILTIN_CJK else BUILTIN[(bold, italic)]


@functools.cache
def font_object(font):
    path = file_for(font)
    if path:
        return pdf.font_from_file(path)
    return pdf.builtin_font(builtin(font))


def covering(font, text):
    """`font`'s spec, or, when it lacks a glyph of `text`, the first FALLBACKS font that has them
    all, else BUILTIN_CJK: Japanese notes name Meiryo UI or MS Gothic, which are seldom installed,
    and the Arial used in their place has no kana or kanji (2019 and 2025 サンプル構造's notes
    printed blank)."""
    s = spec(font)
    if text.isascii():
        return s
    f = font_object(s)
    if all(c.isspace() or f.has_glyph(ord(c)) for c in text):
        return s
    for family in FALLBACKS + (BUILTIN_CJK,):
        if family == BUILTIN_CJK or (family.lower(), False, False) in registry():
            fb = font_object((family, False, False))
            if all(c.isspace() or fb.has_glyph(ord(c)) for c in text):
                return (family, s[1], s[2])
    return s


def text_length(text, font, size):
    """`text`'s advance at `size`, as PyMuPDF's Font.text_length gives it (the glyphs' advances
    added in order, then times the size: the same float), from each character's advance kept per
    font: PyMuPDF encodes every character again on each call (21 s of a 39-sheet MEP model's
    121 s profiled print, 1.2 million characters in 65,555 calls)."""
    spec_ = covering(font, text)
    adv = _advances(spec_)
    rc = 0
    for ch in text:
        a = adv.get(ch)
        if a is None:
            a = adv[ch] = pdf.char_advance(font_object(spec_), ch)
        rc += a
    return rc * size


@functools.cache
def _advances(font):
    """{character: advance at size 1} of `font` (a spec), filled as text_length meets them."""
    return {}


# {characters: advance, thousandths of the size} of a font seldom installed off Windows, whose text a
# substitute is widened to: medians over an MEP model's Revit prints (61 sheets, 290,000 characters)
_VERDANA = {
    '’': 262, "'": 269, 'il': 274, ' f': 352, ',.': 364, 't': 394, 'I': 421, 'r': 427, '“”': 450, '()-/:': 454,
    'J': 455, 'cs': 521, 'L': 557, 'F': 575, 'vxy': 592, 'e': 596, 'a': 601, 'P': 603, 'o': 607, 'Y': 615, 'T':
    616, 'bdgp': 623, 'E': 632, 'hnu': 633, '0123456789': 636, 'ASV': 684, 'BXZ': 685, 'K': 693, 'R': 695, 'C':
    698, '&': 727, 'U': 732, 'N': 748, 'H': 751, 'D': 771, 'G': 775, 'OQØ': 787, 'w': 818, 'M': 843, 'm': 973,
    'W': 989}
_VERDANA_BOLD = {  # 4,100 characters of the same prints
    ' il': 342, '.': 361, 't': 456, '-': 480, 'r': 497, 'I': 546, 'c': 588, 's': 593, 'L': 637, 'F': 650, 'e': 664,
    'a': 668, 'x': 669, 'T': 682, 'E': 683, 'o': 687, 'bdgpq': 699, 'S': 710, '0123456789': 711, 'hnu': 712, 'C': 724,
    'P': 733, 'Y': 737, 'B': 762, 'VX': 764, 'K': 771, 'A': 776, 'R': 782, 'G': 811, 'U': 812, 'D': 830, 'H': 837,
    'N': 847, 'OØ': 850, '&': 862, 'M': 948, 'm': 1050, 'W': 1128}
# by family and whether bold
WIDTHS = {("verdana", bold): {c: w / 1000 for cs, w in table.items() for c in cs}
          for bold, table in ((False, _VERDANA), (True, _VERDANA_BOLD))}


@functools.lru_cache(maxsize=65536)
def widening(text, font):
    """How much wider `text` is in `font` than in the font drawn in its place (file_for), from the
    characters whose WIDTHS are known; 1 where the font itself is found. Verdana's names are 1.14 of
    Arial's, its capitals 1.03."""
    family, bold, italic = spec(font)
    known = WIDTHS.get((family.lower(), bool(bold)))
    if not known:
        return 1.0
    if (_find(family, bold, italic)[1] or "").lower() == family.lower():
        return 1.0
    drawn = [c for c in text if c in known]
    ours = text_length("".join(drawn), font, 1.0) if drawn else 0.0
    return sum(known[c] for c in drawn) / ours if ours > 0 else 1.0


def alias(font):
    family, bold, italic = spec(font)
    return "F" + "".join(c for c in family if c.isalnum())[:20] + ("B" if bold else "") + ("I" if italic else "")
