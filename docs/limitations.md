# Limitations

rvt-prt is not a complete Revit renderer. It draws what has been decoded and measured against
Revit's own prints, and this page lists what is known to be missing or different. If your sheets
depend on something listed here, the print will differ from Revit's there.

The list comes from the development record and is in user terms. It is not exhaustive: Revit has many features that no reference model here uses.
[Accuracy](accuracy.md) shows how to find out what differs on a model of your own.

## Supported files

| Files | Support |
|---|---|
| Revit 2019 to 2027 projects (`.rvt`) | Supported. Every such file of the test corpus prints |
| Revit 2014 to 2018 | Read by the same code. Text is checked on Autodesk's 2015 to 2018 samples, whose notes, labels and title blocks read as in their later copies; the rest of their drawings is unverified |
| Revit 2012 and 2013 | Two corpus files print. System elements (walls, floors) have no geometry there, so only family instances and annotations are drawn |
| Revit 2011 and older | Not supported. The command stops with a message naming the release |
| Families (`.rfa`), templates (`.rte`) | Not printed. They have no sheets |
| Models with no sheets | Nothing to print. rvt-prt prints sheets, not single views |
| Cloud models, models on Revit Server | Only as a local `.rvt` file |

What each corpus file does is in `bench/versions.md`.

Workshared files: a view hides the worksets it turns off, and those not "Visible in all views" that
it does not turn on. In files older than Revit 2024 the elements' worksets are not read, and all are
drawn. A linked model's worksets are not taken into account.

## Views

| View type | State |
|---|---|
| Floor plans, ceiling plans | Drawn: cut at the view range's cut plane and projected. The best-measured views |
| Sections, elevations | Drawn: cut at the view plane, hidden lines removed. Heavy for whole buildings |
| Schedules on sheets | Drawn: sheet lists, element schedules, revision tables |
| Drafting views | Their detail lines, text, filled regions and images are drawn |
| 3D views | A simplified orthographic drawing of the model's own ducts and equipment only. No shading, no crop, no linked models |
| Legends | Drawn: their components in elevation or plan, detail lines, text, regions and images. The text inside a component's symbol (a receptacle's "GFCI") is not. Only a pipe elbow is measured against Revit; doors, receptacles and lights are checked by eye. No model at hand has a wall, floor or other system type in a legend |
| Detail and callout views | Drawn as the plan or section they are. Detail components owned by one view are drawn in every plan of the model (they should appear only in their own view) |
| Area plans | Drawn as plans. Area boundaries are left out |
| Consistent Colors display | Drawn in floor plans, for the model's own elements. Its materials' drafting surface patterns are drawn, model patterns (brick, tiles) not. Linked models, ceiling plans and sections are not coloured, and a DXF has no fills |
| Shaded, realistic, ray-traced display | Not supported. Everything prints as hidden-line linework |

## What is not drawn, or drawn differently

### Annotation

- **Dimensions**: linear, radial and angular ones are drawn, with their type's lines, ticks, text and
  units. Linear and radial ones are measured against Revit; no reference shows an angular one. Arc
  length and diameter dimensions, spot elevations, spot coordinates and spot slopes are not drawn. A
  tick other than a diagonal or an arrow is drawn as a diagonal. Arrows are not flipped outside a
  short segment, a text moved away gets no leader, and a segment shown as "EQ" prints its length. A
  dimension of elements the view does not show is still drawn. Its text lies up to 0.9 points nearer
  to or further from its line than Revit's.
- **Elements hidden one by one** in a view are left out, but not those of a linked model, nor a
  link hidden whole. A hidden stair's treads can still show.
- **Surface transparency** set by category is followed in ceiling plans only, not in floor plans, sections or
  elevations. At other settings than 50% it has not been checked against a Revit print.
- **Ramps**' "UP" and "DN" are not drawn: the file holds no graphics of them.
- **Tags** whose label names a parameter not read yet are left out. A linked element's tag shows a
  duct's size or a Mark only, and is drawn where the element itself is hidden.
- **Text with mixed formatting**: bold or italic changing within a line is not drawn as such.
- **Section heads and level heads** are drawn simply. The families Revit uses for them are not.
  Elevation markers are drawn by their family where their type names one, else simply too.
- **Grids with a gap or a custom centre** are drawn in one line pattern from end to end.
- **Keynotes, revision clouds, matchlines, scope boxes, reference planes**: not measured against
  any reference. Assume they are missing.
- **The Date/Time Stamp** in a title block shows the time of the rvt-prt print, as day/month/year
  whatever the machine's own format. It is drawn in its label's direction (up the sheet's edge
  in Autodesk's title blocks). A stamp longer than its box wraps where Revit prints one line.

### Model elements

- **Walls** are single solids. Compound wall layers at Medium and Fine detail are not drawn. Door
  and window openings are cut a little wider than Revit's. Wall sweeps and reveals in plan differ.
- **Walls, floors, roofs and ceilings** are drawn from the solids Revit saved for them. Where such a
  solid cannot be meshed whole (some with trimmed curved faces), rvt-rs's shape is drawn instead,
  which can be flat where the element slopes. Stairs, stringers and railings do not use their saved
  solids.
- **Hidden lines in plans**: a floor plan hides what lies under the walls and columns it cuts, but
  nothing behind floors or other elements below the cut.
  A chair under a table, or a wall under a slab, is drawn where Revit hides it. Ceiling plans do
  hide what is above the floors and roofs over the cut, and the building's elements above the
  walls and curtain walls there.
- **Flex ducts** have the strokes of the one line pattern and scale seen in a Revit print (1:96). Others
  are drawn with the same strokes.
- **Handrails and top rails above the cut plane** are left out. Revit draws some of them.
  Railing balusters are drawn as separate symbols.
- **Solid-fill cut patterns** are left empty. Hatched cut patterns are drawn.
- **Phases**: elements are shown or hidden by the view's phase and phase filter, but the
  filter's graphic overrides are not applied. A demolished element that the filter shows
  overridden (dashed, say) is drawn as it is.
- **View filters and visibility overrides**: categories and filters that *hide* elements are
  applied, and so are categories in halftone and, in plans, a filter's projection line colour,
  solid surface fill, transparency (of fills) and halftone. Annotation and detail symbols also take its line
  weight and line pattern; model elements do not. Its hatched fills and cut overrides are not applied, nor are the colours a view gives a whole category or a single element.
- **Linked models**: a view that sets a link to a display of its own ("By Linked View", custom) is
  not followed, nor is one that hides a link in sections. A link's own annotations and view-specific elements
  are never drawn. Nested links are not followed.
- **Design options, groups, parts, assemblies, point clouds and topography**: not measured against
  any reference. Assume they are missing or drawn as plain geometry.
- **Imported CAD** is drawn in plans, drafting views, legends and sheets, not in sections, elevations
  or 3D views. A linked model's CAD files and 3D face meshes are not drawn. AutoCAD's stroke fonts
  other than Simplex print in a substitute, heavier than Revit's.
- **Extensible Storage** data is not read.

### Pages

- **A sheet without a title block** prints on a page fitted to its contents. Its margin may not
  match Revit's.
- **Title block labels** print at the size of their text type, as Revit prints it. A label that
  does not read left to right is sized by a rule measured on two title blocks only (both
  Date/Time Stamps). A label whose text type is not found falls back to its box's height, which
  can be a few percent small.
- **Text of mixed style in one line** (a regular heading with an italic colon, a bold name in a
  sentence) is drawn in each run's style. Underline is
  drawn on a line whose words are all underlined, not on part of one.
- **Raster images** placed on sheets are drawn. Images that Revit generates at print time
  (rendered views, shaded views) are not.

## Accuracy

On the reference models, plans and ceiling plans reach 95 to 98% recall and 94 to 98% precision
against Revit's PDF, and family symbols 91% and 84% ([Accuracy](accuracy.md)). A print is good
for reading, checking and comparing. It is **not** a substitute for Revit's print where the
drawing is a contract document: check it against Revit's before you rely on it.

## Platforms

| Platform | State |
|---|---|
| Linux, 64-bit ARM (Debian-based) | Developed and tested here |
| Linux, x86-64 | Expected to work. Untested |
| macOS | Untested. Worker processes are forked, which is not safe with every system library there |
| Windows | Untested. No worker processes: sheets are drawn one at a time, with no memory guard |

There are no prebuilt packages. Installing compiles a Rust extension
([Installing](install.md)).

## Memory and time

A sheet with a section or elevation of a whole building needs 1.5 to 2 GB of its own, and large
sheet sets take minutes ([Performance and memory](performance.md)). A sheet that does not fit in
memory even alone is drawn without its section linework, or left blank, with a message.

## Input you do not trust

rvt-prt bounds what a hostile file can do: how much it may inflate to, the counts it may claim,
which files it can make the print open, and, with `--sheet-timeout` and `--memory-limit`, the
time and memory it may take. Reading the model has no time limit of its own, and the native
extension and the PDF library parse file data with their own safeguards. Print untrusted files
with both limits, in a sandbox or container. See [`SECURITY.md`](../SECURITY.md).

## Licence of a dependency

rvt-prt is Apache-2.0, but it writes PDFs with PyMuPDF, which is AGPL-3.0 unless you hold a
commercial licence from Artifex. That affects anyone who distributes a program built on
rvt-prt or offers one over a network.
