"""How far each line of our text starts from the same line in Revit's PDF, in points.

python -m rvt_prt.metrics.placement ours.pdf oracle_dir

The ink score allows 2 pixels at 50 dpi, 2.9 points, so a text a point out of place scores as if it
were in it; this does not. A line is compared with the nearest of the same words within REACH; the
two pages are laid centre on centre, Revit's being rounded up to a whole 0.24 points.
"""
import collections
import pathlib
import statistics
import sys

from rvt_prt import pdf  # absolute: this file is also run as a script

REACH = 6.0
WITHIN = (0.05, 0.1, 0.25, 0.5, 1.0)


def lines(page):
    """[(words, x, y, font, size, whether it reads level)] of a page, about its centre, y down."""
    out = []
    cx, cy = page.rect.width / 2, page.rect.height / 2
    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            words = " ".join("".join(s["text"] for s in line["spans"]).split())
            if words:
                first = line["spans"][0]
                out.append((words, first["origin"][0] - cx, first["origin"][1] - cy, first["font"].split("+")[-1],
                            round(first["size"], 1), abs(line["dir"][0] - 1) < 1e-4))
    return out


def offsets(ours, theirs):
    """[(along the line, across it, Revit's font and size)] of our lines that Revit has too."""
    by = collections.defaultdict(list)
    for words, x, y, font, size, _level in theirs:
        by[words].append((x, y, font, size))
    out = []
    for words, x, y, _font, _size, level in ours:
        near = min(by.get(words, ()), key=lambda q: abs(x - q[0]) + abs(y - q[1]), default=None)
        if near and abs(x - near[0]) + abs(y - near[1]) <= REACH:
            dx, dy = x - near[0], y - near[1]
            out.append((dx, dy, near[2:]) if level else (dy, dx, near[2:]))
    return out


def main(ours_path, oracle):
    ours, total, all_ = pdf.open_document(ours_path), 0, []
    toc = pdf.toc(ours)
    revit = {p.stem: p for p in sorted(pathlib.Path(oracle).glob("*.pdf"))}
    for i, page in enumerate(ours):
        for name in ({toc[i]} if i in toc else set(pdf.page_text(page).split())) & revit.keys():
            mine = lines(page)
            total += len(mine)
            all_ += offsets(mine, lines(pdf.open_document(revit[name])[0]))
    if not all_:
        print("no line of ours is on a sheet of Revit's")
        return
    off = [max(abs(a), abs(b)) for a, b, _f in all_]
    print(f"{len(all_)} of our {total} lines on Revit's; within " + ", ".join(f"{w:g} pt {sum(o <= w for o in off) / len(off):.1%}" for w in WITHIN)
          + f"; mean {statistics.fmean(off):.3f} pt")
    fonts = collections.defaultdict(list)
    for a, b, font in all_:
        fonts[font].append((a, b))
    for (font, size), got in sorted(fonts.items(), key=lambda t: -len(t[1])):
        along, across = (statistics.median(v[k] for v in got) for k in (0, 1))
        print(f"  {font} {size:g}: {len(got)} lines, median {along:+.2f} along, {across:+.2f} across (down)")


if __name__ == "__main__":
    main(*sys.argv[1:3])
