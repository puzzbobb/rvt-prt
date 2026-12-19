"""Every use of PyMuPDF, the PDF library, goes through this module: no other module imports it.

PyMuPDF is licensed AGPL-3.0 (or commercially, by Artifex). Kept here, it can be replaced by a
permissive library (ReportLab to write, pypdfium2 to read) by reimplementing this module alone,
the names below and the methods rvt_prt calls on what they return:

Writing (render/, formats/drawing.from_page, render/pool):
- Document (new_document, open_document, copy_page): new_page(width=, height=), insert_pdf(doc), len(),
  indexing and iteration over pages; Page.parent is its document.
- Page: rect, mediabox, set_mediabox(Rect), new_shape(), insert_text(point, text, fontname=,
  fontsize=, color=, morph=(Point, Matrix)).
  Matrix(degrees) a rotation, Matrix(a, b, c, d, e, f) any.
- Shape: draw_line(p, q), draw_polyline([Point]), draw_rect(Rect), draw_circle(Point, r),
  finish(color=, fill=, width=, closePath=, lineCap=, dashes=, even_odd=), commit().
- Point(x, y) (.x, .y), Rect(x0, y0, x1, y1) (x0..y1, width, height, tl/tr/br/bl, |), Matrix(degrees).
- Layers: layer(page, name) (a with block), layer_ops(page, name, operators), order_layers(doc, order).
- Images: image_size, resampled_image(bytes, w, h). Colours: grey_colours(page, stroke, fill, text), grey_image(bytes).
  Line widths: line_widths(page, width).
- Font (font_from_file, builtin_font, char_advance): name, buffer, is_bold, is_italic, has_glyph(ord(c)),
  text_length(text, fontsize=).

Links (render/links): add_links, page_links. Paper (render/placement): place_on_paper, rasterise_page,
stamp, watermark. Images (formats/image): page_strips, page_jpeg.

Reading (metrics/, formats/drawing.read_pdf, tests): open_document, toc, page_text, page_words,
page_drawings, page_text_dict, rasterise, write_png.

PDF space here is PyMuPDF's: points, y down from the page's top.
"""
import bisect
import contextlib
import re

import numpy as np

import pymupdf
from pymupdf import mupdf

Point = pymupdf.Point
Rect = pymupdf.Rect
Matrix = pymupdf.Matrix


# --- documents ---------------------------------------------------------------------------------

def new_document():
    """An empty PDF document."""
    return pymupdf.open()


def open_document(source):
    """A PDF document from a path or from its bytes."""
    if isinstance(source, (bytes, bytearray)):
        return pymupdf.open("pdf", source)
    return pymupdf.open(str(source))


def document_bytes(doc):
    """The document as PDF bytes, unfinished (a worker's page, merged later)."""
    return doc.tobytes()


def finished_bytes(doc, bookmarks, links=None, layer_order=None, info=None):
    """The document as its file's bytes: `bookmarks` [(title, page number from 1)] at level 1,
    `links` as add_links takes them, its layers listed by `layer_order` (order_layers), its
    document information `info` (document_info), only the glyphs used of each embedded font
    (the library's subsetting, then _subset_cff: needs fontTools), unused objects dropped."""
    doc.set_toc([[1, title, page] for title, page in bookmarks])
    add_links(doc, links)
    if layer_order is not None:
        order_layers(doc, layer_order)
    if info:
        document_info(doc, info)
    shown = pymupdf.TOOLS.mupdf_display_errors()
    pymupdf.TOOLS.mupdf_display_errors(False)  # a font it cannot subset is said on stderr; left whole, then _subset_cff
    try:
        doc.subset_fonts()
    except Exception:
        pass
    finally:
        pymupdf.TOOLS.mupdf_display_errors(shown)
    _subset_cff(doc)
    # zlib a little below its default effort: plan pages written 2.3 times as fast, 5% larger
    return doc.tobytes(garbage=1, deflate=True, compression_effort=50)


def _subset_cff(doc):
    """Each OpenType font with CFF outlines (FontFile3 /OpenType) the PDF library left whole,
    subset by fontTools to the glyphs its text draws, their ids kept (the pages' codes are glyph
    ids: Identity-H). The library's own subsetting fails on such a font ("format error: Index
    bounds"): Noto Sans CJK, which text set in a fallback font is drawn in (fonts.covering), was
    embedded whole, 13.7 MB of each page of an MEP model's schematics with one "∅" on it (0.36 MB
    subset)."""
    if not any(f[1] == "otf" and "+" not in f[3] for page in doc for f in page.get_fonts()):
        return  # nearly every page: fontTools not imported in each sheet's process (2 s of 60 sheets' 10)
    import io
    try:
        from fontTools import subset, ttLib
    except ImportError:
        return
    used = None
    for x in range(1, doc.xref_length()):
        if doc.xref_get_key(x, "Type")[1] != "/FontDescriptor" or "+" in doc.xref_get_key(x, "FontName")[1]:
            continue  # not a font, or subset already (its name tagged)
        kind, ref = doc.xref_get_key(x, "FontFile3")
        if kind != "xref" or doc.xref_get_key(int(ref.split()[0]), "Subtype")[1] != "/OpenType":
            continue
        stream = int(ref.split()[0])
        try:
            # its bounds not worked out again (the descriptor's FontBBox is the PDF's): 0.2 s of a page's 0.65
            font = ttLib.TTFont(io.BytesIO(doc.xref_stream(stream)), lazy=True, recalcBBoxes=False)
            if used is None:  # {font name: glyph ids} of the text drawn, its fonts named as their PostScript names
                used = {}
                for page in doc:
                    for span in page.get_texttrace():
                        used.setdefault(span["font"], set()).update(c[1] for c in span["chars"])
            gids = used.get(font["name"].getDebugName(6))
            if not gids:
                continue
            options = subset.Options()
            options.retain_gids, options.notdef_outline, options.layout_features, options.name_IDs = True, True, [], []
            options.drop_tables += LAYOUT_TABLES
            sub = subset.Subsetter(options)
            sub.populate(gids=sorted(gids))
            sub.subset(font)
            out = io.BytesIO()
            font.save(out)
        except Exception:  # noqa: BLE001 - left whole, drawn the same
            continue
        doc.update_stream(stream, out.getvalue())
        _tag_subset(doc, x, sorted(gids))



# what a PDF's text does not read of an OpenType font (its glyphs are placed by the page, written
# vertically by no text here): subset with the rest, 0.15 s of Noto Sans CJK's 0.65 and 20 KB
LAYOUT_TABLES = ["GSUB", "GPOS", "GDEF", "BASE", "JSTF", "MATH", "VORG", "vhea", "vmtx"]


def _tag_subset(doc, descriptor, gids):
    """A subset font's names tagged as the PDF format asks (six capitals and "+"): its descriptor's
    FontName, and the BaseFont of the CIDFont naming it and of the font naming that."""
    import hashlib
    digest = hashlib.sha1(repr(gids).encode()).digest()
    tag = "".join(chr(65 + b % 26) for b in digest[:6]) + "+"
    named = {descriptor}
    for x in range(1, doc.xref_length()):
        if doc.xref_get_key(x, "FontDescriptor")[1] == f"{descriptor} 0 R":
            named.add(x)
            named |= {y for y in range(1, doc.xref_length()) if doc.xref_get_key(y, "DescendantFonts")[1] == f"[{x} 0 R]"}
    for x in named:
        key = "FontName" if x == descriptor else "BaseFont"
        kind, name = doc.xref_get_key(x, key)
        if kind == "name":
            with contextlib.suppress(ValueError):  # a name PyMuPDF will not set: left untagged
                doc.xref_set_key(x, key, "/" + tag + name[1:].replace("#", "#23").replace(" ", "#20"))


def joined_bytes(pages, bookmarks, links=None, layer_order=None, info=None):
    """Finished documents (finished_bytes, as bytes) joined in order into one file's bytes, with
    `bookmarks` [(title, page number from 1)], `links` (add_links), the pages' layers made one
    per name (order_layers) and the document information `info` (document_info): nothing is
    subset or deflated again."""
    doc = new_document()
    for b in pages:
        doc.insert_pdf(open_document(b))
    doc.set_toc([[1, title, page] for title, page in bookmarks])
    add_links(doc, links)
    if layer_order is not None:
        order_layers(doc, layer_order)
    if info:
        document_info(doc, info)
    return doc.tobytes(garbage=1, deflate=True)


def document_info(doc, info):
    """The document's information (its Info dictionary) from `info`, a dict: "date" (a datetime,
    local where it has no time zone) its creation and modification dates, "producer", and where
    given "title", "author", "subject", "keywords", "creator". With "pdfa", what PDF/A-2b adds
    (formats/pdfa.py): the XMP packet repeating them, an sRGB output intent, and the print flag on
    each annotation (its links), which PDF/A requires."""
    when = info["date"]
    when = when.astimezone() if when.tzinfo is None else when
    minutes = round(when.utcoffset().total_seconds() / 60)
    sign, minutes = "+" if minutes >= 0 else "-", abs(minutes)
    pdf_date = when.strftime("D:%Y%m%d%H%M%S") + f"{sign}{minutes // 60:02d}'{minutes % 60:02d}'"
    text = {k: info.get(k) or "" for k in ("title", "author", "subject", "keywords", "creator", "producer")}
    doc.set_metadata({**text, "creationDate": pdf_date, "modDate": pdf_date})
    if not info.get("pdfa"):
        return
    from .formats import pdfa
    xmp_date = when.strftime("%Y-%m-%dT%H:%M:%S") + f"{sign}{minutes // 60:02d}:{minutes % 60:02d}"
    doc.set_xml_metadata(pdfa.xmp(*(text[k] for k in ("title", "author", "subject", "keywords", "creator", "producer")),
                                  xmp_date))
    icc = doc.get_new_xref()
    doc.update_object(icc, "<</N 3>>")
    doc.update_stream(icc, pdfa.srgb_profile())
    intent = doc.get_new_xref()
    doc.update_object(intent, f"<</Type/OutputIntent/S/GTS_PDFA1/OutputConditionIdentifier({pdfa.SRGB})"
                              f"/Info({pdfa.SRGB})/DestOutputProfile {icc} 0 R>>")
    doc.xref_set_key(doc.pdf_catalog(), "OutputIntents", f"[{intent} 0 R]")
    for page in doc:
        for xref in page.annot_xrefs():
            doc.xref_set_key(xref[0], "F", "4")  # Print


_PLACED = "RvtPrtPlaced"  # a placed page's property list (resources): /M the matrix its drawing was placed by


def place_on_paper(page, width, height, matrix):
    """Put what the page draws on paper of `width` x `height` points: everything moved by
    `matrix` (a, b, c, d, e, f: from its PDF space, y up, to the paper's), the page's boxes the
    paper's. The matrix is kept with the page for add_links."""
    page.wrap_contents()
    doc = page.parent
    cm = " ".join(f"{v:.6g}" for v in matrix)
    pymupdf.TOOLS._insert_contents(page, f"q {cm} cm\n".encode(), False)  # before everything
    pymupdf.TOOLS._insert_contents(page, b"\nQ\n", True)
    page.set_mediabox(Rect(0, 0, width, height))
    # in the page's resources, which joining documents (insert_pdf) copies, as its own keys not
    xref = doc.get_new_xref()
    doc.update_object(xref, f"<</M[{cm}]>>")
    page._set_resource_property(_PLACED, xref)


def rasterise_page(page, dpi, grey=False, strip_pixels=16_000_000):
    """Replace what the page draws by an image of it at `dpi` (greys with `grey`): drawn in strips
    across the page of at most `strip_pixels` each, each deflated as it is made, so that a large
    sheet never has its whole image in memory at once (an A0 at 300 dpi is 140 megapixels). The
    page keeps its boxes and its place_on_paper matrix; its text, fonts and layers go."""
    import zlib
    doc = page.parent
    r = page.rect
    zoom = dpi / 72
    rows = max(1, int(strip_pixels // max(1, round(r.width * zoom))))
    step = rows / zoom
    strips, y = [], r.y0
    while y < r.y1 - 1e-6:
        clip = Rect(r.x0, y, r.x1, min(r.y1, y + step))
        pix = page.get_pixmap(matrix=Matrix(zoom, zoom), clip=clip, colorspace=pymupdf.csGRAY if grey else pymupdf.csRGB,
                              alpha=False)
        strips.append((clip, pix.width, pix.height, pix.n, zlib.compress(pix.samples, 6)))
        y += step
    kept = [(name, xref) for name, xref in page._get_resource_properties() if name == _PLACED]
    for xref in page.get_contents():
        doc.update_stream(xref, b"")
    doc.xref_set_key(page.xref, "Resources", "<<>>")
    for name, xref in kept:
        page._set_resource_property(name, xref)
    for clip, w, h, n, data in strips:
        # the strip's image object written here, its pixels deflated already, then placed
        xref = doc.get_new_xref()
        doc.update_object(xref, f"<</Type/XObject/Subtype/Image/Width {w}/Height {h}/BitsPerComponent 8"
                                f"/ColorSpace/{'DeviceGray' if n == 1 else 'DeviceRGB'}>>")
        doc.update_stream(xref, data, compress=False)
        doc.xref_set_key(xref, "Filter", "/FlateDecode")  # after: update_stream takes a stream as not filtered
        page.insert_image(clip, xref=xref, keep_proportion=False)


def page_strips(page_bytes, dpi, grey=False, strip_pixels=16_000_000):
    """The first page of the PDF `page_bytes` drawn at `dpi` on white, in strips across it of at
    most `strip_pixels` each, top first: yields (width, height, samples), samples a strip's rows
    of RGB (grey: one byte) pixels. Each strip's edges lie on whole pixels, so the strips meet
    without a seam and their heights add up to the page's."""
    doc = open_document(page_bytes)
    page = doc[0]
    r = page.rect
    zoom = dpi / 72
    height = max(1, round(r.height * zoom))
    rows = max(1, int(strip_pixels // max(1, round(r.width * zoom))))
    for top in range(0, height, rows):
        clip = Rect(r.x0, r.y0 + top / zoom, r.x1, r.y0 + min(height, top + rows) / zoom)
        pix = page.get_pixmap(matrix=Matrix(zoom, zoom), clip=clip, colorspace=pymupdf.csGRAY if grey else pymupdf.csRGB,
                              alpha=False)
        yield pix.width, pix.height, pix.samples


def page_jpeg(page_bytes, dpi, grey=False, quality=90):
    """The first page of the PDF `page_bytes` as a JPEG file's bytes at `dpi`, on white: drawn
    whole, as a JPEG is written in one piece."""
    page = open_document(page_bytes)[0]
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY if grey else pymupdf.csRGB, alpha=False)
    return pix.tobytes("jpg", jpg_quality=quality)


STAMP_PT = 6.0  # a plot stamp's text height: small, as plotters' stamps are
STAMP_MARGIN_PT = 9.0  # from the paper's left and bottom edges (1/8 in), within a printer's unprinted margin's reach
WATERMARK_GREY = 0.5
WATERMARK_OPACITY = 0.2  # the drawing seen through it


_STAMP_FONT = "RvtPrtStamp"


def _latin(text):
    """`text` as the stamp's Helvetica shows it (Latin-1): others as "?"."""
    return text.encode("latin-1", "replace").decode("latin-1")


def _stamp_font(page):
    """The stamp's and watermark's font on the page: MuPDF's Helvetica, embedded (subset when the
    page is finished), as PDF/A requires of every font."""
    page.insert_font(fontname=_STAMP_FONT, fontbuffer=pymupdf.Font("helv").buffer)
    return _STAMP_FONT


def stamp(page, text):
    """A plot stamp: `text` in one line along the page's foot, from its lower left corner, black
    Helvetica STAMP_PT high."""
    r = page.rect
    page.insert_text(Point(r.x0 + STAMP_MARGIN_PT, r.y1 - STAMP_MARGIN_PT), _latin(text), fontsize=STAMP_PT,
                     fontname=_stamp_font(page), color=(0, 0, 0))


def watermark(page, text):
    """`text` across the page along its diagonal from lower left to upper right, in grey
    Helvetica seen through (WATERMARK_OPACITY), as long as two thirds of the diagonal."""
    import math
    text = _latin(text)
    r = page.rect
    length = pymupdf.Font("helv").text_length(text, fontsize=1)
    if not length:
        return
    diagonal = math.hypot(r.width, r.height)
    size = 2 / 3 * diagonal / length
    angle = math.degrees(math.atan2(r.height, r.width))
    centre = Point(r.x0 + r.width / 2, r.y0 + r.height / 2)
    start = Point(centre.x - 2 / 3 * diagonal / 2, centre.y + size * 0.35)  # the text's middle at the centre
    page.insert_text(start, text, fontsize=size, fontname=_stamp_font(page), color=(WATERMARK_GREY,) * 3,
                     fill_opacity=WATERMARK_OPACITY, morph=(centre, Matrix(angle)))


def _placed(page):
    """The matrix place_on_paper placed the page's drawing by, as a Matrix, or None."""
    doc = page.parent
    for name, xref in page._get_resource_properties():
        if name == _PLACED:
            kind, value = doc.xref_get_key(xref, "M")
            if kind == "array":
                return Matrix(*map(float, value.strip("[]").split()))
    return None


def add_links(doc, links):
    """Links to pages, `links` {page index: [((x0, y0, x1, y1), target, (x, y) or None)]} in the
    pages' PDF space (y up), a target a page index of `doc` or another PDF file's name (its first
    page): each opens its target page with that point at the top left of the window, or at the
    page's top left. A page's PDF space stays where it was drawn when its media box is moved or
    cut (render.sheet), so the boxes and points are turned into the pages' present coordinates
    here, as PyMuPDF takes them (another file's point it writes as given: its PDF space)."""
    for i, items in (links or {}).items():
        page = doc[i]
        m = page.transformation_matrix
        placed = _placed(page)
        if placed is not None:  # drawn, then placed on paper (place_on_paper)
            m = placed * m
        for box, to, at in items:
            if isinstance(to, str):
                name = to.replace("(", "\\(").replace(")", "\\)")  # PyMuPDF writes it unescaped in a PDF string
                # where on another file's page its drawing was placed is not known here: its top
                at = None if placed is not None else at
                page.insert_link({"kind": pymupdf.LINK_GOTOR, "from": Rect(box) * m, "file": name, "page": 0,
                                  "to": Point(at) if at is not None else Point(0, 0), "zoom": 0})
                continue
            to_placed = _placed(doc[to])
            to_m = doc[to].transformation_matrix if to_placed is None else to_placed * doc[to].transformation_matrix
            dest = Point(at) * to_m if at is not None else Point(0, 0)
            page.insert_link({"kind": pymupdf.LINK_GOTO, "from": Rect(box) * m, "page": to, "to": dest, "zoom": 0})


def page_links(page):
    """[(Rect on the page, target, Point on it)] of the page's links to pages: a target a page
    index of its document, or (file name, page index) of another file's."""
    from urllib.parse import unquote
    out = []
    for lk in page.get_links():
        if lk.get("kind") == pymupdf.LINK_GOTO:
            out.append((Rect(lk["from"]), lk["page"], Point(lk.get("to") or (0, 0))))
        elif lk.get("kind") == pymupdf.LINK_GOTOR:
            # MuPDF reads the file's name back as a URI ("%20" for a space)
            out.append((Rect(lk["from"]), (unquote(lk.get("file") or ""), lk.get("page")), Point(lk.get("to") or (0, 0))))
    return out


def copy_page(doc, src, index):
    """Append page `index` of the document `src` to `doc`."""
    doc.insert_pdf(src, from_page=index, to_page=index)


def set_bookmarks(doc, bookmarks):
    """The document's bookmarks: [(title, page number from 1)] at level 1."""
    doc.set_toc([[1, title, page] for title, page in bookmarks])


def toc(doc):
    """{page index: title} of the document's bookmarks."""
    return {page - 1: title for _level, title, page in doc.get_toc()}


# --- drawing -----------------------------------------------------------------------------------

def stroke_raw(page, operators):
    """Append raw content-stream operators (str, balanced q / Q) to the page: thousands of
    segments at once, where a Shape costs about 0.15 ms a segment."""
    pymupdf.TOOLS._insert_contents(page, operators.encode(), True)


# --- layers (optional content) ------------------------------------------------------------------

def _layer_tag(page, name):
    """The page's resource name of the layer `name` (an OCG of its document, made once)."""
    doc = page.parent
    made = doc.__dict__.setdefault("_rvt_layers", {})
    xref = made.get(name)
    if xref is None:
        xref = made[name] = doc.add_ocg(name, on=True)
    tag = f"L{xref}"
    page._set_resource_property(tag, xref)
    return tag


def layer_ops(page, name, operators):
    """Content-stream `operators` (str) marked as on the layer `name`, for stroke_raw."""
    return f"/OC /{_layer_tag(page, name)} BDC\n{operators}\nEMC\n"


@contextlib.contextmanager
def layer(page, name):
    """What the block adds to the page's content (each addition a content stream of its own,
    PyMuPDF's and stroke_raw's) marked as on the layer `name`."""
    page.wrap_contents()  # first: its q and Q outside any layer
    before = len(page.get_contents())
    yield
    new = page.get_contents()[before:]
    if new:
        doc = page.parent
        doc.update_stream(new[0], b"/OC /%s BDC\n" % _layer_tag(page, name).encode() + doc.xref_stream(new[0]))
        pymupdf.TOOLS._insert_contents(page, b"\nEMC\n", True)


def order_layers(doc, order):
    """The document's layers made one per name and listed as `order` (a function of the names
    used, giving the list a reader shows: names, and [label, names...] for a group). Pages joined
    from several documents (insert_pdf) bring each their own; the first of a name is kept."""
    first, used = {}, []
    for page in doc:
        for tag, xref in page._get_resource_properties():
            if "/Type/OCG" not in doc.xref_object(xref, compressed=True):
                continue
            name = doc.xref_get_key(xref, "Name")[1]
            if name not in first:
                first[name] = xref
                used.append(name)
            if first[name] != xref:
                page._set_resource_property(tag, first[name])
    if not used:
        return
    esc = lambda n: "(" + n.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"  # noqa: E731
    shown = lambda items: "[" + " ".join(f"{first[i]} 0 R" if isinstance(i, str) else  # noqa: E731
                                         "[" + esc(i[0]) + " " + " ".join(f"{first[n]} 0 R" for n in i[1:]) + "]"
                                         for i in items) + "]"
    refs = " ".join(f"{first[n]} 0 R" for n in used)
    doc.xref_set_key(doc.pdf_catalog(), "OCProperties",
                     f"<</OCGs[{refs}]/D<</Name(Layers)/Order{shown(order(used))}/ON[{refs}]/OFF[]>>>>")


def polyline_ops(page, parts, color, width=1, fill=None, cap=0, close=False, even_odd=False, dashes=None):
    """The content-stream operators of a Shape that draws each of `parts` (lists of (x, y), page
    coordinates, y down) with draw_polyline and is finished with these arguments, as PyMuPDF
    writes them (its points through MuPDF's single-precision transform, its numbers in MuPDF's
    %g), for one stroke_raw of many: a Shape costs 0.5 ms (a 3D view's 2,800: 1.4 s). `even_odd`:
    filled by the even-odd rule (f*), so that a part inside another is a hole. `dashes`: finish's
    (a dash array and phase, "[6 4] 0")."""
    import numpy as np
    m = ~page.transformation_matrix
    g = pymupdf.mupdf.fz_format_double
    f32 = np.float32
    a, b, c, d, e, f = (f32(v) for v in (m.a, m.b, m.c, m.d, m.e, m.f))
    out, last = [], None
    for part in parts:
        xy = np.asarray(part, dtype=np.float64).reshape(-1, 2).astype(f32)
        x32, y32 = xy[:, 0], xy[:, 1]  # fz_transform_point, in float: a part at once, the same
        # float32 sums as point by point (1.9 s of a 39-sheet MEP model's 15,183 calls)
        px, py = (x32 * a + y32 * c + e).tolist(), (x32 * b + y32 * d + f).tolist()
        for i in range(1 if len(part) and tuple(part[0]) == last else 0, len(px)):
            out.append(f"{g('%g', px[i])} {g('%g', py[i])} {'m' if i == 0 else 'l'}\n")
        last = tuple(part[-1])
    if not out:
        return ""
    body = "".join(out)
    if width != 1 and width != 0:
        body += g("%g", width) + " w\n"
    if cap:
        body = f"{cap} J\n" + body
    if dashes not in (None, "", "[] 0"):
        body = f"{dashes} d\n" + body
    if close:
        body += "h\n"
    colour = " ".join(g("%g", c) for c in color) + " RG " if color else ""
    if fill is not None:
        body += colour + " ".join(g("%g", c) for c in fill) + " rg " + ("B" if color else "f") + ("*\n" if even_odd else "\n")
    else:
        body += colour + "S\n"
    return "\nq\n" + body + "Q\n"


_WRAPPED = set()
_wrap_contents = pymupdf.Page.wrap_contents


def _wrap_once(self):
    """PyMuPDF re-counts the page's whole content stream on every Shape.commit (14 s of a 72 s
    sheet); everything drawn here is balanced, so once per page is enough."""
    key = (id(self.parent), self.xref)
    if key not in _WRAPPED:
        _WRAPPED.add(key)
        _wrap_contents(self)


pymupdf.Page.wrap_contents = _wrap_once  # type: ignore[method-assign]


_NUMBER = rb"[-+]?(?:\d+\.?\d*|\.\d+)"
# a colour operator and its operands: RG / rg (RGB), G / g (grey), K / k (CMYK), as PyMuPDF and
# render write them (no colour spaces, patterns or shadings)
_COLOUR_OP = re.compile(rb"(?<![^\s\[\]()<>{}/%])((?:" + _NUMBER + rb"\s+){1,4})(RG|rg|G|g|K|k)(?![^\s\[\]()<>{}/%])")
_TEXT_OBJECT = re.compile(rb"(?<![^\s])(BT|ET)(?![^\s])")
_WIDTH_OP = re.compile(rb"(?<![^\s\[\]()<>{}/%])(" + _NUMBER + rb")\s+w(?![^\s\[\]()<>{}/%])")


def _rgb(values):
    if len(values) == 1:
        return (values[0],) * 3
    if len(values) == 4:
        c, m, y, k = values
        return (1 - min(1.0, c + k), 1 - min(1.0, m + k), 1 - min(1.0, y + k))
    return tuple(values)


def grey_colours(page, stroke, fill, text):
    """Every colour the page's content sets made a grey: `stroke`, `fill` and `text` (the fill of
    text, set between BT and ET) each take an (r, g, b) in 0..1 and give a grey level in 0..1.
    The page's text is written in hex strings (insert_text, PyMuPDF's), so no operator is looked
    for inside a string."""
    doc = page.parent
    want = {b"RG": 3, b"rg": 3, b"G": 1, b"g": 1, b"K": 4, b"k": 4}

    def recoloured(chunk, in_text):
        def one(m):
            values = [float(v) for v in m.group(1).split()]
            op = m.group(2)
            if len(values) != want[op]:
                return m.group(0)
            to = stroke if op.isupper() else text if in_text else fill
            return b"%s %s" % (_format_g(to(_rgb(values))).encode(), b"G" if op.isupper() else b"g")
        return _COLOUR_OP.sub(one, chunk)

    for xref in page.get_contents():
        data = doc.xref_stream(xref)
        if not data:
            continue
        parts, in_text, out = _TEXT_OBJECT.split(data), False, []
        for part in parts:
            if part in (b"BT", b"ET"):
                in_text = part == b"BT"
                out.append(part)
            else:
                out.append(recoloured(part, in_text))
        doc.update_stream(xref, b"".join(out))


def line_widths(page, width):
    """Every line width the page's content sets (its `w` operators) made `width` (points), but
    a width of 0, the thinnest the device draws, kept. As in grey_colours, the page's text is in
    hex strings, so no operator is looked for inside a string."""
    doc, to = page.parent, b"%s w" % _format_w(width).encode()

    def one(m):
        return m.group(0) if float(m.group(1)) == 0 else to
    for xref in page.get_contents():
        data = doc.xref_stream(xref)
        if data:
            doc.update_stream(xref, _WIDTH_OP.sub(one, data))


def _format_w(v):
    return f"{v:.4g}"


def _format_g(v):
    return f"{max(0.0, min(1.0, v)):.4g}"


def drawn_boxes(page):
    """[Rect] of everything drawn on the page so far."""
    return [Rect(r) for _kind, r in page.get_bboxlog()]


# --- fonts -------------------------------------------------------------------------------------

def font_from_file(path):
    return pymupdf.Font(fontfile=str(path))


MISSING_ADVANCE = 0.5  # half an em: a character's advance when no font MuPDF has can measure it


def char_advance(font, ch):
    """`ch`'s advance in `font` at size 1, as Font.text_length gives it: MuPDF's own fonts measure
    a character `font` lacks. Where the one it takes cannot be read (the browser version's
    PyMuPDF has most of them left out, web/stage.py), MISSING_ADVANCE, not an error."""
    try:
        return font.text_length(ch, fontsize=1)
    except pymupdf.mupdf.FzErrorBase:
        return MISSING_ADVANCE


def builtin_font(name):
    """One of the library's own fonts: "helv", "hebo", "heit", "hebi" (Helvetica), "cjk"."""
    return pymupdf.Font(name)


def page_font_names(page):
    """The names of the fonts the page has embedded: read from the page once, then kept with it
    (_text_state), embed_font adding to them."""
    st = _text_state(page)
    if st["names"] is None:
        st["names"] = {f[4] for f in page.get_fonts()}
    return st["names"]


def embed_font(page, name, path=None, buffer=None):
    """Embed a font in the page under `name`, from its file or its bytes (once per document)."""
    if path:
        xref = page.insert_font(fontname=name, fontfile=path)
    else:
        xref = page.insert_font(fontname=name, fontbuffer=buffer)
    st = _text_state(page)
    st["xrefs"][name] = xref
    if st["names"] is not None:
        st["names"].add(name)
    font = pymupdf.Font(fontfile=path) if path else pymupdf.Font(fontbuffer=buffer)
    _glyph_ids(page.parent)[xref] = _GlyphIds(font)
    try:
        _plain_text_map(page.parent, xref, font)
    except Exception:  # noqa: BLE001 - the text is drawn the same; only what is read back of it differs
        pass


class _GlyphIds:
    """A font's glyph ids by character code, as getTJstr reads them (glyphs[code][0]), looked up
    as asked: doc.get_char_widths worked out every code up to the highest a line holds, for each
    document, a curly quote or a dash 8,200 of them (4.1 s of an MEP model's 60 sheets' 42 s
    drawing them, profiled)."""

    def __init__(self, font):
        self.font, self.ids = font, {}

    def __getitem__(self, code):
        got = self.ids.get(code)
        if got is None:
            got = self.ids[code] = (self.font.has_glyph(code), 0.0)  # fz_encode_character, as get_char_widths
        return got


def _glyph_ids(doc):
    """{font xref: _GlyphIds} of the fonts embed_font embedded in `doc`."""
    held = getattr(doc, "_rvt_glyph_ids", None)
    if held is None:
        held = doc._rvt_glyph_ids = {}
    return held


def _text_state(page):
    """What insert_text and the font lookups keep of a page while it is drawn: its height and crop
    box position as a Shape reads them, its fonts' names and xrefs. Dropped when its media box is
    set (_set_mediabox)."""
    st = getattr(page, "_rvt_text", None)
    if st is None:
        st = {"names": None, "xrefs": {}, "height": page.mediabox_size.y, "x": page.cropbox_position.x,
              "y": page.cropbox_position.y}
        page._rvt_text = st
    return st


_set_mediabox_orig = pymupdf.Page.set_mediabox


def _set_mediabox(self, rect):
    self.__dict__.pop("_rvt_text", None)
    return _set_mediabox_orig(self, rect)


pymupdf.Page.set_mediabox = _set_mediabox  # type: ignore[method-assign]


def insert_text(page, point, text, fontname="helv", fontsize=11, color=None, rotate=0, morph=None, **other):
    """page.insert_text as PyMuPDF writes it (Shape.insert_text then commit: the same operators,
    in a content stream of their own), for one line in a font embedded in the page, without what
    each call cost there: a Shape reading the media box and the page's fonts scanned to find the
    font again (36.7 s of a 39-sheet MEP model's 79 s profiled print, 22,695 lines). Anything else
    (several lines, other options) goes to PyMuPDF's."""
    lines = text.splitlines() if isinstance(text, str) else None
    st = _text_state(page)
    xref = st["xrefs"].get(fontname)
    if other or not lines or len(lines) != 1 or xref is None:
        return page.insert_text(point, text, fontname=fontname, fontsize=fontsize, color=color, rotate=rotate,
                                morph=morph, **other)
    doc = page.parent
    info = pymupdf.CheckFontInfo(doc, xref)
    if info is None:
        return page.insert_text(point, text, fontname=fontname, fontsize=fontsize, color=color, rotate=rotate, morph=morph)
    fontdict = info[1]
    maxcode = max(ord(c) for c in text)
    simple, bfname = fontdict["simple"], fontdict["name"]
    lazy = _glyph_ids(doc).get(xref) if not simple and fontdict["ordering"] < 0 else None
    glyphs = lazy if lazy is not None else doc.get_char_widths(xref, maxcode + 1) if maxcode > 255 else fontdict["glyphs"]
    tj = pymupdf.getTJstr(text, None if simple and bfname not in ("Symbol", "ZapfDingbats") else glyphs, simple,
                          fontdict["ordering"])
    fmt = pymupdf._format_g
    height, x, y = st["height"], st["x"], st["y"]
    point = pymupdf.Point(point)
    if pymupdf.CheckMorph(morph):
        m1 = pymupdf.Matrix(1, 0, 0, 1, morph[0].x + x, height - morph[0].y - y)
        cm = fmt(pymupdf.JM_TUPLE(~m1 * morph[1] * m1)) + " cm\n"
    else:
        cm = ""
    rot = rotate
    if rot % 90 != 0:
        raise ValueError("bad rotate value")
    rot %= 360
    top, left = height - point.y - y, point.x + x
    if rot == 90:
        left, top = height - point.y - y, -point.x - x
        cm += "0 1 -1 0 0 0 cm\n"
    elif rot == 270:
        left, top = -height + point.y + y, point.x + x
        cm += "0 -1 1 0 0 0 cm\n"
    elif rot == 180:
        left, top = -point.x - x, -height + point.y + y
        cm += "-1 0 0 -1 0 0 cm\n"
    ops = f"\nq\nBT\n{cm}1 0 0 1 {fmt((left, top))} Tm\n/{fontname} {fmt(fontsize)} Tf "
    if color is not None:
        ops += pymupdf.ColorCode(color, "c") + pymupdf.ColorCode(color, "f")
    ops += tj + "TJ" + "\nET\nQ\n"
    # lines drawn one after another share a content stream, while it is still the page's last: a
    # stream each, made, compressed and the page's balance counted again for each, was 7.7 s of an
    # MEP model's 60 sheets' 42 s drawing them (18,077 lines, profiled). The stream holds a buffer
    # each line is appended to, which reading it and writing the file see as it is: the run
    # rewritten whole for each line, and the page's /Contents read as text to find its last, were
    # 4.5 s of their 43 s. Left uncompressed while it grows; the file's writing compresses it
    # (finished_bytes, joined_bytes).
    run = st.get("run")
    if run is not None and _last_contents(st, page) == run[0]:
        mupdf.fz_append_string(run[1], ops)
        mupdf.pdf_dict_put_int(run[2], mupdf.PDF_ENUM_NAME_Length, run[1].m_internal.len)
        return 1
    page.wrap_contents()
    xref = pymupdf.TOOLS._insert_contents(page, b" ", True)
    pdf = pymupdf._as_pdf_document(doc)
    buf, obj = mupdf.fz_new_buffer(len(ops)), mupdf.pdf_new_indirect(pdf, xref, 0)
    mupdf.fz_append_string(buf, ops)
    mupdf.pdf_update_stream(pdf, obj, buf, 0)  # kept, not copied: later lines appended to it
    st["run"] = (xref, buf, obj)
    return 1


def _last_contents(st, page):
    """The xref of the page's last content stream, from its /Contents as MuPDF holds it: as text
    (xref_get_key), the whole array written out for each line; page.get_contents walks it in
    Python."""
    contents = mupdf.pdf_dict_get(st.get("obj") or st.setdefault("obj", pymupdf._as_pdf_page(page).obj()),
                                  mupdf.PDF_ENUM_NAME_Contents)
    if mupdf.pdf_is_array(contents):
        n = mupdf.pdf_array_len(contents)
        return mupdf.pdf_to_num(mupdf.pdf_array_get(contents, n - 1)) if n else None
    return mupdf.pdf_to_num(contents) or None


_BF = re.compile(rb"<([0-9A-Fa-f]{4})>\s*<([0-9A-Fa-f]{4})>\s*<([0-9A-Fa-f]{4})>")


def _plain_text_map(doc, xref, font):
    """Make the embedded font's glyphs read back as the plain characters that draw them. A glyph
    many characters share is given one of them in the font's ToUnicode map, and not the plain one:
    Trebuchet MS's hyphen read back as U+2010 and Arial's as the soft hyphen U+00AD, so that
    "7765328-33-M" was not found by a search, nor copied as typed. Each printable ASCII character
    is mapped again, after the ranges (the later entry is the one readers take)."""
    kind, ref = doc.xref_get_key(xref, "ToUnicode")
    if kind != "xref":
        return
    cmap_xref = int(ref.split()[0])
    stream = doc.xref_stream(cmap_xref)
    if not stream or b"endcmap" not in stream:
        return
    wanted = {}  # glyph -> the printable ASCII character it draws (the first, where several do)
    for cp in range(0x20, 0x7F):
        gid = font.has_glyph(cp)
        if gid:
            wanted.setdefault(gid, cp)
    reads = {}  # of those glyphs, the character each reads back as now (the last entry naming it)
    gids = sorted(wanted)  # each range's found by bisection: each range against each glyph was 1.4 s of 60 sheets' 43
    for lo, hi, uni in _BF.findall(stream):
        lo, hi, uni = int(lo, 16), int(hi, 16), int(uni, 16)
        for k in range(bisect.bisect_left(gids, lo), bisect.bisect_right(gids, hi)):
            reads[gids[k]] = uni + gids[k] - lo
    again = {gid: cp for gid, cp in wanted.items() if reads.get(gid) != cp}
    if not again:
        return
    block = b"%d beginbfchar\n" % len(again) + b"".join(b"<%04x> <%04x>\n" % item for item in sorted(again.items())) + b"endbfchar\n"
    head, tail = stream.rsplit(b"endcmap", 1)
    doc.update_stream(cmap_xref, head + block + b"endcmap" + tail)


# --- images ------------------------------------------------------------------------------------

def image_stream(data):
    """An image's bytes (TIFF, BMP, ...) as PNG when it has alpha, else JPEG (quality 85)."""
    pix = pymupdf.Pixmap(data)
    return pix.tobytes("png") if pix.alpha else pix.tobytes("jpeg", jpg_quality=85)


def grey_image(data, weights=(0.299, 0.587, 0.114)):
    """An image's bytes as a greyscale image's, each pixel the sum of its r, g, b by `weights`
    (MuPDF's own conversion is its colour management's, red 200, 30, 30 grey 104 against 81 so): PNG
    when it has alpha, else JPEG (quality 85)."""
    pix = pymupdf.Pixmap(data)
    if pix.colorspace is None or pix.colorspace.n != 3:
        pix = pymupdf.Pixmap(pymupdf.csRGB, pix)
    px = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.width, pix.n).astype(np.float32)
    grey = np.clip(np.rint(px[..., :3] @ np.asarray(weights, np.float32)), 0, 255).astype(np.uint8)
    if pix.alpha:
        grey = np.dstack([grey, px[..., 3].astype(np.uint8)])
    out = pymupdf.Pixmap(pymupdf.csGRAY, pix.width, pix.height, np.ascontiguousarray(grey).tobytes(), bool(pix.alpha))
    return out.tobytes("png") if pix.alpha else out.tobytes("jpeg", jpg_quality=85)


def image_size(data):
    """(width, height) in pixels of an image's bytes."""
    pix = pymupdf.Pixmap(data)
    return pix.width, pix.height


def resampled_image(data, width, height):
    """An image's bytes scaled to `width` x `height` pixels (PNG when it has alpha, else JPEG,
    quality 85)."""
    pix = pymupdf.Pixmap(pymupdf.Pixmap(data), width, height, None)
    return pix.tobytes("png") if pix.alpha else pix.tobytes("jpeg", jpg_quality=85)


def insert_image(page, rect, stream=None, xref=None):
    """Place an image in `rect`, stretched to it, from its bytes or an image already in the
    document (its xref); the xref."""
    if xref is not None:
        return page.insert_image(rect, xref=xref, keep_proportion=False)
    return page.insert_image(rect, stream=stream, keep_proportion=False)


def raw_image_xrefs(page, xref):
    """The xrefs of the image `xref` and of its soft mask (alpha) that are stored uncompressed:
    PyMuPDF keeps a PNG's pixels raw, to be deflated when the file is written."""
    doc = page.parent
    out = []
    for x in (xref, _ref(doc.xref_get_key(xref, "SMask"))):
        if x and doc.xref_get_key(x, "Filter")[0] == "null":
            out.append(x)
    return out


def _ref(key):
    kind, value = key
    return int(value.split()[0]) if kind == "xref" else 0


def image_stream_bytes(page, xref):
    """An xref's stream as stored."""
    return page.parent.xref_stream_raw(xref)


def set_deflated(page, xref, data):
    """Store `data`, deflated already, as the xref's stream: writing the file leaves it as it is."""
    doc = page.parent
    doc.update_stream(xref, data, compress=False)
    doc.xref_set_key(xref, "Filter", "/FlateDecode")


# --- reading -----------------------------------------------------------------------------------

def page_text(page):
    """The page's text."""
    return page.get_text()


def page_words(page):
    """[(x0, y0, x1, y1, word, ...)] of the page's words."""
    return page.get_text("words")


def page_text_dict(page):
    """The page's text as blocks / lines / spans (PyMuPDF's "dict" layout)."""
    return page.get_text("dict")


def page_drawings(page):
    """The page's vector paths (PyMuPDF's get_drawings layout: items "l", "c", "re", "qu")."""
    return page.get_drawings()


def rasterise(page, dpi, gray=False):
    """The page as a uint8 array, (height, width, 3) RGB or (height, width) grey, white
    background."""
    pix = page.get_pixmap(dpi=dpi, colorspace=pymupdf.csGRAY if gray else pymupdf.csRGB, alpha=False)
    a = np.frombuffer(pix.samples, np.uint8).reshape(pix.height, pix.stride)[:, :pix.width * pix.n]
    return a if gray else a.reshape(pix.height, pix.width, 3)


def write_png(rgb, path):
    """A (height, width, 3) uint8 array to a PNG file."""
    h, w = rgb.shape[:2]
    pymupdf.Pixmap(pymupdf.csRGB, w, h, np.ascontiguousarray(rgb, np.uint8).tobytes(), False).save(str(path))
