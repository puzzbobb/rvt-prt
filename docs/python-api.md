# Python API

The public API is what `import rvt_prt` exports:

| Name | What it is |
|---|---|
| `RevitModel` | A Revit project opened for listing and printing its sheets |
| `UnsupportedFile` | Raised for a file that is not a Revit project, is damaged or made to mislead a reader, or is from a release rvt-prt does not read. A `ValueError` |
| `NoSheets` | Raised when a print finds no sheet to draw. A `LookupError` |
| `__version__` | The installed version, as a string |

Everything else in the package (`rvt_prt.core`, `model`, `elements`, `geometry`, `render`,
`formats`, `metrics`) is internal. It can be imported, and [How it works](how-it-works.md)
describes it, but it carries no promise of stability between releases.

rvt-prt is at version 0.1. The public API may still change before 1.0.

## A first example

```python
from rvt_prt import RevitModel

model = RevitModel("Snowdon Towers Sample HVAC.rvt")

for sheet in model.sheets:
    print(sheet.number, sheet.name, [v.view_name for v in sheet.viewports])

summary = model.render_to_pdf("out/sheets.pdf", sheet_numbers=["M101", "M102"], workers=4)
print(summary["files"], summary["elapsed_s"])
```

## RevitModel

### `RevitModel(path)`

Opens the project at `path` (a `str` or `pathlib.Path`). Opening reads only the file's directory.
The sheets are read when first asked for.

Raises `FileNotFoundError` when there is no such file, and `UnsupportedFile` when the file is not
a Revit project or cannot be read as one.

### `model.sheets`

The model's sheets, as a list of `Sheet` objects sorted by sheet number. Read once and kept.

Raises `UnsupportedFile` for a file from a Revit release whose sheets cannot be read. The message
names the release, or the build date when the file records no release.

### `model.get_sheet(sheet_number)`

The sheet with that number (for example `"M101"`), or `None`.

### `model.sheet_parameters`

`{sheet number: {parameter name: value}}`: each sheet's parameters as Revit shows them, all as
strings. The built-in ones come first (`Sheet Number`, `Sheet Name`, `Appears In Sheet List`,
`Sheet Issue Date`, `Drawn By`, `Checked By`, `Designed By`, `Approved By`, `Current Revision`,
`Current Revision Date`, `Current Revision Description`, `Current Revision Issued To`,
`Current Revision Issued By`), then the model's project and shared parameters that hold text,
whole numbers or Yes/No, by name. A Yes/No parameter is `"Yes"` or `"No"`; one with no value is
`""`. Read once and kept.

### `model.sheet_revisions`

`{sheet number: [(number, date, description, issued to, issued by)]}`: the revisions each sheet
lists in its Revisions on Sheet, in the project's order, so the current revision is last. Each is
numbered as that sheet numbers it, which differs from the project's number when revisions are
numbered per sheet. Read once and kept.

### `model.project_parameters`

`{name: value}` of the project's information: `Project Number`, `Project Name`, `Client Name` and
`Project Issue Date`, `""` where unset. Read once and kept.

### `model.views`

The views that print on their own (floor and ceiling plans, sections, elevations, 3D and drafting
views), each as a `Sheet` numbered `"<kind> - <name>"` with an empty name and the view as its one
viewport.

### `model.sheet_sets`

Revit's View/Sheet Sets saved in the model: a dict from each set's name to its sheet numbers and its
views' names, as `views` numbers them. Print one with
`model.render_to_pdf(path, sheet_numbers=sheets or None, views=views)`.

### `model.select_views(names)`

The views whose name or `"<kind> - <name>"` matches one of `names`, in any case, `*` and `?` as
wildcards. Raises `LookupError` naming those no view has.

### `model.select_sheets(where)`

The sheets (`Sheet` objects) whose parameters satisfy every filter in `where`, a list of strings
written as for `--where` ([Command line](usage.md#choosing-sheets-by-their-parameters)). An empty
list selects every sheet. Raises `ValueError` for a string that is not a filter, and `LookupError`
for a name no sheet parameter has.

```python
issue = model.select_sheets(["Appears In Sheet List=Yes", "Sheet Group=Architectural"])
model.render_to_pdf("issue.pdf", sheet_numbers=[s.number for s in issue])
```

Pass `sheet_numbers` only when the list is not empty: an empty list prints every sheet.

### `model.render_to_pdf(output_path, sheet_numbers=None, workers=None, benchmark=False, geometry_jobs=None, sheet_timeout=None, settings=None, **options)`

Prints sheets to vector PDF.

| Argument | Meaning |
|---|---|
| `output_path` | A path ending in `.pdf`: every sheet in that one file, a page and a bookmark each. Any other path is a folder: each sheet goes to its own file in it, `<number> - <name>.pdf` |
| `sheet_numbers` | The sheets to print, by number. `None` prints all, but where only `views` are given |
| `views` | Views to print, each on a page of its own as Revit prints a view: names, or `"<kind> - <name>"` (`"Floor Plan - L2"`), `*` and `?` as wildcards (see [Views](usage.md#views)). With `views` and no `sheet_numbers`, only the views. All the output methods take it |
| `workers` | Sheets drawn at once, each in its own process. `None` uses the CPU count |
| `benchmark` | `True` also prints the stage times to stdout |
| `geometry_jobs` | Models and links whose caches are built at once on a first print. `None` reads `RVT_PRT_GEOMETRY_JOBS`, else `0`: as many as cores and free memory allow. `1` builds them one by one in this process |
| `sheet_timeout` | Seconds a sheet may take to draw before it is stopped. `None` reads `RVT_PRT_SHEET_TIMEOUT`, else no limit |
| `colour` | `"colour"`, `"black"` (Black Lines) or `"grey"` (Grayscale), as `print --colour` (see [Colour](usage.md#colour)). `None` reads `RVT_PRT_COLOUR`, else `"colour"`. Raises `ValueError` for another |
| `layers` | `True` puts what each sheet draws on PDF layers: the model's lines by category, the title block, grids, text and so on (see [Layers](usage.md#layers)). `None` reads `RVT_PRT_LAYERS`, else none |
| `image_dpi` | An image's pixels an inch, where the format is `"png"`, `"jpg"` or `"tif"` (`render_formats`). `None`: 150 |
| `pdf_info`, `pdf_author`, `pdfa` | As `print --pdf-info`, `--pdf-author`, `--pdfa`: the PDF's title, subject and keywords from the project and its sheets, its author, and PDF/A-2b (see [Document information and PDF/A](usage.md#document-information-and-pdfa)) |
| `stamp`, `watermark` | A plot stamp along each PDF page's foot and a watermark across it, as `print --stamp`, `--watermark` take them (fields as `file_name`'s, with `<f>` the model's file and `<t>` the time; see [Plot stamp and watermark](usage.md#plot-stamp-and-watermark)). `None`: none |
| `file_name` | Each sheet's file name, when `output_path` is a folder: a template of fields as `print --name` takes them (`"<s>_<r> <sn>"`; see [File names](usage.md#file-names)). `None` is `"<s> - <sn>"`. Raises `LookupError` for a field no sheet parameter has |
| `clean_lines` | `True` draws lines as CAD plots do (see [Clean lines](usage.md#clean-lines)). `None` reads `RVT_PRT_CLEAN_LINES`, else off |
| `hide_unreferenced_tags` | `True` leaves out the elevation marks and section lines of views that are on no sheet, as Revit's Hide unreferenced view tags |
| `halftone_thin_lines` | `True` prints a halftone linked model's lines black and thin rather than grey, as Revit's Replace halftone with thin lines |
| `links_blue` | `True` prints the linked models' lines in blue, as Revit's View links in blue |
| `paper`, `orientation`, `zoom`, `placement` | Each sheet put on paper, as `print --paper`, `--orientation`, `--zoom`, `--placement` take them (`paper="A3"`, `zoom="50"`, `placement="10mm,10mm"`; see [Paper](usage.md#paper)). `None`: each page is the sheet |
| `date_format`, `invalid_char` | How `<d>` writes the date in `file_name` and fields in `output_path` (`"yy-MM-dd"`), and what replaces the characters a file name cannot hold (`"_"`; `""` drops them); see [File names](usage.md#file-names) |
| `raster` | `True` prints each PDF page as one image at the raster quality (300 pixels an inch without one), as Revit's Raster processing (see [Raster processing](usage.md#raster-processing)); no layers |
| `raster_quality` | `"low"`, `"medium"`, `"high"` or `"presentation"`: images scaled down to 72, 150, 300 or 600 pixels an inch as placed (see [Raster quality](usage.md#raster-quality)). `None` reads `RVT_PRT_RASTER_QUALITY`, else images as held |
| `settings` | All of the above as one `rvt_prt.settings.PrintSettings`, which the keyword arguments override. `PrintSettings.of(**options)` makes one, as the environment and the arguments give it; `PrintSettings.load(path)` reads one that `.save(path)` (or `print --save-settings`) wrote |

`output_path` may hold fields, `<d>`, `<pn>` and the project parameters (`"issue/<pn>/<d>"`), filled in as `print -o` fills them.

Returns a [summary](#the-summary). Raises `NoSheets` when no sheet matches.

### `model.render_to_dwfx(output_path, sheet_numbers=None, workers=None, benchmark=False, geometry_jobs=None)`

Prints sheets to DWFx: the PDF's content, with the linework grouped by the element that drew it.
A path ending in `.dwfx` holds every sheet in one package. Any other path is a folder with one
package per sheet. Returns a summary.

### `model.export_dxf(output_dir, sheet_numbers=None, benchmark=False, geometry_jobs=None)`

Writes each plan view placed on the sheets as `<view name>.dxf` in `output_dir`, in model feet,
with family instances as blocks. Needs the `dxf` extra (ezdxf). Returns a summary.

### `model.render_formats(formats, output_path, sheet_numbers=None, workers=None, ...)`

Prints sheets to several formats at once (`("pdf", "dwfx", "dxf")`; `"png"`, `"jpg"` and `"tif"` write each sheet as an image), the model decoded once for
them all; each format's output is as its own method writes it. `output_path` is a folder they all
go to, or a file named for one of the formats (`"issue/set.pdf"`), the others then beside it
(`issue/set.dwfx`, DXF's views in `issue/set/`). Takes `settings` and the print options as
`render_to_pdf` does. Returns a summary whose `files` are every format's and `formats` lists them.

### `model.view_drawings(sheet_numbers=None)`

The same plan views as `export_dxf` writes, kept in memory: a dict from sheet number to a list of
drawings. The drawing objects are internal (`rvt_prt.formats.drawing.Drawing`) and may change.

### The summary

The three output methods return a dict:

| Key | Value |
|---|---|
| `sheets_count` | How many sheets were printed |
| `views_count` | How many views were printed (`views`) |
| `output` | The output path, as given |
| `files` | The files written, as a list of paths |
| `elapsed_s` | Seconds the print took |
| `peak_rss_mb` | The printing process's peak memory in MB (PDF only, else `None`) |
| `stages` | Seconds per stage, as a dict |

## Sheet

| Attribute | Meaning |
|---|---|
| `number` | The sheet number, for example `"M101"` |
| `name` | The sheet name |
| `size` | The paper's `(width, height)` in **feet**. Multiply by 12 for inches |
| `viewports` | The views placed on the sheet, as a list of viewport objects |
| `fields` | The sheet's title block fields (drawn by, checked by, date and so on), as a dict |
| `scheduled` | Whether the sheet appears in the sheet list |

Each viewport has `detail` (its detail number), `view_name`, `scale` (100 for 1 : 100) and
`view_id`. Its other attributes describe how the view is placed and are internal.

## Errors

```python
from rvt_prt import NoSheets, RevitModel, UnsupportedFile

try:
    RevitModel(path).render_to_pdf("out", sheet_numbers=["A101"])
except FileNotFoundError:
    ...                       # no such file
except UnsupportedFile as e:
    print(e)                  # "old.rvt is from Revit 2011: rvt-prt reads the sheets of Revit 2014-2027 files only"
except NoSheets as e:
    print(e)                  # "no sheets to print in model.rvt numbered A101"
```

A linked model that is not found is not an error. The print goes on without it, and a warning on
stderr names the file and the folders searched.

## Things to know

- **Progress output.** The API is silent by default. The command line turns progress on. To see
  it from your own code, call `rvt_prt.core.progress.enable(True)` before printing (internal,
  and may change).
- **Processes.** On Linux and macOS a print forks worker processes: one per sheet being drawn,
  and on a first print one per model whose caches are built. Call the output methods from the
  main thread of a process that can fork. On Windows sheets are drawn one at a time in the
  calling process.
- **Caches.** A print writes caches under the cache folder (`RVT_PRT_CACHE`, see
  [Fonts, linked models and caches](configuration.md#caches)). The folder is read when
  `rvt_prt` is imported, so set the variable before the import.
- **One model per process is the tested case.** Printing several different models from one
  long-lived process works through the same code, but module-level state is shared between
  prints. For a batch, one process per model is the safe choice.
- **Licence.** PDF pages are written with PyMuPDF, which is AGPL-3.0 (or commercial). That
  matters if you distribute a program built on rvt-prt or offer it over a network. See the
  README's licence section.
