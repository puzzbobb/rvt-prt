"""The sheet's paper: its title block (lines, texts, labels, images) and placed images."""

from .. import pdf
from ..model import pens
from . import state
from .primitives import PT, owner, to_sheet
from .text import draw_text_block, scale_text


def _sheet_scale(scale):
    """A sheet's Scale as its title block prints it: a ratio after a space, " 1 : 100" (all seven
    sheets of a 39-sheet MEP model whose views are at one scale)."""
    text = scale_text(scale)
    return f" {text}" if text.startswith("1 : ") else text


def label_value(param, sheet, project):
    from ..elements import titleblock as T
    f = sheet.fields
    scales = {round(1 / v.scale) for v in sheet.viewports if v.scale}
    path, revs = project.get(T.REVISION_NUMBERS), getattr(sheet, "revisions", ())
    return {
        T.SHEET_NUMBER: sheet.number, T.SHEET_NAME: sheet.name,
        T.SHEET_ISSUE_DATE: f.get("issue_date"),
        T.SHEET_CURRENT_REVISION: T.sheet_revision(path, revs) if path and revs else "",
        T.SHEET_DRAWN_BY: f.get("drawn_by"), T.SHEET_CHECKED_BY: f.get("checked_by"),
        T.PRINT_DATE_TIME: state.PRINT_TIME.strftime("%d/%m/%Y %H:%M:%S"),
        T.SHEET_SCALE: (_sheet_scale(1 / scales.pop()) if len(scales) == 1 else "As indicated") if scales else "",
    }.get(param, getattr(sheet, "custom", {}).get(param) or project.get(param, ""))


def draw_titleblock(page, tb, sheet, project):
    H = page.rect.height
    for im in tb.images:
        (cx, cy), (w, h) = im.centre, im.size
        place_image(page, pdf.Rect((cx - w / 2) * PT, H - (cy + h / 2) * PT, (cx + w / 2) * PT, H - (cy - h / 2) * PT), im.png)
    # each line at its graphics style's annotation pen (pens.py); 0.7 pt where not known
    by_width = {}
    for (x0, y0, x1, y1), pen in zip(tb.lines, getattr(tb, "pens", None) or [None] * len(tb.lines)):
        w = (pens.annotation_width_pt(state.PEN_PATH, pen) if state.PEN_PATH and pen else None) or 0.7
        by_width.setdefault(w, []).append((x0, y0, x1, y1))
    for w, lines in by_width.items():
        shape = page.new_shape()
        for x0, y0, x1, y1 in lines:
            shape.draw_line(pdf.Point(x0 * PT, H - y0 * PT), pdf.Point(x1 * PT, H - y1 * PT))
        shape.finish(color=(0, 0, 0), width=w, closePath=False)
        shape.commit()
    for t in tb.texts:
        tab = getattr(t, "tab", None)
        draw_text_block(page, t.origin, t.width, t.flags, t.lines, t.size_pt, t.family, base=t.base, nominal=t.nominal_pt,
                        width_factor=t.width_factor, tab=tab * PT if tab else None, box_height=t.height * PT)
    from ..elements.titleblock import label_lines
    for l in tb.labels:
        parts = getattr(l, "parts", None)
        lines = label_lines(parts, lambda p: label_value(p, sheet, project)) if parts else \
            [v for v in [label_value(l.param, sheet, project)] if v]
        if lines:
            draw_text_block(page, l.origin, l.width, l.flags, [(v, l.bold, l.italic) for v in lines], l.size_pt, l.family,
                            base=l.base, nominal=l.nominal_pt, width_factor=l.width_factor, box_height=l.height * PT, label=True)


_IMAGE_CACHE = {}  # (id(bytes), state.COLOUR, pixels or None) -> (compact bytes); xrefs per document in _XREFS


_XREFS = {}


def compact_image(data, pixels=None):
    """A compact stream for embedding: TIFF and BMP are decoded and stored as JPEG (photos, no
    alpha) or PNG; JPEG and PNG pass through; in greys for a print in black or grey; scaled to
    `pixels` (width, height) where given (raster_pixels)."""
    key = (id(data), state.COLOUR, pixels)
    if key not in _IMAGE_CACHE:
        if state.COLOUR != "colour":  # Black Lines and Grayscale print images in greys (colours.py)
            from .colours import WEIGHTS
            out = pdf.grey_image(data, WEIGHTS)
        elif data[:3] == b"\xff\xd8\xff" or data[:8] == b"\x89PNG\r\n\x1a\n":
            out = data
        else:
            out = pdf.image_stream(data)
        _IMAGE_CACHE[key] = pdf.resampled_image(out, *pixels) if pixels else out
    return _IMAGE_CACHE[key]


RASTER_DPI = {"low": 72, "medium": 150, "high": 300, "presentation": 600}  # print --raster-quality


def raster_pixels(rect, data):
    """(width, height) pixels an image placed in `rect` (points) is scaled down to at the print's
    raster quality (state.RASTER_DPI), or None: no quality set, or it has no more pixels than that."""
    if not state.RASTER_DPI:
        return None
    w = max(1, round(rect.width / 72 * state.RASTER_DPI))
    h = max(1, round(rect.height / 72 * state.RASTER_DPI))
    have_w, have_h = pdf.image_size(data)
    return (w, h) if have_w > w and have_h > h else None


def place_image(page, rect, data):
    """Embed an image once per document (and size, at a raster quality); later pages reuse its xref."""
    doc = page.parent
    if not hasattr(doc, "_xrefs"):
        doc._xrefs = {}
    pixels = raster_pixels(rect, data)
    key = (id(data), pixels)
    if key in doc._xrefs:
        pdf.insert_image(page, rect, xref=doc._xrefs[key])
    else:
        doc._xrefs[key] = xref = pdf.insert_image(page, rect, stream=compact_image(data, pixels))
        _deflated(page, xref, data, pixels)


def _deflated(page, xref, data, pixels=None):
    """An image's raw pixels (and alpha) stored deflated, from the model's cache: PyMuPDF keeps a
    PNG's pixels raw, and deflating them when each print is written cost Snowdon's M001, four
    2550 x 3300 images, 0.9 of its 2 s. Keyed by the image's own bytes."""
    import hashlib
    import zlib
    from ..core import diskcache
    xrefs = pdf.raw_image_xrefs(page, xref)
    if not xrefs or state.PEN_PATH is None:
        return
    key = hashlib.sha1(data).hexdigest()[:16] + ("" if state.COLOUR == "colour" else "_grey") \
        + (f"_{pixels[0]}x{pixels[1]}" if pixels else "")
    packed = diskcache.cached(state.PEN_PATH, f"image_{key}", ("paper", "pdf"),
                              lambda: [zlib.compress(pdf.image_stream_bytes(page, x)) for x in xrefs])
    if len(packed) == len(xrefs):
        for x, z in zip(xrefs, packed):
            pdf.set_deflated(page, x, z)


def draw_images(page, v, images):
    """Images owned by the viewport's view (or, for the sheet's own 'viewport', the sheet)."""
    if not (v.view_basis and v.view_origin and v.crop):
        return 0
    H = page.rect.height
    n = 0
    for im in images:
        if im.owner_view != owner(v) or im.instance_id in v.hidden_elements:
            continue
        x, y = to_sheet(v, im.centre)
        w, h = im.size[0] * v.scale, im.size[1] * v.scale
        try:
            place_image(page, pdf.Rect((x - w / 2) * PT, H - (y + h / 2) * PT, (x + w / 2) * PT, H - (y - h / 2) * PT), im.data)
            n += 1
        except Exception:
            pass
    return n
