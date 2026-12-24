# rvt-rs v0.28.0 -> v0.30.0

Generated 2026-12-23 19:17 by `python -m rvt_prt.metrics.rvtrs diff`.
Old: `v0.28.0` crates.io  
New: `v0.30.0` crates.io  
Elements matched by tag; box moved more than 0.001 ft, volume by more than 1%.

| File | Old | New | Elements | Triangles | Lost | Gained | Class | Box | Volume | Other | s | MB |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Snowdon Architectural | ok | ok | 6050 → 6171 | 127328 → 132176 | 0 | 121 | 134 | 0 | 0 | 501 | 25.29 → 22.51 | 834 → 1026 |
| Snowdon Electrical | ok | ok | 2428 → 2428 | 29136 → 29136 | 0 | 0 | 0 | 0 | 0 | 530 | 5.64 → 5.08 | 395 → 426 |
| Snowdon Facades | ok | ok | 474 → 474 | 7716 → 7716 | 0 | 0 | 0 | 0 | 0 | 45 | 10.48 → 9.18 | 377 → 497 |
| Snowdon Plumbing | ok | ok | 6243 → 6404 | 333476 → 335408 | 0 | 161 | 179 | 0 | 0 | 0 | 8.23 → 8.34 | 479 → 493 |
| Snowdon Site | ok | ok | 64 → 86 | 3780 → 4044 | 0 | 22 | 0 | 0 | 0 | 10 | 4.5 → 4.31 | 403 → 459 |
| Snowdon Structural | ok | ok | 1284 → 1298 | 30908 → 154696 | 0 | 14 | 0 | 0 | 411 | 36 | 4.45 → 4.79 | 317 → 502 |
| Snowdon HVAC | ok | ok | 2596 → 2627 | 114752 → 115124 | 0 | 31 | 0 | 0 | 0 | 0 | 3.48 → 3.4 | 277 → 279 |
| test02 | ok | ok | 14 → 14 | 228 → 228 | 0 | 0 | 0 | 0 | 0 | 0 | 0.65 → 0.58 | 119 → 122 |
| testfamily | ok | ok | 6 → 6 | 72 → 72 | 0 | 0 | 0 | 0 | 0 | 0 | 0.19 → 0.18 | 99 → 101 |

## Test oracles

| Oracle | Score | Old | New | Δ points |
|---|---|---|---|---|
| testfamily | line recall | 100.00% | 100.00% | +0.00 |
| testfamily | line precision | 100.00% | 100.00% | +0.00 |
| test02 | line recall | 98.67% | 98.67% | +0.00 |
| test02 | line precision | 99.51% | 99.51% | +0.00 |
| test02 | text recall | 90.00% | 90.00% | +0.00 |
| test02 | ink recall | 100.00% | 100.00% | +0.00 |
| test02 | ink precision | 93.09% | 93.09% | +0.00 |

## Snowdon Architectural

| Change | Class | Elements | Example tags |
|---|---|---|---|
| class | IfcSanitaryTerminal -> IfcFlowTerminal | 134 | 1392647, 1392648, 786594, 786599, 786610 |
| family | IfcMember | 93 | 622051, 622055, 1644703, 1644704, 1644705 |
| family | IfcBuildingElementProxy | 7 | 2033509, 2033525, 2034755, 1514545, 2239073 |
| gained | IfcGeographicElement | 75 | 1409810, 1409918, 1409937, 1409956, 791516 |
| gained | IfcSpace | 46 | 2494761, 2494785, 2494789, 2494820, 2492875 |
| materials | IfcMember | 157 | 622040, 622041, 622047, 622051, 622055 |
| materials | IfcRailing | 131 | 1644711, 1644715, 2235181, 1623273, 1607299 |
| materials | IfcStairFlight | 43 | 1556760, 622042, 688520, 688860, 688940 |
| materials | IfcSlab | 25 | 622044, 1644699, 1394726, 2134315, 1397309 |
| materials | IfcCurtainWall | 18 | 1593678, 1593679, 1593693, 1593694, 1593695 |
| materials | IfcRoof | 17 | 1935345, 1985275, 759489, 1924305, 1924316 |
| materials | IfcBuildingElementProxy | 9 | 1428699, 2006793, 2006856, 2007014, 1500975 |
| materials | IfcWall | 1 | 1996153 |

## Snowdon Electrical

| Change | Class | Elements | Example tags |
|---|---|---|---|
| family | IfcCableCarrierSegment | 530 | 1540173, 1540181, 1540238, 1630467, 1630479 |

## Snowdon Facades

| Change | Class | Elements | Example tags |
|---|---|---|---|
| materials | IfcBuildingElementProxy | 39 | 658435, 608310, 658689, 658698, 658708 |
| materials | IfcRoof | 6 | 1247248, 1247306, 1247352, 1247924, 1248098 |

## Snowdon Plumbing

| Change | Class | Elements | Example tags |
|---|---|---|---|
| class | IfcSanitaryTerminal -> IfcFlowTerminal | 179 | 1474652, 1474793, 1474911, 1411040, 1411455 |
| gained | IfcValve | 126 | 1671776, 1573712, 1625218, 1639747, 1394273 |
| gained | IfcBuildingElementProxy | 35 | 1426157, 1426414, 1426502, 1426612, 1658526 |

## Snowdon Site

| Change | Class | Elements | Example tags |
|---|---|---|---|
| family | IfcBuildingElementProxy | 1 | 1348443 |
| gained | IfcGeographicElement | 22 | 1190916, 1264941, 1139274, 1139275, 1160010 |
| materials | IfcSlab | 7 | 1340680, 1325862, 1332009, 1266992, 1139535 |
| materials | IfcRailing | 2 | 1139376, 1348313 |

## Snowdon Structural

| Change | Class | Elements | Example tags |
|---|---|---|---|
| family | IfcFooting | 9 | 676633, 677215, 670988, 671001, 671013 |
| gained | IfcReinforcingBar | 14 | 835634, 835816, 836956, 834072, 834899 |
| materials | IfcSlab | 12 | 790567, 680685, 680724, 722041, 726219 |
| materials | IfcFooting | 9 | 676633, 677215, 670988, 671001, 671013 |
| triangles | IfcBeam | 4 | 795779, 640539, 702228, 797187 |
| triangles | IfcColumn | 2 | 608216, 608223 |
| volume | IfcBeam | 373 | 770055, 770056, 770057, 770058, 626834 |
| volume | IfcColumn | 38 | 643097, 663713, 705124, 779278, 706126 |

## Snowdon HVAC

| Change | Class | Elements | Example tags |
|---|---|---|---|
| gained | IfcDuctSegment | 31 | 1466432, 1466577, 1474770, 1467362, 1467548 |
