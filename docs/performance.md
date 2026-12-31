# Performance and memory

All figures on this page are from the development machine: a small ARM64 single-board computer
with 4 cores and 8 GB. A desktop is several times faster. Every print in a clone is recorded in `bench/prints.local.jsonl` (not tracked), and the prints behind these figures in `bench/prints.jsonl`.

## Cold and warm prints

A print has two parts: reading the model, and drawing the sheets.

- A **cold** print is the first print of a model, or the first after the model was saved again or
  an update changed a decoder. It meshes the model and each linked model and builds their caches.
- A **warm** print reads the caches and spends nearly all its time drawing.

| Model | Sheets | Cold | Warm |
|---|---:|---:|---:|
| Snowdon Towers Sample HVAC (6 linked models) | 18 | 70–73 s | 5.3–5.5 s |
| `test02` (a room, one sheet) | 1 | 5 s | 1 s |

Heavy models, warm, default jobs (2026-10-17, `bench/versions.md`):

| Model | Sheets | Time |
|---|---:|---:|
| Snowdon Architectural | 55 | 370 s |
| model b35787 | 22 | 518 s |
| model fc817f | 40 | 768 s |
| Autodesk structure sample (basic), 2027 | 8 | 48 s |

Snowdon Architectural now (2026-12-08): 87–97 s when its sections' and elevations' linework is
worked out, then 17.5 s on a reprint, which reads it back. Snowdon HVAC (2026-12-31): 70–73 s
cold, 5.3–5.5 s on a reprint.

Where the time goes on a warm print of Snowdon HVAC: 21 s of drawing over 4 cores, the heaviest
sheets (plans) under 2 s each, then 1 s joining the pages. In sections and elevations of a whole
building, removing hidden lines is the largest part.

## What makes it fast

- **Disk caches** per model and decoder, keyed on the file's size and modification time and on
  the decoder's source ([Caches](configuration.md#caches)).
- **Hidden lines of family types kept between prints.** Which lines of a family type its own
  solids hide depends on the type and the view direction, not on the sheet. It was over half of
  the time the heaviest plans took to draw. Each sheet's process now keeps what it works out,
  later sheets of the same print reuse it, and so does every later print (2026-11-10: drawing
  Snowdon's 18 sheets 32.4 s to 23.1 s on a reprint, 33.5 s to 30.2 s on a first print, the
  pages identical).
- **Sheets drawn in parallel**, each in a process of its own (`-j`, default the CPU count),
  heaviest first, by how long each took last time.
- **A cold print builds several models' caches at once**, each in a process of its own, largest
  first, as many as the cores allow and their estimated memory fits in what is free
  (`--geometry-jobs`). Meanwhile the printing process reads the model's own sheets and
  annotations.
- **Each page finished where it is drawn.** A sheet's process subsets its page's fonts and
  compresses it, and the printing process only joins the pages. Finishing all 18 of Snowdon's
  in the printing process took 6.3 s on one core; joining them takes 1.2 s. The file is 5%
  larger, because each page carries its own subset of a font.
- **A warm print does no cold print's housekeeping.** Memory is handed back to the system only
  after something was decoded, and the decoders' source is hashed once a print (Snowdon's
  reading: 5.2 s to 3.9 s).
- **Each plan view's linework kept between prints.** What a plan view shows of a model
  depends on the model, its placement and the view's range, detail level, phase and what it
  hides, not on the sheet or the output format. It was over half of a heavy plan sheet's time.
  It is kept on disk (`<model>.views` in the cache folder, 96 MB for Snowdon's 18 sheets) and
  read by later prints, PDF, DWFx and DXF alike, until a model or the code changes (Snowdon,
  reprinted: drawing 25 s to 12 s; the heaviest sheet 12 s to 4 s).
- **Each section's and elevation's linework kept between prints.** A section or elevation
  of a whole building is nearly all hidden-line removal, and it depends only on the models,
  their placement and the view's frame, depth, crop, detail level, phase and what it hides. It is
  kept beside the plans' (Snowdon Architectural's 55 sheets: a reprint 300 s to 17.6 s, its
  kept linework 132 MB to 232 MB), the pages the same.
- **Cut patterns clipped in the extension.** A pattern grid's lines are clipped to a region by
  scanline in Rust, each region edge meeting only the lines it crosses, rather than numpy's table
  of every line against every edge: the same runs bit for bit, 2.2 s to 0.9–1.1 s of a warm
  Snowdon HVAC print's drawing (reprint 7.6–7.7 s to 7.2–7.3 s).
- **A plan walks only what reaches its crop.** Elements whose plan box lies more than 3 ft
  outside a plan's crop are not walked (they would be clipped away; a ceiling plan still hides
  lines behind the whole model's floors). On Snowdon 58% of the elements walked lay outside;
  a first print's drawing went from 37 s to 28 s. On a project of many linked models spread
  over a site, most of each model is outside any one view.
- **Saved graphics read as a few large arrays.** Each model's family graphics are kept as one
  array of points and one of mesh vertices and faces, split into views when read, not as
  hundreds of thousands of small arrays (Snowdon: reading them 2.75 s to 1.1 s on a reprint).
- **Sheet processes start together when memory allows.** Each sheet's process may start at
  once if there is room for it to grow as it did when last drawn (2 GB for a sheet not drawn
  before); otherwise they start a second apart. Sheets of two or three seconds each, a second
  apart, kept four cores to two and a half.
- **A model's saved graphics decoded on the cores the other models leave idle**: its symbols are
  shared out among helper processes, six at most, as many as there are idle cores when it begins.
  It is the longest single job of a cold print. By itself, Snowdon Architectural's went from
  33 s to 16 s in four processes. While every core has a model there are no helpers: they would
  only take from the others. With the workers' memory estimated closer to what they take, so that
  four models are built at once on 8 GB and not three (2026-12-31): a first print of Snowdon HVAC
  73.7 s to 71.3 s, the least memory left free during it 3.4 GB to 2.7 GB.
- **A view's linework drawn in few calls.** A plan's lines, one stroke per element and pen (as
  Revit's PDF draws them), are clipped to the crop in one go and written to the page as one
  content stream, not 19,000 clips and streams of a few dozen lines each over Snowdon's 18
  sheets; a cut pattern's lines are clipped to their region in one call per pattern grid. The
  pages are the same to the pixel; the PDF is 12% smaller, having fewer streams (2026-12-07:
  drawing 37 s to 28 s of sheet time, a reprint 13.4–14.3 s to 10.7–10.9 s, the printing
  process's peak 660 to 620 MB). Drawing consecutive elements in one pen as one stroke was tried
  and dropped: thin grey lines that overlap within one path print lighter, and M106's
  ink recall fell 0.8 points.
- **A 3D view drawn as one content stream.** Its elements were each drawn with a PyMuPDF Shape
  (0.5 ms each); the same operators are now written directly, all of the view at once
  (2026-12-07: Snowdon's cover sheet M000, 2,800 elements, 3.4 s to 1.4 s; a reprint 10.2–10.4 s
  to 9.8–9.9 s; the page's operators identical).
- **Cut patterns clipped by scanline.** A cut pattern's lines are clipped to their region with
  arithmetic on the region's edges, all of a pattern grid's lines at once, where GEOS was asked
  for each line's intersection (2026-12-07: Snowdon's 133,000 hatch lines 3.7 s to 1.6 s, the
  same lines to 1e-14 ft; a reprint 9.8–9.9 s to 9.1–9.2 s, every line written as before).
- **Pages compressed a little below zlib's default effort** (`compression_effort=50`): plan
  pages are written 2.3 times as fast for 5% more bytes (Snowdon: 10.7–10.9 s to 10.2–10.4 s,
  the file 23.1 to 23.8 MB).
- **Images deflated once.** PyMuPDF keeps a PNG's pixels raw until the file is written, so each
  print deflated them again. They are deflated when first placed and kept in the model's cache
  (`<model>.image_<hash>.pkl`, by the image's bytes), and later prints place them as they are
  (2026-12-07: Snowdon's M001, four 2550 x 3300 images, 2.0 s to 0.9 s; a reprint 9.1–9.2 s to
  8.8–8.9 s; the pages the same to the pixel).
- **Kept linework sorted by pen per element, not per segment.** A view's kept linework is read
  back as one array, each segment's element and graphics style a code into a table of the
  distinct ones, so a plan's million segments are sorted into strokes (element by element, a
  stroke per pen) by working out the pen of each of its few thousand element and style pairs,
  and all of a view's strokes are formatted in one operation (2026-12-07: sorting 2.4 s to 0.4 s
  of sheet time, drawing 23 s to 21 s; a reprint 8.8–8.9 s to 8.2–8.5 s; the page's operators
  identical).
- **Meshing in Rust.** Element meshes come from rvt-rs, compiled into the extension and run
  in-process on a thread that releases Python's lock.
- **Element records read in Rust.** A record body's object graph (`objgraph.Decoder.graph`) is
  read by the extension (`native/src/objgraph.rs`), with the class layouts Python compiles from
  the file's schema, into the same objects the Python reader makes. Reading is about twice as
  fast, and is then as fast as making those objects can be: `pickle.loads` makes them more
  slowly. Every record of Snowdon's 7 models (1.19 million) reads the same with both
  (2026-12-07: the models' caches on a first print 83 s to 74 s, the first print 104 s to 96 s;
  the pages the same). `RVT_PRT_PY_GRAPH=1` reads with Python.
- **Element fields read without the rest.** Phases and design options read two or three fields
  of every element record's root object. The extension walks each root without making the
  fields not asked for (`objgraph.root_fields`), the same 147,136 roots of Snowdon's 7 models
  as reading them whole: 7.7 s to 3.5 s a sweep. On the command line it ran beside rvt-rs's
  meshing thread, so a first print is no faster (89.7 / 91.6 s to 89.0 / 90.1 s); in the browser
  version, with no threads, the whole Snowdon HVAC set's first print took 669 s to 653 s
  (2026-12-13; the pages the same).
- **No collection after each cache where memory is not measured.** After building a cache, a
  process is collected and trimmed only once it has grown by 64 MB, as `/proc` tells. Where there
  is no `/proc` (the browser, macOS, Windows), every cache was followed by a full collection:
  in the browser version, which builds every model's caches in its one process, 87 s of the
  596 s Snowdon's seven models took (under the profiler). Such trims are now left out there; a
  model's caches done are still collected everywhere. The whole Snowdon HVAC set's first print
  in the browser: 652.6 / 654.4 s to 508.9 / 505.9 s, the tab's peak 4.44 GB to 4.37 GB
  (2026-12-13; the pages the same).
- **The browser version on GEOS 3.14.** Pyodide's shapely recipe builds GEOS 3.12.3, whose
  constrained Delaunay triangulation (each family solid's faces) took 79 s of the browser's 596 s
  model caches against 1.9 s natively on GEOS 3.14, where its other calls run 2.5 times slower
  than native. The Pages workflow builds the recipe on GEOS 3.14.1: the whole Snowdon HVAC set's
  first print in the browser 508.9 / 505.9 s to 428.4 s, the tab's peak the same; the plans'
  drawing lines differing from the command line's 18,193 to 595 (2026-12-13; scores the same).
- **The browser version with WebAssembly SIMD.** The extension was built for WebAssembly without
  SIMD, so the byte searches that are about a third of rvt-rs's export (each partition scanned
  for a record marker) ran a byte at a time. Built with `+simd128`, rvt-rs's export of the seven
  Snowdon models in WebAssembly under Node takes 89.6 s, not 133.6 s, with the same output; the
  whole Snowdon HVAC set's first print in the browser 434.8 / 428.4 s to 380.4 s, the tab's peak
  4.33 to 4.37 GB (2026-12-13; the pages the same but for the print stamp).
- **A family solid's faces meshed together.** A solid's faces (12 on average in Snowdon) are
  traced in Python and then made regions and triangles by shapely in one call each for all of
  them, rather than three or four calls a face; the face's surfaces are made once for the solid,
  not again for each neighbouring face, and its loops are chained and its curved edges divided
  with plain floats rather than an array per edge. Face by face (`savedgraphics._face_triangles`)
  remains for a solid shapely fails on. Every solid of Snowdon's 7 models meshes to the same
  vertices and triangles (2026-12-08: meshing 33.9 s to 17.8 s on one core, Architectural's
  15.6 s to 8.9 s; the first print 96 s to 88 s; the pages the same).
- **A family solid's B-rep walked in Rust.** Its faces' loops as (u, v) rings and its edges as
  xyz polylines (`_face_rings`, `_solid_edges`) come from the extension (`native/src/brep.rs`),
  which reads the objects the record reader made and does the Python code's arithmetic in its
  order (numpy's `@` as its BLAS's chain of fused multiply-adds). What the Python code would
  fail at in an unexpected way, it hands back, for Python to walk. Every solid of Snowdon's 7
  models meshes and outlines the same, none handed back (2026-12-08: a model's symbols and
  meshes 39.4 s to 29.8 s on one core, Architectural's 20.3 s to 15.2 s; the first print 88 s
  to 87 s, its models' caches now waiting on the order they are built in; the pages the same).
  `RVT_PRT_PY_BREP=1` walks in Python.
- **A model's meshes taken up before its saved graphics are decoded.** rvt-rs meshes a model on
  a thread while its lighter caches are decoded; its meshes are then taken up and saved, and
  only then are its saved graphics decoded. Decoded beside the meshing, they peaked while rvt-rs
  still held its memory (2026-12-08: Snowdon Architectural by itself 3.36 GB to 2.79 GB, Plumbing
  1.46 to 1.10; the first print 86.3–87.8 s to 83.8–85.3 s, the least memory left free during it
  2.2–2.5 GB to 2.95–3.04 GB; the pages the same). The model waiting for its meshes takes
  longer by itself (Architectural 30.5 s to 43.5 s), but its main thread waits while the other
  models' workers have the cores.

## Memory

| Situation | What it needs |
|---|---|
| Warm print | About 1 GB, plus each sheet's own. Snowdon HVAC's 18 sheets: 0.6 GB in the main process |
| A sheet with a section or elevation of a whole building | 1.5 to 2 GB of its own |
| Cold print, 8 GB machine | Three or four models' caches built at once. The largest worker (Snowdon's Architectural link) peaks at about 1.6 GB, the printing process at 0.8 GB |
| Cold print, 4 GB machine | Caches built one at a time. About 3 GB free is needed for the largest |

4 GB works and 8 GB is recommended. With less memory, fewer sheets are drawn at once and the
print takes longer. The pages are the same.

### Many linked models

While the sheets are drawn, the printing process holds the geometry of every model they show,
and each sheet's process shares it. Snowdon's seven models take 0.36 GB; fifty can take more
memory than the machine has. When the models together would take more than half the free memory
(`RVT_PRT_MODELS_GB` sets the limit), the sheets are drawn in groups instead:

1. Where each model lies is read first, and each sheet's plans, sections and elevations are
   checked against it: a sheet shows the models its views' crops reach.
2. Sheets showing the same models are grouped, so that each group's models fit the limit. A
   sheet whose models are all loaded already joins the group whatever the limit, as it costs no
   memory.
3. Each group's models are loaded, its sheets drawn, and the models the next group does not show
   dropped. The pages are joined in sheet order at the end.

A model is loaded again for each group that shows it, so this is slower than holding them all, a
little where most sheets show most models (Snowdon, forced into groups: 19 s against 17) and much
less than loading the models for each sheet. On a simulated campus of 50 models (13.7 GB) and
1,000 sheets showing one to four each, a 3 GB limit gave 18 groups and 137 model loads, against
2,329 loads for one sheet at a time. The pages are the same either way.

How much memory a model takes is noted each time it is loaded (in the cache folder), and the
next print plans with that; before then it is taken as 2.5 times its caches' size on disk.

### The memory guard

A heavy sheet can need more memory than the machine has, and a machine that runs out of memory
can freeze or restart. rvt-prt guards against that on Linux and macOS:

1. Each sheet is drawn in a process of its own, with its address space capped at its share of
   the memory that is free.
2. The machine's free memory is watched while the sheets are drawn. Sheet processes start one a
   second, not all at once.
3. A sheet that runs short is drawn again with fewer sheets at once, then alone.
4. If it still does not fit, it is drawn without the model linework of its sections and
   elevations, and a message says so.
5. Only then is its page left blank, with a message. A sheet is never drawn unguarded.

The same applies to the cache-building workers of a cold print: each is capped, and a model
whose worker fails is built in the printing process instead.

The printing process itself is not capped.

On Windows there are no forked workers. Sheets are drawn one at a time in the calling process,
with no guard.

### What keeps heavy sections affordable

In a section or elevation, every line must be tested against every face that could hide it. For
Snowdon Towers' south elevation that is 3.1 million lines and 13 million triangles before
anything is done about it. rvt-prt leaves out what cannot matter before testing: elements,
lines and triangles outside the view's crop, elements wholly hidden behind nearer faces, and the
back faces of closed solids. That leaves 0.3 million lines and 1.4 million triangles.
A family instance is first tried by its mesh's box, grown by 1 ft, behind the faces of the
walls, floors and other elements drawn from their meshes; only if that leaves it in are its
saved graphics drawn, the costly part (Snowdon Architectural's South elevation: 12,775 of its
15,237 family instances left out so). Whether a family's mesh is closed is worked out once, not
once each time it is placed, and the boxes too large for the search grid's cells are listed once
a grid, not once for each block of lines. Which lines lie behind which triangles, each pair of
a line and a triangle whose boxes meet tried, is found in the native extension (`behind.rs`), its
arithmetic numpy's to the bit: A200's two views 18.0 s and 10.6 s to 6.0 s and 2.7 s.
2026-12-08: Snowdon Architectural's A200, two whole-building elevations, 122 s to 62 s before the
extension's part; the 55 sheets' first print 300 s to 121 s with it, and 106 s with lines
intersected with the view plane's cut sections only where a prepared test finds they meet them.
Whether an element is hidden whole behind several faces is found by taking them from its box one
at a time; it is no longer tried when a corner, the middle of a side or the centre of its box is
reached by none of them, nor tried on once a point of what is left is reached by none of the
faces still to come (within 10⁻⁶ ft, so a sliver GEOS takes away counts as reached). That left
out half of the subtractions, with the same elements hidden on every one of the five heaviest
sheets' 22 views (38.4 s to 24.1 s). A family's saved graphics, drawn in the first pass for its
box, are kept for the second rather than drawn again. The 55 sheets' first print 106 s to
91–97 s, the pages the same.

An elevation with no far clip (Snowdon's are) reaches through the whole building: its depth and
crop leave nothing out, and what lies behind the facade must be found hidden, not skipped.

## Tuning

| You want | Do this |
|---|---|
| A faster print on a machine with memory to spare | Nothing. The defaults use every core |
| To keep the machine usable while printing | `-j 2`, or fewer |
| A cold print on a 4 GB machine | `--geometry-jobs 1`, and close other programs |
| One heavy sheet that failed | `--sheet X -j 1`, so it has all the memory |
| No progress output | `-q` |

## History

Snowdon HVAC, warm, 18 sheets: 1,277 s and 3.5 GB at first, then 415 s, 78 s, 21 s (before
sections, hidden lines and the model's own families were drawn), 52.6 s with whole-building
sections and per-sheet memory caps (2026-10-18), 32 s (2026-10-24), and 28 s now, 23 s of it drawing
(2026-11-10; 37 s, 32 s of it drawing, measured the same day before the change).

With rvt-rs v0.23.0 (2026-11-14), which meshes round ducts round (Snowdon HVAC: 31,000
triangles to 115,000): 38 s warm, then 30 s with pages finished in their sheets' processes and
no housekeeping on a warm print, then 17 to 18 s with each plan view's linework kept and the
sheets started by what they need, then 16.8 s with saved graphics read as joined arrays; with
rvt-rs 0.28.0 (2026-12-07) 13.4 to 14.3 s, then 10.7 to 10.9 s with each view's linework
drawn in few calls, 10.2 to 10.4 s with pages compressed at a lower effort,
9.8 to 9.9 s with a 3D view drawn as one content stream, 9.1 to 9.2 s with cut
patterns clipped by scanline, 8.8 to 8.9 s with images deflated once, and 8.2 to 8.5 s with linework sorted by pen per
element. Its
peak in the printing process fell from 1.2 GB to 0.67 GB. A first print takes 6 to 11 s more
since elements demolished before the last phase are meshed too (one more export of Snowdon's
Facades link).

Cold: about 553 s, then 193 s (2026-10-24: each model's caches in a process of its own), then
110 to 116 s (2026-10-25), 132 s with rvt-rs v0.10.0-4, whose meshing is slower, and 130 to
137 s with v0.23.0.

At release 0.1.0 (2026-11-15, rvt-rs 0.24.0): 126 s cold into an empty cache, then 20 s warm.
At release 0.4.0 (2026-12-31, rvt-rs 0.30.0): 70 to 73 s cold, then 5.3 to 5.5 s warm.

## Benchmarks

```bash
python -m rvt_prt.metrics.geobench backends --repeat 3     # the mesher, on Snowdon's 7 models
python -m rvt_prt.metrics.geobench scaling --jobs 1,2,3,4  # --geometry-jobs into an empty cache
python -m rvt_prt.metrics.geobench versions --corpus DIR   # one project per year folder
python -m rvt_prt.metrics.geobench summary                 # bench/geometry.md from bench/geometry.jsonl
```

Each measurement runs in a fresh process under an address-space cap (`--cap`, 5.5 GB) and records
stage times, the peak memory of the process and its children, and the machine's peak use, in
`bench/geometry.jsonl`. `bench/geometry.md` has the tables of the latest runs, and
`bench/rvtrs.md` compares rvt-rs revisions element by element.
