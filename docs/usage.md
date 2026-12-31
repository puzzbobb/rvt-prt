# Command line

The `rvt-prt` command has eight subcommands. `python -m rvt_prt` is the same command.

| Command | What it does |
|---|---|
| [`rvt-prt list MODEL`](#list) | Lists the sheets and the views placed on each |
| [`rvt-prt print MODEL`](#print) | Prints sheets and views to PDF, DWFx or images, or their plan views to DXF |
| [`rvt-prt run JOBFILE`](#run) | Prints the jobs of a job file, each model in a process of its own |
| [`rvt-prt schedules MODEL`](#schedules) | Lists the schedules placed on sheets, or writes them out as CSV or JSON |
| [`rvt-prt diff OLD NEW`](#diff) | Marks what changed between two versions of a model's sheets, in revision clouds |
| [`rvt-prt compare REFERENCE OURS`](#compare) | Scores one drawing against another, line by line |
| [`rvt-prt cache`](#cache) | Shows what the cache folder holds, or clears it |
| [`rvt-prt ifc MODEL -o FILE`](#ifc) | Writes rvt-rs's IFC4 export of the model |

`rvt-prt --version` prints the version, and `rvt-prt COMMAND --help` lists a command's
options.

A command that cannot go on stops with one line on stderr and exit status 1. This covers a
missing file, a file that is not a Revit project, a damaged file, a file from a Revit release
that is not supported, and a request for sheets the model does not have. Any other failure is
also one line, and `RVT_PRT_DEBUG=1` shows its traceback.

For a file you do not trust, give `--memory-limit` and `--sheet-timeout`
([`SECURITY.md`](../SECURITY.md)).

## list

```bash
rvt-prt list model.rvt
```

One line per sheet: its number, name, paper size in inches, and its viewports. Each viewport is
shown as its detail number, the view's name and the view's scale.

```text
A101   TEST                             42.0 x 30.0 in  viewports: 1 Level 1 - Fine (1 : 100); 2 Level 1 - Medium (1 : 100); 3 Level 1 - Coarse (1 : 100)
```

A model with no sheets prints nothing on stdout and says so on stderr.

| Option | Meaning |
|---|---|
| `--where FILTER` | Only the sheets whose parameters match. Repeat it for several, which must all hold. See [Choosing sheets by their parameters](#choosing-sheets-by-their-parameters) |
| `--params` | Each sheet's parameters that have a value, a line each under the sheet |
| `--csv` | Every sheet's parameters as CSV on stdout: a row per sheet, a column per parameter |
| `--json` | Every sheet as JSON: its number, name, paper size in inches, viewports and parameters |
| `--sets` | Revit's View/Sheet Sets saved in the model (`print --set`) instead, each with its sheets and views. With `--json`, as JSON |
| `--views` | The views that print on their own (`print --view`) instead: each as `<kind> - <name>`, its scale, and the sheets it is on. With `--json`, as JSON |

```bash
rvt-prt list model.rvt --params
rvt-prt list model.rvt --csv > sheets.csv
rvt-prt list model.rvt --json --where "Appears In Sheet List=Yes"
```

```text
A101   First Floor Plan                 42.0 x 30.0 in  viewports: 1 L1 (1/8" = 1'-0")
       Appears In Sheet List: Yes
       Sheet Issue Date: 08/28/22
       Drawn By: APF
       Sheet Group: Architectural
```

### Choosing sheets by their parameters

`list`, `schedules` and `print` take `--where`, once or several times, to choose sheets by their parameters.

| Filter | A sheet matches when |
|---|---|
| `NAME=VALUE` | the parameter is VALUE. `*` stands for any text and `?` for one character: `"Sheet Number=A1*"` |
| `NAME!=VALUE` | the parameter is anything else |
| `NAME~TEXT` | the parameter contains TEXT: `"Sheet Name~plan"` |

- **Names** are the parameters' names as Revit shows them. The built-in ones are `Sheet Number`,
  `Sheet Name`, `Appears In Sheet List`, `Sheet Issue Date`, `Drawn By`, `Checked By`,
  `Designed By`, `Approved By`, and the current revision's: `Current Revision`,
  `Current Revision Date`, `Current Revision Description`, `Current Revision Issued To` and
  `Current Revision Issued By`. The current revision is the latest of the revisions the sheet
  lists in its Revisions on Sheet, numbered as the sheet numbers it. After them come the model's project and shared parameters
  that hold text, whole numbers or Yes/No (`Sheet Group`, say). `list --params` shows a model's.
  Parameters that are numbers with units, such as lengths, are not read yet.
- **Names and values** are compared in any case. A Yes/No parameter is `Yes` or `No`, and
  `true`, `false`, `1` and `0` mean the same. A parameter a sheet has no value for is empty, so
  `"Drawn By="` chooses the sheets without one.
- **A name no sheet parameter has** stops the command with a line listing the names there are,
  and exit status 1. So does a filter that no sheet matches.
- Put a filter with spaces in quotes.

```bash
rvt-prt print model.rvt -o issue.pdf --where "Appears In Sheet List=Yes" --where "Sheet Group=Architectural"
rvt-prt print model.rvt -o plans --where "Sheet Name~plan" --where "Sheet Number!=SD*"
```

With `--sheet` as well, a sheet is printed when it is one of those numbered and matches the filters.

## print

```bash
rvt-prt print model.rvt                       # every sheet, each to its own PDF in out/sheets
rvt-prt print model.rvt -o sheets             # the same, in sheets/
rvt-prt print model.rvt -o sheets.pdf         # every sheet in one PDF
rvt-prt print model.rvt -o plans.pdf --sheet M101 --sheet M102 -j 4
```

| Option | Meaning |
|---|---|
| `-o`, `--output PATH` | A folder, or a `.pdf` or `.dwfx` file. Default: `out/sheets` (`out/dxf` for DXF) |
| `-f`, `--format pdf\|dwfx\|dxf\|png\|jpg\|tif[,...]` | The output format, or several, comma-separated (`-f pdf,dwfx,dxf`), written from one reading of the model. See [Several formats at once](#several-formats-at-once) and [Images](#images). Default: from the output's extension, else `pdf` |
| `--dpi N` | An image's pixels an inch, for `-f png`, `jpg`, `tif`. Default 150 |
| `--sheet NUMBER` | Print only this sheet. Repeat it for several |
| `--set NAME` | Print a View/Sheet Set saved in the model, as Revit's Print dialog prints it: its sheets and views. Repeatable. See [View/Sheet Sets](#viewsheet-sets) |
| `--view NAME` | Print this view on a page of its own, as Revit prints a view: its name or `"<kind> - <name>"`, `*` and `?` as wildcards. Repeatable. Without `--sheet` or `--where`, only the views are printed. See [Views](#views) |
| `--where FILTER` | Print only the sheets whose parameters match: `"Appears In Sheet List=Yes"`. Repeatable. See [Choosing sheets by their parameters](#choosing-sheets-by-their-parameters) |
| `-j`, `--jobs N` | Sheets drawn at once, each in a process of its own. Default: the number of CPU cores |
| `--geometry-jobs N` | Models and links whose caches are built at once on a first print. Default: `RVT_PRT_GEOMETRY_JOBS`, else `0`, which means as many as the cores and free memory allow. `1` builds them one after another in the printing process |
| `--sheet-timeout SECONDS` | Stop a sheet that takes longer than this to draw. It is drawn again without its sections' model linework, and failing that left blank with a note. Default: `RVT_PRT_SHEET_TIMEOUT`, else no limit |
| `--memory-limit GB` | The most address space the print and each of its workers may take. The print runs in a process of its own, and past the limit it stops with one line (`out of memory within --memory-limit ...`, exit status 1). Linux and macOS |
| `--thin-lines`, `--no-thin-lines` | Print every line at one thin width, whatever its pen. See [Thin lines](#thin-lines). Default off |
| `--clean-lines`, `--no-clean-lines` | Draw lines as CAD plots do: lines that meet as one line with sharp corners, and line patterns running on around corners. See [Clean lines](#clean-lines). Default: `RVT_PRT_CLEAN_LINES=1`, else off (lines as Revit prints them) |
| `--colour {colour,black,grey}` | As Revit's print colour options: `colour`, `black` (Black Lines) or `grey` (Grayscale). See [Colour](#colour). Default: `RVT_PRT_COLOUR`, else `colour` |
| `--paper SIZE` | Put each sheet on this paper: `A0` to `A4`, `Letter`, `Tabloid`, `ANSI-D`, `ARCH-D`, ... or `841x594mm`. See [Paper](#paper). Default: each page is the sheet |
| `--orientation {auto,portrait,landscape}` | The paper's orientation. Default `auto`: the sheet's |
| `--zoom fit\|PERCENT` | `fit` to fill the paper (the default), or a percentage of the sheet's size |
| `--placement center\|X,Y` | `center` (the default), or the sheet's lower left corner from the paper's: `10mm,10mm` |
| `--raster` | Print each PDF page as one image, as Revit's Raster processing, at the raster quality (300 pixels an inch without one). See [Raster processing](#raster-processing) |
| `--raster-quality {low,medium,high,presentation}` | Scale images down to 72, 150, 300 or 600 pixels an inch as placed, as Revit's Raster quality. See [Raster quality](#raster-quality). Default: `RVT_PRT_RASTER_QUALITY`, else as the model holds them |
| `--hide-unreferenced-tags` | Leave out elevation marks and section lines of views that are on no sheet. See [Revit's view options](#revits-view-options) |
| `--halftone-thin-lines` | Print a halftone linked model's lines black and thin, not grey. See [Revit's view options](#revits-view-options) |
| `--links-blue` | Print the linked models' lines in blue. See [Revit's view options](#revits-view-options) |
| `--layers`, `--no-layers` | PDF layers that a PDF reader turns on and off: the model's lines by category, and the title block, grids, details, text, tags and so on. See [Layers](#layers). Default: `RVT_PRT_LAYERS=1`, else none, as Revit's PDFs |
| `--date-format FORMAT` | How `<d>` writes the date in `--name` and the output's path: `yy-MM-dd`, `dd.MM.yyyy`. See [File names](#file-names). Default `yyyy-MM-dd` |
| `--invalid-char CHAR` | What replaces the characters a file name cannot hold. Default `_`; `""` leaves them out |
| `--stamp [TEXT]` | A plot stamp along each PDF page's foot, with fields as `--name` takes them. Default text `"<f> \| <s> - <sn> \| <d> <t>"`. See [Plot stamp and watermark](#plot-stamp-and-watermark) |
| `--watermark TEXT` | TEXT across each PDF page, grey and seen through: `"PRELIMINARY"`. Fields as `--stamp` |
| `--pdf-info` | Fill the PDF's title, subject and keywords from the project and its sheets. See [Document information and PDF/A](#document-information-and-pdfa) |
| `--pdf-author NAME` | The PDF's author |
| `--pdfa` | Write PDF/A-2b, for archiving. Turns `--layers` off |
| `--name TEMPLATE` | Each sheet's file name when the output is a folder, from its fields: `"<s>_<r> <sn>"`. See [File names](#file-names). Default `"<s> - <sn>"` |
| `--settings FILE` | The print settings saved in FILE. Options given as well override them. See [Saved settings](#saved-settings) |
| `--save-settings FILE` | Save this print's settings to FILE, and print |
| `-q`, `--quiet` | No progress lines or bar. Warnings and the summary still print |

### Where the output goes

- **A folder** (any path that does not end in `.pdf` or `.dwfx`): each sheet goes to its own
  file in it, named `<number> - <name>.pdf`. The folder is created if needed.
- **A `.pdf` file**: every sheet in one PDF, one page and one bookmark per sheet.
- **A `.dwfx` file**: every sheet in one DWFx package.
- **DXF** always writes a folder, one `<view name>.dxf` per plan view placed on the sheets.

Existing files with the same names are overwritten. Nothing else in the folder is touched.

### File names

`--name` names each sheet's file, when the output is a folder, from a template. Each field in
angle brackets is replaced by the sheet's value:

| Field | Value |
|---|---|
| `<s>` | Sheet number |
| `<sn>` | Sheet name |
| `<d>` | The date printed, as `2026-12-17` |
| `<r>` | Current revision |
| `<rd>` | Current revision date |
| `<pn>` | Project number |
| `<f>` | The model's file name, as `model.rvt` |
| `<t>` | The time printed, as `14:05` |
| `<NAME>` | Any other sheet parameter, by the name `rvt-prt list --params` shows (`<Drawn By>`, `<Sheet Group>`), or a project one: `<Project Name>`, `<Client Name>`, `<Project Issue Date>` |

```bash
rvt-prt print model.rvt -o issue --name "<s>_<r> <sn>"     # M101_C2 Level 1 Ductwork.pdf
rvt-prt print model.rvt -o issue --name "<d> <s>"          # 2026-12-17 M101.pdf
```

Fields are read in any case. A field the sheet has no value for is left out with the separator
before it, so a sheet with no revision is `M101 Level 1 Ductwork.pdf` rather than
`M101_ Level 1 Ductwork.pdf`. Characters a file name cannot hold, such as `/` and `:`, become `_`.
Two sheets that would get the same name are told apart by ` (2)`, ` (3)` and so on. A field that
names no sheet parameter stops the print before it starts, with a list of the fields there are.
The date is the one the Date/Time Stamp shows, so `SOURCE_DATE_EPOCH` sets it too.

`--date-format` writes `<d>` in the tokens Revit's add-ins use: `yyyy` (2026), `yy` (26), `MMMM`
(December), `MMM` (Dec), `MM` (12), `M`, `dd` (07), `d`, `HH`, `mm` (minutes) and `ss`; anything
else is written as it is, so the separator is yours: `yy-MM-dd`, `dd.MM.yyyy`, `yyyyMMdd`.
`--invalid-char` sets what replaces `/`, `:` and the other characters a file name cannot hold
(`_` by default; `""` leaves them out).

The output's path takes fields too: `<d>`, `<pn>` and the project parameters, so a print can go
to a folder per project and day. Each field's value has its invalid characters replaced; the
rest of the path is as written:

```bash
rvt-prt print model.rvt -o "issue/<pn>/<d>" --name "<pn>-<s>_<r>" --date-format yyMMdd
# Snowdon: issue/7765328-33-M/261217/7765328-33-M-M001_1.pdf
```

In the browser version, set them under **Print settings**, File names, and choose **A PDF per
sheet (zip)**.

### Formats

| Format | What is written |
|---|---|
| PDF | Vector pages at the sheet's paper size, with the model's line weights, colours and patterns, and fonts embedded as subsets. Text can be searched and copied. A plan's elevation arrows and section lines link to the viewports that show those views: on their page in one PDF, or in that sheet's file when each sheet has its own |
| DWFx | The same content as an XPS-based DWFx package, with the linework grouped by the element that drew it |
| DXF | Each plan view in model feet, with family instances as blocks. Needs the `dxf` extra (`pip install -e ".[dxf]"`) |
| PNG, JPEG, TIFF | Each sheet as an image at `--dpi`, as the PDF's page looks. See [Images](#images) |

DWFx and DXF exist mainly so that a print can be compared with Revit's own exports, element by
element (see [compare](#compare)).

### Views

`--view` prints a view by itself, as Revit prints a view rather than a sheet: no title block and no
view title, the view at its scale, the page what it draws and an 18 pt margin, cut by its crop
region where that is on. Floor plans, ceiling plans, sections, elevations, 3D views and drafting
views print, whether or not they are on a sheet; templates and schedules do not.

A view is named by its kind and name, as Revit names a view's exported file, since a floor plan
and a ceiling plan often share their level's name. `--view` takes either that or the name alone,
which picks every view so named:

```bash
rvt-prt list model.rvt --views
rvt-prt print model.rvt --view "Floor Plan - L2" --view "Elevation - *" -o views
rvt-prt print model.rvt --sheet A101 --view "{3D}" -o issue.pdf   # sheets, then views
```

```text
Floor Plan - L2                              1/8" = 1'-0"   on M102
Elevation - North - Mech                     1/8" = 1'-0"   on no sheet
```

Each view is a page bookmarked with its `<kind> - <name>`, or its own file of that name. A view on a
sheet prints as its viewport does there: test02's seven cropped sections and elevations each draw
every line their viewport draws on A101 (`tests/integration/test_views.py`). Links to views go to a
view's page as to a viewport's. `-f dxf` writes the plan views among them.

### Plot stamp and watermark

`--stamp` writes a line of small text along each page's foot, as plotters stamp their prints: by
default the model's file, the sheet and the date and time printed. `--watermark` writes its text
across the page from lower left to upper right, grey and seen through, sized to two thirds of the
diagonal. Both take the fields `--name` does, with `<f>` and `<t>` (see [File names](#file-names)),
kept as they are, not made fit for a file name.

```bash
rvt-prt print model.rvt --stamp -o issue.pdf                       # model.rvt | M101 - Level 1 Ductwork | 2026-12-17 14:05
rvt-prt print model.rvt --stamp "<pn> <s> rev <r>, printed <d>" --watermark "PRELIMINARY - <d>"
```

Both go on the paper, where `--paper` puts the sheet on one, and into the image with `--raster`.
They are drawn in Helvetica, which shows Latin-1 characters only; others are drawn as "?". PDF only.

### Document information and PDF/A

Every PDF records when it was printed and by what (its creation and modification dates and its
producer, `rvt-prt` and its version), as Revit's PDFs do; their title, author, subject and keywords
are empty, as Revit's are. `--pdf-info` fills them: a print in one file is titled by the project's
name (else the model's file name), a sheet's own file by its number and name, and each file's
keywords are its sheets' numbers; the subject is the project's number and name. `--pdf-author` sets
the author.

`--pdfa` writes PDF/A-2b (ISO 19005-2, level B), the archival PDF: every font embedded (the plot
stamp's too), an sRGB output intent with its ICC profile, the document information repeated as XMP
metadata, and links marked to print. Layers are left out. These files have not been checked with a
PDF/A validator here; check them with one (veraPDF) where an archive requires it.

```bash
rvt-prt print model.rvt --pdfa --pdf-info --pdf-author "A. Drafter" -o archive.pdf
```

### View/Sheet Sets

Revit's Print dialog saves the sheets and views to print together as a named View/Sheet Set. `--set`
prints one by its name, in any case:

```bash
rvt-prt list model.rvt --sets
rvt-prt print model.rvt --set "HVAC Sheets" -o issue.pdf
rvt-prt print model.rvt --set "HVAC Sheets" --where "Sheet Number=M2*" --sheet M001
```

```text
HVAC Only: 16 sheets, 24 views
  sheets: M000, M002, M100, M101, ...
  view:   Floor Plan - L1 - Block 43
```

The set's views print each on a page of its own, as `--view` prints them, after its sheets.
`--sheet` and `--view` add to the set; `--where` keeps those of its sheets that match.

### Images

`-f png`, `jpg` or `tif` writes each sheet (and view) as an image file, as Revit's Export Image
does: the page as the PDF draws it, on its paper with `--paper`, with its stamp and watermark, at
`--dpi` pixels an inch (default 150). With `--colour black` or `grey` the image is greyscale. Images
always go a file per sheet, named as the PDFs would be, into the output folder, or beside a named
PDF in a folder of its name:

```bash
rvt-prt print model.rvt -f png --dpi 300 -o images              # images/M101 - Level 1.png
rvt-prt print model.rvt -f pdf,png -o issue/set.pdf             # issue/set.pdf, issue/set/M101 - Level 1.png
```

PNG and TIFF (Deflate-compressed) are lossless and drawn in strips, so a large sheet's whole image
is never in memory: Snowdon's M101, 42 x 30 in, at 300 dpi is 12601 x 9000 pixels, a 4.1 MB PNG,
in 10.1 s against the PDF's 7.7 s. JPEG is smaller for sheets with photographs and fills, but blurs
fine lines, and is drawn whole. Each file records its resolution, so it prints at the sheet's size.

### Several formats at once

`-f` takes several formats, comma-separated, as the export plug-ins' format boxes do. The model
is read and decoded once, then each format is written from it, so this is quicker than a print
per format: Snowdon's M101, M001 and M201 as PDF and DWFx took 11.6 s, against 5.5 s and 9.9 s
printed apart. Each format's output is the same as it would be on its own.

```bash
rvt-prt print model.rvt -f pdf,dwfx,dxf -o issue            # issue/A101 - Plans.pdf, .dwfx, Level 1.dxf
rvt-prt print model.rvt -f pdf,dwfx,dxf -o issue/set.pdf    # issue/set.pdf, issue/set.dwfx, issue/set/*.dxf
```

A folder takes every format, under the same file names (`--name`). A file named for one of the
formats (`set.pdf`) puts each of the others beside it under its name, and DXF's views in a folder
of that name. Without `-o`, they go to `out/sheets`.

### Clean lines

By default a print draws its lines as Revit prints them. Each piece of a line is a stroke of its
own with round ends. Where two lines meet at a corner, their round ends overlap, so heavy pens
print rounded, slightly blobby corners. A line pattern also starts again on every piece. A
dashed arc is drawn in many short pieces, so it can print almost solid.

`--clean-lines` draws them as AutoCAD and MicroStation plots do:

- Pieces of one pen that meet end to end, within 0.01 pt, are drawn as one line. This includes
  pieces from different elements, such as a wall's layers or its cut and projected lines. Where
  more than two meet, the line goes on the straightest way. A shape that closes is drawn closed.
- Corners are mitred: square and sharp. A corner sharper than about 29 degrees is cut off
  square, so it does not end in a long spike.
- A line pattern runs on along the whole line and around its corners. A dash can bend around
  a corner.
- A line drawn twice in the same place is drawn once. This often happens where two elements
  share an edge, and it makes the file smaller.

What is drawn and where stays the same; only the corners, the dashes and the file size change.
One thing can differ: where lines of two different pens overlap, a different one may end up on
top. That is because all the strokes of one pen are drawn together.

On Snowdon HVAC's M101, the PDF draws 5,742 inches of line instead of 9,406, and M101 and M201 together are 42% smaller (1.2 MB rather than 2.0 MB).
Revit's own print draws 4,941 inches. The line match scores against Revit's print are
unchanged. The cost is a fraction of a second per sheet.

It applies to PDF and DWFx. Set `RVT_PRT_CLEAN_LINES=1` to make it the default; in Python, use
`render_to_pdf(..., clean_lines=True)`. In the browser version, tick **Clean lines** under
**Print settings**.

### Thin lines

`--thin-lines` prints every line at one width, 0.24 pt (1/300 in), the thinnest line Revit
prints, whatever its pen: the model's lines, hatching, the title block, text boxes and tables.
It is like Revit's **Thin Lines** switch, which shows a view this way on screen, and is useful
for checking a dense drawing or for a print to mark up. Text and fills are not changed, and a
line of width 0 (the thinnest the printer draws) stays so.

The width is the same for every model, not the model's pen 1: some models' pen 1 is heavier
than most of their lines (test02's annotation pen 1 is 0.85 pt; its walls print at 0.37 pt).

On Snowdon HVAC's M101 the PDF has one line width instead of eight, and is 5% smaller. It
costs nothing measurable. It applies to PDF, DWFx, DXF and images. In Python, use
`render_to_pdf(..., thin_lines=True)`. In the browser version, tick **Thin lines** under
**Print settings**.

### Colour

`--colour` does what Revit's Print Setup colour options do:

| Option | What prints |
|---|---|
| `colour` | The model's colours, as Revit prints them in Color (the default) |
| `black` | Black Lines: every line, pattern line and text that is not white in black. Solid fills and images in greys |
| `grey` | Grayscale: everything in greys, each colour as light as it looked |

```bash
rvt-prt print model.rvt -o issue.pdf --colour black
```

A colour's grey is its luma, 0.299 red + 0.587 green + 0.114 blue, for lines, fills, text and
images alike. White stays white, so masking regions still hide what lies under them. A halftone
linked model stays its grey in `black` too, so an architectural background stays in the background.
DWFx prints take the same option. In the browser version, choose it from **Colours** under
**Print settings**.

### Revit's view options

These do what the options of the same names in Revit's Print Setup do:

| Option | Revit's option | What it does |
|---|---|---|
| `--hide-unreferenced-tags` | Hide unreferenced view tags | Elevation marks and section lines whose views are on no sheet of the model are left out. An elevation marker none of whose arrows is left goes too |
| `--halftone-thin-lines` | Replace halftone with thin lines | A halftone linked model's lines print black, at the model's thinnest pen (pen 1 at the view's scale), rather than grey |
| `--links-blue` | View links in blue | The linked models' lines print blue; the host model's keep their colours |

Revit's Hide ref/work planes, Hide scope boxes and Hide crop boundaries need no option:
rvt-prt never prints reference planes, work planes, scope boxes or crop boundaries.

### Paper

Without these options, each page is its sheet, as in Revit's own PDFs. These options do what
Revit's Print Setup does with a paper size:

| Option | Revit's setting | What it does |
|---|---|---|
| `--paper A3` | Paper size | Each sheet goes on paper of this size. A name (`A0` to `A4`; `Letter`, `Legal`, `Tabloid`; `ANSI-A` to `ANSI-E`; `ARCH-A` to `ARCH-E1`), or `WIDTHxHEIGHT` with `mm`, `in` or `pt` (`841x594mm`, `36x24in`; a size without a unit is in mm) |
| `--orientation` | Orientation | `auto` (the default) turns the paper to the sheet's orientation; `portrait` or `landscape` sets it. The sheet itself is never turned |
| `--zoom` | Zoom | `fit` (Fit to page, the default) scales the sheet to fill the paper, with no margin; a percentage (`100`, `50%`) prints it at that share of its size |
| `--placement` | Paper placement | `center` (the default) centres the sheet; `X,Y` (`10mm,10mm`, `0.5in,0.5in`) puts its lower left corner that far from the paper's |

```bash
rvt-prt print model.rvt -o half-size.pdf --paper A3              # A1 sheets fitted to A3
rvt-prt print model.rvt -o check.pdf --paper A1 --zoom 50 --placement 20mm,20mm
```

`--zoom` and `--placement` also work without `--paper`: the paper is then the sheet's own size.
The sheet stays vector, its text searchable, and the links from elevation and section marks
still go to their views. A link to another sheet's file opens that file at its first page's top,
not at the view, as where the other file put its sheet on its paper is not known. Paper applies
to PDF; DWFx pages are the sheets.

### Raster quality

`--raster-quality` is Revit's Print Setup option of the same name. rvt-prt prints everything else
as vectors, so it applies to the raster images on the sheets: each is scaled down to this many
pixels an inch at the size it is placed, and never up.

| Option | Pixels an inch |
|---|---|
| `low` | 72 |
| `medium` | 150 |
| `high` | 300 |
| `presentation` | 600 |

Revit does not document the resolution each of its settings stands for; these are the usual
ones. Without the option, images print with all the pixels the model holds. Snowdon's cover sheet,
four pages of 2550 x 3300 pixels at 300 pixels an inch: 2.6 MB as held or at `high`, 1.1 MB at
`medium`, 0.46 MB at `low`.

### Raster processing

`--raster` is Revit's Raster processing: each PDF page printed as an image, not as lines and text,
at the raster quality's pixels an inch (`--raster-quality`; 300, `high`, without it). It suits
a sheet that must look the same in every viewer and printer, whose fills and transparency some
cannot draw, or one that should not be taken apart again. Its text can no longer be searched or
copied, it has no layers (`--layers` is set aside), and it is larger and slower to print:
Snowdon's M101, M001 and M201, 4.6 MB as vectors, are 15 MB at 300 pixels an inch, 6.8 MB in
black and white and 5.3 MB at `medium`. Links to views and sheets are kept. The page is drawn in
strips, so that a large sheet's whole image is never in memory at once. DWFx prints stay vectors.

### Layers

`--layers` puts what each sheet draws on PDF layers (optional content), which Acrobat, Foxit,
Bluebeam and most other PDF readers list in a Layers panel and can turn on and off:

| Layer | What it holds |
|---|---|
| Title block | The title block, its labels and its revision schedule |
| Grids and levels | Grids, levels, elevation marks and section lines |
| Model | Elements drawn from the host model's own outlines (3D views, some MEP plans) |
| Model categories | The model's lines, a layer per Revit category: Walls, Doors, Duct Curves, Pipe Fitting, ... |
| Hatching | Cut patterns of elements' materials |
| Schedules | Schedules placed on the sheet |
| Images | Raster images |
| Imported CAD | Imported and linked DWG, DXF and DGN files |
| Details and symbols | Filled regions, detail lines, detail components and annotation symbols |
| Text | Text notes |
| Tags | Element tags and room tags |
| Viewport titles | The views' titles |

```bash
rvt-prt print model.rvt -o issue.pdf --layers
```

Every layer is on when the file opens, so the page looks as it does without layers. A category
that rvt-prt has no name for goes on **Other model lines**; the model does not store the names
of Revit's built-in categories. With layers, each category's lines are drawn together rather than
element by element, so where lines of two categories overlap, the order they stack in can differ
a little from Revit's. In one PDF of many sheets, a layer is shared by every page that uses it.
Only PDF has layers; DWFx groups the linework by element already, and DXF has its own layers. In
the browser version, tick **PDF layers** under **Print settings**.

### Saved settings

`--save-settings office.json` saves the print's settings (every option on this page that changes
what is printed or how files are named) to a JSON file, as Revit saves a print setup by name.
`--settings office.json` prints with them. Options given as well override the file's, and the
on and off options have `--no-` forms for that: `--no-layers`, `--no-clean-lines`, `--no-thin-lines`.

```bash
rvt-prt print model.rvt -o issue --colour black --paper A3 --name "<pn>-<s>_<r>" --save-settings office.json
rvt-prt print other.rvt -o issue --settings office.json
rvt-prt print other.rvt -o check.pdf --settings office.json --no-layers --zoom 50
```

A file's settings stand in for the environment variables'. A setting the file does not name
takes its default. In the browser version, **Save…** and **Load…** under **Print settings** write and
read the same files, so a file saved on the command line loads there, and the other way round.

### What you see while it prints

`print` reports each stage on stderr as it starts, with the seconds since it began and the memory
the process holds:

```text
[   2.1 s  0.1 GB] model 1/1: TestProject2.rvt: meshes, patterns, saved graphics, stairs, phases
[   2.1 s  0.1 GB]   meshing TestProject2.rvt (once per file: cached in out/links)
[   3.5 s  0.1 GB]   building the saved_graphics cache of TestProject2.rvt (once per file or decoder change)
[   4.2 s  0.1 GB] drawing 1 sheet(s), up to 1 at a time
[   5.4 s] sheet A101 drawn (1/1)
wrote 1 sheets to out/test02.dwfx in 5.5 s
```

While the sheets are drawn it shows a bar: sheets done, those being drawn, and memory free.
Piped to a file, the bar is a line per sheet. The last line, on stdout, is the summary. A PDF
print also reports its stage times against the previous print of the same model.

### Linked models

A model's linked models are drawn too, their building elements halftone in mechanical, electrical
and plumbing views, as Revit prints them. They are found
by file name: beside the model, in a `links/` folder beside it, then in the folders
`RVT_PRT_LINKS` names. A link that is not found is left out of the print, with a warning that
names the file and the folders searched. See
[Fonts, linked models and caches](configuration.md#linked-models).

## run

```bash
rvt-prt run issue.json [--only NAME] [--dry-run] [-q]
```

Prints the jobs of a job file one after another, each in a process of its own, so that no two
models are in memory together: an issue of several models in one command, unattended. A job that
fails is said, and the rest go on; the exit status is then 1. Every job is checked before the first
prints (a missing model, a key no job has, a setting that cannot be: exit status 2).

```json
{"rvt-prt jobs": 1,
 "settings": "issue-settings.json",
 "jobs": [
  {"name": "HVAC", "model": "models/hvac.rvt", "set": "HVAC Sheets", "formats": ["pdf", "dwfx"],
   "output": "issue/<pn>/<d>/HVAC", "settings": {"stamp": "<f> <s> <d> <t>"}},
  {"name": "Architecture", "model": "models/arch.rvt", "where": ["Sheet Group=A*"], "output": "issue/arch.pdf",
   "jobs": 2}
 ]}
```

| Key | Meaning |
|---|---|
| `settings` | The print settings every job starts from: a settings file (`print --save-settings` writes one) or the settings by name, as [Saved settings](#saved-settings) lists them |
| `name` | What `--only` and the summary call the job. Default `job 1`, `job 2`, ... |
| `model` | The model to print |
| `set`, `sheets`, `views`, `where` | What to print, as `print --set`, `--sheet`, `--view`, `--where` take it: a text or a list |
| `formats` | The formats, as `print -f` takes them. Default `["pdf"]` |
| `output` | As `print -o` takes it, fields and all |
| `settings` | The job's own: by name, over the file's; a settings file's path, in their place |
| `jobs` | Worker processes, as `print -j` |

Paths are from the job file's folder. `--dry-run` says each job's `rvt-prt print` command and prints
nothing. Snowdon's "HVAC Sheets" set's M10x sheets and test02 as PDF and PNG, from one job file:
21.8 s.

## schedules

```bash
rvt-prt schedules model.rvt                   # each schedule: rows, columns, the sheets it is on
rvt-prt schedules model.rvt -o schedules      # each to schedules/<name>.csv
rvt-prt schedules model.rvt --json --where "Sheet Number=M0*"
```

The schedules placed on sheets, their cells' text as the print shows it: the rows in their sorted
order, with group headers, footers and the grand total, and numbers in their units (`62 SF`). A
schedule placed on several sheets is one table. One whose rows differ by sheet, as a title block's
revision schedule's do, is a table per sheet, and its files are named `<name> - <sheet number>.csv`.
Blank rows are left out. CSV files are UTF-8, marked so that Excel reads them as such.

| Option | Meaning |
|---|---|
| `-o`, `--output FOLDER` | Write each schedule to a CSV file in FOLDER: its column headings, then its rows |
| `--json` | Every schedule as JSON on stdout: its name, sheets, columns, rows, and each row's kind (`row`, `header`, `footer` or `total`) |
| `--where FILTER` | Only the schedules on the sheets whose parameters match. See [Choosing sheets by their parameters](#choosing-sheets-by-their-parameters) |

Only schedules placed on a sheet are read, and of those the kinds the print draws: sheet lists,
revision schedules, and schedules of spaces, mechanical equipment and family instances.

## diff

```bash
rvt-prt diff model-v1.rvt model-v2.rvt -o changes.pdf
rvt-prt diff issued/ out/sheets --ignore '\d+:\d+:\d+' --ignore '\d+/\d+/\d+'
```

Compares two versions of a model's sheets and writes a PDF of the sheets that changed, each with a
red revision cloud around every area that differs, and of the sheets that are new. Its bookmarks
say `<number> (<n> changes)` or `<number> (new)`. The summary on stdout names each changed, new and
removed sheet. Nothing is written when nothing changed.

Each version is a model, printed for the comparison, or a print of rvt-prt's: one PDF, or a folder
of a PDF per sheet (what `print` writes by default). Sheets are matched by number. On a sheet in
both, everything the pages draw is compared, line by line and word by word, to 0.1 pt: a moved,
added, removed or restyled line is a change, and so is changed text. Changes near each other are
one area.

Two models are printed one after the other, each in a process of its own, with the same time in
their Date/Time Stamps (`SOURCE_DATE_EPOCH`). Prints made at different times differ at their
stamps; `--ignore` leaves those words out.

| Option | Meaning |
|---|---|
| `-o`, `--output FILE` | The PDF of changed and new sheets. Default: `out/changes.pdf` |
| `--sheet NUMBER` | Compare only this sheet. Repeat it for several |
| `--ignore REGEX` | Leave out of the comparison the words this pattern matches whole. Repeatable |
| `-j`, `--jobs N` | Sheets drawn at once in each print of a model |

## compare

```bash
rvt-prt compare revit_exports/M101.dxf out/M101.dwfx
rvt-prt compare revit_exports/ out/sheets.dwfx --json
rvt-prt compare revit_exports/M101.dxf out/dxf --blocks
```

`compare` reads a reference drawing (normally Revit's own export) and one of ours, and reports
how much of each lies on the other. Either side may be a PDF, DWFx or DXF file, or a folder of
them. Drawings are paired by sheet number or view name.

| Option | Meaning |
|---|---|
| `--sheet NAME` | Only these sheet numbers or view names. Repeatable |
| `--tol X` | How close a point must be to count as matched. Default 0.03 in for sheets, 0.05 ft for views |
| `--step X` | The spacing of sample points along lines. Default 0.01 in, 0.02 ft |
| `--top N` | How many of the worst elements to list per side. Default 15 |
| `--blocks` | Compare family blocks in their own coordinates instead (Revit's DXF sheet export against our DXF view export) |
| `--json` | Print the scores as JSON |

The report gives **recall** (the share of the reference's line length that ours also draws) and
**precision** (the share of ours that the reference also draws), overall, by layer, and for the
worst elements on each side:

```text
A101: recall  98.7%  precision  99.5%  (reference 596 in of line, ours 471)  text  90.0%
  by layer (share matched, length):
    ours  99.4%      331.3  (none)
    ours 100.0%       45.3  Walls cut
    ours  98.0%       20.6  Furniture
    ref  100.0%      165.9  Z-040-M_ELEVATION
    ref   80.6%       40.2  Z-020-M_TITLE_BLOCK
  worst groups (ref: missed by ours; ours: not in ref):
    ref   96.5%      222.8  E9274  9274 9267 TitleBlocks B 11 x 17 Horizontal ...
    ours  95.8%        8.6  E5083  5083 Test_Furniture Furniture
```

Each group is an element: `E9274` is element id 9274. [Accuracy](accuracy.md) explains how to
export a sheet from Revit and read these numbers.

A sheet (in inches) cannot be compared with a view (in feet). `compare` says so and skips the
pair.

## cache

```bash
rvt-prt cache                          # what the cache folder holds, per model
rvt-prt cache --clear model.rvt        # remove one model's entries
rvt-prt cache --clear                  # remove every entry
```

```text
cache folder: /home/you/.cache/rvt-prt
       94.2 MB    21 entries  Snowdon Towers Sample Architectural.rvt
       15.2 MB    47 entries  Snowdon Towers Sample HVAC.rvt
        0.9 MB    42 entries  TestProject2.rvt
        0.0 MB     1 entries  (fonts)
      110.3 MB  total
```

`--clear` takes model paths or file names, or one of the groups the listing names: `(bench)`,
`(unfinished)` and `(fonts)`. Printed sheets are never touched. Clearing a cache only makes the
next print of that model slow again.

## ifc

```bash
rvt-prt ifc model.rvt -o model.ifc
rvt-prt ifc model.rvt -o model.ifc --saved-meshes
```

Writes the IFC4 export that rvt-rs makes of the model, as rvt-rs's own `rvt-ifc` tool does, and
reports how many building elements it holds. `--saved-meshes` writes family instances as their
saved meshes instead of boxes. Large models then need over 4 GB of memory.

This command is a convenience. The IFC is rvt-rs's work, and rvt-prt does not read it back.

## Measuring tools

Three more tools score whole sheet sets. They are development tools, run as modules, and their
options may change:

```bash
python -m rvt_prt.metrics.metrics OURS.pdf REVIT_PDF_DIR [dpi] [radius] [mode]
python -m rvt_prt.metrics.blockbench MODEL REVIT_DXF_DIR
python -m rvt_prt.metrics.geobench summary
```

[Accuracy](accuracy.md#measuring-tools) describes each.
