"""Command-line interface for rvt-prt: list sheets, print them (PDF, DWFx, or DXF views),
compare drawings (ours against Revit's PDF, DWFx or DXF exports), and show or clear the caches."""
import argparse
import json
import sys
from typing import Sequence


def _compare(args):
    import pathlib

    from .formats import drawing
    for given in (args.reference, args.ours):
        if not pathlib.Path(given).exists():
            raise FileNotFoundError(f"no such file or directory: {given}")
    refs, ours = drawing.read(args.reference), drawing.read(args.ours)
    if args.blocks:  # family symbols: every block of each side, instances matched by element id
        rows = drawing.compare_blocks(drawing.merged(refs), drawing.merged(ours), args.step, args.tol)
        if args.json:
            print(json.dumps([dict(zip(("ours", "reference", "recall", "precision", "instances"), r)) for r in rows], indent=1))
        else:
            print("family blocks, in their own coordinates (recall, precision, instances matched by element id):")
            for name, rname, rc, pr, n in sorted(rows, key=lambda r: r[2] + r[3]):
                print(f"  {rc:6.1%} {pr:6.1%} {n:4}  {name} -> {rname or '(none found)'}")
        return 0
    pairs = drawing.pair(refs, ours)
    if args.sheet:
        pairs = [(r, o) for r, o in pairs if r.name in args.sheet or o.name in args.sheet]
    if not pairs:
        print(f"no drawings to compare: reference has {[d.name for d in refs]}, ours {[d.name for d in ours]}")
        return 1
    out = []
    for r, o in pairs:
        if r.units != o.units:
            print(f"{r.name}: reference is in {r.units}, ours in {o.units}: not comparable (a sheet against a view)")
            continue
        s = drawing.compare(r, o, args.step, args.tol, args.top)
        if args.json:
            out.append({**s.__dict__, "reference": r.name, "ours": o.name})
        else:
            print(drawing.report(s, r.units))
    if args.json:
        print(json.dumps(out, indent=1, default=str))
    return 0


def _filter(text):
    from .model import sheetparams
    try:
        sheetparams.parse(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(str(e)) from None
    return text


def _where(parser):
    parser.add_argument("--where", action="append", type=_filter, metavar="FILTER", default=[],
                        help="only sheets whose parameter matches (repeatable; all must hold): NAME=VALUE "
                             "(* and ? wildcards), NAME!=VALUE or NAME~TEXT (contains), e.g. "
                             "--where \"Appears In Sheet List=Yes\" --where \"Sheet Group=Arch*\"")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="rvt-prt",
        description="Fast, standalone vector sheet renderer for Autodesk Revit (.rvt) models",
    )
    from . import __version__
    ap.add_argument("--version", action="version", version=f"rvt-prt {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)
    ls = sub.add_parser("list", help="list sheets and their viewports, or their parameters")
    ls.add_argument("model", help="path to the input .rvt Revit model file")
    _where(ls)
    ls.add_argument("--params", action="store_true", help="each sheet's parameters under it, those with a value")
    ls.add_argument("--sets", action="store_true",
                    help="Revit's View/Sheet Sets saved in the model (print --set), each with its sheets and views")
    ls.add_argument("--views", action="store_true",
                    help="the views that print on their own (print --view), with their scales and the sheets they are on")
    lf = ls.add_mutually_exclusive_group()
    lf.add_argument("--csv", action="store_true", help="every sheet's parameters as CSV, a column per parameter")
    lf.add_argument("--json", action="store_true", help="every sheet, its viewports and its parameters as JSON")
    sc = sub.add_parser("schedules", help="list the schedules placed on sheets, or write them out as CSV or JSON")
    sc.add_argument("model", help="path to the input .rvt Revit model file")
    _where(sc)
    sf = sc.add_mutually_exclusive_group()
    sf.add_argument("-o", "--output", default=None,
                    help="directory to write each schedule to as '<name>.csv' (a schedule whose rows differ by sheet, "
                         "as revision schedules do: '<name> - <sheet number>.csv')")
    sf.add_argument("--json", action="store_true", help="every schedule, its sheets, columns and rows as JSON")
    pr = sub.add_parser("print", help="print sheets to PDF or DWFx, or their plan views to DXF")
    pr.add_argument("model", help="path to the input .rvt Revit model file")
    pr.add_argument("-o", "--output", default=None,
                    help="output directory, each sheet to its own file '<number> - <name>.<format>' "
                         "(default out/sheets; dxf: each view, default out/dxf), or a .pdf / .dwfx file "
                         "holding every sheet")
    pr.add_argument("-f", "--format", default=None, metavar="pdf|dwfx|dxf|png|jpg|tif[,...]",
                    help="output format, or several, comma-separated, written from one reading of the model "
                         "(-f pdf,dwfx,dxf); png, jpg and tif: each sheet an image (--dpi); default: from the "
                         "output's extension, else pdf")
    pr.add_argument("--dpi", type=int, default=None,
                    help="an image's pixels an inch, for -f png, jpg, tif (default 150), as Revit's Export Image's resolution")
    pr.add_argument("--sheet", action="append", dest="sheets", help="sheet number to print (repeatable, e.g. --sheet M101)")
    pr.add_argument("--set", action="append", dest="sets", metavar="NAME",
                    help="print a View/Sheet Set saved in the model, as Revit's Print dialog prints it: its sheets and "
                         "views (repeatable; list --sets lists them). --sheet and --view add to it, --where filters its sheets")
    pr.add_argument("--view", action="append", dest="views", metavar="NAME",
                    help="a view to print on a page of its own, as Revit prints a view: its name or \"<kind> - <name>\" "
                         "(\"Floor Plan - L2\"), * and ? as wildcards (repeatable; list --views lists them). Without "
                         "--sheet or --where, only the views are printed")
    _where(pr)
    pr.add_argument("-j", "--jobs", type=int, default=None, help="parallel render worker processes (default cpu_count)")
    pr.add_argument("-q", "--quiet", action="store_true", help="no progress: only warnings and the summary")
    pr.add_argument("--geometry-jobs", type=int, default=None,
                    help="models and links whose caches are built at once, each in its own process, when they are cold "
                         "(default RVT_PRT_GEOMETRY_JOBS, else 0: as many as cores and memory allow; 1 = one at a time in this process)")
    pr.add_argument("--sheet-timeout", type=float, default=None, metavar="SECONDS",
                    help="stop a sheet that takes longer to draw (it is drawn again without its sections' model "
                         "linework, else left blank with a note); default RVT_PRT_SHEET_TIMEOUT, else no limit")
    pr.add_argument("--memory-limit", type=float, default=None, metavar="GB",
                    help="the most address space this process and each of its workers may take; past it the print "
                         "stops with a message (for files that are not trusted; Linux and macOS)")
    pr.add_argument("--clean-lines", action=argparse.BooleanOptionalAction, default=None,
                    help="draw lines that meet as one line with sharp corners, and line patterns running on around "
                         "corners, as CAD plots do (default: as Revit prints them; or RVT_PRT_CLEAN_LINES=1)")
    pr.add_argument("--colour", "--color", choices=("colour", "black", "grey"), default=None,
                    help="as Revit's print colour options: colour, black (Black Lines: lines and text in black, "
                         "fills and images in greys) or grey (Grayscale); default RVT_PRT_COLOUR, else colour")
    pr.add_argument("--stamp", nargs="?", const=DEFAULT_STAMP, default=None, metavar="TEXT",
                    help="a plot stamp along each PDF page's foot: TEXT with fields as --name takes them, and <f> the "
                         f"model's file name, <t> the time (default \"{DEFAULT_STAMP}\")")
    pr.add_argument("--watermark", default=None, metavar="TEXT",
                    help="TEXT across each PDF page, grey and seen through: \"PRELIMINARY\", \"NOT FOR CONSTRUCTION - <d>\"; "
                         "fields as --stamp")
    pr.add_argument("--pdf-info", action=argparse.BooleanOptionalAction, default=None,
                    help="fill the PDF's title, subject and keywords from the project and its sheets (default: only its "
                         "dates and producer, as Revit's PDFs)")
    pr.add_argument("--pdf-author", default=None, metavar="NAME", help="the PDF's author")
    pr.add_argument("--pdfa", action=argparse.BooleanOptionalAction, default=None,
                    help="write PDF/A-2b, for archiving: fonts embedded, an sRGB output intent, XMP metadata; no layers")
    pr.add_argument("--settings", default=None, metavar="FILE",
                    help="the print settings saved in FILE (by --save-settings); options given as well override them")
    pr.add_argument("--save-settings", default=None, metavar="FILE",
                    help="save this print's settings (the options given, over --settings' file's) to FILE, and print")
    pr.add_argument("--date-format", default=None, metavar="FORMAT",
                    help="how <d> writes the date in --name and the output's path: yyyy, yy, MMMM, MMM, MM, M, dd, d "
                         "and anything else as written, as \"yy-MM-dd\" (default yyyy-MM-dd)")
    pr.add_argument("--invalid-char", default=None, metavar="CHAR",
                    help="what replaces the characters a file name cannot hold (default _; \"\" leaves them out)")
    pr.add_argument("--hide-unreferenced-tags", action=argparse.BooleanOptionalAction, default=None,
                    help="as Revit's Print Setup option: no elevation mark or section line of a view that is on no sheet")
    pr.add_argument("--thin-lines", action=argparse.BooleanOptionalAction, default=None,
                    help="print every line at one thin width, 0.24 pt (the thinnest Revit prints), whatever its pen (default: each at its pen's)")
    pr.add_argument("--halftone-thin-lines", action=argparse.BooleanOptionalAction, default=None,
                    help="as Revit's Replace halftone with thin lines: a halftone linked model's lines black and thin, not grey")
    pr.add_argument("--links-blue", action=argparse.BooleanOptionalAction, default=None,
                    help="as Revit's View links in blue: the linked models' lines in blue")
    pr.add_argument("--paper", default=None, metavar="SIZE",
                    help="put each sheet on this paper, as Revit's Paper size: A0 to A4, Letter, Tabloid, ANSI-D, ARCH-D, "
                         "... or WIDTHxHEIGHT (841x594mm, 36x24in); default: the sheet's own size")
    pr.add_argument("--orientation", choices=("auto", "portrait", "landscape"), default=None,
                    help="the paper's orientation (default auto: the sheet's)")
    pr.add_argument("--zoom", default=None, metavar="fit|PERCENT",
                    help="fit (Fit to page, the default) or a percentage of the sheet's size (100: actual size)")
    pr.add_argument("--placement", default=None, metavar="center|X,Y",
                    help="center (the default) or the sheet's lower left corner from the paper's: 10mm,10mm or 0.5in,0.5in")
    pr.add_argument("--raster", action=argparse.BooleanOptionalAction, default=None,
                    help="as Revit's Raster processing: each PDF page an image at the raster quality (300 dpi without "
                         "one); no searchable text or layers, the same look in every viewer")
    pr.add_argument("--raster-quality", choices=("low", "medium", "high", "presentation"), default=None,
                    help="as Revit's Raster quality: images scaled down to 72, 150, 300 or 600 pixels an inch as "
                         "placed (default RVT_PRT_RASTER_QUALITY, else as the model holds them)")
    pr.add_argument("--layers", action=argparse.BooleanOptionalAction, default=None,
                    help="PDF layers a reader turns on and off: the model's lines by category, and the title block, "
                         "grids, details, text, tags, ... (default: none, as Revit's PDFs; or RVT_PRT_LAYERS=1)")
    pr.add_argument("--name", default=None, metavar="TEMPLATE",
                    help="each sheet's file name, where the output is a folder: <s> sheet number, <sn> sheet name, "
                         "<d> date printed, <r> current revision, <rd> its date, <pn> project number, <NAME> any sheet or project parameter "
                         "(default \"<s> - <sn>\")")
    df = sub.add_parser("diff", help="mark what changed between two versions of a model's sheets, in revision clouds")
    df.add_argument("old", help="the earlier version: a .rvt model, or a print of rvt-prt's (a PDF, or a folder of a PDF per sheet)")
    df.add_argument("new", help="the later version, the same")
    df.add_argument("-o", "--output", default="out/changes.pdf",
                    help="the PDF of the changed sheets, clouded, and the new ones (default out/changes.pdf)")
    df.add_argument("--sheet", action="append", dest="sheets", help="compare only this sheet number (repeatable)")
    df.add_argument("-j", "--jobs", type=int, default=None, help="parallel render worker processes for each print")
    df.add_argument("--ignore", action="append", default=[], metavar="REGEX",
                    help="leave out words this pattern matches whole: prints made apart differ at their Date/Time "
                         "Stamp (--ignore '\\d+:\\d+:\\d+' --ignore '\\d+/\\d+/\\d+'); repeatable")
    rn = sub.add_parser("run", help="print the jobs of a job file, each model in its own process: unattended issues")
    rn.add_argument("jobfile", help="the job file (JSON): models, sets or sheets, formats, outputs and settings")
    rn.add_argument("--only", action="append", metavar="NAME", help="only the job of this name (repeatable)")
    rn.add_argument("--dry-run", action="store_true", help="say each job's print command, print nothing")
    rn.add_argument("-q", "--quiet", action="store_true", help="no progress from the prints: only warnings and summaries")
    ic = sub.add_parser("ifc", help="export a model to IFC4 with rvt-rs (as its rvt-ifc tool does)")
    ic.add_argument("model", help="path to the input .rvt Revit model file")
    ic.add_argument("-o", "--output", required=True, help="the .ifc file to write")
    ic.add_argument("--saved-meshes", action="store_true",
                    help="family instances as their saved meshes instead of boxes (large models need over 4 GB)")
    cp = sub.add_parser("compare", help="compare drawings line by line: a reference (Revit's export) against ours")
    cp.add_argument("reference", help="Revit's drawing: a .pdf, .dwfx or .dxf file, or a directory of them")
    cp.add_argument("ours", help="our drawing: a .pdf, .dwfx or .dxf file, or a directory of them")
    cp.add_argument("--sheet", action="append", help="only these sheet numbers or view names (repeatable)")
    cp.add_argument("--tol", type=float, default=None, help="match tolerance (in for sheets, ft for views; default 0.03 / 0.05)")
    cp.add_argument("--step", type=float, default=None, help="sampling step along lines (default 0.01 in / 0.02 ft)")
    cp.add_argument("--top", type=int, default=15, help="worst groups listed per side (default 15)")
    cp.add_argument("--blocks", action="store_true", help="compare family blocks in their own coordinates instead (DXF: Revit's sheet export against our view export)")
    cp.add_argument("--json", action="store_true", help="print the scores as JSON")
    ca = sub.add_parser("cache", help="show what the cache folder holds per model, or clear it")
    ca.add_argument("--clear", nargs="*", metavar="MODEL", default=None,
                    help="remove the entries of these model files (a path or a file name) or groups the listing names "
                         "('(bench)', '(unfinished)', '(fonts)'), or with none named every entry; printed sheets are never touched")
    args = ap.parse_args(argv if argv is not None else sys.argv[1:])
    if getattr(args, "memory_limit", None):
        return _limited(args)
    return _guarded(args)


def _limited(args):
    """The print in a child process under `--memory-limit` (RLIMIT_AS), its outcome said here. In
    a child because what runs out of memory in the native extension (rvt-rs) aborts the process,
    where Python could not report it: here a child that dies so is one line, like any other."""
    import os
    try:
        import resource
    except ImportError:
        print("rvt-prt: warning: --memory-limit not applied (no address-space limits on this system)", file=sys.stderr)
        return _guarded(args)
    limit = int(args.memory_limit * 2**30)
    try:  # loaded before the limit applies: mapping it is not what a limit is for
        from . import _native  # type: ignore[attr-defined]  # noqa: F401
    except ImportError:
        pass
    sys.stdout.flush()
    sys.stderr.flush()
    pid = os.fork()
    if pid == 0:
        code = 1
        try:
            resource.setrlimit(resource.RLIMIT_AS, (limit, limit))
            code = _guarded(args)
        finally:
            sys.stdout.flush()
            sys.stderr.flush()
            os._exit(code)
    _pid, status = os.waitpid(pid, 0)
    if os.WIFEXITED(status):
        return os.WEXITSTATUS(status)
    sig = os.WTERMSIG(status)
    if sig in (6, 9, 11):  # SIGABRT (the native extension out of memory), SIGKILL, SIGSEGV (a library at the cap)
        print(f"rvt-prt: out of memory within --memory-limit {args.memory_limit:g} GB (the print was stopped)", file=sys.stderr)
    else:
        print(f"rvt-prt: the print was stopped by signal {sig}", file=sys.stderr)
    return 1


def _guarded(args):
    """The command, any failure one line on stderr and exit status 1."""
    from .api import NoSheets
    from .core.container import UnsupportedFile
    try:
        return _run(args)
    except (UnsupportedFile, NoSheets, OSError) as e:
        # a file that is missing, not Revit's, damaged, or cannot be written: one line, no traceback
        print(f"rvt-prt: {e}", file=sys.stderr)
        return 1
    except MemoryError:
        limit = getattr(args, "memory_limit", None)
        print(f"rvt-prt: out of memory{f' within --memory-limit {limit:g} GB' if limit else ''}", file=sys.stderr)
        return 1
    except ImportError as e:  # a library that cannot be mapped into what the limit leaves
        limit = getattr(args, "memory_limit", None)
        if not limit:
            raise
        print(f"rvt-prt: out of memory within --memory-limit {limit:g} GB (loading {e.name or 'a library'})", file=sys.stderr)
        return 1
    except Exception as e:  # noqa: BLE001 - what a file's contents led to, short of the above
        import os
        if os.environ.get("RVT_PRT_DEBUG"):
            raise
        print(f"rvt-prt: could not {args.command} {getattr(args, 'model', '') or 'it'}: {type(e).__name__}: {str(e)[:200]} "
              "(the file may be damaged; set RVT_PRT_DEBUG=1 for the traceback)", file=sys.stderr)
        return 1


def _run(args):
    if args.command == "compare":
        return _compare(args)
    if args.command == "cache":
        from .core import cachedir
        if args.clear is None:
            print(cachedir.report())
            return 0
        done = cachedir.clear(args.clear)
        print(f"removed {len(done)} entries, {sum(n for _p, n in done) / 2**20:.1f} MB")
        return 0
    if args.command == "run":
        from . import batch
        try:
            done = batch.run(args.jobfile, args.only, args.dry_run, args.quiet)
        except (ValueError, OSError) as e:
            print(f"rvt-prt: {e}", file=sys.stderr)
            return 2
        failed = [n for n, status, _s in done if status]
        if done:
            print(f"{len(done) - len(failed)} of {len(done)} jobs printed in {sum(s for *_x, s in done):.1f} s"
                  + (f"; failed: {', '.join(failed)}" if failed else ""))
        return 1 if failed else 0
    if args.command == "diff":
        from . import changes
        found, written = changes.diff(args.old, args.new, args.output, args.sheets, args.jobs, args.ignore)
        for c in found:
            if c.status == "changed":
                print(f"{c.number:12} changed: {len(c.areas)} area(s), {c.pieces} line pieces and words")
            elif c.status != "same":
                print(f"{c.number:12} {c.status}")
        same = sum(c.status == "same" for c in found)
        print(f"{same} of {len(found)} sheets unchanged" + (f"; wrote {args.output}" if written else "; nothing written"))
        return 0
    if args.command == "ifc":
        import pathlib

        from . import _native  # type: ignore[attr-defined]  # the compiled extension
        if not pathlib.Path(args.model).is_file():
            raise FileNotFoundError(f"no such file: {args.model}")
        diagnostics = json.loads(_native.export_ifc(args.model, args.output, args.saved_meshes))
        exported = diagnostics["exported"]
        print(f"wrote {args.output}: {exported['building_elements']} building elements, "
              f"{exported['building_elements_with_geometry']} with geometry")
        return 0
    return _model_command(args)


def _print_settings(args):
    """The print's settings (settings.PrintSettings): the options given, else --settings' file's,
    else the environment's, else the defaults; saved to --save-settings' file where given."""
    from .settings import PrintSettings
    base = PrintSettings.load(args.settings) if args.settings else None
    settings = PrintSettings.of(
        base,
        clean_lines=args.clean_lines, thin_lines=args.thin_lines, file_name=args.name, colour=args.colour, layers=args.layers,
        hide_unreferenced_tags=args.hide_unreferenced_tags, halftone_thin_lines=args.halftone_thin_lines,
        links_blue=args.links_blue, raster=args.raster, raster_quality=args.raster_quality, paper=args.paper,
        orientation=args.orientation, zoom=args.zoom, placement=args.placement, date_format=args.date_format,
        invalid_char=args.invalid_char, image_dpi=args.dpi, pdf_info=args.pdf_info, pdf_author=args.pdf_author,
        pdfa=args.pdfa, stamp=args.stamp, watermark=args.watermark)
    if args.save_settings:
        settings.save(args.save_settings)
        print(f"saved the print settings to {args.save_settings}", file=sys.stderr)
    return settings


DEFAULT_STAMP = "<f> | <s> - <sn> | <d> <t>"  # print --stamp without its text


def _formats(args):
    """The formats `print` writes: -f's list, else the output's extension's, else pdf."""
    from .api import FORMATS
    if not args.format:
        named = args.output.rsplit(".", 1)[-1].lower() if args.output and "." in args.output else ""
        return [named if named in ("pdf", "dwfx") else "pdf"]
    fmts = list(dict.fromkeys(f.strip().lower() for f in args.format.split(",") if f.strip()))
    unknown = [f for f in fmts if f not in FORMATS]
    if unknown or not fmts:
        raise ValueError(f"no such format: {', '.join(unknown) or args.format} (-f takes {', '.join(FORMATS)}, "
                         "or several, comma-separated)")
    return fmts


def _model_command(args):
    """`list`, `schedules` and `print`: the model read, its sheets chosen (--where) and the
    templates checked once, then the command's own part."""
    from .api import RevitModel
    from .core import progress
    settings = None
    fmts = []
    if args.command == "print":
        try:  # a setting that cannot be is said before the model is read
            fmts = _formats(args)
            settings = _print_settings(args)
        except (ValueError, OSError) as e:
            print(f"rvt-prt: {e}", file=sys.stderr)
            return 2
        progress.enable(not args.quiet)
        progress.step(f"opening {args.model}")
    model = RevitModel(args.model)
    try:
        chosen = model.select_sheets(args.where)
        templates = [x for x in (args.name, settings.stamp, settings.watermark) if x] if args.command == "print" else []
        if templates:  # a misspelt field said before the print, not after
            import datetime

            from .model import sheetparams
            fields = model.print_fields(datetime.datetime.now())
            for template in templates:
                sheetparams.texts(template, chosen, model.sheet_parameters, "", fields)
        if args.command == "print" and args.output and "<" in args.output:
            from .model import sheetparams
            sheetparams.folder_name(args.output, model.project_parameters, "")
    except LookupError as e:  # a parameter name no sheet has
        print(f"rvt-prt: {e}", file=sys.stderr)
        return 1
    if args.where and model.sheets and not chosen:
        print(f"rvt-prt: no sheet of {args.model} matches " + " and ".join(f'"{w}"' for w in args.where),
              file=sys.stderr)
        return 1

    if args.command == "list" and args.views:
        return _list_views(args, model)
    if args.command == "list" and args.sets:
        return _list_sets(args, model)
    if args.command == "list":
        return _list_sheets(args, model, chosen)
    if args.command == "schedules":
        return _schedules(args, model, {s.number for s in chosen})

    failed = _choose(args, model, chosen)
    if failed:
        return failed
    return _print(args, model, fmts, settings)


def _print(args, model, fmts, settings):
    """`print` of the sheets and views chosen (args.sheets, args.views) in the formats `fmts`."""
    if len(fmts) > 1 or fmts[0] in ("png", "jpg", "tif"):  # images: by render_formats, a file per sheet
        output = args.output or "out/sheets"
        summary = model.render_formats(fmts, output, args.sheets, args.jobs, geometry_jobs=args.geometry_jobs,
                                       sheet_timeout=args.sheet_timeout, settings=settings, views=args.views)
        print(f"wrote {_printed(summary)} as {', '.join(f.upper() for f in fmts)} to {summary['output']}"
              f" ({len(summary['files'])} files) in {summary['elapsed_s']:.1f} s")
        return 0
    fmt, = fmts
    output = args.output or {"pdf": "out/sheets", "dwfx": "out/sheets", "dxf": "out/dxf"}[fmt]
    if fmt == "pdf":
        summary = model.render_to_pdf(output_path=output, sheet_numbers=args.sheets, workers=args.jobs, benchmark=True,
                                     geometry_jobs=args.geometry_jobs, sheet_timeout=args.sheet_timeout,
                                     settings=settings, views=args.views)
    elif fmt == "dwfx":
        summary = model.render_to_dwfx(output, args.sheets, args.jobs, geometry_jobs=args.geometry_jobs,
                                       sheet_timeout=args.sheet_timeout, settings=settings, views=args.views)
    else:
        summary = model.export_dxf(output, args.sheets, geometry_jobs=args.geometry_jobs, views=args.views)
    print(f"wrote {_printed(summary)} to {summary['output']}"
          + (f" ({len(summary['files'])} files)" if len(summary["files"]) > 1 or fmt == "dxf" else "")
          + f" in {summary['elapsed_s']:.1f} s")
    return 0


def _list_sheets(args, model, chosen):
    """`list`: the sheets chosen, as a table (with --params their parameters), CSV or JSON."""
    from .render import scale_text
    if not model.sheets:
        print(f"rvt-prt: {args.model} has no sheets", file=sys.stderr)
    params = model.sheet_parameters if args.params or args.csv or args.json else {}
    if args.csv:
        import csv
        columns = list(dict.fromkeys(n for s in chosen for n in params[s.number]))
        w = csv.writer(sys.stdout, lineterminator="\n")
        w.writerow(columns)
        for s in chosen:
            w.writerow([params[s.number].get(c, "") for c in columns])
        return 0
    if args.json:
        print(json.dumps([{"number": s.number, "name": s.name,
                           "size_in": [round(s.size[0] * 12, 2), round((s.size[1] - s.bottom) * 12, 2)],
                           "viewports": [{"detail": v.detail, "view": v.view_name, "scale": scale_text(v.scale)}
                                         for v in s.viewports],
                           "parameters": params[s.number]} for s in chosen], indent=2, ensure_ascii=False))
        return 0
    for s in chosen:
        vps_str = "; ".join(f"{v.detail} {v.view_name} ({scale_text(v.scale)})" for v in s.viewports)
        print(f"{s.number:6} {s.name:32} {s.size[0] * 12:.1f} x {(s.size[1] - s.bottom) * 12:.1f} in  viewports: {vps_str}")
        for name, value in params.get(s.number, {}).items():
            if value and name not in ("Sheet Number", "Sheet Name"):
                print(f"       {name}: {value}")
    return 0


def _choose(args, model, chosen):
    """What `print` prints, in args.sheets and args.views: a set's sheets and views (--set) with
    those named besides, of the sheets those of `chosen` (--where); 1 with what is wrong said, for
    a set or view the model has not or no sheet left, else None."""
    if args.sets:  # a set's sheets and views, with those named besides
        found = model.sheet_sets
        missing = [n for n in args.sets if n not in found and n.casefold() not in {k.casefold() for k in found}]
        if missing:
            print(f"rvt-prt: {args.model} has no View/Sheet Set " + ", ".join(f'"{n}"' for n in missing)
                  + (f"; it has {', '.join(repr(k) for k in found)}" if found else "; it has none"), file=sys.stderr)
            return 1
        by_name = {k.casefold(): v for k, v in found.items()}
        sheets, views = list(args.sheets or []), list(args.views or [])
        for n in args.sets:
            numbers, names = by_name[n.casefold()]
            sheets += numbers
            views += names
        # None, not [], where there are none: no sheet numbers prints every sheet, but where views are given
        args.sheets = list(dict.fromkeys(sheets)) or None
        args.views = list(dict.fromkeys(views)) or None
        if not args.sheets and not args.views:
            print(f"rvt-prt: the View/Sheet Set {', '.join(args.sets)} of {args.model} holds no sheet or view rvt-prt prints",
                  file=sys.stderr)
            return 1

    if args.views:  # a misspelt view said before the print
        try:
            model.select_views(args.views)
        except LookupError as e:
            print(f"rvt-prt: {e}", file=sys.stderr)
            return 1

    if args.where:  # the sheets the filters chose, of those --sheet names
        named = args.sheets
        args.sheets = [s.number for s in chosen if not named or s.number in named]
        if not args.sheets:  # never an empty list passed on: that would print every sheet
            print(f"rvt-prt: no sheet of {args.model} numbered {', '.join(named or [])} matches "
                  + " and ".join(f'"{w}"' for w in args.where), file=sys.stderr)
            return 1
    return None


def _printed(summary):
    """"3 sheets", "2 views", "3 sheets and 2 views": what a print's summary says it printed."""
    sheets, views = summary["sheets_count"], summary.get("views_count", 0)
    parts = ([f"{sheets} sheet{'s' if sheets != 1 else ''}"] if sheets or not views else []) \
        + ([f"{views} view{'s' if views != 1 else ''}"] if views else [])
    return " and ".join(parts)


def _list_sets(args, model):
    """`list --sets`: Revit's View/Sheet Sets saved in the model, each with its sheets and views."""
    sets = model.sheet_sets
    if args.json:
        print(json.dumps([{"name": k, "sheets": s, "views": v} for k, (s, v) in sets.items()], indent=2, ensure_ascii=False))
        return 0
    if not sets:
        print(f"rvt-prt: {args.model} has no View/Sheet Sets", file=sys.stderr)
    for name, (sheets, views) in sets.items():
        print(f"{name}: {len(sheets)} sheet{'s' if len(sheets) != 1 else ''}, {len(views)} view{'s' if len(views) != 1 else ''}")
        if sheets:
            print("  sheets: " + ", ".join(sheets))
        for v in views:
            print("  view:   " + v)
    return 0


def _list_views(args, model):
    """`list --views`: each view that prints on its own, its scale, and the sheets it is placed on."""
    from .render import scale_text
    on = {}
    for s in model.sheets:
        for v in s.viewports:
            on.setdefault(v.view_id, []).append(s.number)
    rows = [(v.number, v.viewports[0].view_name, scale_text(v.viewports[0].scale), on.get(v.viewports[0].view_id, []))
            for v in model.views]
    if args.json:
        print(json.dumps([{"view": label, "name": name, "scale": scale, "sheets": sheets} for label, name, scale, sheets in rows],
                         indent=2, ensure_ascii=False))
        return 0
    if not rows:
        print(f"rvt-prt: {args.model} has no views that print on their own", file=sys.stderr)
    for label, _name, scale, sheets in rows:
        print(f"{label:44} {scale:14} " + (f"on {', '.join(sheets)}" if sheets else "on no sheet"))
    return 0


def _schedules(args, model, chosen):
    """The schedules on the `chosen` sheets: listed, as CSV files in a directory, or as JSON."""
    import csv
    import pathlib
    tables = [t for t in model.schedules() if chosen & set(t.sheets)]
    if args.json:
        print(json.dumps([{"name": t.name, "sheets": t.sheets, "columns": t.columns, "rows": t.rows, "kinds": t.kinds}
                          for t in tables],
                         indent=2, ensure_ascii=False))
        return 0
    if args.output is None:
        if not tables:
            print(f"rvt-prt: no schedule with rows on the sheets of {args.model}", file=sys.stderr)
        for t in tables:
            print(f"{t.name:40} {len(t.rows):5} rows x {len(t.columns)}  on {', '.join(t.sheets)}")
        return 0
    out = pathlib.Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    names = [t.name for t in tables]
    for t in tables:
        name = t.name if names.count(t.name) == 1 else f"{t.name} - {t.sheets[0] if t.sheets else ''}"
        f = out / ("".join(c if c.isalnum() or c in " -_.()" else "_" for c in name).strip(" .") + ".csv")
        with open(f, "w", newline="", encoding="utf-8-sig") as fh:  # the mark tells Excel it is UTF-8
            w = csv.writer(fh)
            w.writerow(t.columns)
            w.writerows([str(c) for c in r] for r in t.rows)
    print(f"wrote {len(tables)} schedules to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
