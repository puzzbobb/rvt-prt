"""Sheets put on paper as Revit's Print Setup puts them (Paper size, Orientation, Zoom: Fit to
page or a percentage, Paper placement: Center or Offset from corner), for `print --paper`,
`--orientation`, `--zoom` and `--placement`. Without them a sheet's page is the sheet, as
Revit's PDFs are.

A sheet is drawn as before, then the whole page is placed on the paper by one matrix
(pdf.place_on_paper): its lines, text and images stay vectors and searchable. Fit to page fills
the paper with no margin (a PDF has no printer's limits); the sheet is never turned, the paper
is: Orientation auto takes the sheet's.
"""
import re

from .. import pdf
from . import state

MM = 72 / 25.4
IN = 72.0
# ISO 216 A sizes (mm) and the ANSI and ARCH sizes (inches), portrait
PAPER = {
    "A0": (841 * MM, 1189 * MM), "A1": (594 * MM, 841 * MM), "A2": (420 * MM, 594 * MM),
    "A3": (297 * MM, 420 * MM), "A4": (210 * MM, 297 * MM),
    "LETTER": (8.5 * IN, 11 * IN), "LEGAL": (8.5 * IN, 14 * IN), "TABLOID": (11 * IN, 17 * IN),
    "ANSI-A": (8.5 * IN, 11 * IN), "ANSI-B": (11 * IN, 17 * IN), "ANSI-C": (17 * IN, 22 * IN),
    "ANSI-D": (22 * IN, 34 * IN), "ANSI-E": (34 * IN, 44 * IN),
    "ARCH-A": (9 * IN, 12 * IN), "ARCH-B": (12 * IN, 18 * IN), "ARCH-C": (18 * IN, 24 * IN),
    "ARCH-D": (24 * IN, 36 * IN), "ARCH-E": (36 * IN, 48 * IN), "ARCH-E1": (30 * IN, 42 * IN),
}
ORIENTATIONS = ("auto", "portrait", "landscape")
_LENGTH = re.compile(r"^\s*([0-9]*\.?[0-9]+)\s*(mm|in|pt)?\s*$", re.I)


def length(text, default_unit="mm"):
    """Points of a length: "10mm", "0.5in", "36pt", or a number in `default_unit`."""
    m = _LENGTH.match(text)
    if not m:
        raise ValueError(f"not a length: {text!r} (a number of mm, or with mm, in or pt after it)")
    unit = (m.group(2) or default_unit).lower()
    return float(m.group(1)) * {"mm": MM, "in": IN, "pt": 1.0}[unit]


def paper(text):
    """(width, height) points of a paper: a name (A0 to A4, Letter, Legal, Tabloid, ANSI-A to
    ANSI-E, ARCH-A to ARCH-E1) or WIDTHxHEIGHT with a unit ("841x594mm", "36x24in"; mm without)."""
    name = text.strip().upper().replace(" ", "-")
    if name in PAPER:
        return PAPER[name]
    m = re.match(r"^\s*([0-9]*\.?[0-9]+)\s*[x×]\s*([0-9]*\.?[0-9]+)\s*(mm|in|pt)?\s*$", text, re.I)
    if not m:
        raise ValueError(f"not a paper size: {text!r} (one of {', '.join(PAPER)}, or WIDTHxHEIGHT such as 841x594mm)")
    unit = m.group(3) or "mm"
    return length(m.group(1) + unit), length(m.group(2) + unit)


def zoom(text):
    """None for "fit" (Fit to page), else the scale of a percentage ("50", "50%")."""
    t = str(text).strip().lower().rstrip("%")
    if t == "fit":
        return None
    try:
        z = float(t)
    except ValueError:
        raise ValueError(f"not a zoom: {text!r} (fit, or a percentage such as 50)") from None
    if not 0 < z <= 1000:
        raise ValueError(f"not a zoom: {text!r} (a percentage above 0 and at most 1000)")
    return z / 100


def offset(text):
    """None for "center", else (x, y) points of "X,Y" from the paper's lower left corner."""
    t = str(text).strip().lower()
    if t in ("center", "centre"):
        return None
    parts = t.split(",")
    if len(parts) != 2:
        raise ValueError(f"not a placement: {text!r} (center, or X,Y from the lower left corner, such as 10mm,10mm)")
    return length(parts[0]), length(parts[1])


def check(paper_size, orientation, zoom_text, placement):
    """ValueError for a setting none of the above reads."""
    if paper_size:
        paper(paper_size)
    if orientation not in (None, *ORIENTATIONS):
        raise ValueError(f"not an orientation: {orientation!r} (one of {', '.join(ORIENTATIONS)})")
    if zoom_text:
        zoom(zoom_text)
    if placement:
        offset(placement)


def matrix(box, size, scale, at):
    """((paper width, height), (a, b, c, d, e, f)): a sheet whose page is `box` (x0, y0, x1, y1,
    PDF space) on paper of `size` (its own size when None), at `scale` (None: Fit to page) and
    placed at `at` ((x, y) of its lower left corner from the paper's; None: centred)."""
    x0, y0, x1, y1 = box
    sw, sh = x1 - x0, y1 - y0
    pw, ph = size if size else (sw, sh)
    s = min(pw / sw, ph / sh) if scale is None else scale
    tx, ty = ((pw - sw * s) / 2, (ph - sh * s) / 2) if at is None else at
    return (pw, ph), (s, 0.0, 0.0, s, tx - s * x0, ty - s * y0)


def place(page):
    """The drawn sheet's page put on the print's paper (state.PAPER), where one is set."""
    if state.PAPER is None:
        return
    size_text, orientation, zoom_text, placement = state.PAPER
    r = page.mediabox
    size = paper(size_text) if size_text else (r.width, r.height)
    landscape = {"landscape": True, "portrait": False}.get(orientation or "auto", r.width >= r.height)
    short, long = sorted(size)
    size = (long, short) if landscape else (short, long)
    (pw, ph), m = matrix((r.x0, r.y0, r.x1, r.y1), size, zoom(zoom_text) if zoom_text else None,
                         offset(placement) if placement else None)
    pdf.place_on_paper(page, pw, ph, m)
