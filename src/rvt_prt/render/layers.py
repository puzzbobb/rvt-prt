"""PDF layers (optional content) by what a sheet draws, for `print --layers`: a reader turns each
on and off. The model's linework goes on a layer per Revit category (its elements' BuiltInCategory,
as DXF layers are named: core.categories), its cut-pattern hatching on Hatching; the rest of the
sheet by the part of draw_sheet that draws it. Off by default (state.LAYERS): Revit's PDFs have no
layers, and with them a reader draws each layer's lines apart.

The order a reader lists them in is the sheet's, with the model categories in name order under a
label of their own, Other model lines last (`order`).
"""
import contextlib
import re

from .. import pdf
from . import state

TITLE_BLOCK = "Title block"
GRIDS = "Grids and levels"
MODEL = "Model"  # the host's elements drawn as footprints (draw_model, draw_model_3d)
HATCHING = "Hatching"
SCHEDULES = "Schedules"
IMAGES = "Images"
IMPORTS = "Imported CAD"
IMPORTED = -2000196  # the category every MasterImportSymbol gives: what draws on IMPORTS
DETAILS = "Details and symbols"
TEXT = "Text"
TAGS = "Tags"
DIMENSIONS = "Dimensions"
TITLES = "Viewport titles"
SHEET = (TITLE_BLOCK, GRIDS, MODEL, HATCHING, SCHEDULES, IMAGES, IMPORTS, DETAILS, DIMENSIONS, TEXT, TAGS, TITLES)
CATEGORIES = "Model categories"  # the label the categories are listed under


OTHER = "Other model lines"  # the categories core.categories has no name for


def category(cat):
    """A model category's layer name: its BuiltInCategory's ('Duct Fitting'), or OTHER for one
    core.categories does not name (the model stores no names of built-in categories, nor do
    Revit's DWFx prints of Snowdon: 28 of its categories so)."""
    from ..core import categories
    if cat == IMPORTED:
        return IMPORTS
    if cat not in categories.MODEL and cat not in categories.OST:
        return OTHER
    return re.sub(r"(?<=[a-z])(?=[A-Z])", " ", categories.name(cat))


@contextlib.contextmanager
def of(page, name):
    """What the block draws on `page`, on the layer `name` (when state.LAYERS)."""
    if not state.LAYERS:
        yield
        return
    with pdf.layer(page, name):
        yield


def _operators(ops):
    """The operators of `ops` in order: strokes (render.primitives.stroke_ops), and fills between
    them, which are operators already."""
    from .primitives import stroke_ops
    out, run = [], []
    for op in ops:
        if isinstance(op, str):
            out += [stroke_ops(run), op]
            run = []
        else:
            run.append(op)
    return "".join([*out, stroke_ops(run)])


def stroke(page, ops, names):
    """_operators of `ops` (render.primitives strokes, and fills) on the page, each on the layer of
    its name in `names` (one per stroke or fill), a layer's in the order first met; without
    state.LAYERS, all at once."""
    if not state.LAYERS:
        text = _operators(ops)
        if text:
            pdf.stroke_raw(page, text)
        return
    by = {}
    for op, name in zip(ops, names):
        by.setdefault(name, []).append(op)
    for name, group in by.items():
        text = _operators(group)
        if text:
            pdf.stroke_raw(page, pdf.layer_ops(page, name, text))


def order(names) -> list:
    """A reader's list of the layers `names`: the sheet's in SHEET's order, the categories in name
    order where Model is, under their label."""
    names = set(names)
    cats = sorted(names - set(SHEET), key=lambda n: (n == OTHER, n.lower()))
    out: list = []
    for n in SHEET:
        if n in names:
            out.append(n)
        if n == MODEL and cats:
            out.append([CATEGORIES, *cats])
    return out

def listing():
    """pdf.finished_bytes' and joined_bytes' `layer_order`: `order` when the print has layers."""
    return order if state.LAYERS else None
