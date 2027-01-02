# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Plans in the Consistent Colors visual style print in colour: ducts, pipes and fittings in their
  system type's material, equipment in its own, with its transparency or the view filter's, each
  over what lies under it. On the 46 of an MEP model's sheets with Revit's prints that this release's
  colours and duct fixes change, mean recall goes from 82.8% to 87.4% and precision from 86.5% to
  87.4%; its roof plans' recall from 49% and 60% to 94%. Materials' drafting surface patterns are drawn
  too, where Revit draws them (its clearance zones' cross-hatching). Linked models, ceiling plans and sections
  stay line drawings, and a DXF has no fills.
- Linear, radial and angular dimensions, in PDF, DWFx and DXF, on their own PDF layer. Against
  Revit's DXF of the 12 it prints of an MEP model's 21 placed ones, all 124 lines match to 0.3
  points; the other 9 are left out as Revit leaves them out. No reference shows an angular one.
  Feet and fractional inches are written as Revit does (`5' - 6 1/2"`). Spot dimensions are still
  not drawn.
- Legend components: a legend's doors, devices and fittings, in elevation or plan, with hidden lines
  removed. The one kind with a Revit print to check, an MEP model's pipe elbow on six sheets, has
  its ends within 0.05 points of Revit's, at Revit's line weight. The text inside a symbol (a
  receptacle's "GFCI") is not drawn.
- Imported and linked CAD files (DWG, DXF, DGN) in plans, drafting views, legends and sheets: lines,
  hatches, fills and text, from the graphics Revit saved, so the CAD file is not needed. Four files
  linked in an MEP model, against Revit's prints: its level 1 plans' ink recall goes from 17-37% to
  93-96%, precision from 81-85% to 93-95%.

### Fixed

- Text in Verdana and Georgia prints at Revit's size: a type's size is the height of its font's own
  capitals, and Arial's had been used for all (a 3.5 mm Verdana note is 13.5 points, not 14). A
  note's line up to 1.4 points over its box stays whole, whatever its size: headings and room names
  of an MEP model's lighting plans had broken in two (five plans' recall from 85-90% to 93-96%).
- Cones in families (lamp shades, reducers) have their real size: a cone's surface was read by its height where
  Revit keeps the length of its side, and a wide one came out over four times too large. All 606 edges
  checked in four models now meet the flat faces they border, and none did.
- Lights, and other fittings Revit shows above a plan's cut, are filled in the Consistent Colors style as
  ducts are, and hide the parts inside them: a hanging light had shown its fixings. On an MEP model's
  lighting plan the share of ink far off Revit's colour goes from 10.7% to 7.0%.
- The annotation symbols inside devices' families (a presence detector's circled "PD", an emergency light's
  mark) print in plans, at their size on paper, in the detail levels they show at. On an MEP model's lighting
  plan recall goes from 94.9% to 98.0%. A type parameter of a nested family now takes its host's value too.
- Symbols print the text of the families nested in them: the "M" of a meter, "UPS", "FACU". On an MEP model's
  schematics recall goes up by as much as 1.8 points.
- Text notes are aligned by their own setting, not their RTF's, which can keep an old one; a note hung by its
  middle or bottom counts the empty lines at its end; a word wider than its box starts at the box's left.
- A solid Revit does not print (a light source's ball) is left out.
- Elevation markers are drawn by their family, with their sheet and detail numbers and view names, in the plans
  whose view range their views reach. On an MEP model they now show on the same 20 sheets as in Revit's prints.
- Text in symbols sits at its font's height, as notes do.
- Grids stop at their ends, as Revit's do, unless a scope box sets them: only then do they run on past. A grid
  whose type is continuous takes the type's own line style, not its centre's.
- Dashed lines have the same dash at both ends, as Revit's do, and one shorter than its pattern is solid.
- A pipe symbol placed along a line hides the lines under it again, 2 mm wide and as long as the pipe, and a dashed
  line starts again on either side. An MEP model's schematics go from 97-98% recall to 99.4% and over. With the
  grids, the mean of its sheets goes from 97.9% recall and 99.0% precision to 99.3% and 99.4%.
- Dependent views show their primary view's notes, tags, dimensions, symbols and detail lines; they had none. An
  MEP model's coordination plan goes from 94.5% recall to 99.0%.
- A view title set to show only among several viewports is left out on a sheet of one: its line had crossed the
  sheet.
- Grids and section marks are drawn over filled and masking regions, as Revit draws them.
- Title block labels in Verdana and Georgia print at Revit's size, as notes do: a 5 mm Verdana title is 19.5 points,
  not 20, and stays on one line where its box fits it.
- A self-sizing revision table's cell may run to its column's far side before it wraps, as in Revit's prints: five
  sheets of an MEP model had rows a line too high.
- CAD text across a view's edge is cut there letter by letter, as Revit cuts it, not kept or dropped whole.
- Title blocks print what Revit saved for them: a logo kept as an imported drawing, which was missing, and a nested
  key plan's curved walls, without the reference lines that place them. Recall 98.2% to 99.1% on a 39-sheet model.
- Spline curves in saved family graphics are drawn.
- A text note set not to wrap keeps each line whole past its box, as in Revit: legends had their labels a line too low.
- A revision table's columns take their own alignment: numbers and dates set centred print so.
- Text notes' lists print as Revit's: a dash and its text on a line broken inside a numbered item start at
  the item's indent and the next tab stop, and the text of items 10 and up starts a space after the
  number. Spaces at a line's end no longer push its last word down. An MEP model's mechanical plans
  with such notes go from 89-91% recall to 98-99%.
- A line of Arial Narrow breaks where Revit breaks it, 0.55 points over its box and not 1.4: 170 labels of a
  39-sheet MEP model had stayed on one line.
- Notes in Verdana sit at Revit's height; they were 0.1 of their size low (2.9 points at 27.5).
- A revision table with no revisions ends at its header, without the line above it.
- A sheet left blank says why on its page: memory, time, or the error. All were put down to memory.
- Detail and annotation symbols placed along a line (the pipes of a schematic) are as long as their
  line, without the white strip that hid what lay beside them, and take the colour, line weight, pattern
  and halftone a view's filters give them, or are hidden by them. An MEP model's nine pipework and
  drainage schematics had printed most pipes black, thin or not at all.
- The text in a mirrored symbol reads the right way, in its mirrored place, not upside down, and a
  symbol's long notes wrap at their box. With the above, the nine schematics' ink recall goes from
  76-90% to 94-96%, precision from 83-96% to 96-98%.
- Solid regions in symbols and title blocks are filled in every file: the solid pattern is the one the
  file stores without lines, not always number 20. A logo drawn in a title block's family prints, and
  safety symbols have their colours. On 60 sheets of an MEP model against Revit's prints, mean ink
  recall goes from 94.0% to 96.4%.
- A title block's revision table that sizes itself to its rows prints as Revit draws it: no empty rows,
  with its title, the gap under its header, and long cells wrapped. Revision numbers keep their
  sequence's prefix (P01, not 01), in the table and in the title block. On 58 sheets of an MEP model,
  mean ink precision goes from 93.9% to 95.5%.
- A symbol's filled and masking regions are stacked in the order its family sets: a schematic's flow
  arrows print solid, not hidden by their own mask.
- A title block label in Verdana up to 0.6 points over its box stays on one line ("Scale (@ A0):").
- Upright ducts carry their system type's rise/drop symbol: a cross, a diagonal, or the half-filled
  box. All 102 that an MEP model's Revit prints show have theirs; the types' other symbols, round
  ducts' and pipes' are not drawn. In plans with colours a shaft no longer covers the ducts that
  come up in it, and a riser a hair out of plumb is no longer drawn as a sliver.
- An element joined to several duct or pipe systems (a heat recovery unit, a sink) is drawn without
  a system's colour, as Revit draws it, not in the first one's; and a linked model's fixtures in
  their system's colour are in halftone where the view draws their category so.
- Flex ducts are drawn in plans as Revit draws them, strokes across their course, not as an outline
  (the one pattern Snowdon HVAC's 31 have; others keep the outline).
- Ducts, pipes and fittings in their system's colour are drawn at their category's line weight, not
  at a fixed 1.3 points: an MEP model's are 0.51 points, as in Revit's prints of it.
- Text notes and title blocks in Verdana break their lines where Revit does on machines without the
  font (most Linux ones), and are as wide: the font drawn in its place is fitted to Verdana's own
  widths, regular and bold. Against 60 of Revit's prints of an MEP model, mean recall goes from 86.2%
  to 91.2%, precision from 88.3% to 92.3%, and no sheet is worse.
- The parts nested in a family (a plant unit's access zones) are shown and hidden with it where it is
  in a design option; they were drawn in every view, without their unit.
- Ducts and pipes print in their system type's line colour where an add-in keeps data of its own on
  the type: those types' colours could not be read, 86 of an MEP model's 93, and their ducts printed
  near black.
- Vertical ducts and pipes are drawn turned as they stand, round ones as circles, not as boxes square
  to the model's axes, which lay askew on sheets whose project is turned from them.
- A view shows and hides what its template says, for what the template sets, not its own older copy:
  an MEP model's roof coordination plan had lost its duct bends and tapers.
- Plans show the cable trays, tray fittings, electrical equipment (busbar trunking) and linked ducts
  between the view's cut plane and its top, as Revit does; high-level containment plans had none. On
  the nine sheets with Revit's prints this changes, neither recall nor precision falls: a containment
  plan's recall goes from 35.3% to 80.1%, its precision from 93.5% to 97.3%.
- CAD text in AutoCAD's Simplex prints in its single thin strokes at Revit's size, not in larger, heavy
  Arial: an MEP model's plans over an architect's CAD room names, precision 78.4% to 86.8% on seven
  sheets.
- Room, space and element tags are as wide as Revit's: their text type's Width Factor is applied, and
  where Verdana is not installed the font drawn in its place is widened to Verdana's own widths. An
  MEP model's 0.8 factor tags printed a quarter too wide.
- Tag leaders reach what they tag, start at the label's edge and end in their type's arrowhead or
  heavy bar; most ended in an arrow on their own label. On Snowdon Towers HVAC's M101 to M104, M201
  and M203 all 331 heavy ends are where Revit's are. Tags of a linked model's ducts show their size, not the link's
  Mark, and point at them.
- Tags of elements a plan does not show (outside its range, or hidden by category, filter, workset or
  one by one) are not drawn, as Revit leaves them out.
- Cable tray tags print their size, and duct, pipe and tray sizes are in the project's units (`200 mm`,
  `1 1/2"`), not always decimal inches.
- Tags labelled by any text parameter of what they tag, or of its type, print: an MEP model's 214
  lighting tags show their luminaire's type mark, as Revit's do. Only ducts' sizes and Marks did.
- In mechanical, electrical and plumbing views the building prints pale and the services do not,
  whether they are the model's own or a link's, as Revit does by the view's discipline. Links were
  always grey, a linked plumbing model's ducts too, and the model's own walls and generic models
  never. A link prints whole in halftone only where the view asks for it, and not at all where the
  view hides it. An MEP model's 43 such sheets: precision 82.7% to 84.4%.
- The line colours, solid surface fills and halftone a view's filters give the elements they match, in
  plans: an MEP model's cable ducts and trays print in their service's orange and blue, hiding what
  lies under them, as in Revit's prints.
- View filters that test a type's name, its family's name, its mark, its comments or another text
  parameter hide what they match; only rules on a system's classification did.
- Categories a view draws in halftone (Visibility/Graphics) print pale, in their own colour: grids,
  room and space tags, model elements and CAD files. An MEP model's sheets had black grids and
  space tags where Revit's are grey: precision 79.3% to 83.4% over 45 sheets.
- Grid lines and bubbles print in the model's annotation pens, not always at 0.24 points.
- A filled region's hatching hides what is under it where its type's background is opaque.
- Elements hidden one by one in a view (Hide in View > Elements) are no longer drawn: model
  elements, notes, tags, dimensions, detail lines, regions, images, grids, levels, section lines and
  elevation markers.
- A legend's viewport title shows the legend's name, not "view" and a number.
- A workset not "Visible in all views" is hidden in the views that do not say they show it. An MEP
  model's lighting plans had another discipline's pipes and ducts across them: on the five sheets
  with Revit's prints, precision goes from 63.9% to 79.7%.
- Cable trays, conduits and pipe and duct insulation are drawn from the solids Revit saved, not as
  boxes square to the model: in a building at an angle to its model's axes they were strewn across
  the sheet. An MEP model's external services plan against Revit's print: recall 56.3% to 68.2%,
  precision 81.1% to 88.5%.
- Round conduits, ducts and pipes show the outline of their sides where only their ends were drawn.
- Text notes turned in their view print turned, about their origin, and take the bold, italic and
  underline of their text type as well as their own. Underlined lines are underlined, in notes,
  title blocks and families.
- A symbol's second label that Revit does not print is left out (a stray "LCP", "LAN" and "G" in the legend of
  an MEP model's lighting schematics): a label prints where the symbol's type holds it.
- A symbol whose family is made of an imported drawing is drawn (a computer in an MEP model's lighting
  schematics). On its legends recall goes from 99.2-99.7% to 99.6-99.9%, precision from 99.0-99.3% to 99.7-99.9%.
- A note's line that begins with a tab starts at its first tab stop, not at the box's left.
- Text notes have their type's border and background: a table laid out in bordered notes had no lines (an MEP
  model's sheets' recall from 98.2% and 98.5% to 99.9%), and an opaque note hides what is under its lines.
- A symbol's label that shows several parameters shows them all (a speaker's "SP" over its "3").
- A symbol's fills lie in the order Revit saved them: speakers and fire telephones had printed as grey discs,
  their white centre hidden. With the label rule, one sheet's precision goes from 97.7% to 99.7%.
- Detail splines print as curves in their own line style: each had been the straight line between its ends, in black.
- A symbol's label whose text parameter is left empty prints nothing, not its family's sample text ("N/C").
- A filled region keeps its holes: an MEP model's earthing schematic had its white rooms grey (precision 98.7% to 99.8%).
- A line pattern's dots are 1.5 points long, as Revit prints them, and lengthen the pattern (they hardly showed).
- A schedule prints the values a symbol holds of its own even where they are empty or nought: its
  type's had been printed instead, and a 0 left blank for Revit's `0 A`. Only the columns set to
  calculate totals are summed. One of an MEP model's cable schedules goes from 97.5% to 99.9%
  precision.
- Schedules sort by the numbers in their texts, as Revit does: M2 before M10.
- A title block's text stays on one line where its box is one line high ("Sheet Number", on all 38 of
  an MEP model's sheets with Revit's prints).
- Title block labels have Revit's size where a rounded factor put them half a point over (a 7 mm
  Arial Narrow sheet number is 27.5 points, not 28).
- A title block's metric scale prints after a space, as Revit's does.
- A sheet list shows the sheets its filters choose, in its own sort order, not every sheet by number.
- A schedule's "Blank row before data" and "Show Title" settings are followed.
- Areas and volumes in schedules print in their unit (`2.30 m²` for `24.757`).
- A filled region's hatching is drawn in its type's line weight, not at a fixed 0.24 points (an MEP
  model's earthing details: recall from 99.07% to 99.93%).
- Detail lines whose style is named only on the line itself print in it: an MEP model's busbars are thick and
  orange, not thin and black (five LV schematics' recall from about 99.5% to 99.9%).
- Notes break a line after a hyphen where a letter follows, as Revit does ("E-00-680-" / "xx-010").
- A symbol nested in another is drawn at the size its host asks for, not its family's default: its labelled
  and equal dimensions are solved (an MEP model's distribution boards, 12 x 6 mm where 10 x 5 was drawn;
  that sheet's recall from 99.59% to 99.99%).
- A detail line drawn after an annotation symbol lies over its mask, as Revit prints it; symbols were always
  drawn over lines.
- Verdana, where it is not installed, is drawn in DejaVu Sans if that is (`fonts-dejavu-core`), whose shapes are
  near its own, before Arial (a 60-sheet MEP model's recall from 99.51% to 99.63%, its precision from 99.45%
  to 99.61%).
- A view filter's solid fill paints a symbol's masks and regions, as it does a model's surfaces: a schematic's
  cables print as the heavy red bars Revit's do.
- A family's label wraps at its box, whose width was never read, and at its spaces alone; one set to
  "Wrap between parameters only" keeps each value whole.
- Notes and labels in an installed font are laid out as Revit does it, on whole pixels at 384 dpi with the font
  file's own line heights and widths, not by constants measured on a few prints: of 266 notes in Autodesk's and
  other models, 229 now have the height Revit stores, where 1 had. A 39-sheet MEP model's recall goes from
  99.956% to 99.966%.
- Revit 2015 and 2016 files print their notes, labels and title block texts, which they store without RTF, and
  2017 files their title blocks' fixed texts: none of these were read. A sample project's sheets now print the
  same words from its 2016, 2017 and 2018 copies.
- Title block texts, grid heads and tag texts are placed by their font's own line height, as notes are, where the
  font is installed, in place of spacings measured on prints. Against Revit's PDFs, a 39-sheet MEP model's text
  lines within half a point go from 96.8% to 99.0% (its 20 pt title block texts were 1.1 pt low, now 0.2 high).
  The ink score does not change: it allows 2.9 pt.
- Text in imported drawings is sized and placed by its font's pixel metrics, which its stored height, descent and
  leading are: it was up to 0.6 pt low and 1% narrow. Against Revit's PDFs, 2,800 Arial lines of an MEP model are
  now within about 0.05 pt, and of all its text the lines within half a point go from 90.2% to 94.8%.
- A grid's name is set as its head's label is: with its type's Width Factor, bold and italic, and at the label's own
  place. An MEP model's 736 names of Width Factor 0.8 printed a quarter too wide.
- Centred and right-aligned notes, labels and title block texts are centred by the width Revit lays them out at, not
  their printed letters'. With Verdana installed, a 226-sheet MEP model's lines within 0.1 pt of Revit's go from 68% to
  84%. Schedules' cells stay centred by their letters: Revit's are, as two models' prints show.
- A grid is cut 72.56 pt past its view's crop, as in Revit's prints of two models, and no longer at its type's end
  segment length, which only a scope box's grid runs past its extents. An MEP model's bubbles were 1.7 pt too near;
  of its text, lines within half a point of Revit's go from 95.0% to 98.4%.
- Schedules' text stands where Revit's does: inset 0.3 of its type's size (it was 0.75 mm at any size), down its row
  by half that and its font's ascent, and centred by its size before rounding. A title row is its stored height, and
  rows go by their type's own size. Of Snowdon Towers HVAC's text, lines within half a point of Revit's go from 75.6%
  to 97.7%; of a 39-sheet MEP model's, lines within a quarter point from 92.9% to 98.8%.
- A text all in bold or italic is laid out by that font's own line height: Arial's bold is taller than its regular.
  Snowdon Towers HVAC's 229 bold room names were 0.19 pt low.
- Lines break where Revit breaks them in fonts whose letters' widths do not simply scale: a letter under the size its
  font's LTSH table gives is as wide as the font's own instructions leave it, run by skrifa in the native extension
  (Verdana's T is a pixel wider at 8 pt, its I, i and l at 13.5). Of a 226-sheet MEP model's 272 notes as wide as their
  text, 267 are now that wide to the pixel, from 172, and a title block's paragraph breaks as Revit's on its sheets.
- A note's tab stops are whole pixels of Revit's layout grid. With the above, the same model's prints go from 99.65%
  recall and 99.68% precision to 99.82% and 99.85%.
- The annotation symbols nested in a linked model's families are drawn, as the model's own are: Snowdon Towers' "FD",
  "REF.", "DW" and "Washer Dryer", each where Revit prints it on all 17 sheets. Ceiling plans have those of what rises
  past their cut, a floor plan no longer a plumbing fixture's from above its cut, and a family that keeps its text
  readable has it turned to read along the sheet or up it.
- Ceiling plans follow a view's surface transparency (Visibility/Graphics): the building's lines behind a see-through
  ceiling, floor, roof or wall are as much fainter as it is solid, ducts and fixtures whole, and it hides nothing.
  Snowdon Towers' ceiling plans M201 to M205: the share of our ink that is Revit's rises from 90.5% to 91.3%.

### Changed

- Walls, wall sweeps, floors, slab edges, roofs, ceilings, foundations and ramps are drawn from the
  solids Revit saved in the file, where they are whole, instead of shapes worked out from their
  sketches. Sloped roofs and floors slope, and no longer hide beams Revit draws. Snowdon Towers
  HVAC's plans against Revit's DXF: 97.6% to 97.9% recall, 97.2% to 98.0% precision; against its
  PDF, sheet M205 gains 0.9 points of recall and 1.3 of precision. A first print takes about 5%
  longer (74.5 s to 78.8 s); a reprint takes the same.

## [0.4.0] - 2026-12-31

### Changed

- Ceiling plans hide beams, joists, floors and walls behind the walls, roofs, curtain panels and
  mullions above the cut, whichever linked model each is in. MEP elements, fixtures, lights and
  ceilings still show through, as in Revit's prints.
- Ceiling plans draw what lies between the view range's top and its view depth without hiding it
  behind the floor (the fixtures of the storey above).
- Floor plans draw a light, a canopy or other overhead family that reaches the view range whole,
  not only its parts below the range's top.
- Floor plans leave out framing, columns and fixtures that end at the view range's bottom, and
  columns, casework and other overhead elements that start at its top.
- Floor plans hide what lies under the walls and columns they cut (base plates, footings).
- A revision table's rows are as far apart as Revit's: they follow the text type's size, not the
  size printed.

  Snowdon Towers HVAC against Revit's PDF: ink recall and precision up on every plan (recall 0.1
  to 1.6 points, precision 0.8 to 2.8); its plans' lines against Revit's DXF 96.5% to 97.6%
  recall, 95.7% to 97.2% precision.
- A first print of a model with several links is a little faster (Snowdon Towers HVAC on four
  cores and 8 GB: 73.7 s to 71.3 s): more models are read at once, and the longest one's family
  graphics are decoded on the cores the others leave idle.

## [0.3.0] - 2026-12-24

### Added

- `rvt-prt print --thin-lines` (`render_to_pdf(thin_lines=True)`, the browser's Thin lines box): every
  line printed at one thin width, 0.24 pt, whatever its pen.
- `rvt-prt run JOBFILE`: the print jobs of a JSON job file (models, sets or sheets, formats, outputs
  and settings), each model in a process of its own, for unattended issues.
- `rvt-prt print --pdfa`, `--pdf-info` and `--pdf-author NAME` (`render_to_pdf(pdfa=True, ...)`): PDF/A-2b
  files for archiving, and the PDF's title, subject, keywords and author filled.
- `rvt-prt print -f png|jpg|tif --dpi N` (`render_formats(["png"], ..., image_dpi=N)`): each sheet and view
  as an image file, as Revit's Export Image writes them.
- `rvt-prt print --stamp [TEXT]` and `--watermark TEXT` (`render_to_pdf(stamp=..., watermark=...)`): a plot
  stamp along each PDF page's foot and a watermark across it, with the file name fields and `<f>`
  (the model's file) and `<t>` (the time), which `--name` now takes too.
- `rvt-prt print --set NAME` and `list --sets` (`RevitModel.sheet_sets`): Revit's View/Sheet Sets
  saved in the model printed by name, their sheets and views.
- `rvt-prt print --view NAME` (`render_to_pdf(views=[...])`, `RevitModel.views`, `select_views`) and
  `rvt-prt list --views`: views printed on their own, as Revit prints a view, each a page or a file
  named `<kind> - <name>`. The summary's `views_count` counts them; a print says "1 sheet".
- `rvt-prt print -f pdf,dwfx,dxf` (`RevitModel.render_formats`): several formats from one reading
  of the model, into one folder or beside one named file.
- `rvt-prt print --raster` (`render_to_pdf(raster=True)`): each PDF page printed as one image at
  the raster quality (300 dpi without one), as Revit's Raster processing; links kept.
- The browser version's Print settings: Options (Hide unreferenced view tags, Replace halftone
  with thin lines, View links in blue, Clean lines, PDF layers), Appearance (Raster processing,
  Raster quality, Colours), Paper (size, orientation, zoom, placement) and File names (format,
  date format, invalid characters), saved and loaded as the command line's settings files.
- `rvt-prt print --save-settings FILE` and `--settings FILE` (`PrintSettings.save`, `.load`):
  a print's settings saved to a JSON file and printed with again, options given overriding the
  file's; `--no-clean-lines`, `--no-layers` and the like turn a file's setting off.
- Names from the project: `<pn>` (project number), `<Project Name>`, `<Client Name>` and
  `<Project Issue Date>` in `print --name`, and fields in the output's path
  (`-o "issue/<pn>/<d>"`); `--date-format yy-MM-dd` for `<d>`; `--invalid-char` for what replaces
  the characters a file name cannot hold. `RevitModel.project_parameters` gives the project's.
- `rvt-prt print --paper SIZE --orientation --zoom fit|PERCENT --placement center|X,Y`
  (`render_to_pdf(paper="A3", ...)`): sheets put on paper as Revit's Print Setup puts them, by
  paper size, orientation, Fit to page or a zoom, and centred or offset from the corner.
- `rvt-prt print --raster-quality low|medium|high|presentation` (`RVT_PRT_RASTER_QUALITY`,
  `render_to_pdf(raster_quality=...)`): images scaled down to 72, 150, 300 or 600 pixels an inch
  as placed, as Revit's Raster quality.
- Revit's Print Setup view options: `rvt-prt print --hide-unreferenced-tags`,
  `--halftone-thin-lines` and `--links-blue` (`render_to_pdf(hide_unreferenced_tags=True, ...)`).
  The print settings are also one `rvt_prt.settings.PrintSettings`, which `render_to_pdf` and
  `render_to_dwfx` take as `settings=`.
- The browser version's print options: Colour (Colour, Black lines, Grayscale), a Layers box,
  and a File names template for a PDF per sheet, remembered by the browser with the format and
  Clean lines.
- `rvt-prt print --layers` (`RVT_PRT_LAYERS=1`, `render_to_pdf(layers=True)`): PDF layers a
  reader turns on and off, the model's lines by Revit category and the title block, grids,
  details, text, tags, schedules and images each on their own.
- `rvt-prt print --colour black|grey` (`RVT_PRT_COLOUR`, `render_to_pdf(colour=...)`): Revit's
  Black Lines and Grayscale print options. Lines and text in black with fills and images in
  greys, or everything in greys; white and halftone kept.
- `rvt-prt print --name TEMPLATE` (`render_to_pdf(file_name=...)`): each sheet's file named from
  its fields, `<s>` number, `<sn>` name, `<d>` date printed, `<r>` current revision, `<rd>` its
  date, or any sheet parameter by name (`"<s>_<r> <sn>"`).
- Sheet parameters for the current revision: `Current Revision`, `Current Revision Date`,
  `Current Revision Description`, `Current Revision Issued To` and `Current Revision Issued By`,
  in `list --params`, `list --csv` and `--json`, and `--where` filters
  (`"Current Revision Date=*2024"`). `RevitModel.sheet_revisions` gives every revision a sheet
  lists.
- The browser version's sheet table: choose its columns (any sheet parameter, every revision a
  sheet lists, the paper size) from a Columns menu that this browser remembers, sort by any
  column (dates as dates) by clicking its heading, and filter on the columns shown.
- `rvt-prt print --clean-lines` (`RVT_PRT_CLEAN_LINES=1`, `render_to_pdf(clean_lines=True)`):
  lines drawn as CAD plots draw them. Pieces that meet become one line with mitred corners, line
  patterns run on around corners, and a line drawn twice is drawn once. The default stays as
  Revit prints. The browser version has a Clean lines box beside the format.
- `rvt-prt diff OLD NEW`: what changed between two versions of a model's sheets, as a PDF of the
  changed sheets with a revision cloud around each changed area, and the new sheets. Each version
  is a model or a print (one PDF, or a folder of a PDF per sheet).
- Prints stamp the time `SOURCE_DATE_EPOCH` gives, when it is set, in their Date/Time Stamps.
- `rvt-prt schedules MODEL`: the schedules placed on sheets as data, their cells as printed:
  listed, written each to a CSV file (`-o FOLDER`), or as JSON (`--json`). `RevitModel.schedules()`
  returns them as `schedules.Table`.
- PDF prints link a plan's elevation arrows and section lines to the viewport that shows the
  elevation or section: on its sheet's page in one file, or in that sheet's own file when sheets
  are printed each to its own file. The links are invisible; the page prints as before.
- The browser version lists the fonts the chosen model names, each found (served with the page,
  dropped, or from this computer) or missing, with the font its text is drawn in instead. In
  Chrome and Edge, "Use this computer's fonts" reads the missing ones from the installed fonts,
  once allowed (Local Font Access); other browsers take the font files dropped on the page.
- `RevitModel.fonts()`: the font families a model's texts name, each with the font file it is
  drawn with, or the font drawn in its place where none is found.
- The browser version shows a progress bar while printing, "Sheet X of N", above Details.
  Printing without separate processes (the browser, Windows) shows the sheets drawn, as Linux and
  macOS prints already did.
- In the browser version, Stop says what follows it: the page starts Python again and reads the
  models again ("Stopped. Starting again: …") rather than seeming to go on printing, and the
  stopped print's log is cleared.

### Changed

- Every PDF records its print's date and its producer (`rvt-prt` and its version), as Revit's
  PDFs do. The plot stamp's font is embedded.
- The browser version prints a first time about a fifth faster (Snowdon HVAC's 18 sheets and six
  linked models: 425 s to 346 s): the family solids' flat faces are triangulated in the native
  extension, where GEOS's triangulation ran some 60 times slower in WebAssembly than natively.
- Linked models' plans draw their families' lines hidden by the families' own solids faster:
  the test of each line against the solids' triangles is in the native extension (Snowdon HVAC's
  plans of its six links: 58 s to 47 s in the browser version, 24 s to 20 s natively; the same
  pages), and join their walls' sections faster (47 s to 40 s in the browser version, 20 s to
  17 s natively; the same pages).
- The browser version's first visit downloads 23.3 MB instead of 32.7 MB: PyMuPDF's wheel is
  staged without the fonts MuPDF holds for scripts a print never draws in (its Noto fonts other
  than CJK, Charis SIL) and without MuPDF's C headers, 9.0 MB instead of 18.4 MB.
- A print warns of each font the model names that is not found, and what its text is drawn in
  instead, once, after its sheets. Fonts were already taken from the user's and the system's
  font folders, but a missing one was replaced silently.
- The browser version prints a first time about 40% faster (Snowdon HVAC's 18 sheets and six
  linked models: 653 s to 380 s): it no longer collects memory after each cache it builds, is
  built on GEOS 3.14, as the command line is, whose triangulation is far faster, and uses the
  browser's SIMD instructions (Chrome 91, Firefox 89, Safari 16.4 and later); its plans now
  draw the lines the command line draws.
- rvt-rs 0.30.0 (`rvt = "=0.30.0"`, from 0.28.0). Snowdon's linked models mesh 349 more
  elements (valves, flex ducts, spaces, rebar, site elements), 313 plumbing fixtures are exported
  as IfcFlowTerminal rather than IfcSanitaryTerminal, and 411 structural beams and columns have
  truer bodies. Site elements rvt-rs knows only by their record's box are left out, and rebar is
  hidden inside its host concrete, as Revit draws it; with those, Snowdon HVAC's sheets score as
  before or better (M101 ink precision 95.0% to 95.2%). `native/NOTICE-rvt-rs` unchanged.
  `bench/rvtrs.md` has the comparison.

### Fixed

- A PDF with text in a fallback font (a symbol such as "∅" or Japanese text that the named font
  lacks, set in Noto Sans CJK) embeds only the glyphs it draws: the whole font was embedded, 14 MB a
  page, and MuPDF said "format error: Index bounds" for each.
- A title block whose frame measures a paper size but is drawn off the sheet origin prints on that
  paper: an A3 cover drawn 2.5 mm right of and 1 mm below its origin printed on a page 7 pt too
  wide, everything on it out of place.
- A tab in a title block's text moves on to its text type's Tab Size: a numbered list's items
  start in a column after their numbers, as on Revit's prints, where the tab printed as nothing.
- Title block text in fonts other than Trebuchet MS is spaced as Revit spaces it, by its box: a
  cover's 13-line disclaimer in Arial Narrow no longer runs off the foot of the page.
- A line of text ending in a space no longer wraps at that space: a two-line note whose first
  line's trailing space reached past its box printed a blank line between its lines.
- Annotation and title block families draw their solid filled regions, in their types' colours
  (a distribution board symbol half black, panel symbols' white backgrounds), under their lines.
- Schedule cells inset their text 0.75 mm from their sides, as Revit does, not 1 mm.
- A view's filled regions, detail lines and detail and annotation families are drawn in the
  view's draw order (Bring to Front, Send to Back), and a family's masking regions hide what lies
  under it: a schematic's cables stop at the symbols they run through, as on Revit's prints.
- Notes set in Arial Narrow take Revit's line spacing and first line: a schematic's legend no
  longer drifts up a line from its samples by its foot.
- Text notes and the texts and labels of annotation families print in their text type's colour
  (grey level heads, red notes), where they printed black; a white type prints black, as on
  Revit's prints.
- Annotation families placed in views (generic annotations such as a schematic's switches,
  transformers and cable references) are drawn; before, only those on the sheet itself were.
  Each shows what its instance's Yes/No parameters leave visible, its labels with the text the
  instance gives them, and none of its family's reference lines or unused sketches.
- Detail lines print in their line style's colour, weight and pattern, not all black.
- Legend viewports are printed; having no detail number, they had been left out.
- Schedules of any family category (generic annotations, say) list their rows, with shared and
  family parameters' values; before, only a few categories had rows. Numbers print in the
  field's unit, or the project's for that kind of value (100 A, 36 kA). Group headings and blank
  lines between groups print as the schedule sets them, and footers only where it asks for one.
- Schedule rows are as high as their text type makes them. Column headings and cells too long
  for their column wrap onto more lines, set closer than rows as Revit sets them, with headings
  at the foot of their row; the grid takes the schedule's border line style. Text sizes round up
  to the half point (a 5 mm title prints at 20 pt, not 19.5).
- Title block labels of several parameters print each one, on its own line where the label
  breaks it, with its prefix and suffix; before, only the first printed. Labels show the sheet's
  own project and shared parameters, its issue date and its current revision.
- Revisions are numbered per sheet where the project numbers them so, from their numbering
  sequence (an alphanumeric one repeats its values once used up); before, the stored per-project
  number printed.
- A revision schedule built from the bottom up, as title blocks' are, prints its rows upwards
  from its foot with any empty rows above them, and without its header when it hides it. Its
  issued-by column is filled, and its outline is drawn as its grid unless it shows an outline.
- Filled regions with a hatch pattern are hatched in it, a drafting pattern at its paper size and
  a model one with the view's scale; before, every region was filled solid.
- Detail arcs and circles are drawn. Their records also hold a zero-length line at the arc's
  centre, which had been taken for the curve, so arcs were lost and regions bounded by them
  were not filled.
- Viewport titles are drawn from the viewport type's view title family where its document is
  read: its lines and labels, with the detail number, the view's Title on Sheet (else its
  name) and any view parameter a label shows, such as a written scale.
- A text note's leader starts at the end of its text, not at the side of its text box, which
  can lie well beyond a short line.
- The families a title block's family places, such as a key plan, a north arrow or a scale bar,
  are drawn where its Yes/No parameters show them. Their parameters take the title block's
  values where it drives them, and parameters set by formula (comparisons, if, and, or) are
  worked out from those, so a key plan highlights the sheet's own tile.
- Annotation families' lines take their line style's colour, weight and pattern (a level
  marker's dashed grey line, a key plan's heavy outline); before, all were thin and black.
- A family nested in an annotation family shows what its own parameters and its host's leave
  visible, in the type its host's family type parameter chooses; before, it was drawn whole,
  reference lines included (a breaker symbol's masking region drew long lines across a
  schematic). Lines in <Invisible lines> are not printed.
- An annotation family's own lines and filled regions' outlines are drawn as Revit last
  regenerated them for the instance's values, so a length or width parameter sizes them (a
  level line across the whole schematic, a panel's box stretched to fit its label); before, they
  kept the size the family was saved at.
- A detail component placed along a line that nests another line-based family no longer draws
  that nested line at the length the family was saved at: a drainage schematic's short pipe
  runs each drew a long line across the sheet.
- Drafting views show only their own lines, text, regions and detail components, as in Revit:
  the model's pipes and ducts, grids and levels are no longer drawn into them as if they were
  plans (a drafting view's notes sheet had the building's ductwork across it).
- Elements in a design option a view does not show are no longer drawn: each view shows each
  option set's primary option, or the option it (or its template) chooses instead. Plans had drawn
  every option at once, a superseded core's risers over the current one's.
- In a workshared model, elements on a workset a view hides (or its template does) are no longer
  drawn in it: a drainage plan had drawn the ventilation ductwork and the electrical equipment
  that the view turns off.
- Text notes, and title blocks' texts and labels, print at their text type's Width Factor, narrower
  or wider as Revit prints them, and wrap and indent so; before, all printed at full width. Verdana notes are spaced and set
  down from their box's top as Revit sets them.
- Section marks in a plan follow the view: they are left out where it hides the sections category
  or where one of its filters hides them, by the section view's own parameters. A lighting plan
  had drawn every section in the model across it.
- Formatted text set in All Caps prints in capitals, as Revit prints it: a notes family's
  paragraphs had printed in the sentence case they are typed in.
- A grid whose ends were dragged in a view (2D extents) is drawn there between those ends, not its
  model ends.
- Room and space tags show the room they tag, also when it is in a linked model; before, a tag
  took the room it sat in, so tags of linked rooms (a parking level's machine rooms and storage)
  showed a neighbouring room or nothing. Each tag is drawn from its type's family: its lines and
  the labels its type shows, in their font and size, so a tag family with no box prints none.
- A title block whose frame is drawn in lines at a standard paper size now prints on that paper,
  even where the family's stored sheet envelope is larger: an A0 sheet had come out 59 × 34 in.
  The page also starts at the title block's left edge when that lies left of the sheet origin,
  instead of cutting off what is drawn there.
- A model whose records hold an object the reader cannot follow (an Extensible Storage entity,
  say) no longer stops the print with `IndexError: list index out of range`; the pointers that
  lead past it are treated as unset.
- Meshing a model with much geometry needs less memory at its peak: its vertices are no longer
  held three times over.
- The browser version prints large models that stopped with `memory allocation ... failed`
  while meshing: it now meshes a model first, while the tab's memory is still free, rather than
  after reading the rest of the model.

## [0.2.0] - 2026-12-08

### Added

- Sheet parameters: `rvt-prt list --params`, `--csv` and `--json` show each sheet's built-in
  parameters (Appears In Sheet List, Sheet Issue Date, Drawn By, ...) and its project and shared
  ones (text, whole numbers, Yes/No). `--where NAME=VALUE` (also `!=` and `~` for contains, `*`
  and `?` wildcards) chooses the sheets `list` shows and `print` prints. In Python:
  `RevitModel.sheet_parameters` and `RevitModel.select_sheets`.
- A release workflow that builds abi3 wheels for Linux (x86_64, aarch64) and macOS (arm64,
  x86_64) and the sdist, and checks each wheel on a clean runner. rvt-prt is not on PyPI yet, so
  installing still means a clone and a Rust toolchain.
- `RVT_PRT_VIEWS_MB`: kept view linework (`<model>.views` in the cache folder) is limited to 1 GB
  per model by default; past it, the views used longest ago are removed first (`0` keeps none).

### Changed

Prints are much faster, every page the same as before. At 0.1.0 Snowdon HVAC printed in 126 s
into an empty cache and 20 s warm. Measured before and after this release's speed work (4 cores,
8 GB):

| | Before | 0.2.0 |
|---|---:|---:|
| Snowdon HVAC, 18 sheets, reprint | 13.4–14.3 s | 7.2–7.3 s |
| Snowdon HVAC, first print | 104 s | 84–85 s |
| Snowdon HVAC, after one linked model is edited | 39.5 s | 23.6–23.8 s |
| Snowdon Architectural, 55 sheets, reprint | 300 s | 17.5 s |
| Snowdon Architectural, first print | 300 s | 87 s |

- **Sections and elevations** keep their linework between prints, as plans do. Worked out the
  first time, a family is tried by its mesh's box behind walls and floors before its graphics are
  drawn, elements hidden whole are found with fewer tests, and hidden lines are found in the
  native extension.
- **After an edit** only the changed model's caches and linework are rebuilt: kept linework is
  filed against the files of the models it is drawn from, and the changed model is meshed on a
  thread while the rest is read.
- **First prints**: element records are read and family solids walked in the native extension,
  each solid triangulated in one call, and a model's meshes taken up before its saved graphics
  are decoded, so less memory is held at once (Snowdon Architectural's cache build 3.36 GB to
  2.79 GB).
- **Drawing**: a view's linework is clipped to its crop in one go, sorted into pens per element,
  and written as one content stream, its coordinates formatted in the native extension; cut
  patterns are clipped by scanline in the native extension; images are compressed once and kept;
  a 3D view is drawn as one stream.
- Each native path has its Python reference, the one it is tested against: `RVT_PRT_PY_GRAPH`,
  `RVT_PRT_PY_BREP`, `RVT_PRT_PY_BEHIND`, `RVT_PRT_PY_STROKES` and `RVT_PRT_PY_HATCH` (`=1`)
  ([configuration](docs/configuration.md)).
- rvt-rs 0.28.0 (`rvt = "=0.28.0"`, from 0.24.0). Snowdon's 7 models mesh to the same elements,
  triangles, boxes and volumes; 17 stair landings of the Architectural link now carry their family
  name, and 77 pile caps and round footings of the Structural link are exported as IfcSlab rather
  than IfcFooting, which changes no page. `native/NOTICE-rvt-rs` follows rvt-rs's NOTICE (its
  `phi-ag/rvt` sources MIT, their sample files CC BY-NC-SA 3.0). `bench/rvtrs.md` has the
  comparison.

### Fixed

- CI's check that the extension loads, which was a Python syntax error.

## [0.1.0] - 2026-11-15

First public release.

### What it does

- Prints a Revit model's sheets to vector PDF straight from the `.rvt` file, without Revit:
  - title blocks, viewports, plans, ceiling plans, sections and elevations;
  - schedules, sheet indexes, text, tags, room tags, grids, levels and markers;
  - in the model's line weights, colours and patterns.
- Draws standalone models and models with linked models alike, each view at its own phase,
  elements demolished in an earlier phase included.
- Title blocks and text notes in their text types' sizes, styles and baselines, mixed-style runs
  and RTF dashes, bullets and quotes included. Text in the PDF is searchable and copyable.
- Also writes DWFx, and plan views as DXF. `rvt-prt compare` scores a print against Revit's
  own PDF, DWFx or DXF.
- Reads Revit 2014 to 2027 files. Older files stop with a message naming their release.

- A file that cannot be printed stops the command with one line and exit status 1: a missing
  file, a file that is not a Revit project, a damaged file, an unsupported release.
- `rvt-prt --version`. `rvt-prt cache` lists and clears the caches. `rvt-prt ifc` writes
  rvt-rs's IFC4 export.
- The Python API is `rvt_prt.RevitModel`, with the errors `UnsupportedFile` and `NoSheets`.

- Speed: Snowdon Towers HVAC's 18 sheets print in about 2 minutes into an empty cache and
  20 s again, on a 4-core ARM board with 8 GB. Sheets are drawn in parallel, each page finished
  in its sheet's process; each family type's hidden lines and each plan view's linework are
  kept between prints; a plan view walks only the elements that reach its crop.
- Projects whose linked models do not fit in memory together print: the sheets are drawn in
  groups, each with only the models its views show (`RVT_PRT_MODELS_GB` sets the limit).

- Bounds on what a hostile file can do: a limit on how much a file may inflate to, refused
  counts, linked models by file name alone, private cache folders, `--sheet-timeout` and
  `--memory-limit` (`SECURITY.md`).

- rvt-rs is the `rvt` crate from crates.io, pinned exactly (`rvt = "=0.24.0"`).

### Known limitations

- Accuracy is measured, not complete: see `docs/accuracy.md` for the scores against Revit's
  prints and `docs/limitations.md` for what is not yet drawn as Revit draws it.
- Tested on Linux only. On Windows, sheets print one at a time without the memory guard.
- No prebuilt packages: installing compiles a Rust extension.
- The whole print has no time limit, only each sheet (`SECURITY.md`).
