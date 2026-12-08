# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added

- Sheet parameters: `rvt-prt list --params`, `--csv` and `--json` show each sheet's built-in
  parameters (Appears In Sheet List, Sheet Issue Date, Drawn By, ...) and its project and shared
  ones (text, whole numbers, Yes/No). `--where NAME=VALUE` (also `!=` and `~` for contains, `*`
  and `?` wildcards) chooses the sheets `list` shows and `print` prints. In Python:
  `RevitModel.sheet_parameters` and `RevitModel.select_sheets`.
- Prebuilt wheels for Linux (x86_64, aarch64) and macOS (arm64, x86_64), built and published
  by a release workflow, so installing a release needs no Rust toolchain.

### Changed

- Kept view linework (`<model>.views` in the cache folder) is limited to 1 GB per model
  (`RVT_PRT_VIEWS_MB`; `0` keeps none): past it, the views used longest ago are removed first. A
  plan view that none of a linked model's elements reach keeps no file for that model.
- Kept view linework is kept against the files of the models it is drawn from, not every model
  of the print: after one model is edited, a plan's linework of the others is read back. Snowdon
  HVAC printed after its Plumbing link changed: 39.5 s to 33.0 s (25 s of it rebuilding
  Plumbing's own caches), the pages the same.
- A print after one model has changed rebuilds that model's caches sooner: rvt-rs meshes it on a
  thread while the host and the other models are read, its saved graphics are decoded while that
  runs, and caches are built with Python's cyclic collector off. Snowdon HVAC after its Plumbing
  link changed: 32.7 s to 23.6–23.8 s, the pages the same.
- Strokes are written to the page as text in the native extension, to Python's `%.3f` digit for
  digit (`RVT_PRT_PY_STROKES=1`: in Python). Snowdon HVAC's reprint 8.1 s to 7.4 s, the pages the
  same.
- Cut patterns' lines are clipped to their regions in the native extension, each region edge
  meeting only the pattern lines it crosses (`RVT_PRT_PY_HATCH=1`: with numpy, the same runs
  bit for bit); a family symbol's plan segments are made in one go; a section's wall joins test
  each wall's faces once, and its pass 2 keeps the faces pass 1 found facing the view. Snowdon
  HVAC's reprint 7.6–7.7 s to 7.2–7.3 s, Architectural's first print 88.9 s to 86.7 s, the pages
  the same.
- A reprint starts drawing sooner: the models' saved graphics are cut back into their pieces by
  slicing rather than `np.split`. Snowdon HVAC's start-up 3.1 s to 2.5 s, its reprint 8.4 s to
  8.1–8.3 s.
- Faster warm prints: a view's linework is clipped to its crop in one go and drawn as one content
  stream, as is a 3D view, cut patterns are clipped by scanline rather than line by line with
  GEOS, images are deflated once and kept in the model's cache, kept linework is sorted into
  strokes per element rather than per segment, and pages are compressed a little below zlib's
  default effort. Snowdon HVAC's 18 sheets reprint in 8.2–8.5 s (13.4–14.3 s
  before), the pages the same to the pixel, the file 23.3 MB (26.4 MB before).
- Faster first prints: element records are read in the native extension rather than in Python,
  into the same objects, and a family solid's faces are triangulated with one call to the
  geometry library for them all rather than three or four a face, and its faces and edges are
  walked in the native extension. Snowdon HVAC's first print 104 s to 85 s, the pages the same.
- Sections and elevations: their linework is kept between prints, as plans' is, and works
  out faster the first time: a family instance is tried by its mesh's box, behind the walls' and
  floors' faces, before its saved graphics are drawn, and drawn only if that leaves it in;
  whether a family's mesh is closed is found once, not each time it is placed; the search grid's
  large boxes are listed once; joined walls are found by one test of all their boxes a line; and
  the lines hidden behind faces are found in the native extension, to the same numbers; lines are
  intersected with the cut sections only where they meet them; an element whose box has a corner,
  side's middle or centre that no nearer face reaches is not tried further for being hidden whole,
  nor one when a point of what is left of it is reached by none of the faces still to try; and a
  family's saved graphics, drawn for its box, are kept for drawing it. Snowdon Architectural's 55
  sheets reprint in 17.5 s (300 s before) and print first in 91–97 s (300 s);
  its kept linework 132 MB to 232 MB; the pages the same.
- Less memory on a first print: a model's meshes are taken up from rvt-rs before its saved
  graphics are decoded, not beside them. Snowdon Architectural's cache build 3.36 GB to 2.79 GB by
  itself; the least memory left free during Snowdon HVAC's first print 2.2 GB to 2.95 GB.
- rvt-rs 0.28.0 (`rvt = "=0.28.0"`, from 0.25.0). Snowdon's 7 models mesh to the same elements,
  triangles, boxes and volumes; 77 pile caps and round footings of the Structural link are now
  exported as IfcSlab rather than IfcFooting, which changes no page (rvt-prt draws them from
  their families, as Structural Foundations). `native/NOTICE-rvt-rs` follows rvt-rs's NOTICE.
  `bench/rvtrs.md` has the comparison.
- rvt-rs 0.25.0 (`rvt = "=0.25.0"`, from 0.24.0). Snowdon's 7 models mesh to the same elements,
  triangles, boxes and volumes; 17 stair landings of the Architectural link now carry their
  family name (Non-Monolithic Landing). `bench/rvtrs.md` has the comparison.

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
