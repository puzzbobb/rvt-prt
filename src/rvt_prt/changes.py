"""What changed between two versions of a model's sheets: `rvt-prt diff OLD NEW -o changes.pdf`.

Each version is a model (.rvt), printed here to one PDF in a process of its own (so that two large
models are never in memory at once), or a print of rvt-prt's: one PDF, or a folder of a PDF per
sheet (print's default), each sheet bookmarked with its number. Prints made apart differ at their
Date/Time Stamps: `ignore` takes patterns of words to leave out (a time, "\\d+:\\d+:\\d+"). Both prints of models are made with one SOURCE_DATE_EPOCH, so their Date/Time Stamps
match. Sheets are matched by number. On a sheet in both, what each page draws is taken apart into
line pieces (a path's segments, curves and rectangles, with its colours, width and dashes) and
words (with their boxes), at 0.1 pt; those only one page has are the changes. Nearby changes are
merged into areas, and each area is marked with a revision cloud on the new sheet. The output
holds the sheets with changes and the new sheets, bookmarked "<number> (<n> changes)" and
"<number> (new)"; removed sheets are named in the summary.
"""
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import time
from collections import Counter
from dataclasses import dataclass, field

from . import pdf

ROUND = 1  # decimals of a point that two pages' pieces must agree to
GROW = 9.0  # points: changes closer than twice this are one area (1/8 in)
CLOUD_RED = (0.85, 0.0, 0.0)


@dataclass
class SheetChange:
    number: str
    status: str  # "changed", "new", "removed", "same"
    areas: list = field(default_factory=list)  # [Rect] on the new page, y down
    pieces: int = 0  # line pieces and words that differ


def pieces(page, ignore=()):
    """Counter of (kind, rounded points, stroke, fill, width, dashes) of every line piece the page
    draws, and ("word", text, rounded box) of every word but those a pattern of `ignore` (compiled
    regular expressions) matches whole; and {piece: Rect} of where each is."""
    r = lambda v: round(v, ROUND)
    count, where = Counter(), {}
    for path in pdf.page_drawings(page):
        style = (tuple(map(r, path.get("color") or ())), tuple(map(r, path.get("fill") or ())), r(path.get("width") or 0),
                 path.get("dashes") or "")
        for item in path.get("items", ()):
            kind, args = item[0], item[1:]
            if kind == "re":
                rect = pdf.Rect(args[0])
                pts = ((rect.x0, rect.y0), (rect.x1, rect.y1))
            elif kind == "qu":
                q = args[0]
                pts = tuple((p.x, p.y) for p in (q.ul, q.ur, q.lr, q.ll))
            else:
                pts = tuple((p.x, p.y) for p in args)
            key = (kind, tuple((r(x), r(y)) for x, y in pts), *style)
            count[key] += 1
            xs, ys = [x for x, _y in pts], [y for _x, y in pts]
            where.setdefault(key, pdf.Rect(min(xs), min(ys), max(xs), max(ys)))
    for w in pdf.page_words(page):
        if any(x.fullmatch(w[4]) for x in ignore):
            continue
        key = ("word", w[4], tuple(map(r, w[:4])))
        count[key] += 1
        where.setdefault(key, pdf.Rect(w[:4]))
    return count, where


def page_changes(old, new, ignore=()):
    """(areas [Rect], pieces that differ) between two pages: the boxes of what only one of them
    draws, grown by GROW and merged where they meet; `ignore` as pieces takes it."""
    a, at_a = pieces(old, ignore)
    b, at_b = pieces(new, ignore)
    gone, added = a - b, b - a
    boxes = [at_a[k] for k in gone] + [at_b[k] for k in added]
    return merged([pdf.Rect(x.x0 - GROW, x.y0 - GROW, x.x1 + GROW, x.y1 + GROW) for x in boxes]), \
        sum(gone.values()) + sum(added.values())


def merged(rects):
    """`rects` with those that meet replaced by their common box, until none meet."""
    out = [pdf.Rect(r) for r in rects]
    changed = True
    while changed:
        changed = False
        keep = []
        for r in sorted(out, key=lambda r: (r.x0, r.y0)):
            for i, k in enumerate(keep):
                if k.intersects(r) or k.contains(r):
                    keep[i] = pdf.Rect(min(k.x0, r.x0), min(k.y0, r.y0), max(k.x1, r.x1), max(k.y1, r.y1))
                    changed = True
                    break
            else:
                keep.append(r)
        out = keep
    return out


def cloud_points(rect, arc=14.0):
    """A revision cloud around `rect`: its outline as bumps about `arc` points long bulging out,
    each a half circle, as a closed list of (x, y)."""
    corners = [(rect.x0, rect.y0), (rect.x1, rect.y0), (rect.x1, rect.y1), (rect.x0, rect.y1)]
    pts = []
    for i in range(4):
        (x0, y0), (x1, y1) = corners[i], corners[(i + 1) % 4]
        length = math.hypot(x1 - x0, y1 - y0)
        n = max(1, round(length / arc))
        ux, uy = (x1 - x0) / length, (y1 - y0) / length
        nx, ny = uy, -ux  # outward, the corners going clockwise on the page (y down)
        for k in range(n):
            ax, ay = x0 + ux * length * k / n, y0 + uy * length * k / n
            half = length / n / 2
            cx, cy = ax + ux * half, ay + uy * half
            for j in range(9):
                t = math.pi * j / 8
                pts.append((cx - ux * half * math.cos(t) + nx * half * math.sin(t),
                            cy - uy * half * math.cos(t) + ny * half * math.sin(t)))
    return pts + pts[:1]


def mark(page, areas):
    """Draw a red revision cloud around each area."""
    shape = page.new_shape()
    for a in areas:
        shape.draw_polyline([pdf.Point(x, y) for x, y in cloud_points(a)])
    shape.finish(color=CLOUD_RED, width=1.5, closePath=False)
    shape.commit()


def compare(old_doc, new_doc, ignore=()):
    """[SheetChange] of every sheet of either print, in the new print's order, then the removed."""
    old_toc, new_toc = pdf.toc(old_doc), pdf.toc(new_doc)
    old_at = {n: i for i, n in old_toc.items()}
    out = []
    for i in sorted(new_toc):
        number = new_toc[i]
        if number not in old_at:
            out.append(SheetChange(number, "new"))
            continue
        areas, n = page_changes(old_doc[old_at[number]], new_doc[i], ignore)
        out.append(SheetChange(number, "changed" if n else "same", areas, n))
    seen = set(new_toc.values())
    out += [SheetChange(n, "removed") for i, n in sorted(old_toc.items()) if n not in seen]
    return out


def write(old_doc, new_doc, sheets, out):
    """The changed sheets of the new print, clouded, and the new ones, to the PDF `out`."""
    at = {n: i for i, n in pdf.toc(new_doc).items()}
    doc, marks = pdf.new_document(), []
    for s in sheets:
        if s.status not in ("changed", "new"):
            continue
        pdf.copy_page(doc, new_doc, at[s.number])
        if s.status == "changed":
            mark(doc[len(doc) - 1], s.areas)
        n = len(s.areas)
        marks.append((f"{s.number} ({n} change{'s' if n != 1 else ''})" if s.status == "changed" else f"{s.number} (new)",
                      len(doc)))
    if not marks:
        return False
    pathlib.Path(out).write_bytes(pdf.finished_bytes(doc, marks))
    return True


def opened(source, folder, name, sheets, epoch, jobs=None):
    """`source` as one PDF document, a page and a bookmark per sheet: itself if it is a PDF; the
    sheets' files in it, joined, if it is a folder; else the model printed to `folder` in a
    process of its own at the time `epoch` (SOURCE_DATE_EPOCH)."""
    source = pathlib.Path(source)
    if source.is_dir():
        doc, marks = pdf.new_document(), []
        for f in sorted(source.glob("*.pdf")):
            one = pdf.open_document(f)
            for i, number in sorted(pdf.toc(one).items()):
                pdf.copy_page(doc, one, i)
                marks.append((number, len(doc)))
        if not marks:
            raise ValueError(f"{source} holds no sheet of rvt-prt's (PDF files bookmarked with their sheet numbers)")
        pdf.set_bookmarks(doc, marks)
        return doc
    if source.suffix.lower() == ".pdf":
        return pdf.open_document(source)
    if not source.is_file():
        raise FileNotFoundError(f"no such file: {source}")
    out = pathlib.Path(folder) / f"{name}.pdf"
    cmd = [sys.executable, "-m", "rvt_prt", "print", str(source), "-o", str(out)]
    for s in sheets or ():
        cmd += ["--sheet", s]
    if jobs:
        cmd += ["-j", str(jobs)]
    done = subprocess.run(cmd, env=dict(os.environ, SOURCE_DATE_EPOCH=str(epoch)), stdout=sys.stderr)  # its summary is not ours
    if done.returncode or not out.is_file():
        raise RuntimeError(f"printing {source.name} failed (exit status {done.returncode})")
    return pdf.open_document(out)


def diff(old, new, out, sheets=None, jobs=None, ignore=()):
    """Compare two versions (models, or prints: a PDF or a folder of them) and write the changed
    and new sheets, clouded, to `out`: [SheetChange] of every sheet, and whether `out` was written
    (no changes: not). `ignore`: patterns (str) of words to leave out of the comparison."""
    import re
    ignore = [re.compile(x) for x in ignore]
    out = pathlib.Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    # beside the output, not in the system's temporary folder (on some systems memory)
    with tempfile.TemporaryDirectory(prefix=".rvt-prt-diff-", dir=out.parent) as tmp:
        epoch = int(time.time())
        old_doc = opened(old, tmp, "old", sheets, epoch, jobs)
        new_doc = opened(new, tmp, "new", sheets, epoch, jobs)
        if not pdf.toc(old_doc) or not pdf.toc(new_doc):
            raise ValueError("a PDF to compare has no sheet bookmarks: give a model, or a print of rvt-prt's")
        changes = compare(old_doc, new_doc, ignore)
        if sheets:
            changes = [c for c in changes if c.number in sheets]
        return changes, write(old_doc, new_doc, changes, out)
