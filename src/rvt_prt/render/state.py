"""What one print shares across the sheets it draws: set by pool.write (the level elevations by
model.py) before any sheet is drawn, read by the drawing modules as state.NAME. Forked workers
inherit it."""
import datetime
import os


def _print_time():
    """The Date/Time Stamp label's value: now, or SOURCE_DATE_EPOCH's time (seconds since 1970,
    the reproducible-builds convention), so that two prints stamp the same time
    (rvt-prt diff prints both versions of a model so)."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH", "").strip()
    if epoch.isdigit():
        return datetime.datetime.fromtimestamp(int(epoch))
    return datetime.datetime.now()


STOREYS_FT = {}  # level elevations by name (levels.read), set by model.py
PRINT_TIME = _print_time()  # the Date/Time Stamp label's value
SHOW_CROP = False  # draw viewport crop frames (Revit does not print them), for checking
COLOUR = "colour"  # "black" (Revit's Black Lines) or "grey" (Grayscale): the page's colours made grey once drawn (colours.py)
LAYERS = False  # PDF layers by what is drawn, the model's lines by category (layers.py)
PLACED_VIEWS = None  # with Hide unreferenced view tags: the views on a sheet, whose marks alone are drawn (annotate.datum_marks)
VIEW_SHEETS = {}  # {view id: (its sheet's number, its detail number)} of the views on the model's sheets: what marks name
HALFTONE_THIN = False  # Replace halftone with thin lines: a halftone link's lines black, at the thinnest pen (linework.draw_links)
LINKS_BLUE = False  # View links in blue: the linked models' lines blue (linework.draw_links)
RASTER_DPI = None  # Raster quality: images scaled down to this many pixels an inch as placed (paper.raster_pixels); None as embedded
PAPER = None  # (paper size, orientation, zoom, placement) a PDF's sheets are put on paper by (placement.place); None: each page the sheet
IMAGE_DPI = None  # an image print's pixels an inch (formats/image.py); None its DEFAULT_DPI
RASTER = False  # Raster processing: each page an image (sheet.draw_sheet), at RASTER_DPI or 300
THIN_LINES = False  # every line one thin width, the thinnest Revit prints, 0.24 pt (colours.apply); default: each its pen's
CLEAN_LINES = False  # lines chained, corners mitred, patterns run on around corners (primitives.clean_ops); default: as Revit prints
DOC_INFO = None  # a finished PDF's document information (pdf.document_info: date, producer, ... pdfa); "titled": titles filled (pool._info)
STAMPS = {}  # {sheet number: its plot stamp's text} by print --stamp (sheetparams.texts); drawn by sheet.draw_sheet
WATERMARKS = {}  # {sheet number: its watermark's text} by print --watermark
FILE_NAMES = {}  # {sheet number: its own file's name, no extension} by print --name (sheetparams.file_names); none: "<number> - <name>"
NO_SECTION_LINES = False  # sections and elevations drawn without their model linework: a sheet too heavy with it (pool._parallel)

PEN_PATH = None  # the model whose Object Styles and pen table give line weights
HIDDEN = {}  # {view id: BuiltInCategory ids the view hides}
FILTER_LOOKS = {}  # {view id: [(filters.Filter, filters.Look)] of the filters it draws otherwise}
FLAT = set()  # the ids of the views in solid colours, the Consistent Colors style (surfaces.py)
HIDDEN_FILTERS = {}  # {view id: [filters.Filter] the view hides}

LINK_ITEMS = []  # [(linkgeom.meshes(source), {material: cut pattern grids}, symbols, stair edges)] per source (host, links)
TAGGED = {}  # {element id: ([linkgeom.Item], [Footprint])} of the model's tagged elements (annotate.tagged_elements)
GRIDS = []  # grids.read()
GRID_TYPES = {}  # grids.grid_types()
PLAN_VIEWS = set()  # DBViewPlan ids: the views that draw grids
REGIONS = []  # fills.read()
INVISIBLE = set()  # CurveElem ids drawn in <Invisible lines>
SHEET_ANNOTATIONS = []  # families.sheet_annotations()
SYMBOL_VALUES = {}  # {instance id: {parameter id: text}} of those the views' filters test (filters.symbol_values)
DETAILS_BY_VIEW = None  # (curves, annotate.details_by_view of REGIONS, curves, SHEET_ANNOTATIONS)
TAG_SYMBOLS = {}  # {tag family symbol id: TitleBlock-like symbol}
ROOM_TAGS = []  # roomtags.read()
DIMENSIONS = []  # dimensions.read()
LEGENDS = {}  # legends.read(): {legend view id: its components}
IMPORTS = []  # imports.read(): CAD files
ROOM_TAG_STYLE = None  # roomtags.TagStyle

RECORD = None  # [drawing.Prim] while a sheet is drawn for export: link linework is recorded, not stroked
RECORD_META = {}  # {group: {"element", "family", "category"}} of the recorded linework
