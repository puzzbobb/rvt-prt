"""High-level public Python API for inspecting and printing Revit sheets."""
import pathlib
import sys
import time
from typing import Sequence

from .elements import annotations, dimensions, families, fills, grids, images, patterns, roomtags, schedules, stairs, titleblock
from .metrics import bench
from .core import container, memory, progress
from .model import filters, layout, levels, options, phases, views, worksets
from .geometry import imports, legends, linkgeom, links, model2d, surfaces
from . import render
from .settings import PrintSettings

FORMATS = ("pdf", "dwfx", "dxf", "png", "jpg", "tif")
IMAGES = ("png", "jpg", "tif")  # a file per sheet always, as DXF's per view (formats/image.py)


def format_output(path, fmt, fmts):
    """(where the format `fmt` of a print in the formats `fmts` is written, whether a file per
    sheet): `path` names one file when its extension is one of the formats' (sheets.pdf), and the
    others go beside it under its name (sheets.dwfx; dxf, a file per view, in the folder
    "sheets"); else `path` is a folder they all go to, a file per sheet (dxf: per view)."""
    path = pathlib.Path(path)
    named = path.suffix.lower().lstrip(".")
    if named in fmts and named in ("pdf", "dwfx"):
        if fmt == "dxf" or fmt in IMAGES:
            return path.with_suffix(""), fmt != "dxf"
        return path.with_suffix("." + fmt), False
    return path, fmt != "dxf"


def _model_caches(source, host_path):
    """Build the disk caches _prepare reads of one model (the host, or a link): a prefetch worker's
    task (linkgeom.prefetch), so that a cold print builds several models' at once, each in a
    fresh process. Keep it in step with _prepare's loop over the models."""
    from .elements import savedgraphics
    from .model import pens
    # rvt-rs meshes the file on a thread meanwhile; the lighter caches first, while it holds its memory
    linkgeom.start_meshing(source)
    pens.style_pens(str(source.path)), pens.style_colours(str(source.path)), pens.style_dashes(str(source.path))
    stairs.runs(source.path)
    phases.source_phases(host_path, source.path, getattr(source, "phase_map", None))
    if not isinstance(source, links.Host):
        families.view_owned(source.path)
    patterns.link_cut_patterns(source.path)
    # design options and worksets read every record body of the file: here, beside the other
    # caches' reading, not in the print's process once the model's meshes are in (a cold Snowdon
    # Architectural's 4.3 s, when nothing else was left to wait for)
    options.source_options(source.path)
    if isinstance(source, links.Host):
        worksets.source_worksets(source.path)
    # rvt-rs's meshes taken up (waiting for its thread) and saved, before the saved graphics are
    # decoded: decoded beside it, they peaked while rvt-rs still held its memory (a cold Snowdon
    # Architectural: 3.36 GB by itself, 2.79 GB so; its print 86.3-87.8 s, 83.8-85.3 s so, the
    # least memory left free during it 2.2-2.5 GB, 2.95 GB so: the others' workers have the cores
    # while one waits). As _load_model reads them
    linkgeom.meshed(source)
    savedgraphics.load(str(source.path))
    families.device_symbols(str(source.path))
    # the system elements' saved solids (in decoded) last, in as many processes as cores are idle by
    # then: read right after rvt-rs's meshes, they held back a cold print of Snowdon HVAC more
    linkgeom.decoded(source)
    # what was decoded from the file is held no longer
    memory.forget(source.path)


def _prefetch(sources, jobs, task, ready):
    """linkgeom.prefetch of the models' caches (_model_caches), on a thread beside _prepare: each
    source is put on the queue `ready` once its caches are built (or left to be computed where they
    are read: what fails here is computed by _prepare instead), every one by the time it returns."""
    put = set()

    def done(source):
        if id(source) not in put:
            put.add(id(source))
            ready.put(source)
    try:
        linkgeom.prefetch(sources, jobs, task, _caches_built, _caches_need, on_done=done)
    except Exception as e:  # noqa: BLE001 - the caches are then built where they are read
        progress.say(f"rvt-prt: building the models' caches in workers failed ({type(e).__name__}: {e}); building them here")
    finally:
        for s in sources:
            done(s)


def _caches_stamp(source):
    """Where a model's caches are noted as built (_caches_built), and the key they were built for:
    the file's size and mtime and the package's source (every decoder; the extension's build)."""
    from .core import diskcache, paths
    st = source.path.stat()
    return paths.CACHE / "cache" / f"{source.file_name}.caches", f"{st.st_size} {st.st_mtime_ns} {diskcache.package_hash()}"


def _caches_built(source):
    """Whether a model's caches were built (_model_caches) by this code from this file, and its meshes are fresh."""
    try:
        f, key = _caches_stamp(source)
        return f.read_text() == key and linkgeom.fresh(linkgeom.CACHE / (source.file_name + ".npz"), source.path)
    except OSError:
        return False


def _caches_need(source):
    """A _model_caches worker's peak (resident, address space) bytes for its model."""
    mb = source.path.stat().st_size / 1e6
    return (linkgeom.CACHES_RSS_BASE + linkgeom.CACHES_RSS_PER_MB * mb,
            linkgeom.CACHES_VM_BASE + linkgeom.CACHES_VM_PER_MB * mb)


class _Drawn:
    """What RevitModel._draw has drawn of a print so far, for _finish: the files written, the
    sheets' pages (PDF bytes) and drawings by sheet (id), and the DXF views' names written."""

    def __init__(self):
        self.written, self.pages, self.drawings, self.seen = [], {}, {}, set()


class NoSheets(LookupError):
    """No sheet of the model matches the request (or it has none)."""


def _open(path):
    """The file as a container.RevitFile, or UnsupportedFile saying in a line what it is instead:
    not a compound file at all, a damaged or cut-off one, or a compound file that is not Revit's."""
    import olefile.olefile
    name = pathlib.Path(path).name
    if not pathlib.Path(path).is_file():
        raise FileNotFoundError(f"no such file: {path}")
    try:
        rf = container.RevitFile(path)
    except olefile.olefile.NotOleFileError:
        raise container.UnsupportedFile(f"{name} is not a Revit file (it is not an OLE compound file)") from None
    except olefile.olefile.OleFileError as e:
        raise container.UnsupportedFile(f"{name} cannot be read: it is damaged or incomplete ({e})") from None
    except OSError:
        raise  # permissions and the like: the system's own message
    except Exception as e:  # noqa: BLE001 - olefile on a mangled header: ValueError, IndexError, struct.error
        raise container.UnsupportedFile(
            f"{name} cannot be read: it is damaged or incomplete ({type(e).__name__}: {e})") from None
    if not rf.ole.exists("BasicFileInfo"):
        raise container.UnsupportedFile(f"{name} is not a Revit file (it has no BasicFileInfo stream)")
    return rf


class RevitModel:
    """High-level Revit model representation for inspection and vector PDF sheet rendering."""

    def __init__(self, path: str | pathlib.Path):
        """Open the Revit project at `path`. Raises FileNotFoundError when there is no such file,
        and UnsupportedFile (a ValueError) when it is not a Revit file or cannot be read as one."""
        self.path = str(path)
        self.rf = _open(self.path)
        self._sheets: list[layout.Sheet] | None = None
        self._params: dict[str, dict[str, str]] | None = None
        self._revisions: dict[str, list[tuple[str, str, str, str, str]]] | None = None
        self._project: dict[str, str] | None = None
        self._views: list[layout.Sheet] | None = None

    def fonts(self) -> list[tuple[str, str | None, str | None]]:
        """The font families the model's texts name, each with the font file it is drawn with, or,
        where none is found, None and the font drawn in its place: [(family, file, substitute)]."""
        from .elements import annotations
        from .model import fonts
        return fonts.check(annotations.font_families(self.rf, self.path))

    @property
    def sheets(self) -> list[layout.Sheet]:
        """Discovered printable sheets in the model."""
        if self._sheets is None:
            try:
                self._sheets = layout.sheets(self.rf, self.path)
            except container.DamagedFile:
                raise
            except container.UnsupportedFile:
                self._sheets = []
            release = container.revit_release(self.path)
            if not self._sheets and (release is None or release < container.SHEET_RELEASES[0]):
                lo, hi = container.SHEET_RELEASES
                build = None if release else container.revit_build(self.path)
                saved_by = f"Revit {release}" if release else "an older Revit release" + (f" (build {build})" if build else "")
                raise container.UnsupportedFile(
                    f"{pathlib.Path(self.path).name} is from {saved_by}: "
                    f"rvt-prt reads the sheets of Revit {lo}-{hi} files only")
        return self._sheets

    def get_sheet(self, sheet_number: str) -> layout.Sheet | None:
        """Find a sheet by its sheet number (e.g. 'M101')."""
        for s in self.sheets:
            if s.number == sheet_number:
                return s
        return None

    @property
    def sheet_parameters(self) -> dict[str, dict[str, str]]:
        """{sheet number: {parameter name: value}}: each sheet's built-in parameters (Sheet Number,
        Appears In Sheet List, Drawn By, ..., Current Revision, Current Revision Date, ...), then its
        project and shared ones, as Revit shows them."""
        if self._params is None:
            from .model import sheetparams
            defs = sheetparams.definitions(self.path)
            revs = self.sheet_revisions
            self._params = {s.number: sheetparams.of(s, defs, revs[s.number]) for s in self.sheets}
        return self._params

    @property
    def project_parameters(self) -> dict[str, str]:
        """{name: value} of the project's information (ProjectInfo): Project Number, Project Name,
        Client Name and Project Issue Date, "" where unset."""
        if self._project is None:
            from .model import sheetparams
            values = titleblock.project_params(self.rf, self.path)
            ids = (titleblock.PROJECT_NUMBER, titleblock.PROJECT_NAME, titleblock.CLIENT_NAME, titleblock.PROJECT_ISSUE_DATE)
            self._project = {name: str(values.get(i, "")) for name, i in zip(sheetparams.PROJECT, ids)}
        return self._project

    def print_fields(self, when) -> dict[str, str]:
        """The project's fields (project_parameters) with those of a print made at `when` (a
        datetime): "File Name", the model's, and "Print Time", HH:mm, as <f> and <t> name them."""
        from .model import sheetparams
        return {**self.project_parameters, "File Name": pathlib.Path(self.path).name,
                "Print Time": sheetparams.date_text(when, "HH:mm")}

    @property
    def sheet_revisions(self) -> dict[str, list[tuple[str, str, str, str, str]]]:
        """{sheet number: [(number, date, description, issued to, issued by)]}: the revisions each
        sheet lists, in the project's order (its current revision last), numbered as on the sheet."""
        if self._revisions is None:
            from .model import sheetparams
            self._revisions = sheetparams.revisions(self.rf, self.path, self.sheets)
        return self._revisions

    def schedules(self) -> list[schedules.Table]:
        """The schedules placed on the model's sheets, as data: [schedules.Table], each with the
        sheets it is on, its column headings and its rows, the cells' text as printed."""
        placed = schedules.on_sheets(self.rf, self.path, self.sheets, levels.read(self.rf, self.path))
        return schedules.tables(placed, self.sheets)

    @property
    def views(self) -> list[layout.Sheet]:
        """The views that print on their own (plans, ceiling plans, sections, elevations, 3D and
        drafting views), each as a Sheet of its own numbered "<kind> - <name>" ("Floor Plan -
        Level 1") with the view its one viewport (layout.view_sheets)."""
        if self._views is None:
            self._views = layout.view_sheets(self.rf, self.path)
        return self._views

    @property
    def sheet_sets(self) -> dict[str, tuple[list[str], list[str]]]:
        """{name: (sheet numbers, view names)} of Revit's View/Sheet Sets saved in the model, the
        views named as `views` numbers them ("Floor Plan - L2"); sheets in number order."""
        from .model import sheetsets
        drawings = {v.element_id: v.drawing_id for v in views.read(self.rf, self.path)}
        out = {}
        for s in sheetsets.read(self.path):
            numbers, chosen = sheetsets.members(s, self.sheets, self.views, drawings)
            out[s.name] = (numbers, [v.number for v in chosen])
        return out

    def select_views(self, names: Sequence[str]) -> list[layout.Sheet]:
        """The views (as `views` gives them) whose name, or "<kind> - <name>", matches one of
        `names`, in any case, * and ? as wildcards. Raises LookupError for a name no view has."""
        import fnmatch
        out, unmatched = [], []
        for name in names:
            pattern = name.casefold()
            exact = [v for v in self.views if v.number == name]  # as sheet_sets names it: no wildcards read
            found = exact or [v for v in self.views
                     if fnmatch.fnmatchcase(v.number.casefold(), pattern)
                     or fnmatch.fnmatchcase(v.viewports[0].view_name.casefold(), pattern)]
            if not found:
                unmatched.append(name)
            out += [v for v in found if v not in out]
        if unmatched:
            raise LookupError(f"no view of {pathlib.Path(self.path).name} is named "
                              + ", ".join(f'"{n}"' for n in unmatched) + " (rvt-prt list --views lists them)")
        return out

    def select_sheets(self, where: Sequence[str]) -> list[layout.Sheet]:
        """The sheets whose parameters satisfy every filter in `where`: "NAME=VALUE" (* and ? as
        wildcards), "NAME!=VALUE" or "NAME~TEXT" (contains), names and values in any case. Raises
        ValueError for a filter that is not one, and LookupError for a name no sheet parameter has."""
        from .model import sheetparams
        if not where:
            return list(self.sheets)
        known = sheetparams.BUILT_IN + tuple(n for n, _k in sheetparams.definitions(self.path).values())
        return sheetparams.select(self.sheets, self.sheet_parameters, where, known)

    def render_to_pdf(
        self,
        output_path: str | pathlib.Path,
        sheet_numbers: Sequence[str] | None = None,
        workers: int | None = None,
        benchmark: bool = False,
        geometry_jobs: int | None = None,
        sheet_timeout: float | None = None,
        settings: PrintSettings | None = None,
        views: Sequence[str] | None = None,
        **options,
    ) -> dict:
        """Render model sheets to a high-quality vector PDF.

        Args:
            output_path: Target PDF file path, or a directory (a path without the .pdf extension):
                each sheet then goes to its own file in it, "<number> - <name>.pdf".
            sheet_numbers: Optional subset of sheet numbers to render (e.g. ['M101', 'M102']).
            workers: Number of concurrent parallel worker processes (defaults to CPU count).
            benchmark: If True, record and return stage timing benchmarks.
            geometry_jobs: Models and links whose caches are built at once when cold, each in its
                own process (linkgeom.prefetch): default RVT_PRT_GEOMETRY_JOBS, else 0, as many
                as the cores and the available memory allow; 1 = one by one, in this process.
            sheet_timeout: Seconds a sheet may take to draw before it is stopped (drawn again
                without its sections' model linework, else left blank with a note). Default
                RVT_PRT_SHEET_TIMEOUT, else no limit. For files that are not trusted.
            settings: The print's settings (settings.PrintSettings); default from the environment.
            views: Views to print each on a page of its own, as Revit prints a view (select_views:
                names, "<kind> - <name>", * and ? as wildcards). With views and no sheet_numbers,
                only the views are printed.
            **options: Settings by name, over `settings`'s:
                clean_lines: Draw lines that meet as one line with sharp corners, and run line
                    patterns on around corners, as CAD plots do, rather than as Revit prints them.
                    Default RVT_PRT_CLEAN_LINES=1, else off.
                file_name: Each sheet's own file's name, where `output_path` is a directory: <s>
                    its number, <sn> its name, <d> the print's date, <r> its current revision,
                    <rd> that revision's date, <NAME> any sheet parameter (sheetparams.file_name).
                    Default "<s> - <sn>".
                colour: As Revit's print colour options: "colour" as the model draws it, "black"
                    (Black Lines: lines and text not white in black, fills and images in greys)
                    or "grey" (Grayscale). Default RVT_PRT_COLOUR, else "colour".
                layers: PDF layers a reader turns on and off: the model's lines by category, and
                    the title block, grids, details, text, tags and so on (render/layers.py).
                    Default RVT_PRT_LAYERS=1, else none, as Revit's PDFs.
                hide_unreferenced_tags: Elevation marks and section lines of views on no sheet
                    not drawn (Revit's Hide unreferenced view tags).
                thin_lines: Every line at one thin width, 0.24 pt (the thinnest
                    Revit prints), whatever its pen. Default off.
                halftone_thin_lines: A halftone linked model's lines black, at the model's
                    thinnest pen, not grey (Revit's Replace halftone with thin lines).
                links_blue: The linked models' lines blue (Revit's View links in blue).

        Returns:
            Dict containing render metadata and stage timings.
        """
        return self._output("pdf", output_path, sheet_numbers, workers, benchmark, geometry_jobs, sheet_timeout,
                            PrintSettings.of(settings, **options), views)

    def render_to_dwfx(self, output_path, sheet_numbers=None, workers=None, benchmark=False, geometry_jobs=None,
                       sheet_timeout=None, settings=None, views=None, **options) -> dict:
        """Render sheets to a DWFx (XPS) package: the PDF's content, with the linked models'
        linework grouped by the element that drew it (see dwfx.py). A directory `output_path` (no
        .dwfx extension): one package per sheet in it, "<number> - <name>.dwfx". `settings`,
        `views`, `**options`: as render_to_pdf (no layers)."""
        return self._output("dwfx", output_path, sheet_numbers, workers, benchmark, geometry_jobs, sheet_timeout,
                            PrintSettings.of(settings, **options), views)

    def render_formats(self, formats, output_path, sheet_numbers=None, workers=None, benchmark=False,
                       geometry_jobs=None, sheet_timeout=None, settings=None, views=None, **options) -> dict:
        """Print the sheets to several formats at once ("pdf", "dwfx", "dxf"), the model read and
        decoded once for them all. `output_path`: a folder they all go to, or a file named for one
        of them ("issue/sheets.pdf"), the others beside it ("issue/sheets.dwfx"; DXF's views in
        "issue/sheets"). The rest as render_to_pdf; the result's "files" are every format's."""
        return self._output(tuple(formats), output_path, sheet_numbers, workers, benchmark, geometry_jobs,
                            sheet_timeout, PrintSettings.of(settings, **options), views)

    def export_dxf(self, output_dir, sheet_numbers=None, benchmark=False, geometry_jobs=None, views=None) -> dict:
        """Write each plan view placed on the sheets as `<view name>.dxf` in model feet, family
        instances as blocks (see export.py), for comparison with Revit's DXF export of the view."""
        return self._output("dxf", output_dir, sheet_numbers, None, benchmark, geometry_jobs, views=views)

    def view_drawings(self, sheet_numbers=None) -> dict:
        """{sheet number: [Drawing]}: each sheet's plan views as export_dxf writes them (model
        feet, family instances as blocks), kept in memory."""
        target_sheets = [s for s in self.sheets if not sheet_numbers or s.number in sheet_numbers]
        link_list = self._links()
        timer = bench.Timer(self.path, [s.number for s in target_sheets], False)
        return self._view_drawings(target_sheets, self._prepare(target_sheets, link_list, timer))

    def _links(self):
        """The model's links whose files are found; a warning for each file that is not (its
        elements are then left out of every view)."""
        found, missing = [], {}
        for l in links.read(self.rf, self.path):
            if l.path:
                found.append(l)
            else:
                missing.setdefault(l.file_name, (l, []))[1].append(l.name)
        for file_name, (l, names) in missing.items():
            print(f"rvt-prt: warning: linked model {file_name} not found (link instance{'s' if len(names) > 1 else ''} "
                  f"{', '.join(repr(n) for n in names)}); its elements are left out of the sheets. "
                  f"Looked in: {', '.join(str(f) for f in l.folders)}; or set RVT_PRT_LINKS to its folder",
                  file=sys.stderr)
        return found

    def _batched(self, fmt, output_path, separate, target_sheets, sources, args, need, limit, workers, timer):
        """The sheets drawn in groups (render.batches.plan), each with the models its sheets show
        loaded and the others dropped (memory.unload); the files written, as _output writes them
        drawn together. The host's own geometry (args' link items) stays loaded throughout."""
        from .render import batches
        host = args["link_items"][0]
        boxes = {}
        with timer.stage("link meshes", say=False):
            for k, l in enumerate(sources[1:], 1):
                boxes[k] = batches.extent(linkgeom.meshes(l))  # where it lies, its geometry dropped again
                memory.unload(l.path)
        shows = batches.sheet_models(target_sheets, boxes)
        groups = batches.plan(target_sheets, shows, need, limit - need.get(0, 0))
        loaded, got = {}, _Drawn()
        for g, (sheets, models) in enumerate(groups):
            for k in [k for k in loaded if k not in models]:
                del loaded[k]
                memory.unload(sources[k].path)
            for k in sorted(models):
                if k not in loaded:
                    progress.step(f"group {g + 1}/{len(groups)}: loading {sources[k].path.name}")
                    loaded[k] = self._load_model(sources[k], args["footprints"], timer)
            progress.step(f"group {g + 1}/{len(groups)}: {len(sheets)} sheet(s), {len(models)} linked model(s)")
            a = dict(args, link_items=[host] + [loaded[k] for k in sorted(loaded)])
            self._draw(fmt, output_path, separate, sheets, a, workers, target_sheets, got)
        for k in list(loaded):
            memory.unload(sources[k].path)
        return self._finish(fmt, output_path, separate, target_sheets, got)

    def _write(self, fmt, output_path, separate, target_sheets, sources, args, need, limit, workers, timer, batched):
        """The sheets drawn and written in one format, from _prepare's `args`: the files written."""
        if batched:
            return self._batched(fmt, output_path, separate, target_sheets, sources, args, need, limit, workers, timer)
        if fmt == "pdf" and not separate:  # drawn and joined to the file at once (render.write)
            render.write(target_sheets, str(output_path), workers=workers, **args)
            return [output_path]
        got = _Drawn()
        self._draw(fmt, output_path, separate, target_sheets, args, workers, target_sheets, got)
        return self._finish(fmt, output_path, separate, target_sheets, got)

    def _draw(self, fmt, output_path, separate, sheets, args, workers, all_sheets, got):
        """Draw `sheets` (some or all of `all_sheets`, the print's) in `fmt` into `got` (_Drawn):
        a PDF's separate files written at once, else each sheet's page or drawing kept for
        _finish; a DXF's views written at once, each once."""
        if fmt == "pdf" and separate:
            got.written += render.write(sheets, str(output_path), workers=workers, separate=True, all_sheets=all_sheets, **args)
        elif fmt == "pdf" or fmt in IMAGES:
            got.pages.update(zip(map(id, sheets), render.write(sheets, None, workers=workers, pages=True, **args)))
        elif fmt == "dwfx":
            got.drawings.update(zip(map(id, sheets), render.write(sheets, None, workers=workers, fmt="drawings", **args)))
        else:
            from .formats import dxf
            for sheet_views in self._view_drawings(sheets, args).values():
                for d in sheet_views:
                    if d.name not in got.seen:
                        got.seen.add(d.name)
                        f = output_path / ("".join(c if c.isalnum() or c in " -_." else "_" for c in d.name) + ".dxf")
                        dxf.write(d, f)
                        got.written.append(f)

    def _finish(self, fmt, output_path, separate, target_sheets, got):
        """The files of what _draw kept in `got`, in the sheets' order: one PDF of the pages, the
        images, or the DWFx (one, or one a sheet); every file written."""
        written = got.written
        if fmt == "pdf" and not separate:
            from . import pdf
            from .render import layers as render_layers
            from .render.links import sheet_links
            from .render.pool import info as pool_info
            progress.step(f"writing {output_path}")
            pathlib.Path(output_path).write_bytes(pdf.joined_bytes(
                [got.pages[id(s)] for s in target_sheets], [(s.number, i + 1) for i, s in enumerate(target_sheets)],
                sheet_links(target_sheets), render_layers.listing(), pool_info(target_sheets)))
            written.append(output_path)
        elif fmt in IMAGES:
            written += self._images(fmt, output_path, target_sheets, [got.pages[id(s)] for s in target_sheets])
        elif fmt == "dwfx":
            from .formats import dwfx
            from .render.pool import sheet_file
            if separate:
                for s in target_sheets:
                    written.append(output_path / sheet_file(s, "dwfx"))
                    dwfx.write([got.drawings[id(s)]], written[-1])
            else:
                dwfx.write([got.drawings[id(s)] for s in target_sheets], output_path)
                written.append(output_path)
        return written

    @staticmethod
    def _images(fmt, output_path, target_sheets, pages):
        """Each sheet's finished page (`pages`, PDF bytes) to its image file in the folder
        `output_path`, named as its PDF would be: the files."""
        from .formats import image
        from .render import state
        from .render.pool import sheet_file
        written = []
        progress.step(f"writing {len(target_sheets)} {fmt.upper()} file(s) to {output_path}")
        for s, page in zip(target_sheets, pages):
            written.append(output_path / sheet_file(s, image.FORMATS[fmt]))
            image.write(page, written[-1], fmt, state.IMAGE_DPI, grey=state.COLOUR != "colour")
        return written

    @staticmethod
    def _view_drawings(target_sheets, args):
        from .formats import export
        out, done = {}, {}
        for s in target_sheets:
            for v in s.viewports:
                if v.view_id not in done:
                    done[v.view_id] = export.view_drawing(v, args["link_items"], args["footprints"],
                                                          args["hidden"].get(v.view_id, frozenset()),
                                                          args["hidden_filters"].get(v.view_id, ()))
                if done[v.view_id] is not None:
                    out.setdefault(s.number, []).append(done[v.view_id])
        return out

    def _load_model(self, l, footprints, timer):
        """One model's (the host's, or a link's) entry of render's link items: its meshes, cut
        patterns, saved graphics (families.Symbols), stair edges and pen colour, from its caches;
        what decoding it left is dropped (memory.forget), and the memory it holds is noted for the
        next print's sheet batches (render.batches)."""
        from .render import batches
        before = batches.resident()
        if linkgeom.meshing(l):  # its saved graphics decoded while rvt-rs meshes it (an edited link)
            from .elements import savedgraphics
            with timer.stage("saved graphics", say=False):
                savedgraphics.load(str(l.path))
        with timer.stage("link meshes", say=False):
            meshes = linkgeom.meshes(l)
        with timer.stage("link patterns", say=False):
            cut = patterns.link_cut_patterns(l.path)
        with timer.stage("saved graphics", say=False):
            fam = families.Symbols()
            from .elements import savedgraphics
            import numpy as np
            fam.link = getattr(l, "type_id", None)
            fam.saved = savedgraphics.load(str(l.path))
            families.device_symbols(str(l.path))  # here, not in each sheet's process (linework.draw_devices)
            fam.saved.read_selections()  # what earlier prints worked out, shared by the sheet processes
            from .model import pens  # built here, before the render workers fork (their disk caches)
            pens.style_pens(str(l.path)), pens.style_colours(str(l.path)), pens.style_dashes(str(l.path))
            fam.place = np.eye(4)
            fam.place[:3, :3], fam.place[:3, 3] = np.array(l.axes, dtype=float).T, np.array(l.origin, dtype=float)
        with timer.stage("link stairs", say=False):
            edges = stairs.plan_edges(stairs.runs(l.path), l.axes, l.origin)
        with timer.stage("phases", say=False):
            of = phases.source_phases(self.path, l.path, getattr(l, "phase_map", None))
            meshes = [i._replace(phase=of[i.tag]) if i.tag in of else i for i in meshes]
        with timer.stage("view filters", say=False):
            tested = filters.values(self.rf, self.path, l.path)
            if tested:
                meshes = [i._replace(values=tested[i.tag]) if i.tag in tested else i for i in meshes]
        with timer.stage("design options and worksets", say=False):
            opts = options.source_options(l.path)
            if opts:
                meshes = [i._replace(option=opts[i.tag]) if i.tag in opts else i for i in meshes]
                if isinstance(l, links.Host):
                    for fp in footprints:
                        fp.option = opts.get(fp.element_id)
                else:  # a link shows its own primary options (options.py)
                    meshes = [i._replace(option=None) for i in options.visible(meshes, options.view_shows(l.path, None))]
            if isinstance(l, links.Host):  # a view's worksets are the host's (a link's own are not read)
                ws = worksets.source_worksets(l.path)
                if ws:
                    meshes = [i._replace(workset=ws[i.tag]) if i.tag in ws else i for i in meshes]
                    for fp in footprints:
                        fp.workset = ws.get(fp.element_id)
        if isinstance(l, links.Host) and views.all_hidden_elements(self.path):
            meshes = [i._replace(own=i.tag) for i in meshes]
        if not isinstance(l, links.Host):
            # a link's view-specific elements (detail items, annotation symbols) never show
            owned = families.view_owned(l.path)
            meshes = [i for i in meshes if i.tag not in owned]
        if isinstance(l, links.Host):
            # the host's own elements: a family instance with saved graphics draws from them
            # here, in place of its footprint box; the rest stay with the footprints (model2d)
            drawn = {fp.element_id for fp in footprints}
            meshes = [i for i in meshes if i.tag in fam.saved.instances or i.tag not in drawn]
            for fp in footprints:
                fp.saved = fp.element_id in fam.saved.instances
            if surfaces.flat_views(self.path):
                with timer.stage("surface colours", say=False):
                    surfaces.paint(str(l.path), fam)
        entry = (meshes, cut, fam, edges)
        if not isinstance(l, links.Host):
            # what decoding the link left (a cold print builds its caches from it; a warm
            # one never holds it): Snowdon's, kept, took a cold print's parent to 2.4 GB
            memory.forget(l.path)
        batches.note_model_memory(self.path, l, batches.resident() - before)
        return entry

    def _prepare(self, target_sheets, link_list, timer, ready=None, load_links=True):
        """Everything render.write draws, decoded (each stage timed): the model's own first, then
        each model's and link's in the order the queue `ready` gives them (prefetch's, as their
        caches are built; None: in order). With `load_links` False, the links' caches are waited
        for but not loaded: the sheet batches load each for the sheets that show it (render.batches)."""
        with timer.stage("levels"):
            render.STOREYS_FT.update(levels.read(self.rf, self.path))

        with timer.stage("title blocks"):
            tbs = titleblock.for_sheets(self.rf, self.path, target_sheets)
            project = titleblock.project_params(
                self.rf, self.path,
                {lbl.param for tb in tbs.values() if tb for lbl in tb.labels}
            )

        with timer.stage("annotations"):
            tag_list = annotations.tags(self.rf, self.path)
            notes = annotations.text_notes(self.rf, self.path)
            curves = annotations.detail_curves(self.rf, self.path)
            tag_symbols = titleblock.symbols_by_id(self.rf, self.path, {t.symbol_id for t in tag_list})
            families.view_titles(self.path)  # here, not in each sheet's process (sheet.draw_sheet's view titles)

        with timer.stage("MEP footprints"):
            footprints = model2d.footprints(self.rf, self.path)

        with timer.stage("images"):
            placed_images = images.placed(self.rf, self.path)

        with timer.stage("schedules"):
            # every sheet of the model: a sheet list lists them all, whichever are printed
            scheds = schedules.on_sheets(self.rf, self.path, self.sheets, render.STOREYS_FT)

        with timer.stage("pens"):
            from .model import pens
            pens.table(self.path), pens.category_pens(self.path), pens.category_colours(self.path), pens.category_dashes(self.path)
            # read here, not first in a forked render worker: workers share the model's open file
            # (a first read there garbled another's: zlib "invalid distance too far back")
            from .elements import datums
            datums.read(self.path)
            families.elevation_marks(str(self.path))

        with timer.stage("grids"):
            grid_list = grids.read(self.rf, self.path)
            plan_ids = grids.plan_view_ids(self.rf, self.path)
            grid_types = grids.grid_types(self.rf, self.path)

        with timer.stage("filled regions"):
            regions = fills.read(self.rf, self.path)
            invisible = fills.invisible_curves(self.rf, self.path)

        with timer.stage("room tags"):
            room_tags = roomtags.read(self.rf, self.path)
            tag_style = roomtags.tag_style(self.rf, self.path)

        with timer.stage("dimensions"):
            placed_dimensions = dimensions.read(self.rf, self.path)

        with timer.stage("legends"):
            legend_components = legends.read(self.rf, self.path)

        with timer.stage("CAD imports"):
            cad = imports.read(self.rf, self.path)

        with timer.stage("visibility"):
            def ruled(v, *params):
                return views.ruled_by(self.rf, self.path, v.view_id, *params)
            hidden = {}
            for v in (v for s in target_sheets for v in s.viewports):
                template = ruled(v, views.VIEW_MODEL, views.VIEW_ANNOTATION)
                hidden[v.view_id] = (views.hidden_categories(self.rf, self.path, template) if template is not None
                                     else views.hidden_categories(self.rf, self.path, v.view_id)
                                     or views.hidden_categories(self.rf, self.path, v.template_id))

        with timer.stage("detail levels"):
            for s in target_sheets:
                s.draw_order = views.draw_order(self.path, s.view_id) if s.view_id else {}
                s.hidden_elements = views.hidden_elements(self.path, s.view_id)
                for v in s.viewports:
                    v.draw_order = views.draw_order(self.path, v.view_id) or views.draw_order(self.path, v.primary_id)
                    v.hidden_elements = views.hidden_elements(self.path, v.view_id) | views.hidden_elements(self.path, v.primary_id)
                    v.detail_level = views.detail_level(self.rf, self.path, v.view_id)
                    v.halftones = views.halftones(self.path, v.view_id, v.template_id)
                    v.transparencies = views.transparencies(self.path, v.view_id, v.template_id)
                    v.discipline = views.discipline(self.rf, self.path, v.view_id)
                    v.hidden_links, v.halftone_links = views.link_sets(self.path, v.view_id, v.template_id)
                    v.phase = phases.view_table(self.path, v.view_id)
                    v.options = options.view_shows(self.path, v.view_id)
                    v.worksets = worksets.view_hidden(self.path, v.view_id)

        with timer.stage("view filters"):
            hidden_filters, filter_looks, flat = {}, {}, set()
            for v in (v for s in target_sheets for v in s.viewports):
                template = ruled(v, views.VIEW_FILTERS)
                of = template if template is not None else v.view_id
                hidden_filters[v.view_id] = (filters.hidden_in_view(self.rf, self.path, of)
                                             or template is None and filters.hidden_in_view(self.rf, self.path, v.template_id) or [])
                filter_looks[v.view_id] = filters.looks_in_view(self.rf, self.path, of, v.template_id)
                if (ruled(v, views.VIEW_STYLE) or v.view_id) in surfaces.flat_views(self.path):
                    flat.add(v.view_id)

        with timer.stage("annotation families"):
            sheet_annotations = families.sheet_annotations(self.path)
            filtered = {v for per_view in (hidden_filters, filter_looks) for v, found in per_view.items() if found}
            symbol_values = filters.symbol_values(self.rf, self.path, [(i, category) for owner, _m, _c, _t, category, i in sheet_annotations
                                                                       if owner in filtered])

        # the models' caches: built by prefetch's workers while this process read the above
        sources = [links.Host(pathlib.Path(self.path))] + link_list
        if ready is None:
            import queue
            ready = queue.Queue()
            for l in sources:
                ready.put(l)
        link_items = [None] * len(sources)  # in the sources' order, whichever is read first
        for n in range(len(sources)):
            with timer.stage("link meshes", say=False):
                l = ready.get()
            k = next(i for i, s in enumerate(sources) if s is l or (s.path == l.path and link_items[i] is None))
            if not load_links and k > 0:
                link_items[k] = False  # built, not loaded: the sheet batches load it (render.batches)
                continue
            progress.step(f"model {n + 1}/{len(sources)}: {l.path.name}: meshes, patterns, saved graphics, stairs, phases")
            link_items[k] = self._load_model(l, footprints, timer)
        link_items = [item for item in link_items if item is not False]

        return dict(
            footprints=footprints, notes=notes, tags=tag_list, curves=curves, titleblock=tbs, project=project,
            images=placed_images, tag_symbols=tag_symbols, schedules=scheds, link_items=link_items, grids=grid_list,
            plan_views=plan_ids, regions=regions, invisible=invisible, room_tags=room_tags,
            dimensions=placed_dimensions, legends=legend_components, imports=cad, hidden=hidden,
            grid_types=grid_types, sheet_annotations=sheet_annotations, symbol_values=symbol_values, hidden_filters=hidden_filters, filter_looks=filter_looks, flat_views=flat, tag_style=tag_style,
            pen_path=self.path,
        )

    def _output(self, fmts, output_path, sheet_numbers, workers, benchmark, geometry_jobs=None, sheet_timeout=None,
                settings=None, views=None):
        """Print the sheets to the format `fmts` names ("pdf", "dwfx", "dxf"), or to each of a list
        of them, the model decoded once for them all (format_output: where each goes)."""
        import os

        from .render import pool, state
        fmts = (fmts,) if isinstance(fmts, str) else tuple(dict.fromkeys(fmts))
        unknown = [f for f in fmts if f not in FORMATS]
        if unknown or not fmts:
            raise ValueError(f"no such format: {', '.join(unknown) or 'none given'} (one or more of {', '.join(FORMATS)})")
        settings = settings or PrintSettings.of()
        settings.apply(fmts[0])
        if sheet_timeout is None and os.environ.get("RVT_PRT_SHEET_TIMEOUT"):
            sheet_timeout = float(os.environ["RVT_PRT_SHEET_TIMEOUT"])
        pool.SHEET_TIMEOUT = sheet_timeout or None
        from .model import sheetparams
        date = sheetparams.date_text(state.PRINT_TIME, settings.date_format)
        invalid = "_" if settings.invalid_char is None else settings.invalid_char
        if "<" in str(output_path):  # fields in the output's path: "issue/<pn>/PDF"
            output_path = sheetparams.folder_name(output_path, self.project_parameters, date, invalid)
        output_path = pathlib.Path(output_path)
        outputs = {fmt: format_output(output_path, fmt, fmts) for fmt in fmts}
        for fmt, (out, separate) in outputs.items():
            (out if fmt == "dxf" or separate else out.parent).mkdir(parents=True, exist_ok=True)

        t0 = time.perf_counter()
        progress.step("reading the sheets and their viewports")
        # the sheets (all of them, but where only views are asked for), then the views
        target_sheets = [s for s in self.sheets if not sheet_numbers or s.number in sheet_numbers] \
            if sheet_numbers or not views else []
        chosen_views = self.select_views(views) if views else []
        target_sheets += chosen_views
        if not target_sheets:
            raise NoSheets(f"no sheets to print in {pathlib.Path(self.path).name}"
                              + (f" numbered {', '.join(sheet_numbers)}" if sheet_numbers else ""))
        names = {}
        project = self.print_fields(state.PRINT_TIME)  # with <f> and <t>
        if any(sep for _o, sep in outputs.values()) and (settings.file_name or settings.invalid_char is not None):
            names = sheetparams.file_names(settings.file_name or sheetparams.DEFAULT_NAME, target_sheets,
                                           self.sheet_parameters, date, project, invalid)
        # a finished PDF's information: its dates and producer, as Revit's PDFs have them, and where asked
        # its title, subject, keywords and author (pool.info), and PDF/A's
        from . import __version__
        state.DOC_INFO = {"date": state.PRINT_TIME, "producer": f"rvt-prt {__version__}", "pdfa": settings.pdfa,
                          "titled": settings.pdf_info, "author": settings.pdf_author or ""}
        if settings.pdf_info:
            p = self.project_parameters
            state.DOC_INFO.update(title=p["Project Name"] or pathlib.Path(self.path).stem,
                                  subject=" ".join(x for x in (p["Project Number"], p["Project Name"]) if x),
                                  creator=f"rvt-prt, from {pathlib.Path(self.path).name}")
        # each sheet's plot stamp and watermark, their fields filled here as its file's name is
        state.STAMPS = sheetparams.texts(settings.stamp, target_sheets, self.sheet_parameters, date, project) \
            if settings.stamp else {}
        state.WATERMARKS = sheetparams.texts(settings.watermark, target_sheets, self.sheet_parameters, date, project) \
            if settings.watermark else {}
        # the views on any of the model's sheets, whose marks alone Hide unreferenced view tags draws
        state.PLACED_VIEWS = frozenset(v.view_id for s in self.sheets for v in s.viewports) \
            if settings.hide_unreferenced_tags else None
        state.VIEW_SHEETS = {v.view_id: (s.number, v.detail) for s in reversed(self.sheets) for v in s.viewports}
        layout_sec = time.perf_counter() - t0

        link_list = self._links()
        progress.step(f"{len(target_sheets)} sheet(s) to print; "
                      + (f"{len(link_list)} linked model(s): {', '.join(l.path.name for l in link_list)}" if link_list else "no linked models"))
        warm = all(linkgeom.fresh(linkgeom.CACHE / (l.file_name + ".npz"), l.path) for l in link_list)
        timer = bench.Timer(self.path, [s.number for s in target_sheets], warm)
        timer.start = t0
        timer.stages["layout"] = layout_sec
        sources = [links.Host(pathlib.Path(self.path))] + link_list
        import functools
        import queue
        import threading
        # the models' caches built in worker processes while this one reads the model's own
        # (_prepare reads each model's as its worker finishes)
        ready = queue.Queue()
        worker = threading.Thread(target=_prefetch, daemon=True, args=(
            sources, geometry_jobs, functools.partial(_model_caches, host_path=self.path), ready))
        if sys.platform == "emscripten":  # no threads in the browser: built here first, one by one
            worker.run()
        else:
            worker.start()
        # the models together in memory, or the sheets in groups by the models they show
        from .render import batches
        need = {k: batches.model_need(self.path, s) for k, s in enumerate(sources)}
        limit = batches.budget()
        batched = len(sources) > 1 and sum(need.values()) > limit
        if batched:
            progress.step(f"the {len(sources)} models take about {sum(need.values()) / 1e9:.1f} GB together, more than "
                          f"{limit / 1e9:.1f} GB: the sheets are drawn in groups, each with the models it shows")
        args = self._prepare(target_sheets, link_list, timer, ready, load_links=not batched)
        if worker.is_alive():
            worker.join()
        for s in sources:  # all built now, here or in prefetch's workers
            if s.path is not None:
                f, key = _caches_stamp(s)
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(key)

        written = []
        with timer.stage("render", say=False):
            for fmt in fmts:  # each format from the one decoding
                out, separate = outputs[fmt]
                settings.apply(fmt)
                state.FILE_NAMES = names if separate else {}
                if len(fmts) > 1:
                    progress.step(f"writing {fmt.upper()} to {out}")
                written += self._write(fmt, out, separate, target_sheets, sources, args, need, limit, workers, timer,
                                       batched)

        if fmts == ("pdf",):  # bench/prints*.jsonl track print times
            rec, prev = timer.record()
        else:
            rec, prev = {"total": round(time.perf_counter() - t0, 2), "peak_mb": None, "stages": dict(timer.stages)}, None
        summary = {
            "sheets_count": len(target_sheets) - len(chosen_views),
            "views_count": len(chosen_views),
            "output": str(output_path),
            "formats": list(fmts),
            "files": [str(f) for f in written],
            "elapsed_s": rec["total"],
            "peak_rss_mb": rec["peak_mb"],
            "stages": rec["stages"],
        }
        if benchmark and fmts == ("pdf",):
            print(bench.describe(rec, prev))
        return summary
