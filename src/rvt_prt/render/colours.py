"""Revit's print colour options (Print Setup, Appearance > Colors): Color, as the model's pens
and fills give it; Black Lines, every text, line, pattern line and edge that is not white printed
black, and raster images and solid fills in greys; Grayscale, everything in greys. Revit's help
names what each does; the grey of a colour is not documented, so it is the luma of ITU-R BT.601
(0.299 R + 0.587 G + 0.114 B), what most printers' greyscale is. White stays white in both, so
that masking regions still hide what lies under them. Halftone (a linked model's, LINK_GREY) stays
its grey in Black Lines too, as in Revit's prints of a halftone background: blackened, Snowdon
M101's 1,884 lines of linked architecture drowned out its ductwork.

A page is made grey once it is drawn (state.COLOUR, apply), whichever module set its colours;
images when they are embedded (paper.compact_image, by the same weights); and the linked models' linework recorded
for DWFx (pool.sheet_drawing) by prim.

Thin lines (state.THIN_LINES, rvt-prt's own, as Revit's Thin Lines view switch shows a view on
screen): every line of the page, and of the recorded linework, at one width, the thinnest Revit
prints (pens.MIN_PT, 0.24 pt). Not the model's pen 1: test02's annotation pen 1 is 0.85 pt,
thicker than most of its lines (0.28 and 0.37 pt). A width of 0 (the thinnest the device draws)
stays 0.
"""
from .. import pdf
from . import state
from ..model.pens import MIN_PT
from .linework import LINK_GREY

MODES = ("colour", "black", "grey")
WHITE = 0.999  # each of r, g, b at least this is white
WEIGHTS = (0.299, 0.587, 0.114)  # BT.601 luma, of lines, fills, text and images alike


def luminance(rgb):
    return sum(w * c for w, c in zip(WEIGHTS, rgb))


def line(rgb):
    """A line's or text's grey: black unless white or halftone (Black Lines), else its luminance."""
    if state.COLOUR == "black" and not all(abs(c - h) < 0.005 for c, h in zip(rgb, LINK_GREY)):
        return 1.0 if min(rgb) >= WHITE else 0.0
    return luminance(rgb)


def apply(page):
    """The page's colours as state.COLOUR asks: lines and text by `line`, fills their luminance."""
    if state.COLOUR != "colour":
        pdf.grey_colours(page, line, luminance, line)
    if state.THIN_LINES:
        pdf.line_widths(page, MIN_PT)


def prim(p):
    """A recorded drawing.Prim with its stroke and fill colours made grey, and its width thin, as
    `apply` does."""
    if state.THIN_LINES and p.width:
        p.width = MIN_PT
    if state.COLOUR != "colour":
        if p.colour is not None:
            p.colour = (line(p.colour),) * 3
        if p.fill is not None:
            p.fill = (luminance(p.fill),) * 3
    return p
