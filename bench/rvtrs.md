# rvt-rs v0.25.0 -> v0.28.0

Generated 2026-12-07 09:24 by `python -m rvt_prt.metrics.rvtrs diff`.
Old: `v0.25.0` crates.io  
New: `v0.28.0` crates.io  
Elements matched by tag; box moved more than 0.001 ft, volume by more than 1%.

| File | Old | New | Elements | Triangles | Lost | Gained | Class | Box | Volume | Other | s | MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Snowdon Architectural | ok | ok | 6050 → 6050 | 127328 → 127328 | 0 | 0 | 0 | 0 | 0 | 0 | 25.59 → 25.19 | 834 → 834 |
| Snowdon Electrical | ok | ok | 2428 → 2428 | 29136 → 29136 | 0 | 0 | 0 | 0 | 0 | 0 | 6.05 → 5.63 | 395 → 395 |
| Snowdon Facades | ok | ok | 474 → 474 | 7716 → 7716 | 0 | 0 | 0 | 0 | 0 | 0 | 10.77 → 10.65 | 376 → 376 |
| Snowdon Plumbing | ok | ok | 6243 → 6243 | 333476 → 333476 | 0 | 0 | 0 | 0 | 0 | 0 | 8.55 → 8.21 | 479 → 479 |
| Snowdon Site | ok | ok | 64 → 64 | 3780 → 3780 | 0 | 0 | 0 | 0 | 0 | 0 | 5.02 → 4.53 | 402 → 402 |
| Snowdon Structural | ok | ok | 1284 → 1284 | 30908 → 30908 | 0 | 0 | 77 | 0 | 0 | 0 | 4.74 → 4.44 | 316 → 316 |
| Snowdon HVAC | ok | ok | 2596 → 2596 | 114752 → 114752 | 0 | 0 | 0 | 0 | 0 | 0 | 3.51 → 3.33 | 269 → 276 |
| test02 | ok | ok | 14 → 14 | 228 → 228 | 0 | 0 | 0 | 0 | 0 | 0 | 0.67 → 0.65 | 118 → 118 |
| testfamily | ok | ok | 6 → 6 | 72 → 72 | 0 | 0 | 0 | 0 | 0 | 0 | 0.2 → 0.19 | 99 → 99 |

## Test oracles

| Oracle | Score | Old | New | Δ points |
|---|---|---|---|---|
| testfamily | line recall | 100.00% | 100.00% | +0.00 |
| testfamily | line precision | 100.00% | 100.00% | +0.00 |
| test02 | line recall | 98.67% | 98.67% | +0.00 |
| test02 | line precision | 99.51% | 99.51% | +0.00 |
| test02 | text recall | 90.00% | 90.00% | +0.00 |
| test02 | ink recall | 100.00% | 100.00% | +0.00 |
| test02 | ink precision | 93.11% | 93.11% | +0.00 |

## Snowdon Structural

| Change | Class | Elements | Example tags |
|---|---|---|---|
| class | IfcFooting -> IfcSlab | 77 | 786476, 671837, 786555, 786614, 786615 |
