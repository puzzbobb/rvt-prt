"""A print's settings, together: what Revit's Print Setup offers (colours, Hide unreferenced view
tags, Replace halftone with thin lines, View links in blue, Raster processing, Raster quality, Paper size, Orientation, Zoom, Paper placement) and rvt-prt's own (clean lines,
thin lines, layers, file names, plot stamp, watermark, document information, PDF/A). RevitModel.render_to_pdf and render_to_dwfx take them as keyword arguments or
as one PrintSettings; `rvt-prt print` from its options.

Each setting not given takes its environment variable's value where it has one (ENV), else its
default, which prints as Revit does with its Print Setup's defaults. Settings save to a JSON file
and load from one (`print --save-settings`, `--settings`), as Revit's print setups are saved by
name: a loaded file's settings stand in for the environment's.
"""
import dataclasses
import os
import pathlib

FILE_VERSION = 1  # of the settings file's layout
COLOURS = ("colour", "black", "grey")
RASTER_QUALITIES = ("low", "medium", "high", "presentation")


@dataclasses.dataclass
class PrintSettings:
    colour: str = "colour"  # "colour", "black" (Black Lines) or "grey" (Grayscale): render/colours.py
    clean_lines: bool = False  # lines chained, corners mitred, patterns run on (render/primitives.clean_ops)
    thin_lines: bool = False  # every line at one thin width, the thinnest Revit prints (render/colours.apply)
    layers: bool = False  # PDF layers by what is drawn (render/layers.py)
    file_name: str | None = None  # a sheet's own file's name from its fields (sheetparams.file_name)
    date_format: str | None = None  # <d>'s format in names, .NET tokens ("yy-MM-dd"): sheetparams.date_text; None yyyy-MM-dd
    invalid_char: str | None = None  # what replaces the characters a file name cannot hold; None "_"
    hide_unreferenced_tags: bool = False  # the marks of views on no sheet not drawn (datums.plan_marks)
    halftone_thin_lines: bool = False  # a halftone link's lines black and thin, not grey
    links_blue: bool = False  # the linked models' lines blue
    paper: str | None = None  # a paper size the sheets are put on ("A1", "841x594mm"): render/placement.py; None the sheet's
    orientation: str | None = None  # "auto" (the sheet's), "portrait", "landscape"
    zoom: str | None = None  # "fit" (Fit to page, the default with a paper) or a percentage ("50")
    placement: str | None = None  # "center" (the default) or "X,Y" of the sheet's lower left corner on the paper ("10mm,10mm")
    raster: bool = False  # Raster processing: each PDF page an image at the raster quality (300 dpi without one)
    raster_quality: str | None = None  # "low", "medium", "high", "presentation": images at 72 to 600 dpi; None as embedded
    image_dpi: int | None = None  # an image print's (-f png, jpg, tif) pixels an inch: formats/image.py; None its DEFAULT_DPI
    pdf_info: bool = False  # the PDF's title, subject and keywords from the project and its sheets (pool.info)
    pdf_author: str | None = None  # the PDF's author; None none
    pdfa: bool = False  # PDF/A-2b: XMP, an sRGB output intent, links' print flags (pdf.document_info); no layers
    stamp: str | None = None  # a plot stamp's text along each page's foot, fields as file_name's (sheetparams.filled); None none
    watermark: str | None = None  # a watermark's text across each page, fields as file_name's; None none

    @classmethod
    def of(cls, base=None, **given):
        """Settings: those `given` (a None is not given), else `base`'s, else the environment's
        (ENV), else the defaults; ValueError for a value a setting cannot take, TypeError for a
        name no setting has."""
        names = {f.name for f in dataclasses.fields(cls)}
        unknown = set(given) - names
        if unknown:
            raise TypeError(f"no print setting named {', '.join(sorted(unknown))} (there are {', '.join(sorted(names))})")
        out = dataclasses.replace(base) if base is not None else cls()
        if base is None:
            for name, (var, parse) in ENV.items():
                if os.environ.get(var):
                    setattr(out, name, parse(os.environ[var]))
        for name, value in given.items():
            if value is not None:
                setattr(out, name, value)
        out.check()
        return out

    def check(self):
        if self.colour not in COLOURS:
            raise ValueError(f"not a colour option: {self.colour!r} (one of {', '.join(COLOURS)})")
        if self.invalid_char and (len(self.invalid_char) > 1 or not (self.invalid_char.isalnum() or self.invalid_char in " -_.()")):
            raise ValueError(f"not a character a file name can hold: {self.invalid_char!r} (a letter, digit, space, - _ . ( or ), or none)")
        from .render import placement
        placement.check(self.paper, self.orientation, self.zoom, self.placement)
        if self.image_dpi is not None and not (isinstance(self.image_dpi, int) and 10 <= self.image_dpi <= 1200):
            raise ValueError(f"not an image resolution: {self.image_dpi!r} (pixels an inch, 10 to 1200)")
        if self.raster_quality is not None and self.raster_quality not in RASTER_QUALITIES:
            raise ValueError(f"not a raster quality: {self.raster_quality!r} (one of {', '.join(RASTER_QUALITIES)})")

    def save(self, path):
        """Write the settings to a JSON file (`print --save-settings`), every setting by name."""
        import json
        data = {"rvt-prt print settings": FILE_VERSION, **dataclasses.asdict(self)}
        pathlib.Path(path).write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    @classmethod
    def load(cls, path):
        """Settings from a file `save` wrote (`print --settings`): those it names, the defaults for
        the rest; ValueError for a file that is not one, or a setting it cannot take."""
        import json
        try:
            data = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
        except json.JSONDecodeError as e:
            raise ValueError(f"{path} is not a settings file (not JSON: {e})") from None
        if not isinstance(data, dict) or "rvt-prt print settings" not in data:
            raise ValueError(f"{path} is not a settings file of rvt-prt's (rvt-prt print --save-settings writes one)")
        data.pop("rvt-prt print settings")
        try:
            return cls.of(cls(), **data)
        except TypeError as e:
            raise ValueError(f"{path}: {e}") from None

    def apply(self, fmt):
        """Set the drawing modules' state (render/state.py) for a print in `fmt` ("pdf", "dwfx", or
        an image's, drawn as a PDF page: "png", "jpg", "tif")."""
        from .render import state
        state.IMAGE_DPI = self.image_dpi
        image = fmt in ("png", "jpg", "tif")
        fmt = "pdf" if image else fmt  # on paper as a PDF's page is
        state.COLOUR = self.colour
        state.CLEAN_LINES = bool(self.clean_lines)
        state.THIN_LINES = bool(self.thin_lines)
        state.RASTER = fmt == "pdf" and bool(self.raster) and not image  # an image is one already
        state.LAYERS = fmt == "pdf" and bool(self.layers) and not state.RASTER and not image \
            and not self.pdfa  # an image has no layers; PDF/A's are kept out of its files
        state.HALFTONE_THIN = bool(self.halftone_thin_lines)
        state.LINKS_BLUE = bool(self.links_blue)
        placed = (self.paper, self.orientation, self.zoom, self.placement)
        state.PAPER = placed if fmt == "pdf" and any(placed) else None
        from .render.paper import RASTER_DPI
        state.RASTER_DPI = RASTER_DPI[self.raster_quality] if self.raster_quality else None


ENV = {"colour": ("RVT_PRT_COLOUR", str), "clean_lines": ("RVT_PRT_CLEAN_LINES", lambda v: v == "1"),
       "layers": ("RVT_PRT_LAYERS", lambda v: v == "1"),
       "raster_quality": ("RVT_PRT_RASTER_QUALITY", str.lower)}
