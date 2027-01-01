"""One sheet as one PDF page: everything on it, in Revit's drawing order."""

from .. import pdf
from ..model import pens
from . import colours, layers, state
from .cad import draw_imports
from .primitives import PT
from .text import put_text, scale_text, text_len
from .linework import draw_devices, draw_legend, draw_links, draw_model, draw_model_3d, draw_section, in_colours
from .annotate import draw_datums, draw_details, draw_dimensions, draw_grids, draw_notes, draw_room_tags, draw_tags, draw_titleblock_fills
from .paper import draw_images, draw_titleblock
from .tables import draw_schedule


def draw_sheet(doc, sheet, footprints=None, notes=None, tags=None, axes=None, curves=None, titleblock=None, project=None, images=None, schedules=None,
               fit=True):
    w, h = sheet.size
    page = doc.new_page(width=w * PT, height=h * PT)
    H = page.rect.height
    P = lambda x, y: pdf.Point(x * PT, H - y * PT)
    if titleblock is not None:
        with layers.of(page, layers.TITLE_BLOCK):
            draw_titleblock_fills(page, sheet)
            draw_titleblock(page, titleblock, sheet, project or {})
    # viewport crop frames: Revit does not print them; state.SHOW_CROP draws them for checking
    shape = page.new_shape()
    for v in (sheet.viewports if state.SHOW_CROP else []):
        if v.frame:
            x0, y0, x1, y1 = v.frame
            shape.draw_rect(pdf.Rect(P(x0, y1), P(x1, y0)))
    shape.finish(color=(0.6, 0.6, 0.6), width=0.5, dashes="[6 4] 0")
    shape.commit()
    from ..geometry import sections
    # a drafting view shows no model: drawn as a plan at the origin, a schematic's had the whole
    # building's pipework across its sheet at 1:1 (an MEP model's 41 schematics)
    model = [v for v in sheet.viewports if not v.drafting]
    for v in sheet.viewports + ([sheet.as_viewport()] if sheet.view_id else []):  # behind the model (m_background)
        draw_imports(page, v, state.IMPORTS)
    for v in model:  # linked models first, under the host's elements
        if sections.is_section(v):
            if not state.NO_SECTION_LINES:
                draw_section(page, v, state.LINK_ITEMS)
        else:
            draw_links(page, v, state.LINK_ITEMS, footprints or ())
    for v in sheet.viewports:
        draw_legend(page, v, state.LEGENDS)
    if footprints:
        with layers.of(page, layers.MODEL):
            for v in model:
                if sections.is_section(v):
                    continue  # drawn from the model's geometry (draw_section)
                if v.camera and not v.view_range and not (v.view_basis and abs(v.view_basis[2][2]) > 0.999):
                    draw_model_3d(page, v, footprints)
                else:
                    draw_model(page, v, [] if in_colours(v) else footprints)
    own = [sheet.as_viewport()] if sheet.view_id else []
    with layers.of(page, layers.SCHEDULES):
        for so in schedules or []:
            if so.owner_view == sheet.view_id:
                draw_schedule(page, so)
    if images:
        with layers.of(page, layers.IMAGES):
            for v in sheet.viewports + own:
                draw_images(page, v, images)
    with layers.of(page, layers.DETAILS):
        for v in model:
            draw_devices(page, v, state.LINK_ITEMS)
        made = state.DETAILS_BY_VIEW  # made once for these curves before the sheets are drawn (pool.write)
        draw_details(page, sheet, state.REGIONS, curves, state.SHEET_ANNOTATIONS,
                     made[1] if made is not None and made[0] is curves else None)
    # over the views' regions: a site plan's masking region hides the CAD survey under its building,
    # and Revit prints the grids across it
    with layers.of(page, layers.GRIDS):
        draw_datums(page, model)
        draw_grids(page, model, state.GRIDS)
    if state.DIMENSIONS:
        with layers.of(page, layers.DIMENSIONS):
            for v in sheet.viewports + own:
                draw_dimensions(page, v, state.DIMENSIONS)
    if notes:
        with layers.of(page, layers.TEXT):
            for v in sheet.viewports + own:
                draw_notes(page, v, notes)
    with layers.of(page, layers.TAGS):
        for v in sheet.viewports:
            draw_room_tags(page, v, state.ROOM_TAGS)
        if tags:
            for v in sheet.viewports:
                draw_tags(page, v, tags, axes or {})
    with layers.of(page, layers.TITLES):
        _draw_titles(page, sheet, P)
    colours.apply(page)
    if titleblock is None and fit:
        fit_to_content(page)  # a printed page; a sheet_drawing keeps sheet coordinates
    elif fit:
        # Revit's page is the sheet and 0.24 pt more across, the sheet centred in it (Snowdon
        # 3024.24 pt for 42 in, its edge lines at x 0.12 pt; test02 1224.24 pt for 17 in); from
        # the paper's left and bottom edges, where those are not the sheet origin (Golden Nugget's,
        # an A3 cover's frame)
        r, x0, y0 = page.mediabox, sheet.left * PT, sheet.bottom * PT
        page.set_mediabox(pdf.Rect(r.x0 + x0 - PAGE_EXTRA_PT / 2, r.y0 + y0, r.x1 + x0 + PAGE_EXTRA_PT / 2, r.y1))
    if fit:
        from . import placement
        placement.place(page)  # on the print's paper, where it sets one
        if sheet.number in state.WATERMARKS:  # on the paper, over the drawing, under the stamp
            pdf.watermark(page, state.WATERMARKS[sheet.number])
        if sheet.number in state.STAMPS:
            pdf.stamp(page, state.STAMPS[sheet.number])
        if state.RASTER:  # Raster processing: the page an image at the raster quality
            pdf.rasterise_page(page, state.RASTER_DPI or RASTER_DEFAULT_DPI, grey=state.COLOUR != "colour")
    return page


def _draw_titles(page, sheet, P):
    """The viewports' titles: each its title family's, else a detail circle, a line and labels."""
    # viewport titles, as Revit prints them (M101): a detail circle of radius 0.125 in whose right
    # edge is m_labelOrigin, the title line from there for m_labelLength, the view name 0.079 in in
    # and 0.034 in above the line, the scale 0.167 in below it, all Arial 12.5 pt
    # A viewport type without a title family draws the extension line alone (oracle/testfamily).
    titled = [v for v in sheet.viewports if v.show_title and v.title_family is not None]
    # a viewport type's view title family, where its document is read: its lines and labels at
    # the label origin, the detail number, the view's Title on Sheet (else its name) and its
    # other labels' view parameters filled in
    from ..elements import families
    from .annotate import _draw_family
    drawn = set()
    for v in titled:
        title = families.view_title(state.PEN_PATH, v.title_family) if state.PEN_PATH and v.title_family not in (None, -1) else None
        if title is None:
            continue
        curves, texts = title
        value = lambda p, v=v: v.detail if p == families.VIEW_DETAIL_NUMBER else (getattr(v, "title", "") or v.view_name) \
            if p == families.VIEW_TITLE else (getattr(v, "params", {}) or {}).get(p, "")
        lx, ly = v.label_origin
        _draw_family(page, lambda p, lx=lx, ly=ly: (lx + p[0], ly + p[1]), curves, families.view_title_texts(texts, value))
        drawn.add(id(v))
    titled = [v for v in titled if id(v) not in drawn]
    r = 0.125 / 12
    shape = page.new_shape()
    for v in titled:
        lx, ly = v.label_origin
        shape.draw_circle(P(lx - r, ly), r * PT)
    shape.finish(color=(0, 0, 0), width=0.5, closePath=False)
    shape.commit()
    # the extension line: the viewport type's line weight, annotation pen 1 by default (its
    # parameter is not stored when left so: Snowdon 0.24 pt, test02 0.85 pt)
    shape = page.new_shape()
    for v in sheet.viewports:
        if v.show_title and v.title_line:
            lx, ly = v.label_origin
            shape.draw_line(P(lx, ly), P(lx + v.label_length, ly))
    line_w = (pens.annotation_width_pt(state.PEN_PATH, 1) if state.PEN_PATH else None) or 0.5
    shape.finish(color=(0, 0, 0), width=line_w, closePath=False)
    shape.commit()
    for v in titled:
        lx, ly = v.label_origin
        w = text_len(v.detail, "helv", 12.5)
        put_text(page, (P(lx - r, ly).x - w / 2, P(lx, ly).y + 0.054 * 72), v.detail, fontsize=12.5, fontname="helv")
        put_text(page, P(lx + 0.079 / 12, ly + 0.034 / 12), v.view_name, fontsize=12.5, fontname="helv")
        put_text(page, P(lx + 0.079 / 12, ly - 0.167 / 12), scale_text(v.scale), fontsize=12.5, fontname="helv")


PAGE_EXTRA_PT = 0.24
RASTER_DEFAULT_DPI = 300  # a raster print's pixels an inch with no raster quality set (paper.RASTER_DPI's high)


NO_TITLEBLOCK_MARGIN_PT = 18  # not decoded: Revit pads its own sheet extents (oracle/testfamily)


def fit_to_content(page):
    """A sheet without a title block has no paper: Revit's page is the sheet's extents (the
    viewports and what else is on it). Here: the page moved and cut to what was drawn, plus a
    margin."""
    boxes = pdf.drawn_boxes(page)
    if not boxes:
        return
    box = boxes[0]
    for r in boxes[1:]:
        box |= r
    m, H = NO_TITLEBLOCK_MARGIN_PT, page.mediabox.height
    page.set_mediabox(pdf.Rect(box.x0 - m, H - box.y1 - m, box.x1 + m, H - box.y0 + m))


def sheet_numbers(doc):
    """{page index: sheet number} from the bookmarks write() sets."""
    return pdf.toc(doc)
